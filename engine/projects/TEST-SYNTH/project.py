"""TEST-SYNTH — end-to-end pipeline test on a SYNTHETIC 36x24 roof plan (sheet R-101).
Produced by: plan_intake.py -> Claude visual takeoff -> this file -> build_project.py.
The synthetic sheet deliberately has stated areas that disagree with the drawn geometry, to prove the
two-way geometry check catches it. Seed rates; not a real bid.
"""
import sys, runpy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
_S = runpy.run_path(str(Path(__file__).resolve().parents[1] / "SAMPLE" / "project.py"))

SLUG = "TEST-SYNTH-Warehouse"
# TAKEOFF (Claude, from R-101 image + intake.md). Areas: drawn geometry at 1/16"=1'-0" (A 288.7x160.7 = 46,379 SF;
# B 128.7x96.7 = 12,438 SF) conflicts with stated tags (28,800 / 7,680 SF). Priced on drawn geometry (conservative);
# RFI #1 asks the architect to confirm. Coping: outline perimeter 899 + 451 - 2 x 96.7 shared = ~1,157 LF.
JOB = {
    "name": "TEST-SYNTH — Warehouse re-roof (synthetic R-101)", "crews": 2, "crane_days": 4, "warranty_years": 20,
    "hvhz": False, "bond": False,
    "sections": [
        {"name": "Roof A", "plan_sf": 46379, "slope": 0.25, "tearoff": "bur_gravel", "tearoff_layers": 2,
         "insul_avg_in": 4.5, "tapered": True, "coverboard": True, "system": "TPO-60-FA",
         "drain": 12, "curb": 3, "coping_lf": 706, "wall_flash_lf": 706},
        {"name": "Roof B", "plan_sf": 12438, "slope": 0.25, "tearoff": "bur_gravel", "tearoff_layers": 2,
         "insul_avg_in": 4.5, "tapered": True, "coverboard": True, "system": "TPO-60-FA",
         "coping_lf": 451, "wall_flash_lf": 451},
    ],
}
payments_fn = _S["payments_fn"]

BID = dict(_S["BID"])
BID.update({
  "client_name": "Synthetic Test Owner, LLC",
  "client_addr": "Attn: Facilities<br>Test Address<br>Sample City, FL",
  "site": "Sample Warehouse (synthetic sheet R-101)",
  "proposal_no": "EST-2026-1209-T1", "issue_date": "December 9, 2026",
  "blurb": ("This proposal covers tear-off of <b>two existing gravel built-up layers</b> to the steel deck and a new "
            "<b>fully adhered 60-mil TPO</b> system over tapered polyiso (R-25 min.) and 1/2&quot; HD cover board on "
            "<b>two roof areas (~58,800 SF measured)</b>, with 24-ga coping at all parapets and a <b>20-year NDL warranty</b>."),
  "scope": [
    "<b>Tear-off</b> of two existing gravel-surfaced BUR layers to the steel deck; debris hauled and disposed daily.",
    "<b>Deck inspection</b> after tear-off; deteriorated deck replaced only at the unit price shown, with photos.",
    "<b>Tapered polyiso</b> to R-25 minimum (~4.5&quot; avg) with crickets, plus 1/2&quot; HD cover board, per wind design.",
    "<b>60-mil TPO</b>, fully adhered, heat-welded seams; attachment per ASCE 7-22, 140 mph, Exposure C, Risk Cat. II.",
    "<b>Flashings:</b> 6 roof drains + 6 overflow drains, 2 RTU curbs, 1 roof hatch, parapet base flashing.",
    "<b>Sheet metal:</b> ~1,157 LF 24-ga pre-finished coping at all parapets.",
    "<b>Closeout:</b> daily cleanup, manufacturer final inspection, 20-year NDL warranty, photo report.",
  ],
  "clarifications": ["Areas per drawn geometry at 1/16&quot;=1&#39;-0&quot; (tags differ &mdash; RFI issued)",
                     "Pipe penetrations not shown &mdash; priced per unit", "Asbestos survey by owner (per R-101 note 6)",
                     "Florida Product Approval assembly"],
  "materials": [
    ("System", "60-mil TPO, fully adhered &mdash; Carlisle or GAF per drawings"),
    ("Insulation", "Tapered polyiso, R-25 minimum (~4.5&quot; average)"),
    ("Cover Board", "1/2&quot; high-density cover board"),
    ("Sheet Metal", "24-ga pre-finished coping at all parapets"),
    ("Wind Design", "ASCE 7-22, Vult 140 mph, Exposure C, Risk Category II"),
    ("Warranty", "20-year manufacturer NDL + Company workmanship warranty"),
  ],
  "optionals": [
    # KIT PLACEHOLDER unit price — replace with Company unit price (addendum §E).
    ("Deck replacement", "Remove &amp; replace deteriorated steel deck", "$9.50/SF"),
    ("Wet insulation", "Not applicable &mdash; full tear-off to deck", "Incl."),
    ("Pipe penetration", "Each additional pipe flashing", "[Company UNIT PRICE TBD]/ea"),
    ("Stated-area credit", "If architect confirms 36,480 SF tags, price re-run", "[CREDIT TBD after RFI]"),
  ],
})
PM = dict(_S["PM"])
PM.update({
  "status": "Pipeline test &mdash; synthetic",
  "pages": 3,   # v1.6: material-list row + placeholder row need the third PM page
  "milestones": [("Bid submitted", "TBD", "Estimator"), ("RFI responses (area conflict)", "Before bid", "Architect"),
                 ("Award (PO / NTP)", "TBD", "Owner"), ("Submittals + FL approval", "Award + 5 days", "PM"),
                 ("Permit issued", "Award + 2&ndash;3 wks", "PM"), ("Roof A tear-off &amp; dry-in", "Start + 75 days", "Supt."),
                 ("Roof B complete", "Start + 96 days", "Supt."), ("Mfr inspection / warranty", "Completion + 2 wks", "PM")],
  "facts": [
    ("Source", "Synthetic sheet R-101 (36&quot;&times;24&quot;), plan_intake.py"),
    ("Scale", "1/16&quot; = 1&#39;-0&quot;"),
    ("Existing roof", "2 layers gravel BUR over steel deck"),
    ("System", "60-mil TPO FA, tapered polyiso R-25, 1/2&quot; HD board"),
    ("Manufacturers", "Carlisle or GAF"),
    ("Wind", "ASCE 7-22 &bull; 140 mph &bull; Exp. C &bull; Risk Cat. II"),
    ("Approvals", "Florida Product Approval required"),
    ("Warranty", "20-yr NDL"),
    ("Areas", "Drawn 58,817 SF vs. tagged 36,480 SF &mdash; CONFLICT"),
    ("Asbestos", "Survey by owner"),
  ],
  "takeoff": [("Roof A", "TPO-60-FA", "46,379", "463.8", "12 drains (6 RD + 6 OD) &bull; 2 RTU curbs + hatch &bull; 706 LF coping &bull; 706 LF wall flashing", "R-101"),   # v1.11: wall flashing added - reverse check found it missing
              ("Roof B", "TPO-60-FA", "12,438", "124.4", "451 LF coping &bull; 451 LF wall flashing &bull; drains not shown (RFI)", "R-101")],
  "risks": [
    ("Area conflict: drawn vs. tagged (-38%)", "RFI #1 to architect; priced on drawn geometry", "risk"),
    ("Roof B drainage not shown", "RFI #2", "open"),
    ("Pipe penetrations not shown", "Unit price; RFI #3", "open"),
    ("Asbestos in 2-layer BUR", "Owner survey before mobilization", "open"),
    ("Seed rates", "Calibrate RATES", "risk"),
  ],
})

# v1.11 (Master Prompt 6): the drawing this bid was taken off - verify_bid re-reads it blind
PLANS = ["plans/R-101-synthetic-roof-plan.pdf"]
