"""SAMPLE steep-slope project — 3-building apartment shingle re-roof (seed rates; not a real bid).
Pattern for owner packets that want per-building prices and per-sheet plywood (see addendum §C, §F).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from roofing_estimator import estimate, by_section
from proposal_template import STANDARD_CREDENTIALS

SLUG = "SAMPLE-Oak-Terrace-Apartments"
JOB = {
    "name": "SAMPLE — Oak Terrace Apartments, 3-building shingle re-roof", "crews": 1, "warranty_years": 10,
    "crane_days": 0, "hvhz": False, "bond": False,
    "sections": [
        {"name": "Bldg 1", "plan_sf": 9200, "slope": 5, "tearoff": "shingle", "system": "SHINGLE-ARCH",
         "pipe": 10, "vent": 8, "ridge_lf": 190, "drip_lf": 520, "valley_lf": 60},
        {"name": "Bldg 2", "plan_sf": 9200, "slope": 5, "tearoff": "shingle", "system": "SHINGLE-ARCH",
         "pipe": 10, "vent": 8, "ridge_lf": 190, "drip_lf": 520, "valley_lf": 60},
        {"name": "Clubhouse", "plan_sf": 3100, "slope": 6, "tearoff": "shingle", "system": "SHINGLE-ARCH",
         "pipe": 4, "vent": 3, "ridge_lf": 80, "drip_lf": 240, "valley_lf": 40},
    ],
}
_est = estimate(JOB)
_bldg = by_section(_est, JOB)


def payments_fn(P):
    return [("Mobilization (10%)", f"${P*0.10:,.2f}", "Upon award, before material order"),
            ("Progress billing", "Per building completed &amp; inspected", "Net 30 after municipal inspection approval"),
            ("Final", "Balance", "Upon final inspection &amp; warranty registration")]


BID = {
  "title": "Shingle Roof Replacement Proposal",
  "client_name": "Sample Property Management, Inc.",
  "client_addr": "Attn: Property Manager<br>200 Sample Oak Blvd<br>Clearwater, FL 33756",
  "site": "Oak Terrace Apartments &mdash; 3 buildings",
  "proj_type": "Re-Roof &mdash; Architectural Shingles",
  "start": "Upon award &amp; permit issuance",
  "proposal_no": "EST-2026-1209-01", "issue_date": "December 9, 2026",
  "pay_summary": "10% mobilization &nbsp;&bull;&nbsp; billed per building &nbsp;&bull;&nbsp; net 30",
  "pills": ["Licensed LICENSE-NO-1", "Licensed LICENSE-NO-2", "Manufacturer Warranty"],
  "blurb": ("This proposal covers complete tear-off and replacement of the shingle roofs on <b>two apartment buildings and "
            "the clubhouse (~21,500 SF plan area)</b> with architectural shingles over <b>self-adhered underlayment</b>, "
            "new metals, vents and pipe boots, with roof-to-wall connections inspected and photographed at every building."),
  "scope": [
    "<b>Tear-off</b> of existing shingles, underlayment, nails and metals to the plywood sheathing; debris hauled daily.",
    "<b>Sheathing:</b> re-nail existing plywood to current code; damaged sheathing replaced at the per-sheet unit price.",
    "<b>Underlayment:</b> self-adhered underlayment over the entire roof area, per manufacturer instructions.",
    "<b>Shingles:</b> architectural fiberglass shingles, hand-nailed 6-nail pattern per manufacturer high-wind spec (no staples).",
    "<b>Metals &amp; vents:</b> new drip edge, valley metal, pipe boots/stack flashings, and roof ventilation per current code.",
    "<b>Roof-to-wall connections:</b> inspected at each building and photographed for the site manager.",
    "<b>Closeout:</b> daily cleanup and magnet sweep, municipal inspection, warranty registration, photo report.",
  ],
  "excluded": ["Sheathing / fascia beyond unit prices", "Gutters &amp; downspouts (unless listed)", "Electrical &amp; plumbing work",
               "Satellite / antenna R&amp;R and re-aim", "Structural framing repairs", "Asbestos testing or abatement",
               "Interior repairs from pre-existing leaks", "Payment &amp; performance bond"],
  "clarifications": ["Shingle color submitted for owner&#39;s written approval", "Work per FBC edition in force at permit application",
                     "Normal working hours, Mon&ndash;Fri", "Owner provides staging &amp; dumpster area"],
  "materials": [
    ("System", "Architectural fiberglass shingle (manufacturer per owner spec / Company certification)"),
    ("Underlayment", "Self-adhered underlayment, full coverage"),
    ("Fastening", "6-nail high-wind pattern; galvanized ring/barbed nails per manufacturer"),
    ("Metals", "New drip edge, valley metal, pipe boots, vents"),
    ("Approvals", "Florida Product Approval; wind design per FBC"),
    ("Warranty", "Manufacturer shingle warranty + Company workmanship warranty"),
  ],
  "optionals": [(f"{n} ({sq:,.1f} sq)", "Per-building price (included in base bid)", f"${amt:,.0f}") for n, sq, amt in _bldg] + [
    ("Plywood sheathing", "Replace 4&#39;&times;8&#39;&times;&frac12;&quot; CDX, labor &amp; material", "[Company UNIT PRICE TBD]/sheet"),
    ("Fascia / sub-fascia", "Remove &amp; replace rotted wood", "[Company UNIT PRICE TBD]/LF"),
  ],
  "optionals_title": "Per-Building Prices &amp; Unit Prices",
  "optionals_note": "Per-building prices sum to the base bid. <b>Unit prices are placeholders until Company sets them</b> and apply only to photo-documented quantities.",
  "optionals_page": 3,
  "process": [
    ("Pre-Construction &amp; Permitting", "Submittals, color approval, permits, resident notices, staging plan."),
    ("Tear-Off &amp; Dry-In", "One building at a time; only what can be dried-in the same day."),
    ("Shingles, Metals &amp; Vents", "Underlayment, shingles, metals, vents, boots; roof-to-wall photos."),
    ("Inspection &amp; Closeout", "Municipal inspection per building, magnet sweep, warranty registration."),
  ],
  "process_page_break": True,
  "pay_note": "SOV values include all markup. Sample figures generated from SEED rates &mdash; not a real bid.",
  "warranty": [("Manufacturer", "Shingle manufacturer warranty per product and registration."),
               *STANDARD_CREDENTIALS],
}

PM = {
  "pages": 2,
  "status": "Bidding &mdash; sample",
  "facts": [
    ("Deliverable", "F/A &mdash; Multi-building shingle re-roof (owner bid form)"),
    ("Client / contact", "Sample Property Management &mdash; Property Manager"),
    ("Site", "Oak Terrace Apartments, Clearwater, FL (3 buildings)"),
    ("AHJ / county", "City of Clearwater / Pinellas (confirm)"),
    ("Wind zone", "Non-HVHZ; high-wind 6-nail spec"),
    ("Code edition", "FBC edition in force at permit application (9th Ed. on/after 12/31/2026)"),
    ("System", "Architectural shingle over self-adhered underlayment"),
    ("Existing roof", "1 layer shingles over plywood (verify)"),
    ("Payment trigger", "Per building after municipal inspection approval"),
    ("Funding", "Private (if lender / RD-funded: lender inspection too)"),
  ],
  "takeoff": [(n, "SHINGLE-ARCH", f"{s['plan_sf']:,}", f"{sq:,.1f}",
               f"{s['slope']}/12 &bull; {s['pipe']} pipes &bull; {s['vent']} vents &bull; {s['ridge_lf']} LF ridge &bull; {s['drip_lf']} LF drip &bull; {s['valley_lf']} LF valley")
              for (n, sq, _), s in zip(_bldg, JOB["sections"])],
  "milestones": [
    ("Bid due", "TBD", "Estimator"), ("Award", "TBD", "Owner"),
    ("Color approval + permits", "Award + 2 wks", "PM"),
    ("Bldg 1 complete + inspected", "Start + 5 days", "Supt."),
    ("Bldg 2 complete + inspected", "Start + 10 days", "Supt."),
    ("Clubhouse complete + inspected", "Start + 13 days", "Supt."),
    ("Warranty registration", "Final + 2 wks", "PM"),
  ],
  "submittals": [("Owner bid summary form (per-building prices)", "open"), ("Per-sheet plywood L&amp;M price", "open"),
                 ("License copies", "open"), ("COI per owner requirements", "open"),
                 ("Manufacturer literature", "open"), ("Vendor information sheet", "open")],
  "compliance": [
    ("FL contractor license on bid", "Printed on every page footer (&sect;489.119)", "ok"),
    ("Product approval", "Florida Product Approval for shingle + underlayment", "open"),
    ("Owner spec match", "Named shingle/underlayment, no substitutes, no staples", "open"),
    ("Roof-to-wall photos", "Every building, whether or not work was needed", "open"),
    ("Payment conditions", "Signed municipal inspection report before payment", "open"),
  ],
  "risks": [
    ("Sheathing quantity unknown", "Per-sheet unit price; photo-document", "open"),
    ("Occupied buildings", "Resident notices; daily dry-in; interior damage risk", "open"),
    ("Unit prices not set", "Company to price plywood / fascia before sending", "risk"),
    ("Seed rates", "Calibrate RATES (shingle production, materials)", "risk"),
  ],
  "procurement_notes": ["Shingle color lead time after approval", "Roll-offs per building; magnet sweep daily"],
  "contacts": [("Owner rep", "Property Manager", "TBD"), ("Company estimator", "TBD", "info@example.com"),
               ("Company PM", "TBD", "(000) 000-0000")],
}
