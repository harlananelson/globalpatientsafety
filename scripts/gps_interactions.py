#!/usr/bin/env python3
"""Label-text notes for a medicine list a person will take to an appointment.

NLM retired the RxNav interaction API in January 2024. This module reads
current openFDA drug labels (CC0) and looks for mentions of the other
products, their ingredients, brands, and a maintained class list.

Three states only:
  mention     — a label passage names the other product, ingredient, or class
  no_mention  — labels were read and no such passage was found
  unchecked   — a label could not be fetched or read

"no_mention" is not a finding that the combination is fine to take together.
This module never returns a safety conclusion.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

OPENFDA_URL = "https://api.fda.gov/drug/label.json"
RXNAV_URL = "https://rxnav.nlm.nih.gov/REST/rxcui.json"
DAILYMED_SET = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
USER_AGENT = "globalpatientsafety-scan/1 (+https://globalpatientsafety.com/scan)"
LABEL_TTL_S = 7 * 24 * 3600
LABEL_TIMEOUT_S = 15
LABELS_PER_INGREDIENT = 4
QUOTE_RADIUS = 180

SECTIONS = (
    "drug_interactions",
    "boxed_warning",
    "contraindications",
    "warnings_and_cautions",
    "warnings",
    "ask_doctor_or_pharmacist",
    "do_not_use",
)

# Class names as they appear on labels, plus member ingredients.
# Matching a class term on one product's label flags a pair when the other
# product's ingredient is in that class.
CLASS_LIST: dict[str, tuple[str, ...]] = {
    "cyp3a4 inhibitor": (
        "ketoconazole", "itraconazole", "clarithromycin", "erythromycin",
        "ritonavir", "cobicistat", "nefazodone", "voriconazole", "posaconazole",
    ),
    "strong cyp3a4 inhibitor": (
        "ketoconazole", "itraconazole", "clarithromycin", "ritonavir",
        "cobicistat", "nefazodone", "voriconazole", "posaconazole",
    ),
    "cyp3a4 substrate": (
        "simvastatin", "lovastatin", "atorvastatin", "midazolam", "triazolam",
    ),
    "nsaid": (
        "ibuprofen", "naproxen", "diclofenac", "celecoxib", "meloxicam",
        "indomethacin", "ketorolac", "aspirin",
    ),
    "nsaids": (
        "ibuprofen", "naproxen", "diclofenac", "celecoxib", "meloxicam",
        "indomethacin", "ketorolac", "aspirin",
    ),
    "sedative": (
        "zolpidem", "eszopiclone", "zaleplon", "diazepam", "lorazepam",
        "alprazolam", "clonazepam", "temazepam",
    ),
    "benzodiazepine": (
        "diazepam", "lorazepam", "alprazolam", "clonazepam", "temazepam",
    ),
    "opioid": (
        "oxycodone", "hydrocodone", "morphine", "fentanyl", "tramadol",
        "codeine", "hydromorphone",
    ),
    "ssri": (
        "fluoxetine", "sertraline", "paroxetine", "citalopram", "escitalopram",
        "fluvoxamine",
    ),
    "maoi": (
        "phenelzine", "tranylcypromine", "isocarboxazid", "selegiline",
    ),
    "anticoagulant": (
        "warfarin", "apixaban", "rivaroxaban", "dabigatran", "edoxaban",
    ),
    "statin": (
        "simvastatin", "atorvastatin", "rosuvastatin", "pravastatin",
        "lovastatin", "fluvastatin", "pitavastatin",
    ),
    "ace inhibitor": (
        "lisinopril", "enalapril", "ramipril", "benazepril", "quinapril",
    ),
    "potassium-sparing diuretic": (
        "spironolactone", "eplerenone", "amiloride", "triamterene",
    ),
}

SALT_WORDS = frozenset("""
    acetate hydrochloride hydrobromide sodium potassium calcium maleate
    succinate tartrate mesylate besylate sulfate phosphate fumarate
    hcl anhydrous monohydrate dihydrate
""".split())

Opener = Callable[..., Any]


def fold(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z]+", " ", text.casefold())).strip()


def normalize_name(name: str) -> str:
    words = [w for w in fold(name).split() if w not in SALT_WORDS]
    return " ".join(words) if words else fold(name)


def _now() -> float:
    return time.time()


class LabelCache:
    """Shared public-label cache. Keys are ingredient queries, never a user."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._lock = threading.Lock()
        self._inflight: dict[str, threading.Event] = {}

    def get(self, key: str) -> list[dict[str, Any]] | None:
        with self._lock:
            hit = self._data.get(key)
            if hit and _now() - hit[0] < LABEL_TTL_S:
                return hit[1]
        return None

    def put(self, key: str, labels: list[dict[str, Any]]) -> None:
        with self._lock:
            self._data[key] = (_now(), labels)


def _openfda_url(query: str, api_key: str) -> str:
    params = {"search": query, "limit": str(LABELS_PER_INGREDIENT)}
    if api_key:
        params["api_key"] = api_key
    return OPENFDA_URL + "?" + urllib.parse.urlencode(params)


def _label_query(ingredient: str, brand: str | None, route: str | None) -> str:
    generic = f'openfda.generic_name:"{ingredient}"'
    parts = [generic]
    if brand:
        parts.append(f'openfda.brand_name:"{brand}"')
    if route and route not in ("unknown", "other"):
        parts.append(f'openfda.route:"{route.upper()}"')
    # Prefer brand+route when both exist; openFDA ANDs terms with +.
    if brand and route and route not in ("unknown", "other"):
        return (
            f'openfda.brand_name:"{brand}" AND openfda.generic_name:"{ingredient}" '
            f'AND openfda.route:"{route.upper()}"'
        )
    if brand:
        return f'openfda.brand_name:"{brand}" AND openfda.generic_name:"{ingredient}"'
    return generic


def fetch_labels(ingredient: str, brand: str | None = None, route: str | None = None,
                 opener: Opener | None = None, api_key: str = "",
                 cache: LabelCache | None = None) -> list[dict[str, Any]]:
    key = fold(f"{ingredient}|{brand or ''}|{route or ''}")
    if cache is not None:
        hit = cache.get(key)
        if hit is not None:
            return hit
    queries = [_label_query(ingredient, brand, route)]
    if brand or (route and route not in ("unknown", "other")):
        queries.append(_label_query(ingredient, None, None))
    last_error: Exception | None = None
    labels: list[dict[str, Any]] = []
    open_ = opener or urllib.request.urlopen
    for query in queries:
        req = urllib.request.Request(
            _openfda_url(query, api_key),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with open_(req, timeout=LABEL_TIMEOUT_S) as resp:
                raw = resp.read().decode("utf-8")
            payload = json.loads(raw)
        except urllib.error.HTTPError as exc:
            try:
                exc.read()
            except Exception:
                pass
            exc.close()
            if exc.code == 404:
                continue
            last_error = exc
            continue
        except (TimeoutError, urllib.error.URLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            last_error = exc
            continue
        results = payload.get("results") if isinstance(payload, dict) else None
        if isinstance(results, list) and results:
            labels = [r for r in results if isinstance(r, dict)]
            break
    if cache is not None and labels:
        cache.put(key, labels)
    if not labels and last_error is not None:
        raise last_error
    return labels


def _section_texts(label: dict[str, Any]) -> list[tuple[str, str]]:
    out = []
    for section in SECTIONS:
        value = label.get(section)
        if isinstance(value, list):
            text = "\n".join(str(v) for v in value if v)
        elif isinstance(value, str):
            text = value
        else:
            continue
        if text.strip():
            out.append((section, text))
    return out


def _set_id(label: dict[str, Any]) -> str:
    openfda = label.get("openfda") or {}
    ids = openfda.get("spl_set_id") or []
    if ids:
        return str(ids[0])
    return str(label.get("set_id") or "")


def _quote_around(text: str, needle: str) -> str:
    folded = text.casefold()
    idx = folded.find(needle.casefold())
    if idx < 0:
        return text[: QUOTE_RADIUS * 2].strip()
    start = max(0, idx - QUOTE_RADIUS)
    end = min(len(text), idx + len(needle) + QUOTE_RADIUS)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "…" + snippet
    if end < len(text):
        snippet = snippet + "…"
    return snippet


def _needles_for(product: dict[str, Any]) -> list[str]:
    names: list[str] = []
    brand = product.get("brand")
    if isinstance(brand, str) and brand.strip():
        names.append(brand.strip())
    for item in product.get("active_ingredients") or []:
        if not isinstance(item, dict):
            continue
        for key in ("faers_name", "name"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                names.append(value.strip())
                names.append(normalize_name(value))
    # Class labels that this product belongs to, so the other label can
    # mention "strong CYP3A4 inhibitors" rather than the generic name.
    ingredients = {
        normalize_name(str(item.get("faers_name") or item.get("name") or ""))
        for item in (product.get("active_ingredients") or [])
        if isinstance(item, dict)
    }
    for class_name, members in CLASS_LIST.items():
        if ingredients & {normalize_name(m) for m in members}:
            names.append(class_name)
    # Unique, longest first so "acetaminophen" wins over a short token.
    seen: set[str] = set()
    ordered = []
    for name in sorted({n for n in names if n and len(fold(n)) >= 4}, key=lambda s: -len(s)):
        key = fold(name)
        if key not in seen:
            seen.add(key)
            ordered.append(name)
    return ordered


def _find_mention(labels: list[dict[str, Any]], needles: list[str]) -> dict[str, Any] | None:
    for label in labels:
        set_id = _set_id(label)
        for section, text in _section_texts(label):
            folded = fold(text)
            for needle in needles:
                token = fold(needle)
                if token and token in folded:
                    return {
                        "section": section,
                        "quote": _quote_around(text, needle),
                        "matched": needle,
                        "set_id": set_id,
                        "dailymed": (DAILYMED_SET + set_id) if set_id else "https://dailymed.nlm.nih.gov/",
                    }
    return None


def duplicate_ingredients(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    index: dict[str, list[str]] = {}
    for product in products:
        label = product.get("brand") or product.get("display_name") or "unnamed product"
        seen_here: set[str] = set()
        for item in product.get("active_ingredients") or []:
            if not isinstance(item, dict):
                continue
            name = normalize_name(str(item.get("faers_name") or item.get("name") or ""))
            if not name or name in seen_here:
                continue
            seen_here.add(name)
            index.setdefault(name, []).append(str(label))
    flags = []
    for name, owners in sorted(index.items()):
        unique_owners = list(dict.fromkeys(owners))
        if len(unique_owners) >= 2:
            flags.append({
                "ingredient": name,
                "products": unique_owners,
                "note": (
                    f"{name} appears in more than one product on this list. "
                    "Bring this to the appointment so the clinician can see the overlap."
                ),
            })
    return flags


def check_interactions(products: list[dict[str, Any]],
                       opener: Opener | None = None,
                       api_key: str = "",
                       cache: LabelCache | None = None,
                       label_fetcher: Callable[..., list[dict[str, Any]]] | None = None
                       ) -> dict[str, Any]:
    """Compare every product pair using openFDA label text."""
    fetcher = label_fetcher or (
        lambda ingredient, brand=None, route=None: fetch_labels(
            ingredient, brand, route, opener=opener, api_key=api_key, cache=cache
        )
    )
    labels_by_product: list[list[dict[str, Any]] | None] = []
    fetch_errors: list[str | None] = []
    for product in products:
        ingredients = [
            normalize_name(str(item.get("faers_name") or item.get("name") or ""))
            for item in (product.get("active_ingredients") or [])
            if isinstance(item, dict)
        ]
        ingredients = [n for n in ingredients if n]
        collected: list[dict[str, Any]] = []
        error = None
        if not ingredients:
            error = "no ingredient to look up"
        for ingredient in ingredients:
            try:
                collected.extend(fetcher(
                    ingredient,
                    brand=product.get("brand"),
                    route=product.get("route"),
                ) or [])
            except Exception:
                error = "could not read labels"
        labels_by_product.append(collected if collected else None)
        fetch_errors.append(None if collected else (error or "could not read labels"))

    pairs = []
    for i in range(len(products)):
        for j in range(i + 1, len(products)):
            left, right = products[i], products[j]
            left_name = left.get("brand") or left.get("display_name") or f"product {i + 1}"
            right_name = right.get("brand") or right.get("display_name") or f"product {j + 1}"
            mention = None
            direction = None
            if labels_by_product[i]:
                mention = _find_mention(labels_by_product[i], _needles_for(right))
                if mention:
                    direction = "left_label"
            if mention is None and labels_by_product[j]:
                mention = _find_mention(labels_by_product[j], _needles_for(left))
                if mention:
                    direction = "right_label"
            if mention:
                state = "mention"
                summary = "label mentions this combination"
            elif labels_by_product[i] is None or labels_by_product[j] is None:
                state = "unchecked"
                summary = "could not check"
            else:
                state = "no_mention"
                summary = "no mention found"
            pairs.append({
                "left": left_name,
                "right": right_name,
                "state": state,
                "summary": summary,
                "direction": direction,
                "section": None if not mention else mention["section"],
                "quote": None if not mention else mention["quote"],
                "matched": None if not mention else mention["matched"],
                "dailymed": None if not mention else mention["dailymed"],
                "note": (
                    "Not finding a mention does not mean there is none. "
                    "This is information for the appointment, not a conclusion about the combination."
                ),
            })
    return {
        "pairs": pairs,
        "duplicates": duplicate_ingredients(products),
        "source": "openFDA drug labels (CC0) and DailyMed",
        "disclaimer": (
            "Label text is quoted for discussion with a clinician. "
            "Not finding a mention does not mean there is none. "
            "This is not medical advice."
        ),
    }


def rxnav_normalize(name: str, opener: Opener | None = None) -> str:
    """Best-effort RxNorm lookup. Returns the folded input if RxNav is down."""
    query = urllib.parse.urlencode({"name": name})
    req = urllib.request.Request(
        RXNAV_URL + "?" + query,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    open_ = opener or urllib.request.urlopen
    try:
        with open_(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        ids = ((payload.get("idGroup") or {}).get("rxnormId")) or []
        if ids:
            return normalize_name(name)
    except (TimeoutError, urllib.error.URLError, urllib.error.HTTPError,
            json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        pass
    return normalize_name(name)
