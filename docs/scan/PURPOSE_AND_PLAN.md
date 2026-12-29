# Scan your medicines for your next doctor visit

Purpose and plan for a doctor-patient communication feature on
globalpatientsafety.com. This document is for review before any
implementation ships. Design details live in [DESIGN.md](DESIGN.md).

Status: **proposal, not live.** Public links stay hidden until
`deploy/scan.live` exists, the same way `/portfolio` stayed hidden until
`deploy/portfolio.live`.

## The problem

People often arrive at an appointment with a bag of bottles, a phone photo
of a shelf, or a partial memory of what they take. The clinician needs a
clear list: product, ingredients, strength, form, and anything the person
wants to raise. Public sources already hold pieces of that picture
(FAERS disproportionality on faers.mobi, FDA labels, ClinicalTrials.gov),
but those sources are hard to assemble from a photo of a cabinet.

This feature helps a person **gather information for their next
appointment**. It does not tell them whether a medicine or a combination
is safe, and it does not diagnose.

## Who it is for

- A person preparing for a visit with a doctor, pharmacist, or other
  clinician, who can photograph one product or a whole medicine cabinet.
- A caregiver doing the same for someone they help.
- The clinician, as the reader of the one-page note the person brings
  or shares.

It is not a tool for clinicians to make treatment decisions, and it is
not a substitute for a medication reconciliation done in clinic.

## What it is

A visit-prep helper:

1. The person photographs medicines.
2. A vision model reads the packages and lists products and active
   ingredients.
3. The site shows public information about those ingredients, labeled as
   information to bring to the appointment.
4. The main output is a deterministic one-page note: **Prepare for your
   appointment**.

Homepage button copy (when the feature is live):

> Scan your medicines for your next doctor visit

Results are framed as **information to bring to your appointment**.

## What it is not

- Not medical advice.
- Not a diagnosis.
- Not a check of whether a medicine or combination is safe.
- Not a statement that two products can be taken together.
- Not a substitute for reading the package or talking with a pharmacist
  or doctor.
- Not a store of photos, medicine lists, or appointment notes.

Words to avoid in the UI: "check if safe", "diagnose", "safe to combine",
"no interaction" as a reassurance.

The existing site disclaimer stays on results:

> FAERS disproportionality is a statistical hypothesis from voluntary
> reports, not evidence that a drug causes an event. Product recognition
> by AI can be wrong. Not finding an interaction does not mean there is
> none. This is not medical advice; talk to your pharmacist or doctor
> before making decisions about your medicines.

## User journeys

### Single product

The person taps the camera control, photographs one box or bottle, and
sees the detected name and ingredients. If the reading is confident, the
page loads public FAERS rows, FDA label-match status, and trials for
each ingredient. **Prepare for your appointment** sits at the top of the
results so the note is the thing they leave with.

### Medicine cabinet

The person adds up to five photos of a shelf. The scan returns one card
per product. Duplicate ingredients (for example two acetaminophen
products) are flagged as something to mention at the visit. Label text
is searched for mentions of the other products. Each pair is shown as
"label mentions this combination", "no mention found", or "could not
check". "No mention found" is not a finding that the combination is fine.

A card whose reading is uncertain asks the person to confirm or edit
that product. Other cards can still load. Editing, removing, or adding a
product by hand rebuilds the information and the note without another
photo.

### Doctor's note (phase 1.5, same first release)

**Prepare for your appointment** is the central output, shown at the top
of the results. The note is assembled in the browser from the cards
already on screen. No language model writes it. It includes:

- the date
- a medicine table (product, ingredients, strength, form/route, OTC/Rx)
- label-mention and duplicate-ingredient flags, with quotes and sources
- top FAERS findings, labeled as statistical hypotheses, with sources
- a blank "Symptoms, in my words" area the person can type into
- a short list of generic questions for the visit

The person can print, copy, or share it. Nothing is sent automatically.

### Later: QR follow-up (phase 2, out of scope until reviewed)

After the note exists, a later phase may offer a QR code that opens a
follow-up conversation. That conversation is also visit prep: it helps
the person organize questions and symptoms for their clinician. It does
not interpret symptoms, triage, or advise on treatment. Phase 2 waits
for the legal and provider-policy review below.

## Phased plan

| Phase | What ships | Model use |
| --- | --- | --- |
| Docs (this PR) | Purpose, plan, and design for owner review | None |
| 1 | Photo scan, product cards, FAERS / label / trials information, label-mention and duplicate-ingredient flags | Vision extraction only |
| 1.5 | Deterministic appointment note, print / copy / share | None |
| 2 | Grounded QR follow-up that helps organize questions and symptoms for the clinician; optional LLM-assisted note | Chat, after legal review |

Phase 1 and 1.5 are one implementation PR after these docs are approved.
Phase 2 is a later PR. The first implementation should leave a clean
seam for that chat and should not build it.

Public launch of phase 1 still needs `deploy/scan.live`, server-side API
keys, and a confirmed free port on the VPS. This docs PR does not deploy
anything.

## Success criteria

Phase 1 / 1.5 is successful when:

- A person can photograph one product or a cabinet and get a usable
  medicine list they can correct.
- Confident readings load public information without a second tap.
- Uncertain readings ask for confirmation instead of guessing.
- The appointment note is visible at the top of the results and can be
  printed or shared without an account.
- Results always show the hypothesis-not-causation and not-medical-advice
  disclaimer.
- The UI never says a combination is safe, and never says the tool
  checked safety or made a diagnosis.
- Photos are not stored or logged. API keys stay on the server.
- The feature stays off the public homepage until `deploy/scan.live`
  exists.
- Tests with mocked providers cover the cases listed in DESIGN.md.

Phase 2 is successful only after counsel has reviewed the items below
and the chat stays inside visit-prep: organizing what the person wants
to tell or ask their clinician.

## Costs

Planning figures from the 28 Dec 2026 research, using Claude Haiku 5.5
as the primary vision model:

| Workload | Haiku 5.5, about |
| --- | --- |
| 1,000 single-product scans | $0.71 |
| 1,000 cabinet photos | $1.63 |

List prices checked 29 Dec 2026:

- Claude Haiku 5.5 (`claude-haiku-5-5`): from $0.10 / $0.50 per million
  input / output tokens for prompts up to 100,000 tokens.
- GPT-6 Luna (`gpt-6-luna`), the fallback: $0.10 / $0.50 per million
  input / output tokens.

The default daily budget is $10 (`SCAN_DAILY_BUDGET_USD`). At the
single-scan figure, that is on the order of 14,000 single scans a day
before the kill switch, before fallbacks. Each photo counts, and a
fallback call counts too. FAERS, pipeline, and openFDA calls are public
APIs; openFDA is 120,000 requests/day with a key.

These scan-cost figures were not re-measured in this docs pass. They
should be checked against real token usage once keys exist.

## Legal and regulatory risks to review with a lawyer before phase 2

This is a list for counsel, not a legal opinion. Phase 1 still needs a
privacy and advertising review before public launch; phase 2 adds a
conversation about symptoms and questions, which is closer to the
high-risk uses below.

### FDA: clinical decision support and general wellness

FDA's Clinical Decision Support Software guidance (updated January 2026)
describes when software for health care professionals is excluded from
the device definition under FD&C Act §520(o)(1)(E). That exclusion is
aimed at tools for health care professionals who can independently
review the basis for a recommendation. A patient-facing tool is a
different case. FDA's existing digital-health policies still apply to
software intended for patients or caregivers.

The General Wellness policy covers products that encourage a healthy
lifestyle and are unrelated to diagnosis, cure, mitigation, prevention,
or treatment of a disease. A visit-prep list of the person's own
medicines, plus public FAERS / label / trial facts, is easier to keep
outside device claims than a tool that interprets symptoms or
recommends what to take. Counsel should review the intended-use copy,
the appointment note, and any phase 2 chat before those surfaces go
live.

### FTC Act and the Health Breach Notification Rule

The FTC Act reaches unfair or deceptive practices, including privacy
promises the site does not keep. The Health Breach Notification Rule
(16 CFR Part 318, amended 2024) covers certain non-HIPAA health apps
and sites that hold identifiable health information. A photo of a
medicine cabinet, a typed symptom list, or a chat about an appointment
can be consumer health information even when the site never creates an
account. Counsel should confirm whether this feature is a vendor of
personal health records or a related entity, what "unauthorized
disclosure" would mean if a provider or log mishandled data, and what
the privacy notice must say.

### Washington My Health My Data Act

Washington's My Health My Data Act (chapter 19.373 RCW) covers consumer
health data collected by apps and websites, with consent duties for
collection and sharing, a ban on certain geofencing, and a private right
of action through the Consumer Protection Act. A public site that
photographs medicines and later accepts symptom notes needs a
Washington review even if the operator is elsewhere, if Washington
consumers are targeted or served.

### Nevada and Connecticut consumer health data

Nevada SB 370 (NRS 603A.400–.550) is a consumer-health-data statute
enforced by the state. Connecticut treats consumer health data as
sensitive data under its privacy act, requires opt-in consent for
processing sensitive data, and, since July 2026, covers businesses that
process sensitive data regardless of volume. Counsel should confirm
notice, consent, and processor-contract duties for photos sent to an
AI provider and for any phase 2 chat logs.

### Provider usage policies

Anthropic's Usage Policy (effective 8 Dec 2026) treats medical
high-risk recommendations as requiring a qualified human in the loop
and disclosure that AI was used. The medical category includes
interpreting an individual's symptoms or test results to triage,
diagnose, advise on treatment risks or side effects, or create a
treatment plan.

OpenAI's Usage Policies (effective 17 Dec 2026) prohibit tailored
advice that requires a license, such as medical advice, without
appropriate involvement by a licensed professional, and prohibit
building tools that give others that advice. They also restrict
automation of high-stakes medical actions without human review.

Phase 1 uses the vision models only to read product packages. Phase 2
must stay on the visit-prep side of those policies: help the person
organize questions and symptoms for their clinician, and refuse to
interpret symptoms, triage, or advise on treatment. Counsel and the
provider policies should both be re-read immediately before phase 2.

## Open questions

1. Should phase 1 launch to the public homepage, or stay on a hidden
   `/scan` URL for a closed try-out after the service is up?
2. Is sending photos to Anthropic and, on fallback, OpenAI acceptable
   under the privacy notice, or is a single provider required?
3. Should the appointment note stay entirely in the browser (current
   plan), or may a later phase store a note the person asks to keep?
4. For cabinet scans, should several photos go to the model as one
   request so overlapping bottles can be merged, or should each photo
   be a separate request as the first spec wrote?
5. Port 3848 is a proposal. Portfolio already uses 3847 because
   3841–3846 were taken on 17 Nov 2026. Who confirms 3848 is free
   before the service unit is installed?
6. Should `/scan` appear in `llms.txt` and the sitemap only after
   `deploy/scan.live`, matching `/portfolio`?
7. What retention, if any, is allowed for aggregate rate-limit counters
   (hashed IP, no photos, no product lists)?
8. Phase 2: does the QR chat run on this domain, and does it keep any
   transcript? The current plan is no transcript store.
9. Who is the qualified reviewer if a later chat is judged a high-risk
   medical use under the Anthropic policy?
10. Are the $0.71 / $1.63 planning figures still right after a measured
    Haiku 5.5 run with thinking disabled?

## Disclaimer

This proposal does not change the site's standing rule: FAERS patterns
are hypotheses from voluntary reports, not proof that a medicine caused
an event, and nothing on this site is medical advice.
