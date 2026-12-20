#!/usr/bin/env python3
"""ClinicalTrials.gov pipeline endpoint for globalpatientsafety.com.

GET /pipeline?sponsor=Sanofi
  format omitted + Accept: text/html  -> HTML (the human page)
  format omitted otherwise             -> JSON
  format=json | brief | html
  role omitted                         -> lead sponsor only
  role=collaborator | any              -> collaborator only, or either

Registry facts only. Study ids are copied from the API response.
A timeout or a 5xx from ClinicalTrials.gov is 503/502, never an empty 200.

  python3 scripts/gps_pipeline.py --bind 127.0.0.1 --port 3843
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from difflib import get_close_matches
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

CT_URL = "https://clinicaltrials.gov/api/v2/studies"
SOURCE = "clinicaltrials.gov/api/v2"
DISCLAIMER = (
    "Registry facts from ClinicalTrials.gov. Not efficacy or safety conclusions."
)
FAERS_HYPOTHESIS_NOTE = (
    "FAERS disproportionality is a statistical hypothesis from spontaneous reports, "
    "not proof of causation."
)
TRIAGE_MODEL = "grok-4.7-build"
TRIAGE_DATE = "2026-12-17"
TRIAGE_PUBLISHED_COUNTS = (
    ("unclear", 7233),
    ("known-on-label", 1992),
    ("indication-confound", 1165),
    ("mechanism-or-expected", 407),
    ("genuine-novel", 384),
    ("product-quality", 276),
)
TRIAGE_SOURCE = f"Grok label reading, {TRIAGE_MODEL}, run {TRIAGE_DATE}, 11,457 pairs"
TRIAGE_LABEL_SOURCE = (
    f"FDA label text as cached for the 2026-12-06 export; "
    f"classified by {TRIAGE_MODEL}, {TRIAGE_DATE}"
)
TRIAGE_SOURCE_TYPE = "AI reading of cached FDA label text (not primary FAERS counts)"
TRIAGE_MEANING = (
    "AI label reading is separate from the live novel/known/? string-match flag on faers.mobi. "
    "'Not on current label (Grok reading)' (genuine-novel) means not matched on the "
    "current cached FDA label, not a confirmed signal or proof of causation. "
    "'unclear' stays unclear (many unclear calls had empty cached label text)."
)
DEFAULT_TRIAGE_INDEX_PATH = "/var/cache/gps-portfolio/triage_index.json"
INTERVENTION_PREFIX_RE = re.compile(r"^(drug|biological|combination product)\s*:\s*", re.I)
DOSE_SUFFIX_RE = re.compile(r"\s+\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|ml|iu|units?|%)\b.*$", re.I)
NCT_RE = re.compile(r"^NCT[0-9]{8}$")
USER_AGENT = "globalpatientsafety-pipeline/1 (+https://globalpatientsafety.com/pipeline)"

STATUSES = (
    "RECRUITING",
    "ENROLLING_BY_INVITATION",
    "NOT_YET_RECRUITING",
    "ACTIVE_NOT_RECRUITING",
    "COMPLETED",
    "SUSPENDED",
    "TERMINATED",
    "WITHDRAWN",
    "UNKNOWN",
    "AVAILABLE",
    "NO_LONGER_AVAILABLE",
    "TEMPORARILY_NOT_AVAILABLE",
    "APPROVED_FOR_MARKETING",
    "WITHHELD",
)
PHASES = ("EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA")
# What a pipeline page means by "currently studying" when no status was asked for.
ONGOING = (
    "RECRUITING",
    "ENROLLING_BY_INVITATION",
    "NOT_YET_RECRUITING",
    "ACTIVE_NOT_RECRUITING",
)
STATUS_RANK = {name: i for i, name in enumerate(STATUSES)}
PHASE_RANK = {name: i for i, name in enumerate(
    ("PHASE4", "PHASE3", "PHASE2", "PHASE1", "EARLY_PHASE1", "NA")
)}

# Seed list for the picker. Free text still works; names are not expanded
# into competitors.
ROLES = ("lead", "collaborator", "any")
ROLE_TEXT = {
    "lead": (
        "Lead sponsor only. The name has to appear in the lead sponsor, "
        "including a company-family name such as Sanofi Pasteur. "
        "Collaborator-only trials are not included."
    ),
    "collaborator": (
        "Collaborator only. The name has to appear on a collaborator, "
        "and the lead sponsor is someone else."
    ),
    "any": (
        "Lead or collaborator. This is the ClinicalTrials.gov sponsor search."
    ),
}
SPONSORS = (
    "Pfizer", "Sanofi", "Novartis", "Roche", "Genentech",
    "Johnson & Johnson", "Janssen", "Merck", "AstraZeneca",
    "GlaxoSmithKline", "Eli Lilly", "Novo Nordisk", "Amgen", "AbbVie",
    "Bristol-Myers Squibb", "Gilead", "Bayer", "Boehringer Ingelheim",
    "Takeda", "Regeneron", "Biogen", "Moderna", "BioNTech", "Vertex",
    "CSL Behring", "Teva", "Astellas", "Daiichi Sankyo", "Eisai", "Otsuka",
    "UCB", "Ipsen", "Servier", "Alnylam", "Incyte", "Alexion", "BeiGene",
    "Sandoz", "Organon", "Viatris", "Horizon Therapeutics", "Seagen",
    "Genmab", "argenx", "Ionis", "BioMarin", "Sarepta", "Insmed",
    "Ultragenyx", "Blueprint Medicines",
)

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
COUNT_PAGE_SIZE = 1000
MAX_COUNT_PAGES = 25
TIMEOUT_S = 20
CACHE_TTL_S = 600

Opener = Callable[..., Any]
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_cache_lock = threading.Lock()
_counts_cache: dict[tuple[str, str, str, str, str], tuple[float, dict[str, Any]]] = {}
_counts_lock = threading.Lock()
_triage_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_triage_lock = threading.Lock()


def triage_display_label(cls: str | None) -> str:
    if not cls:
        return ""
    if cls == "genuine-novel":
        return "Not on current label (Grok reading)"
    return str(cls)


def faers_pair_link(drug: str, event: str) -> str:
    return "https://faers.mobi/?" + urllib.parse.urlencode({"drug": drug, "event": event})


def default_triage_summary() -> dict[str, Any]:
    return {
        "source": TRIAGE_SOURCE,
        "label_source": TRIAGE_LABEL_SOURCE,
        "source_type": TRIAGE_SOURCE_TYPE,
        "meaning": TRIAGE_MEANING,
        "hypothesis_note": FAERS_HYPOTHESIS_NOTE,
        "model": TRIAGE_MODEL,
        "run_date": TRIAGE_DATE,
        "total_pairs": sum(n for _, n in TRIAGE_PUBLISHED_COUNTS),
        "by_class": {k: v for k, v in TRIAGE_PUBLISHED_COUNTS},
    }


def load_triage_index(path: str | None = None) -> dict[str, Any] | None:
    target = path if path is not None else os.environ.get("GPS_TRIAGE_INDEX_PATH", DEFAULT_TRIAGE_INDEX_PATH)
    if not target:
        return None
    try:
        mtime = os.path.getmtime(target)
    except OSError:
        return None
    with _triage_lock:
        hit = _triage_cache.get(target)
        if hit and hit[0] == mtime:
            return hit[1]
    try:
        with open(target, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or not isinstance(data.get("by_drug"), dict):
            return None
    except (OSError, ValueError):
        return None
    with _triage_lock:
        _triage_cache[target] = (mtime, data)
    return data


def _intervention_candidates(name: str) -> list[str]:
    raw = re.sub(r"\s+", " ", name.strip())
    if not raw:
        return []
    out: list[str] = []
    def add(val: str) -> None:
        v = val.strip().casefold()
        if v and v not in out:
            out.append(v)
    add(raw)
    stripped = INTERVENTION_PREFIX_RE.sub("", raw).strip()
    add(stripped)
    no_dose = DOSE_SUFFIX_RE.sub("", stripped).strip()
    add(no_dose)
    if "(" in no_dose:
        add(no_dose.split("(", 1)[0].strip())
    return out


def match_study_triage(interventions: list[str],
                       triage_index: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not triage_index:
        return []
    by_drug = triage_index.get("by_drug") or {}
    if not isinstance(by_drug, dict):
        return []
    seen: set[str] = set()
    matches: list[dict[str, Any]] = []
    for raw_name in interventions:
        for cand in _intervention_candidates(raw_name):
            entry = by_drug.get(cand)
            if not entry or cand in seen:
                continue
            seen.add(cand)
            top_pairs = []
            for p in (entry.get("top_pairs") or [])[:2]:
                cls = p.get("triage_class")
                drug_name = str(p.get("drug") or cand)
                event_name = str(p.get("event") or "")
                top_pairs.append({
                    "drug": drug_name,
                    "event": event_name,
                    "eb05": p.get("eb05"),
                    "novel": p.get("novel"),
                    "triage_class": cls,
                    "triage_label": triage_display_label(cls),
                    "triage_reason": p.get("triage_reason"),
                    "triage_model": p.get("triage_model") or TRIAGE_MODEL,
                    "triage_date": p.get("triage_date") or TRIAGE_DATE,
                    "faers_pair_link": p.get("faers_pair_link") or faers_pair_link(drug_name, event_name),
                })
            matches.append({
                "intervention": raw_name,
                "matched_drug": cand,
                "total_pairs": int(entry.get("total") or len(top_pairs)),
                "by_class": dict(entry.get("by_class") or {}),
                "top_pairs": top_pairs,
            })
            break
    return matches


class UpstreamError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        out = []
        for item in value:
            if isinstance(item, str) and item:
                out.append(item)
            elif isinstance(item, dict) and item.get("name"):
                out.append(str(item["name"]))
        return out
    return []


def _name_has(name: str, query: str) -> bool:
    """True when the registry name contains the query, ignoring case."""
    folded = query.casefold()
    return bool(folded) and folded in name.casefold()


def _study_role(lead: str, collaborators: list[str], query: str) -> str | None:
    if not query:
        return None
    if _name_has(lead, query):
        return "lead"
    if any(_name_has(name, query) for name in collaborators):
        return "collaborator"
    return ""


def shape_study(raw: dict[str, Any], sponsor_query: str) -> dict[str, Any] | None:
    """Copy one study. Return None when the registry did not send an NCT id."""
    ps = raw.get("protocolSection") or {}
    nct = str((ps.get("identificationModule") or {}).get("nctId") or "")
    if not NCT_RE.match(nct):
        return None
    status_mod = ps.get("statusModule") or {}
    design = ps.get("designModule") or {}
    module = ps.get("sponsorCollaboratorsModule") or {}
    sponsor = module.get("leadSponsor") or {}
    collaborators = []
    for item in module.get("collaborators") or []:
        if isinstance(item, dict) and item.get("name"):
            collaborators.append(str(item["name"]))
    lead = str(sponsor.get("name") or "")
    ident = ps.get("identificationModule") or {}
    conditions = _as_list((ps.get("conditionsModule") or {}).get("conditions"))
    interventions = []
    for item in (ps.get("armsInterventionsModule") or {}).get("interventions") or []:
        if isinstance(item, dict) and item.get("name"):
            interventions.append(str(item["name"]))
        elif isinstance(item, str) and item:
            interventions.append(item)
    phases = _as_list(design.get("phases"))
    return {
        "nct_id": nct,
        "title": str(ident.get("briefTitle") or ""),
        "status": str(status_mod.get("overallStatus") or ""),
        "phases": phases,
        "conditions": conditions,
        "interventions": interventions,
        "lead_sponsor": lead,
        "role": _study_role(lead, collaborators, sponsor_query),
        "url": f"https://clinicaltrials.gov/study/{nct}",
    }


def _sort_key(study: dict[str, Any]) -> tuple:
    phases = study["phases"] or ["NA"]
    phase_rank = min(PHASE_RANK.get(p, 9) for p in phases)
    return (
        STATUS_RANK.get(study["status"], 50),
        phase_rank,
        study["title"].lower(),
        study["nct_id"],
    )


def shape_payload(payload: dict[str, Any], sponsor_query: str, retrieved_at: str,
                   role_filter: str | None = "lead", drug_query: str = "") -> dict[str, Any]:
    studies = []
    for raw in payload.get("studies") or []:
        if not isinstance(raw, dict):
            continue
        study = shape_study(raw, sponsor_query)
        if study is not None:
            studies.append(study)
    # n_studies stays the registry totalCount unless full-set counts override it.
    if not sponsor_query:
        for study in studies:
            study["role"] = None
        effective_role = None
    elif role_filter == "any":
        for study in studies:
            if study["role"] not in ("lead", "collaborator"):
                study["role"] = "collaborator"
        effective_role = "any"
    else:
        studies = [study for study in studies if study["role"] == role_filter]
        effective_role = role_filter
    studies.sort(key=_sort_key)
    by_phase: Counter[str] = Counter()
    by_status: Counter[str] = Counter()
    sponsors: Counter[str] = Counter()
    for study in studies:
        by_status[study["status"] or "UNKNOWN"] += 1
        sponsors[study["lead_sponsor"]] += 1 if study["lead_sponsor"] else 0
        labels = study["phases"] or ["NA"]
        for label in labels:
            by_phase[label] += 1
    matched = [name for name, _n in sponsors.most_common() if name]
    exact = [name for name in matched if sponsor_query and name.casefold() == sponsor_query.casefold()]
    total = payload.get("totalCount")
    try:
        n_studies = int(total) if total is not None else len(studies)
    except (TypeError, ValueError):
        n_studies = len(studies)
    return {
        "sponsor_query": sponsor_query,
        "drug_query": drug_query or None,
        "role_filter": effective_role,
        "sponsor_matched": (exact or matched or [None])[0] if sponsor_query else None,
        "matched_sponsors": matched,
        "retrieved_at": retrieved_at,
        "source": SOURCE,
        "n_studies": n_studies,
        "n_returned": len(studies),
        "counts_of": "returned",
        "sort": "recruiting_then_later_phase",
        "by_phase": dict(by_phase),
        "by_status": dict(by_status),
        "next_page_token": payload.get("nextPageToken") or None,
        "studies": studies,
        "disclaimer": DISCLAIMER,
    }


def suggestions_for(sponsor: str) -> list[str]:
    hits = get_close_matches(sponsor, SPONSORS, n=5, cutoff=0.55)
    low = sponsor.casefold()
    for name in SPONSORS:
        folded = name.casefold()
        if low and (low in folded or folded in low) and name not in hits:
            hits.append(name)
    return hits[:5]


def _essie_phrase(text: str) -> str:
    """Quote a sponsor so Essie treats it as one phrase, not separate words."""
    cleaned = text.replace('"', " ").replace("[", " ").replace("]", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return '"' + cleaned + '"'


def ct_request_url(sponsor: str, status: str, phase: str, limit: int,
                   page_token: str, role: str = "lead", drug: str = "",
                   fields: tuple[str, ...] | None = None) -> str:
    # query.spons matches lead, collaborator, and organization name.
    # The default asks only LeadSponsorName, so totalCount matches the rows.
    # A quoted phrase still matches a family name that contains it
    # ("Sanofi" matches "Sanofi Pasteur, a Sanofi Company").
    # drug uses query.intr so ClinicalTrials.gov registry synonyms and brand
    # names match (for example sarclisa -> isatuximab).
    field_list = fields or (
        "NCTId", "BriefTitle", "OverallStatus", "Phase",
        "LeadSponsorName", "CollaboratorName", "Condition", "InterventionName",
    )
    query = {
        "pageSize": str(limit),
        "countTotal": "true",
        "fields": ",".join(field_list),
    }
    advanced = []
    if sponsor:
        phrase = _essie_phrase(sponsor)
        if role == "lead":
            advanced.append(f"AREA[LeadSponsorName]{phrase}")
        elif role == "collaborator":
            advanced.append(f"AREA[CollaboratorName]{phrase}")
        else:
            query["query.spons"] = sponsor
    if drug:
        query["query.intr"] = drug
    if status:
        query["filter.overallStatus"] = status
    if phase:
        advanced.append(f"AREA[Phase]{phase}")
    if advanced:
        query["filter.advanced"] = " AND ".join(advanced)
    if page_token:
        query["pageToken"] = page_token
    return CT_URL + "?" + urllib.parse.urlencode(query)


def _fetch_url(url: str, opener: Opener | None = None) -> dict[str, Any]:
    now = time.time()
    if opener is None:
        with _cache_lock:
            hit = _cache.get(url)
            if hit and now - hit[0] < CACHE_TTL_S:
                return hit[1]
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    open_ = opener or urllib.request.urlopen
    try:
        with open_(req, timeout=TIMEOUT_S) as resp:
            raw = resp.read().decode("utf-8")
            code = getattr(resp, "status", 200)
    except urllib.error.HTTPError as exc:
        # 4xx from the registry is still an upstream failure for us: do not
        # turn it into an empty success.
        exc.close()
        status_out = 503 if exc.code == 429 else 502
        raise UpstreamError(status_out, f"ClinicalTrials.gov returned HTTP {exc.code}") from exc
    except (TimeoutError, urllib.error.URLError) as exc:
        raise UpstreamError(503, "ClinicalTrials.gov did not respond") from exc
    if code >= 500:
        raise UpstreamError(502, f"ClinicalTrials.gov returned HTTP {code}")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UpstreamError(502, "ClinicalTrials.gov returned a response that was not JSON") from exc
    if not isinstance(payload, dict):
        raise UpstreamError(502, "ClinicalTrials.gov returned an unexpected response")
    if opener is None:
        with _cache_lock:
            _cache[url] = (time.time(), payload)
    return payload


def fetch_payload(sponsor: str, status: str, phase: str, limit: int,
                  page_token: str, opener: Opener | None = None,
                  role: str = "lead", drug: str = "") -> dict[str, Any]:
    url = ct_request_url(sponsor, status, phase, limit, page_token, role, drug=drug)
    return _fetch_url(url, opener=opener)


def fetch_full_counts(sponsor: str, drug: str, status: str, phase: str,
                      role: str, opener: Opener | None = None) -> dict[str, Any]:
    """Walk all matching ClinicalTrials.gov pages (minimal fields, 1000/page)
    to compute full-set n_studies, by_phase, and by_status. Cached for CACHE_TTL_S.
    """
    cache_key = (sponsor.casefold(), drug.casefold(), status, phase, role if sponsor else "")
    now = time.time()
    if opener is None:
        with _counts_lock:
            hit = _counts_cache.get(cache_key)
            if hit and now - hit[0] < CACHE_TTL_S:
                return hit[1]
    count_fields = ("NCTId", "OverallStatus", "Phase", "LeadSponsorName", "CollaboratorName")
    by_phase: Counter[str] = Counter()
    by_status: Counter[str] = Counter()
    seen_ncts: set[str] = set()
    seen_tokens: set[str] = set()
    token = ""
    for _ in range(MAX_COUNT_PAGES):
        url = ct_request_url(
            sponsor, status, phase, COUNT_PAGE_SIZE, token,
            role=role, drug=drug, fields=count_fields,
        )
        payload = _fetch_url(url, opener=opener)
        for raw in payload.get("studies") or []:
            if not isinstance(raw, dict):
                continue
            study = shape_study(raw, sponsor)
            if study is None:
                continue
            if sponsor and role != "any" and study["role"] != role:
                continue
            nct = study["nct_id"]
            if nct in seen_ncts:
                continue
            seen_ncts.add(nct)
            by_status[study["status"] or "UNKNOWN"] += 1
            for label in (study["phases"] or ["NA"]):
                by_phase[label] += 1
        next_tok = str(payload.get("nextPageToken") or "").strip()
        if not next_tok or next_tok in seen_tokens:
            break
        seen_tokens.add(next_tok)
        token = next_tok
    result = {
        "n_studies": len(seen_ncts),
        "by_phase": dict(by_phase),
        "by_status": dict(by_status),
    }
    if opener is None:
        with _counts_lock:
            _counts_cache[cache_key] = (time.time(), result)
    return result


def validate(args: dict[str, str]) -> dict[str, Any] | UpstreamError | dict[str, Any]:
    """Return a query dict, or an error dict with status 400."""
    sponsor = re.sub(r"\s+", " ", (args.get("sponsor") or "").strip())
    raw_drug = args.get("drug")
    if not (raw_drug or "").strip():
        raw_drug = args.get("intervention")
    drug = re.sub(r"\s+", " ", (raw_drug or "").strip())
    status = (args.get("status") or "").strip().upper()
    phase = (args.get("phase") or "").strip().upper()
    # ALL is an explicit "do not filter". Empty means the ongoing default.
    token = (args.get("pagetoken") or args.get("page_token") or "").strip()
    fmt = (args.get("format") or "").strip().lower()
    role = (args.get("role") or "").strip().lower()
    if fmt not in ("", "json", "brief", "html"):
        return {"status": 400, "error": "unknown format", "allowed": ["json", "brief", "html"]}
    if role == "":
        role = "lead"
    elif role not in ROLES:
        return {"status": 400, "error": "unknown role", "allowed": list(ROLES)}
    if status and status != "ALL" and status not in STATUSES:
        return {"status": 400, "error": "unknown status", "allowed": ["ALL", *STATUSES]}
    if phase and phase not in PHASES:
        return {"status": 400, "error": "unknown phase", "allowed": list(PHASES)}
    raw_limit = (args.get("limit") or "").strip()
    if raw_limit == "":
        limit = DEFAULT_LIMIT
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            return {"status": 400, "error": "limit must be an integer",
                    "allowed": [f"1..{MAX_LIMIT}"]}
        if limit < 1 or limit > MAX_LIMIT:
            return {"status": 400, "error": f"limit must be from 1 to {MAX_LIMIT}",
                    "allowed": [f"1..{MAX_LIMIT}"]}
    if len(sponsor) > 200:
        return {"status": 400, "error": "sponsor is too long"}
    if len(drug) > 200:
        return {"status": 400, "error": "drug is too long"}
    submitted_empty = (not sponsor and not drug and
                       any(k in args for k in ("sponsor", "drug", "intervention")))
    return {
        "sponsor": sponsor,
        "drug": drug,
        "status": status,
        "phase": phase,
        "limit": limit,
        "page_token": token,
        "format": fmt,
        "role": role,
        "submitted_empty": submitted_empty,
    }


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _status_options(selected: str) -> str:
    parts = [
        '<option value=""' + ("" if selected else " selected") + ">Ongoing</option>",
        '<option value="ALL"' + (" selected" if selected == "ALL" else "") + ">Any status</option>",
    ]
    for value in STATUSES:
        sel = " selected" if value == selected else ""
        parts.append(f'<option value="{_esc(value)}"{sel}>{_esc(value)}</option>')
    return "\n".join(parts)


def _options(values: tuple[str, ...], selected: str) -> str:
    parts = ['<option value="">Any</option>']
    for value in values:
        sel = " selected" if value == selected else ""
        parts.append(f'<option value="{_esc(value)}"{sel}>{_esc(value)}</option>')
    return "\n".join(parts)


def _datalist() -> str:
    return "\n".join(f'<option value="{_esc(name)}"></option>' for name in SPONSORS)


def html_document(title: str, body: str, notice: str = "") -> str:
    alert = ""
    if notice:
        alert = (
            '<p class="notice" role="status">' + _esc(notice) + "</p>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)}</title>
  <meta name="description" content="Machine path: GET /pipeline?sponsor= returns JSON, and format=brief returns markdown. {DISCLAIMER}">
  <link rel="alternate" type="text/markdown" href="/pipeline.md">
  <link rel="alternate" href="/llms.txt" title="llms.txt">
  <link rel="service-desc" type="application/json" href="/openapi.json">
  <link rel="icon" href="/favicon.ico">
  <style>
    body {{ font-family: Inter, -apple-system, system-ui, sans-serif; background: #f8fafc; color: #1a2332; margin: 0; }}
    a {{ color: #0b4f6a; }}
    .skip-link {{ position: absolute; left: 0; top: -3rem; background: #fff; color: #0b4f6a; padding: .5rem 1rem; z-index: 5; }}
    .skip-link:focus {{ top: 0; }}
    nav {{ background: #1a2332; color: #fff; padding: .75rem 1.25rem; }}
    nav a {{ color: #d7eef8; margin-right: 1rem; }}
    .llm-access {{ background: #e7eef3; color: #1a2332; padding: .75rem 1.25rem; }}
    .llm-access a {{ color: #0b4f6a; }}
    main {{ max-width: 960px; margin: 0 auto; padding: 1.5rem 1.25rem 3rem; }}
    h1 {{ font-weight: 500; }}
    label {{ display: block; font-weight: 600; margin: .8rem 0 .25rem; }}
    input, select {{ font: inherit; padding: .4rem .5rem; width: min(100%, 28rem); border: 1px solid #334155; border-radius: 4px; background: #fff; color: #1a2332; }}
    button {{ font: inherit; margin-top: 1rem; background: #0f4c6e; color: #fff; border: 0; border-radius: 4px; padding: .5rem 1rem; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 1rem; background: #fff; }}
    th, td {{ border: 1px solid #cbd5e1; padding: .4rem .5rem; text-align: left; vertical-align: top; }}
    th {{ background: #e7eef3; }}
    .notice {{ background: #fff7ed; border: 1px solid #9a3412; padding: .75rem 1rem; }}
    .muted {{ color: #475569; }}
    .triage-badge {{ display: inline-block; font-size: .85em; font-weight: 600; padding: .1rem .4rem; border-radius: 3px; border: 1px solid currentColor; }}
    .triage-genuine-novel {{ background: #fef2f2; color: #7f1d1d; }}
    .triage-known-on-label {{ background: #ecfdf5; color: #064e3b; }}
    .triage-indication-confound {{ background: #eff6ff; color: #1e3a8a; }}
    .triage-mechanism-or-expected {{ background: #f5f3ff; color: #4c1d95; }}
    .triage-product-quality {{ background: #fff7ed; color: #7c2d12; }}
    .triage-unclear {{ background: #f1f5f9; color: #334155; }}
    .triage-detail {{ margin: .2rem 0 .35rem; font-size: .9em; }}
    .triage-detail summary {{ cursor: pointer; color: #0b4f6a; font-weight: 500; }}
    .triage-detail p {{ margin: .2rem 0 0; color: #1a2332; }}
    .triage-summary {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 4px; padding: .75rem 1rem; margin: 1rem 0; }}
    .triage-summary h2 {{ font-size: 1rem; margin: 0 0 .4rem; }}
    .triage-summary table {{ margin-top: .5rem; width: auto; }}
    td ul {{ margin: 0; padding-left: 1.1rem; }}
    footer {{ color: #334155; padding: 1rem 1.25rem 2rem; }}
    footer a {{ color: #0b4f6a; }}
    :focus-visible {{ outline: 3px solid #0b4f6a; outline-offset: 2px; }}
    nav :focus-visible {{ outline-color: #b9e2f5; }}
  </style>
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>
<nav aria-label="Site">
  <a href="/">Global Patient Safety</a>
  <a href="/pipeline" aria-current="page">Pipeline analysis</a>
  <a href="/portfolio">Portfolio safety</a>
  <a href="/articles">Articles</a>
  <a href="/api">API</a>
</nav>
<div class="llm-access">
  <strong>LLM / API access.</strong>
  <a href="/setup">Set it up</a> ·
  <a href="/api">API</a> ·
  <a href="/llms.txt">llms.txt</a> ·
  <a href="/mcp.md">MCP</a> ·
  <a href="/pipeline.md">Markdown</a>
</div>
<main id="main" tabindex="-1">
  <h1>{_esc(title)}</h1>
  {alert}
  {body}
</main>
<footer>
  <p>{_esc(DISCLAIMER)} <a href="/accessibility">Accessibility</a></p>
</footer>
</body>
</html>
"""


def _role_options(selected: str) -> str:
    options = (
        ("lead", "Lead sponsor"),
        ("collaborator", "Collaborator"),
        ("any", "Lead or collaborator"),
    )
    parts = []
    for value, label in options:
        sel = " selected" if value == selected else ""
        parts.append(f'<option value="{value}"{sel}>{label}</option>')
    return "\n".join(parts)


def form_html(sponsor: str = "", status: str = "", phase: str = "",
              role: str = "lead", drug: str = "", error_msg: str = "") -> str:
    err_html = f'<p class="notice" id="form-error" role="alert">{_esc(error_msg)}</p>' if error_msg else ""
    described = ' aria-describedby="form-error"' if error_msg else ""
    return f"""
{err_html}
<form method="get" action="/pipeline">
  <label for="sponsor">Company or sponsor</label>
  <input id="sponsor" name="sponsor" list="sponsor-list" value="{_esc(sponsor)}" autocomplete="off"{described}>
  <datalist id="sponsor-list">
    {_datalist()}
  </datalist>
  <label for="drug">Drug or intervention</label>
  <input id="drug" name="drug" value="{_esc(drug)}" autocomplete="off" placeholder="e.g. isatuximab or daratumumab"{described}>
  <label for="role">Sponsor role (used when sponsor is given)</label>
  <select id="role" name="role">
    {_role_options(role)}
  </select>
  <label for="status">Status</label>
  <select id="status" name="status">
    {_status_options(status)}
  </select>
  <label for="phase">Phase</label>
  <select id="phase" name="phase">
    {_options(PHASES, phase)}
  </select>
  <div><button type="submit">Show pipeline</button></div>
</form>
"""


def _triage_badge_class(cls: str) -> str:
    safe = re.sub(r"[^a-z0-9-]+", "-", cls.casefold()).strip("-")
    return f"triage-badge triage-{safe}" if safe else "triage-badge"


def triage_summary_html(summary: dict[str, Any] | None = None) -> str:
    info = summary or default_triage_summary()
    rows = "".join(
        f"<tr><td>{_esc(triage_display_label(cls) if cls == 'genuine-novel' else cls)}</td>"
        f"<td>{_esc(cls)}</td><td>{count:,}</td></tr>"
        for cls, count in info["by_class"].items()
    )
    return f"""
<section class="triage-summary" aria-label="Grok label reading summary">
  <h2>{_esc(info['source'])}</h2>
  <p><strong>Source type:</strong> {_esc(info['source_type'])}. {_esc(info['label_source'])}.</p>
  <p>{_esc(info['meaning'])} {_esc(FAERS_HYPOTHESIS_NOTE)}</p>
  <details>
    <summary>Class counts across {info['total_pairs']:,} classified FAERS pairs</summary>
    <table>
      <caption>Grok label reading counts ({_esc(info['model'])}, {_esc(info['run_date'])})</caption>
      <thead>
        <tr><th scope="col">Display label</th><th scope="col">Class</th><th scope="col">Pairs</th></tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>
  </details>
</section>
"""


def _study_triage_html(matches: list[dict[str, Any]]) -> str:
    if not matches:
        return '<span class="muted">—</span>'
    items = []
    for m in matches:
        for p in m.get("top_pairs") or []:
            cls = p.get("triage_class")
            if not cls:
                continue
            label = triage_display_label(cls)
            badge = f'<span class="{_esc(_triage_badge_class(cls))}">{_esc(label)}</span>'
            link = p.get("faers_pair_link") or ""
            link_html = (
                f'<a href="{_esc(link)}">{_esc(p["drug"])} × {_esc(p["event"])}</a>'
                if link else f'{_esc(p["drug"])} × {_esc(p["event"])}'
            )
            reason = p.get("triage_reason")
            model = p.get("triage_model") or TRIAGE_MODEL
            run_date = p.get("triage_date") or TRIAGE_DATE
            detail_html = ""
            if reason:
                detail_html = (
                    f'<details class="triage-detail">'
                    f'<summary>Reason ({_esc(model)}, {_esc(run_date)})</summary>'
                    f'<p>{_esc(reason)} <span class="muted">({_esc(TRIAGE_SOURCE_TYPE)})</span></p>'
                    f'</details>'
                )
            items.append(f"<li>{link_html} {badge}{detail_html}</li>")
    return "<ul>" + "".join(items) + "</ul>" if items else '<span class="muted">—</span>'


def _suggest_href(name: str, role: str) -> str:
    query = {"sponsor": name}
    if role != "lead":
        query["role"] = role
    return "/pipeline?" + urllib.parse.urlencode(query)


def _query_label(sponsor: str, drug: str) -> str:
    if sponsor and drug:
        return f"{sponsor} — {drug}"
    return sponsor or drug


def results_html(doc: dict[str, Any], status: str, phase: str) -> str:
    sponsor = doc.get("sponsor_query") or ""
    drug = doc.get("drug_query") or ""
    role = doc.get("role_filter") or ("lead" if sponsor else None)
    q_label = _query_label(sponsor, drug)
    if doc["n_studies"] == 0:
        hint_html = ""
        if sponsor:
            hints = suggestions_for(sponsor)
            if hints:
                links = ", ".join(
                    f'<a href="{_esc(_suggest_href(name, role or "lead"))}">{_esc(name)}</a>'
                    for name in hints
                )
                hint_html = f"<p>Did you mean {links}?</p>"
        where = ""
        if sponsor:
            where = {
                "lead": " as lead sponsor",
                "collaborator": " as a collaborator",
                "any": " as lead or collaborator",
            }[role or "lead"]
        role_p = f"<p>{_esc(ROLE_TEXT[role])}</p>" if role else ""
        body = form_html(sponsor, status, phase, role or "lead", drug=drug) + (
            f"<p>No studies found for {_esc(q_label)}{where}.</p>{hint_html}"
            "<p>Names are searched against ClinicalTrials.gov directly. "
            "Nothing was filled in from another company or drug.</p>"
            f"{role_p}"
        )
        return html_document(f"No studies found for {q_label}", body)
    matched = ", ".join(doc["matched_sponsors"]) or sponsor
    rows = []
    for study in doc["studies"]:
        phases = ", ".join(study["phases"]) or "NA"
        cond = ", ".join(study["conditions"])
        drugs = ", ".join(study["interventions"])
        triage_cell = _study_triage_html(study.get("faers_triage") or [])
        role_text = study["role"] if study["role"] else "—"
        rows.append(
            "<tr>"
            f'<td><a href="{_esc(study["url"])}">{_esc(study["nct_id"])}</a></td>'
            f'<td>{_esc(study["title"])}</td>'
            f'<td>{_esc(study["status"])}</td>'
            f'<td>{_esc(phases)}</td>'
            f'<td>{_esc(cond)}</td>'
            f'<td>{_esc(drugs)}</td>'
            f'<td>{triage_cell}</td>'
            f'<td>{_esc(role_text)}</td>'
            "</tr>"
        )
    phase_bits = ", ".join(f"{k} {v}" for k, v in sorted(doc["by_phase"].items())) or "none"
    status_bits = ", ".join(f"{k} {v}" for k, v in sorted(doc["by_status"].items())) or "none"
    role_line = (
        f"<p>{_esc(ROLE_TEXT[role])}</p>"
        if role
        else "<p>Drug-only search across all sponsors (ClinicalTrials.gov intervention search, including registry synonyms and brand names).</p>"
    )
    meta_bits = []
    if sponsor:
        meta_bits.append(f"Matched sponsor(s): {_esc(matched)}.")
    if drug:
        meta_bits.append(f"Drug / intervention query: {_esc(drug)}.")
    meta_bits.append(f"Data pulled {_esc(doc['retrieved_at'])}.")
    meta_bits.append(f"Showing {doc['n_returned']} of {doc['n_studies']} matching studies.")
    if doc.get("status_default"):
        meta_bits.append("Ongoing studies only. Choose Any status to include completed and stopped trials.")
    body = form_html(sponsor, status, phase, role or "lead", drug=drug) + f"""
{role_line}
<p>{' '.join(meta_bits)}</p>
<p>By phase (all {doc["n_studies"]} matching studies; multi-phase studies count once per phase): {_esc(phase_bits)}</p>
<p>By status (all {doc["n_studies"]} matching studies): {_esc(status_bits)}</p>
{triage_summary_html(doc.get("triage_summary"))}
<table>
  <caption>ClinicalTrials.gov studies for {_esc(q_label)}</caption>
  <thead>
    <tr>
      <th scope="col">NCT id</th>
      <th scope="col">Title</th>
      <th scope="col">Status</th>
      <th scope="col">Phase</th>
      <th scope="col">Conditions</th>
      <th scope="col">Interventions</th>
      <th scope="col">FAERS label reading (Grok)</th>
      <th scope="col">Role</th>
    </tr>
  </thead>
  <tbody>
    {''.join(rows)}
  </tbody>
</table>
"""
    return html_document(f"Pipeline analysis: {q_label}", body)


def brief_text(doc: dict[str, Any]) -> str:
    sponsor = doc.get("sponsor_query") or ""
    drug = doc.get("drug_query") or ""
    q_label = _query_label(sponsor, drug)
    role = doc.get("role_filter")
    lines = [
        f"# Clinical pipeline: {q_label}",
        "",
        DISCLAIMER,
        "",
        f"Retrieved: {doc['retrieved_at']}",
        f"Source: {doc['source']}",
        f"Matching studies: {doc['n_studies']}",
        f"Showing: {doc['n_returned']} (recruiting first, then later phase)",
        "Scope: ongoing studies." if doc.get("status_default") else "Scope: the status filter in the query.",
    ]
    if drug:
        lines.append(f"Drug / intervention query: {drug} (ClinicalTrials.gov query.intr, includes synonyms)")
    if role and role in ROLE_TEXT:
        lines.append(ROLE_TEXT[role])
    elif not sponsor:
        lines.append("Drug-only search across all sponsors; role is null.")
    if sponsor and doc["matched_sponsors"]:
        lines.append("Matched sponsor(s): " + ", ".join(doc["matched_sponsors"]))
    if doc["n_studies"] == 0:
        lines.append("")
        lines.append(f"No studies found for {q_label}.")
        if sponsor:
            hints = suggestions_for(sponsor)
            if hints:
                lines.append("Did you mean: " + ", ".join(hints))
        return "\n".join(lines) + "\n"
    lines.append("")
    lines.append(f"## Phase counts (all {doc['n_studies']} matching studies; multi-phase counted once per phase)")
    for key, value in sorted(doc["by_phase"].items()):
        lines.append(f"- {key}: {value}")
    lines.append("")
    lines.append(f"## Status counts (all {doc['n_studies']} matching studies)")
    for key, value in sorted(doc["by_status"].items()):
        lines.append(f"- {key}: {value}")
    lines.append("")
    lines.append("## Studies")
    for study in doc["studies"]:
        phases = ",".join(study["phases"]) or "NA"
        role_bit = f" — {study['role']}" if study.get("role") else ""
        lines.append(
            f"- {study['nct_id']} — {study['title']} — {study['status']} — {phases}{role_bit}"
        )
        if study["conditions"]:
            lines.append("  Conditions: " + "; ".join(study["conditions"]))
        if study["interventions"]:
            lines.append("  Interventions: " + "; ".join(study["interventions"]))
        for m in study.get("faers_triage") or []:
            for p in m.get("top_pairs") or []:
                label = triage_display_label(p.get("triage_class"))
                lines.append(
                    f"  FAERS Grok label reading ({p.get('triage_model', TRIAGE_MODEL)}, "
                    f"{p.get('triage_date', TRIAGE_DATE)}): {p['drug']} x {p['event']} -> "
                    f"{label} ({p.get('faers_pair_link', '')})"
                )
        lines.append("  " + study["url"])
    ts = doc.get("triage_summary") or default_triage_summary()
    lines.append("")
    lines.append("## " + ts["source"])
    lines.append(f"{ts['source_type']}. {ts['label_source']}. {ts['meaning']}")
    lines.append("Counts: " + ", ".join(f"{k} {v}" for k, v in ts["by_class"].items()))
    lines.append("")
    lines.append(DISCLAIMER + " " + FAERS_HYPOTHESIS_NOTE)
    return "\n".join(lines) + "\n"


def error_body(status: int, message: str, sponsor: str, fmt: str, accept: str,
               role: str = "lead", drug: str = "") -> tuple[int, str, bytes]:
    payload = {
        "error": message,
        "source": SOURCE,
        "sponsor_query": sponsor,
        "drug_query": drug or None,
        "disclaimer": DISCLAIMER,
    }
    want_html = fmt == "html" or (fmt == "" and "text/html" in accept.lower())
    if want_html and status != 400:
        page = html_document(
            "ClinicalTrials.gov is unavailable",
            form_html(sponsor, role=role, drug=drug) + (
                "<p>No study list is shown. This site does not invent NCT ids "
                "when the registry cannot be reached.</p>"
            ),
            notice=message,
        )
        return status, "text/html; charset=utf-8", page.encode("utf-8")
    return status, "application/json; charset=utf-8", json.dumps(payload).encode("utf-8")


def handle_query(query: dict[str, str], accept: str,
                 opener: Opener | None = None,
                 triage_index: dict[str, Any] | None = None) -> tuple[int, str, bytes]:
    checked = validate(query)
    if "error" in checked:
        body = json.dumps({
            "error": checked["error"],
            "allowed": checked.get("allowed"),
            "source": SOURCE,
            "disclaimer": DISCLAIMER,
        }).encode("utf-8")
        return int(checked["status"]), "application/json; charset=utf-8", body
    if triage_index is None:
        triage_index = load_triage_index()
    triage_summary = (
        dict(triage_index["summary"])
        if triage_index and isinstance(triage_index.get("summary"), dict)
        else default_triage_summary()
    )
    sponsor = checked["sponsor"]
    drug = checked["drug"]
    fmt = checked["format"]
    if not sponsor and not drug:
        if fmt in ("json", "brief") or (fmt == "" and "text/html" not in accept.lower()):
            return error_body(400, "sponsor or drug is required", "", fmt, accept)
        err_msg = "Enter a company/sponsor or a drug/intervention." if checked.get("submitted_empty") else ""
        page = html_document(
            "Pipeline analysis",
            form_html(error_msg=err_msg) + (
                "<p>Pick a company, type a drug or intervention (such as isatuximab or daratumumab), or combine both. "
                "The default list is ongoing studies. "
                "When a sponsor is entered, the default role is lead sponsor; collaborator-only trials stay out unless you change the role.</p>"
                + triage_summary_html(triage_summary)
            ),
        )
        return 200, "text/html; charset=utf-8", page.encode("utf-8")
    if checked["status"] == "ALL":
        status_param = ""
        status_default = False
    elif checked["status"] == "":
        status_param = ",".join(ONGOING)
        status_default = True
    else:
        status_param = checked["status"]
        status_default = False
    try:
        payload = fetch_payload(
            sponsor, status_param, checked["phase"], checked["limit"],
            checked["page_token"], opener=opener, role=checked["role"], drug=drug,
        )
        full_counts: dict[str, Any] | None = None
        if payload.get("nextPageToken") or checked["page_token"]:
            full_counts = fetch_full_counts(
                sponsor, drug, status_param, checked["phase"],
                checked["role"], opener=opener,
            )
    except UpstreamError as exc:
        return error_body(exc.status, exc.message, sponsor, fmt, accept, checked["role"], drug=drug)
    doc = shape_payload(payload, sponsor, _now(), checked["role"], drug_query=drug)
    doc["page_by_phase"] = dict(doc["by_phase"])
    doc["page_by_status"] = dict(doc["by_status"])
    if full_counts is not None:
        doc["n_studies"] = full_counts["n_studies"]
        doc["by_phase"] = full_counts["by_phase"]
        doc["by_status"] = full_counts["by_status"]
    else:
        # Single-page result already contains the entire matching set.
        doc["n_studies"] = doc["n_returned"]
    doc["counts_of"] = "matching"
    for study in doc["studies"]:
        study["faers_triage"] = match_study_triage(study.get("interventions") or [], triage_index)
    doc["triage_summary"] = triage_summary
    # Filters echo so a client can see they were applied. They are not study facts.
    doc["status_filter"] = status_param or None
    doc["status_default"] = status_default
    doc["phase_filter"] = checked["phase"] or None
    doc["limit"] = checked["limit"]
    use_html = fmt == "html" or (fmt == "" and "text/html" in accept.lower())
    if fmt == "brief":
        return 200, "text/plain; charset=utf-8", brief_text(doc).encode("utf-8")
    if use_html:
        page = results_html(doc, checked["status"], checked["phase"])
        return 200, "text/html; charset=utf-8", page.encode("utf-8")
    return 200, "application/json; charset=utf-8", json.dumps(doc).encode("utf-8")


def openapi_spec() -> dict[str, Any]:
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Global Patient Safety pipeline",
            "version": "1",
            "description": (
                DISCLAIMER
                + " FAERS signals stay on https://faers.mobi/signals."
                + " VAERS signals stay on https://vaers.globalpatientsafety.com/signals"
                + " (docs: https://vaers.globalpatientsafety.com/api)."
            ),
        },
        "servers": [{"url": "https://globalpatientsafety.com"}],
        "paths": {
            "/pipeline": {
                "get": {
                    "operationId": "getPipeline",
                    "summary": "ClinicalTrials.gov studies for a sponsor and/or drug",
                    "description": (
                        "At least one of sponsor or drug (alias: intervention) is required. "
                        "by_phase and by_status cover all matching studies (counts_of is 'matching'); "
                        "sum(by_status) equals n_studies, multi-phase studies count once per phase in by_phase, "
                        "and n_studies stays stable across pages."
                    ),
                    "parameters": [
                        {"name": "sponsor", "in": "query", "required": False,
                         "description": (
                             "Required unless drug is given. Matched against the lead sponsor name unless role says otherwise. "
                             "A family name that contains the query counts. Not expanded to other companies."
                         ),
                         "schema": {"type": "string"}},
                        {"name": "drug", "in": "query", "required": False,
                         "description": (
                             "Required unless sponsor is given (alias: intervention). Matched against trial interventions "
                             "via ClinicalTrials.gov query.intr (case-insensitive, includes registry synonyms and brand names). "
                             "Echoed as drug_query."
                         ),
                         "schema": {"type": "string"}},
                        {"name": "intervention", "in": "query", "required": False,
                         "description": "Alias for drug.",
                         "schema": {"type": "string"}},
                        {"name": "role", "in": "query", "required": False,
                         "description": (
                             "Default lead when sponsor is given. collaborator is collaborator-only. "
                             "any is lead or collaborator. Ignored for drug-only searches (study role is null)."
                         ),
                         "schema": {"type": "string", "enum": list(ROLES), "default": "lead"}},
                        {"name": "status", "in": "query", "required": False,
                         "description": "Omitted means ongoing studies. ALL means every status.",
                         "schema": {"type": "string", "enum": ["ALL", *list(STATUSES)]}},
                        {"name": "phase", "in": "query", "required": False,
                         "schema": {"type": "string", "enum": list(PHASES)}},
                        {"name": "limit", "in": "query", "required": False,
                         "schema": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT,
                                    "default": DEFAULT_LIMIT}},
                        {"name": "pageToken", "in": "query", "required": False,
                         "schema": {"type": "string"}},
                        {"name": "format", "in": "query", "required": False,
                         "schema": {"type": "string", "enum": ["json", "brief", "html"]}},
                    ],
                    "responses": {
                        "200": {"description": "Studies with full-set matching counts (counts_of='matching'), an empty match, HTML, or a brief"},
                        "400": {"description": "Neither sponsor nor drug provided, or a bad filter"},
                        "502": {"description": "ClinicalTrials.gov returned an error"},
                        "503": {"description": "ClinicalTrials.gov did not respond"},
                    },
                }
            }
        },
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path.rstrip("/") != "/pipeline":
            self._send(404, "application/json; charset=utf-8",
                       json.dumps({"error": "not found"}).encode("utf-8"))
            return
        query = {k: v[-1] for k, v in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items()}
        # parse_qs lowercases nothing; accept pageToken
        if "pageToken" in query and "pagetoken" not in query:
            query["pagetoken"] = query["pageToken"]
        accept = self.headers.get("Accept", "")
        status, ctype, body = handle_query(query, accept)
        self._send(status, ctype, body)

    def _send(self, status: int, ctype: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=300")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3843)
    parser.add_argument("--openapi", action="store_true",
                        help="Print the OpenAPI document and exit")
    args = parser.parse_args(argv)
    if args.openapi:
        print(json.dumps(openapi_spec(), indent=2))
        return 0
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    print(f"gps-pipeline listening on http://{args.bind}:{args.port}/pipeline", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
