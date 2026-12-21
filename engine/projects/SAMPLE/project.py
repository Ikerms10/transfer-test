"""SAMPLE project — 42,000 SF warehouse re-roof (seed rates; not a real bid).
Copy this folder per project: projects/<SLUG>/project.py, then
    python3 build_project.py projects/<SLUG>/project.py <out_dir> <logo.png>
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from roofing_estimator import EXAMPLE_JOB, estimate
import copy
from proposal_template import STANDARD_CREDENTIALS

# Alternates are computed by the estimator (never typed by hand). v1.4 audit: the kit's "+$21,000" for 60->80 mil
# did not match the engine (+$25,500 at seed rates) and was replaced by this calculation.
_alt = copy.deepcopy(EXAMPLE_JOB); _alt["sections"][0]["system"] = "TPO-80-FA"
UPGRADE_80MIL = estimate(_alt)["price"] - estimate(EXAMPLE_JOB)["price"]

SLUG = "SAMPLE-Logistics-Warehouse"
JOB = EXAMPLE_JOB


def payments_fn(P):
    return [("Mobilization (10%)", f"${P*0.10:,.2f}", "Upon award, before material order"),
            ("Progress billing", "Per SOV % complete", "Monthly, net 30"),
            ("Final", "Balance", "Upon warranty issuance")]


BID = {
  "title": "Commercial Roof Replacement Proposal",
  "client_name": "Sample Logistics Partners, LLC",
  "client_addr": "Attn: Facilities Manager<br>1000 Sample Commerce Blvd<br>Sample City, FL 00000",
  "site": "1000 Sample Commerce Blvd, Sample City",
  "proj_type": "Re-Roof &mdash; 60-mil TPO, Fully Adhered",
  "start": "Upon award &amp; permit issuance",
  "proposal_no": "EST-2026-1208-01", "issue_date": "December 8, 2026",
  "pay_summary": "10% mobilization &nbsp;&bull;&nbsp; monthly progress &nbsp;&bull;&nbsp; net 30",
  "pills": ["Licensed LICENSE-NO-1", "Licensed LICENSE-NO-2", "Manufacturer NDL Warranty"],
  "blurb": ("This proposal covers the complete tear-off and replacement of the <b>~42,000 SF main roof</b> with a fully "
            "adhered <b>60-mil TPO</b> system over a new tapered polyiso package and high-density cover board. The new "
            "assembly corrects ponding, upgrades perimeter metal to tested edge systems, and closes out with a "
            "manufacturer inspection and a <b>20-year No-Dollar-Limit warranty</b>."),
  "scope": [
    "<b>Tear-off</b> of one existing gravel-surfaced BUR layer and wet insulation down to the steel deck; debris hauled and disposed daily.",
    "<b>Deck inspection</b> after tear-off; deteriorated deck replaced only at the unit price shown, with photo documentation.",
    "<b>Tapered polyiso</b> (2.5\" average) with crickets at curbs and drains, plus <b>1/2\" HD cover board</b>, mechanically attached per approval.",
    "<b>60-mil TPO membrane</b>, fully adhered, heat-welded seams, enhanced perimeter and corner attachment per wind design.",
    "<b>Flashings:</b> 18 pipes, 9 curbs, 8 drains (new clamping rings), 4 scuppers, 380 LF wall base flashing.",
    "<b>Sheet metal:</b> 420 LF tested edge metal and 410 LF coping, shop-fabricated, 24-ga Kynar finish.",
    "<b>Closeout:</b> daily cleanup, manufacturer final inspection, warranty issuance, and photo report.",
  ],
  "excluded": ["Deck replacement (see unit price)", "Asbestos testing or abatement", "RTU disconnect / reconnect",
               "Electrical &amp; plumbing work", "Lightning protection R&amp;R", "Structural modifications",
               "Interior protection beyond standard", "Payment &amp; performance bond"],
  "clarifications": ["Base assumes 1 roofing layer per core samples", "Wet insulation beyond survey at unit price",
                     "Normal working hours, Mon&ndash;Sat", "Owner provides staging area &amp; power"],
  "materials": [
    ("System", "60-mil TPO, fully adhered ([MANUFACTURER TBD])"),
    ("Insulation", "Polyiso, tapered, 2.5\" average; crickets at curbs/drains"),
    ("Cover Board", "1/2\" high-density polyiso"),
    ("Edge Metal", "ANSI/SPRI ES-1 tested edge; 24-ga Kynar coping"),
    ("Approvals", "Florida Product Approval (non-HVHZ); wind design per FBC"),
    ("Warranty", "20-year manufacturer NDL + Company workmanship warranty"),
  ],
  "optionals": [
    # v1.5: kit placeholder unit prices ($9.50 / $4.25 / $18) replaced by visible tokens — never hand-price (addendum §E).
    ("Deck replacement", "Remove &amp; replace deteriorated 22-ga steel deck", "[Company UNIT PRICE TBD]/SF"),
    ("Wet insulation", "Remove &amp; replace beyond survey quantity", "[Company UNIT PRICE TBD]/SF"),
    ("Upgrade to 80-mil TPO", "Same assembly, thicker membrane", f"+${UPGRADE_80MIL:,.0f}"),
    ("Walkway pads", "Serviceable path to all RTUs", "[Company UNIT PRICE TBD]/LF"),
  ],
  "optionals_note": "Unit prices apply only to verified quantities, documented with photos before work proceeds.",
  "optionals_page": 3,
  "process": [
    ("Pre-Construction &amp; Permitting", "Submittals, wind design, permit, manufacturer pre-job meeting, crane and staging plan."),
    ("Tear-Off &amp; Deck Inspection", "Section-by-section removal, only what can be dried-in the same day; deck inspected and documented."),
    ("Insulation &amp; Membrane", "Tapered package, cover board, and fully adhered TPO with heat-welded seams, probed daily."),
    ("Flashing, Sheet Metal &amp; Closeout", "Details and metal, punch walk, manufacturer inspection, warranty issuance."),
  ],
  "process_page_break": True,
  "pay_note": "SOV values include all markup. Sample figures generated from SEED rates &mdash; not a real bid.",
  "warranty": [("Manufacturer NDL", "20-year No-Dollar-Limit warranty issued after passing final inspection."),
               *STANDARD_CREDENTIALS],
}

PM = {
  "pages": 2,
  "status": "Bidding &mdash; sample",
  "facts": [
    ("Deliverable", "A &mdash; Commercial re-roof bid"),
    ("Client / contact", "Sample Logistics Partners, LLC &mdash; Facilities Manager"),
    ("Site", "1000 Sample Commerce Blvd, Sample City, FL 00000"),
    ("AHJ / county", "City of Sample City / Orange County (confirm)"),
    ("Wind zone", "Non-HVHZ; wind design per FBC"),
    ("Code edition", "FBC 8th Ed. if permit filed before 12/31/2026; 9th Ed. (2026) on/after"),
    ("System", "60-mil TPO FA, tapered polyiso 2.5&quot; avg, 1/2&quot; HD cover board"),
    ("Existing roof", "1 layer gravel BUR over steel deck (per cores)"),
    ("Warranty", "20-yr mfr NDL + Company workmanship (term TBD)"),
    ("Crews / duration", "2 crews &bull; 48 working days"),
    ("Bid due", "TBD"),
    ("Award method", "PO / subcontract / NTP"),
    ("Funding", "Private &mdash; no prevailing wage"),
    ("Bond", "Not required (excluded)"),
  ],
  "takeoff": [("Main roof", "TPO-60-FA", "42,000", "420.0",
               "18 pipes &bull; 9 curbs &bull; 8 drains &bull; 4 scuppers &bull; 420 LF edge &bull; 410 LF coping &bull; 380 LF wall flash")],
  "milestones": [
    ("Bid submitted", "TBD", "Estimator"),
    ("Award (PO / NTP)", "TBD", "Owner"),
    ("Submittals + NOA / FL approval", "Award + 5 days", "PM"),
    ("Permit issued", "Award + 2&ndash;3 wks", "PM"),
    ("Material delivery / crane day 1", "Permit + 1 wk", "PM / Supt."),
    ("Tear-off &amp; dry-in complete", "Start + 40 days", "Supt."),
    ("Mfr final inspection", "Start + 48 days", "PM"),
    ("Warranty issued / final billing", "Inspection + 2 wks", "PM / AR"),
  ],
  "submittals": [
    ("Proposal PDF (this bid)", "ok"),
    ("COI meeting owner limits", "open"),
    ("License copies LICENSE-NO-1 / LICENSE-NO-2", "open"),
    ("Manufacturer literature + FL Product Approval", "open"),
    ("Wind uplift calc / attachment pattern", "open"),
    ("W-9", "open"),
  ],
  "compliance": [
    ("FL contractor license on bid", "Printed on every page footer (Fla. Stat. &sect;489.119)", "ok"),
    ("Product approval", "Florida Product Approval for assembly (non-HVHZ)", "open"),
    ("Code edition", "Permit filed on/after 12/31/2026 &rarr; FBC 9th Ed. (2026)", "open"),
    ("Insurance", "Confirm owner COI limits vs. Company policy", "open"),
    ("Prevailing wage / federal", "Private job &mdash; Davis-Bacon, BABA, Section 3 not applicable", "na"),
    ("Bond", "Not required", "na"),
  ],
  "risks": [
    ("Wet insulation beyond survey", "Unit price (Company to supply); photo-document before work", "open"),
    ("Deck deterioration", "Unit price (Company to supply); photo-document", "open"),
    ("Second roof layer found", "Base assumes 1 layer; change order if more", "open"),
    ("RTU disconnect / lightning protection", "Excluded &mdash; owner&#39;s trades", "ok"),
    ("Seed rates", "Calibrate RATES before real budget", "risk"),
  ],
  "procurement_notes": ["Crane: 4 days budgeted &mdash; schedule with delivery", "Debris: 30-yd roll-offs, gravel BUR is heavy &mdash; confirm haul count"],
  "contacts": [
    ("Owner rep", "Facilities Manager", "TBD"),
    ("Company estimator", "TBD", "info@example.com"),
    ("Company PM", "TBD", "(000) 000-0000"),
  ],
}
