#!/usr/bin/env python3
"""Offline checks for the pipeline service. No ClinicalTrials.gov calls."""

import io
import json
import unittest
import urllib.error
import urllib.parse

import gps_pipeline as gp


FIXTURE = {
    "totalCount": 2,
    "nextPageToken": "tok",
    "studies": [
        {
            "protocolSection": {
                "identificationModule": {
                    "nctId": "NCT05231668",
                    "briefTitle": "A real title",
                },
                "statusModule": {"overallStatus": "RECRUITING"},
                "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sanofi"}},
                "conditionsModule": {"conditions": ["Osteogenesis Imperfecta"]},
                "designModule": {"phases": ["PHASE2"]},
                "armsInterventionsModule": {
                    "interventions": [{"name": "SAR439459"}, {"name": "Placebo"}]
                },
            }
        },
        {
            "protocolSection": {
                "identificationModule": {"nctId": "NOT-AN-ID", "briefTitle": "drop me"},
                "statusModule": {"overallStatus": "COMPLETED"},
                "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sanofi"}},
                "designModule": {"phases": ["PHASE3"]},
            }
        },
    ],
}


class FakeResp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def opener_ok(req, timeout=0):
    return FakeResp(json.dumps(FIXTURE).encode())


def opener_down(req, timeout=0):
    raise TimeoutError("timed out")


def opener_500(req, timeout=0):
    raise urllib.error.HTTPError(req.full_url, 503, "down", hdrs=None, fp=io.BytesIO(b""))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        gp._cache.clear()

    def test_drops_invented_ids_and_counts_the_real_one(self):
        doc = gp.shape_payload(FIXTURE, "Sanofi", "2026-10-10T00:00:00Z")
        self.assertEqual([s["nct_id"] for s in doc["studies"]], ["NCT05231668"])
        self.assertEqual(doc["n_studies"], 2)
        self.assertEqual(doc["n_returned"], 1)
        self.assertEqual(doc["sponsor_matched"], "Sanofi")
        self.assertIn("NCT05231668", doc["studies"][0]["url"])
        self.assertNotIn("NOT-AN-ID", json.dumps(doc))

    def test_unknown_sponsor_is_empty_200(self):
        empty = {"totalCount": 0, "studies": []}

        def opener(req, timeout=0):
            return FakeResp(json.dumps(empty).encode())

        status, ctype, body = gp.handle_query({"sponsor": "NoSuchCoZZZ"}, "", opener)
        self.assertEqual(status, 200)
        doc = json.loads(body)
        self.assertEqual(doc["n_studies"], 0)
        self.assertEqual(doc["studies"], [])
        self.assertNotRegex(body.decode(), r"NCT\d{8}")

    def test_timeout_is_503_and_not_an_empty_success(self):
        status, ctype, body = gp.handle_query(
            {"sponsor": "Sanofi", "format": "json"}, "", opener_down
        )
        self.assertEqual(status, 503)
        doc = json.loads(body)
        self.assertIn("error", doc)
        self.assertNotIn("studies", doc)
        self.assertNotRegex(body.decode(), r"NCT\d{8}")

    def test_upstream_5xx_is_502(self):
        status, _ctype, body = gp.handle_query({"sponsor": "Sanofi"}, "", opener_500)
        self.assertEqual(status, 502)
        self.assertIn("error", json.loads(body))

    def test_html_accept_has_a_labelled_form_and_a_real_table(self):
        status, ctype, body = gp.handle_query(
            {"sponsor": "Sanofi"}, "text/html", opener_ok
        )
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("text/html"))
        text = body.decode()
        self.assertIn('for="sponsor"', text)
        self.assertIn("<table>", text)
        self.assertIn("<caption>", text)
        self.assertIn('scope="col"', text)
        self.assertIn("NCT05231668", text)
        self.assertIn('id="main"', text)
        self.assertIn('lang="en"', text)

    def test_brief_is_plain_text_and_names_the_disclaimer(self):
        status, ctype, body = gp.handle_query(
            {"sponsor": "Sanofi", "format": "brief"}, "", opener_ok
        )
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("text/plain"))
        text = body.decode()
        self.assertIn("NCT05231668", text)
        self.assertIn("Not efficacy", text)
        self.assertNotIn("NOT-AN-ID", text)

    def test_bad_format_and_limit(self):
        status, _c, body = gp.handle_query({"sponsor": "Sanofi", "format": "pdf"}, "", opener_ok)
        self.assertEqual(status, 400)
        self.assertIn("brief", body.decode())
        status, _c, body = gp.handle_query({"sponsor": "Sanofi", "limit": "9999"}, "", opener_ok)
        self.assertEqual(status, 400)

    def test_missing_sponsor_json_is_400_and_html_is_the_form(self):
        status, _c, body = gp.handle_query({"format": "json"}, "", opener_ok)
        self.assertEqual(status, 400)
        status, ctype, body = gp.handle_query({}, "text/html", opener_ok)
        self.assertEqual(status, 200)
        self.assertIn("<form", body.decode())
        self.assertNotRegex(body.decode(), r"NCT\d{8}")

    def test_default_status_is_ongoing_and_all_is_unfiltered(self):
        seen = []

        def opener(req, timeout=0):
            seen.append(req.full_url)
            return FakeResp(json.dumps({"totalCount": 0, "studies": []}).encode())

        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "format": "json", "limit": "5"}, "", opener
        )
        self.assertEqual(status, 200)
        self.assertIn("filter.overallStatus=RECRUITING", seen[0])
        self.assertIn("ACTIVE_NOT_RECRUITING", seen[0])
        self.assertIn("AREA%5BLeadSponsorName%5D", seen[0])
        self.assertIn("%22Sanofi%22", seen[0])
        self.assertNotIn("query.spons", seen[0])
        doc = json.loads(body)
        self.assertTrue(doc["status_default"])
        self.assertIn("RECRUITING", doc["status_filter"])

        seen.clear()
        status, ctype, body = gp.handle_query(
            {"sponsor": "Sanofi", "format": "brief", "limit": "5"}, "", opener
        )
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("text/plain"))
        self.assertIn("Scope: ongoing studies.", body.decode())

        seen.clear()
        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "status": "ALL", "format": "json", "limit": "5"},
            "", opener,
        )
        self.assertEqual(status, 200)
        self.assertNotIn("overallStatus", seen[0])
        doc = json.loads(body)
        self.assertFalse(doc["status_default"])
        self.assertIsNone(doc["status_filter"])

        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "status": "NOPE"}, "", opener
        )
        self.assertEqual(status, 400)
        self.assertIn("ALL", body.decode())

    def test_zero_result_html_is_not_an_error_page(self):
        def opener(req, timeout=0):
            return FakeResp(json.dumps({"totalCount": 0, "studies": []}).encode())

        status, _c, body = gp.handle_query(
            {"sponsor": "NoSuchCoZZZ", "format": "html"}, "", opener
        )
        self.assertEqual(status, 200)
        text = body.decode()
        self.assertIn("No studies found for NoSuchCoZZZ", text)
        self.assertIn("as lead sponsor", text)
        self.assertNotIn("<table>", text)

    def _mixed(self):
        def study(nct, lead, collaborators=None, title="T"):
            module = {"leadSponsor": {"name": lead}}
            if collaborators:
                module["collaborators"] = [{"name": name} for name in collaborators]
            return {
                "protocolSection": {
                    "identificationModule": {"nctId": nct, "briefTitle": title},
                    "statusModule": {"overallStatus": "RECRUITING"},
                    "sponsorCollaboratorsModule": module,
                    "designModule": {"phases": ["PHASE3"]},
                }
            }
        return {
            "totalCount": 4,
            "studies": [
                study("NCT00000001", "Sanofi", title="Plain"),
                study("NCT00000002", "Sanofi Pasteur, a Sanofi Company", title="Family"),
                study("NCT00000003", "Regeneron Pharmaceuticals", ["Sanofi"], title="Collab"),
                study("NCT00000004", "Karolinska Institutet", title="Neither"),
            ],
        }

    def test_default_role_keeps_family_leads_only(self):
        doc = gp.shape_payload(self._mixed(), "Sanofi", "2026-10-11T00:00:00Z")
        self.assertEqual(doc["role_filter"], "lead")
        self.assertEqual(
            sorted(s["nct_id"] for s in doc["studies"]),
            ["NCT00000001", "NCT00000002"],
        )
        self.assertEqual({s["role"] for s in doc["studies"]}, {"lead"})
        self.assertEqual(doc["n_returned"], 2)
        # Registry total stays totalCount. The live request asks LeadSponsorName
        # so that total is already the lead-only count.
        self.assertEqual(doc["n_studies"], 4)
        self.assertNotIn("Regeneron", json.dumps(doc["studies"]))

    def test_role_any_restores_every_row_and_labels_it(self):
        seen = []

        def opener(req, timeout=0):
            seen.append(req.full_url)
            return FakeResp(json.dumps(self._mixed()).encode())

        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "role": "any", "format": "json", "status": "ALL"},
            "", opener,
        )
        self.assertEqual(status, 200)
        self.assertIn("query.spons=Sanofi", seen[0])
        self.assertNotIn("filter.advanced", seen[0])
        doc = json.loads(body)
        self.assertEqual(doc["role_filter"], "any")
        self.assertEqual(doc["n_studies"], 4)
        roles = {s["nct_id"]: s["role"] for s in doc["studies"]}
        self.assertEqual(roles["NCT00000001"], "lead")
        self.assertEqual(roles["NCT00000002"], "lead")
        self.assertEqual(roles["NCT00000003"], "collaborator")
        self.assertEqual(roles["NCT00000004"], "collaborator")

    def test_role_collaborator_uses_collaborator_area(self):
        seen = []

        def opener(req, timeout=0):
            seen.append(urllib.parse.unquote(req.full_url))
            return FakeResp(json.dumps(self._mixed()).encode())

        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "role": "collaborator", "format": "brief", "status": "ALL"},
            "", opener,
        )
        self.assertEqual(status, 200)
        self.assertIn('AREA[CollaboratorName]"Sanofi"', seen[0])
        self.assertNotIn("query.spons", seen[0])
        text = body.decode()
        self.assertIn("Collaborator only", text)
        self.assertIn("NCT00000003", text)
        self.assertNotIn("NCT00000001", text)
        self.assertIn("collaborator", text)

    def test_unknown_role_is_400(self):
        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "role": "both"}, "", opener_ok
        )
        self.assertEqual(status, 400)
        self.assertIn("collaborator", body.decode())

    def test_html_names_the_lead_role(self):
        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "format": "html"}, "", opener_ok, triage_index={}
        )
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertIn('for="role"', text)
        self.assertIn("Lead sponsor only", text)
        self.assertIn('<th scope="col">Role</th>', text)
        self.assertIn('<th scope="col">FAERS label reading (Grok)</th>', text)
        self.assertIn("Grok label reading, grok-4.7-build, run 2026-12-17, 11,457 pairs", text)

    def test_triage_matching_and_rendering_on_pipeline(self):
        triage_index = {
            "summary": gp.default_triage_summary(),
            "by_drug": {
                "dupilumab": {
                    "total": 2,
                    "by_class": {"genuine-novel": 1, "unclear": 1},
                    "top_pairs": [
                        {
                            "drug": "dupilumab",
                            "event": "Example novel event",
                            "eb05": 14.2,
                            "novel": "novel",
                            "triage_class": "genuine-novel",
                            "triage_reason": "Event not named in cached label.",
                            "triage_model": "grok-4.7-build",
                            "triage_date": "2026-12-17",
                            "faers_pair_link": "https://faers.mobi/?drug=dupilumab&event=Example+novel+event",
                        },
                        {
                            "drug": "dupilumab",
                            "event": "Example unclear event",
                            "eb05": 8.1,
                            "novel": "?",
                            "triage_class": "unclear",
                            "triage_reason": "Cached label paste empty.",
                            "triage_model": "grok-4.7-build",
                            "triage_date": "2026-12-17",
                            "faers_pair_link": "https://faers.mobi/?drug=dupilumab&event=Example+unclear+event",
                        },
                    ],
                }
            },
        }
        payload = {
            "totalCount": 1,
            "studies": [{
                "protocolSection": {
                    "identificationModule": {"nctId": "NCT05555555", "briefTitle": "Dupilumab trial"},
                    "statusModule": {"overallStatus": "RECRUITING"},
                    "designModule": {"phases": ["PHASE3"]},
                    "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sanofi"}},
                    "conditionsModule": {"conditions": ["Asthma"]},
                    "armsInterventionsModule": {"interventions": [{"name": "Drug: Dupilumab 300 mg"}]},
                }
            }],
        }
        opener = lambda req, timeout=0: FakeResp(json.dumps(payload).encode())
        status, _c, body = gp.handle_query(
            {"sponsor": "Sanofi", "format": "json"}, "", opener, triage_index=triage_index
        )
        self.assertEqual(status, 200)
        doc = json.loads(body)
        self.assertEqual(doc["triage_summary"]["total_pairs"], 11457)
        matches = doc["studies"][0]["faers_triage"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["matched_drug"], "dupilumab")
        self.assertEqual(matches[0]["top_pairs"][0]["triage_label"], "Not on current label (Grok reading)")
        self.assertEqual(matches[0]["top_pairs"][1]["triage_label"], "unclear")

        status_h, _ch, body_h = gp.handle_query(
            {"sponsor": "Sanofi", "format": "html"}, "", opener, triage_index=triage_index
        )
        html = body_h.decode()
        self.assertEqual(status_h, 200)
        self.assertIn("Not on current label (Grok reading)", html)
        self.assertIn("https://faers.mobi/?drug=dupilumab&amp;event=Example+novel+event", html)
        self.assertIn("LLM / API access.", html)
        self.assertIn("AI reading of cached FDA label text", html)

        status_b, _cb, body_b = gp.handle_query(
            {"sponsor": "Sanofi", "format": "brief"}, "", opener, triage_index=triage_index
        )
        brief = body_b.decode()
        self.assertEqual(status_b, 200)
        self.assertIn("Grok label reading, grok-4.7-build, run 2026-12-17, 11,457 pairs", brief)
        self.assertIn("Not on current label (Grok reading)", brief)

    def test_full_set_counts_across_pages_and_stable_n_studies(self):
        # Page 1 has 1 study (PHASE2, RECRUITING) + nextPageToken "p2";
        # Page 2 has 2 studies (PHASE3+PHASE4, ACTIVE_NOT_RECRUITING; NA, RECRUITING) and no totalCount.
        def mk(nct, status, phases):
            return {
                "protocolSection": {
                    "identificationModule": {"nctId": nct, "briefTitle": f"Trial {nct}"},
                    "statusModule": {"overallStatus": status},
                    "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sanofi"}},
                    "designModule": {"phases": phases},
                }
            }
        all_studies = [
            mk("NCT10000001", "RECRUITING", ["PHASE2"]),
            mk("NCT10000002", "ACTIVE_NOT_RECRUITING", ["PHASE3", "PHASE4"]),
            mk("NCT10000003", "RECRUITING", []),
        ]

        def opener(req, timeout=0):
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(req.full_url).query)
            psize = int(qs.get("pageSize", ["50"])[0])
            tok = qs.get("pageToken", [""])[0]
            if psize >= 1000:
                if not tok:
                    return FakeResp(json.dumps({"totalCount": 3, "nextPageToken": "c2", "studies": all_studies[:2]}).encode())
                return FakeResp(json.dumps({"studies": all_studies[2:]}).encode())
            if not tok:
                return FakeResp(json.dumps({"totalCount": 3, "nextPageToken": "p2", "studies": all_studies[:1]}).encode())
            return FakeResp(json.dumps({"studies": all_studies[1:]}).encode())

        s1, _c1, b1 = gp.handle_query({"sponsor": "Sanofi", "limit": "1", "format": "json"}, "", opener, triage_index={})
        s2, _c2, b2 = gp.handle_query({"sponsor": "Sanofi", "limit": "1", "pageToken": "p2", "format": "json"}, "", opener, triage_index={})
        self.assertEqual(s1, 200)
        self.assertEqual(s2, 200)
        d1, d2 = json.loads(b1), json.loads(b2)
        self.assertEqual(d1["counts_of"], "matching")
        self.assertEqual(d2["counts_of"], "matching")
        self.assertEqual(d1["n_studies"], 3)
        self.assertEqual(d2["n_studies"], 3)
        self.assertEqual(d1["by_status"], {"RECRUITING": 2, "ACTIVE_NOT_RECRUITING": 1})
        self.assertEqual(d2["by_status"], d1["by_status"])
        self.assertEqual(sum(d1["by_status"].values()), d1["n_studies"])
        self.assertEqual(d1["by_phase"], {"PHASE2": 1, "PHASE3": 1, "PHASE4": 1, "NA": 1})
        self.assertEqual(d2["by_phase"], d1["by_phase"])
        self.assertEqual(d1["page_by_status"], {"RECRUITING": 1})

    def test_drug_search_standalone_alias_and_combined(self):
        seen = []
        payload = {
            "totalCount": 1,
            "studies": [{
                "protocolSection": {
                    "identificationModule": {"nctId": "NCT20000001", "briefTitle": "Isatuximab study"},
                    "statusModule": {"overallStatus": "RECRUITING"},
                    "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sanofi"}},
                    "designModule": {"phases": ["PHASE3"]},
                    "armsInterventionsModule": {"interventions": [{"name": "Isatuximab"}]},
                }
            }],
        }

        def opener(req, timeout=0):
            seen.append(req.full_url)
            return FakeResp(json.dumps(payload).encode())

        s_drug, _c, b_drug = gp.handle_query({"drug": "isatuximab", "format": "json"}, "", opener, triage_index={})
        self.assertEqual(s_drug, 200)
        self.assertIn("query.intr=isatuximab", seen[-1])
        self.assertNotIn("AREA%5BLeadSponsorName%5D", seen[-1])
        self.assertNotIn("query.spons", seen[-1])
        d_drug = json.loads(b_drug)
        self.assertEqual(d_drug["drug_query"], "isatuximab")
        self.assertEqual(d_drug["sponsor_query"], "")
        self.assertIsNone(d_drug["role_filter"])
        self.assertIsNone(d_drug["studies"][0]["role"])

        s_alias, _c, b_alias = gp.handle_query({"intervention": "isatuximab", "format": "json"}, "", opener, triage_index={})
        self.assertEqual(s_alias, 200)
        self.assertEqual(json.loads(b_alias)["drug_query"], "isatuximab")

        s_both, _c, b_both = gp.handle_query(
            {"sponsor": "Sanofi", "drug": "isatuximab", "phase": "PHASE3", "format": "json"}, "", opener, triage_index={}
        )
        self.assertEqual(s_both, 200)
        self.assertIn("query.intr=isatuximab", seen[-1])
        self.assertIn("AREA%5BLeadSponsorName%5D", seen[-1])
        self.assertIn("AREA%5BPhase%5DPHASE3", seen[-1])
        self.assertEqual(json.loads(b_both)["studies"][0]["role"], "lead")

        # HTML drug search + setup link in AI block
        s_h, _ch, b_h = gp.handle_query({"drug": "isatuximab"}, "text/html", opener, triage_index={})
        self.assertEqual(s_h, 200)
        html = b_h.decode()
        self.assertIn('for="drug"', html)
        self.assertIn('value="isatuximab"', html)
        self.assertIn('href="/setup"', html)
        self.assertIn("all 1 matching studies", html)
        self.assertNotIn("for the studies shown", html)

        # Empty submit on HTML announces error with role="alert"
        s_e, _ce, b_e = gp.handle_query({"sponsor": "", "drug": ""}, "text/html", opener, triage_index={})
        self.assertEqual(s_e, 200)
        self.assertIn('role="alert"', b_e.decode())

        # Brief no longer says studies shown
        s_b, _cb, b_b = gp.handle_query({"drug": "isatuximab", "format": "brief"}, "", opener, triage_index={})
        self.assertEqual(s_b, 200)
        self.assertNotIn("studies shown", b_b.decode())
        self.assertIn("all 1 matching studies", b_b.decode())

        # OpenAPI includes drug parameter and makes sponsor optional
        params = {p["name"]: p for p in gp.openapi_spec()["paths"]["/pipeline"]["get"]["parameters"]}
        self.assertIn("drug", params)
        self.assertFalse(params["sponsor"]["required"])


if __name__ == "__main__":
    unittest.main()
