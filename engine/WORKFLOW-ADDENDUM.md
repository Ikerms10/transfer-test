
Extends `Estimating-Engine-MASTER-PROMPT.md`. Where the two differ, this file wins (it is newer).
Built from these sources (the owner, 2026-12-09): Company logos; the Sharing Center *Roofing System Bid Packet*
(FY24-25, HUD CDBG, Longwood FL); the Flynn Management *U-1 Roofing Bid Summary + Attachment A spec*;
the RoofSnap *7 Steps to Estimating* checklist; the On Center *On-Screen Takeoff / Quick Bid* white paper;
and a third-party *commercial roofing proposal* (Krumwiede, IL, 2017) used only as a structural reference.
Never copy that proposal's text or its contract terms.

---

## A · THE PER-PROJECT DELIVERABLE PAIR (the #1 workflow rule)

Every project produces **two separate branded PDFs**, built together by one command:

| File | Audience | Built by | Shows |
|---|---|---|---|
| `EST-Bid-[SLUG].pdf` | Client | `proposal_template.build_proposal` | Scope, exclusions, qualifications, specs, alternates, SOV, terms, How to Accept |
| `EST-PM-Summary-[SLUG].pdf` | **Company internal only** | `pm_summary_template.build_pm_summary` | KPIs, project facts, budget vs. price, takeoff, milestones, compliance, bid-package checklist, risks/RFIs, procurement, contacts |
| `Internal-Estimate-[SLUG].md` | the owner / Company estimator | `roofing_estimator.report_md` | Every estimate line |

```
python3 build_project.py projects/<SLUG>/project.py <out_dir> <logo.png>
```
`project.py` holds `SLUG`, `JOB` (takeoff), `BID` (client data dict), `PM` (internal data dict) and an
optional `payments_fn(price)` and `RATES_OVERRIDE` (per-job rates such as Davis-Bacon wages; never edit the
global RATES for one job). Price fields, SOV, duration, budget and KPIs are filled from the estimator
automatically, so the bid and the PM sheet can't disagree. QA runs on both and must print `QA: PASS`.
Copy `projects/SAMPLE/project.py` (low-slope) or `projects/SAMPLE-STEEP/project.py` (multi-building shingle) to start a job. Use `"pages": 2` in PM for small jobs.

**Roof plan on every bid (standing rule, the owner 2026-12-11; engine 1.31a).** Bid page 3 always shows the roof plan
pulled from the PDF blueprints, beside the design basis and the price-by-roof table (plan SF, $/SF, price, summing to
the base bid). Vector sheets: each priced roof's measured outline is tinted (blue = metal, gold = membrane) and
labeled. Scanned sheets: the printed ROOF AREA tag each area was read from is boxed and labeled. Multi-building
jobs: one panel per roof plan sheet (up to 3). A roof whose area came from a schedule is named in the caption,
never drawn by guess. Drawing paths resolve from project.py's folder. A plan-picture error on a job with drawings =

**Never** send the PM summary to a client: it shows cost, overhead and profit. It is marked
"Internal — not for client" on every page.

Project folder (in project files): `/mnt/project-files/projects/<SLUG>/` holding `project.py`, the
source docs, both PDFs, the estimate .md, and the RFI log.

---

## B · INTAKE: THE PRE-BID QUESTIONS (every job)

From the RoofSnap precheck, generalized to commercial work. Get answers or turn each one into a
qualification, unit price, or RFI:
- **Existing roof:** age, number of layers (cores), deck type, wet insulation % (IR / moisture survey),
  cause of damage, obstacles that add labor hours (RTUs, conduit on the roof, antennas, access, height).
- **Owner goal:** service life wanted, system preference, warranty term (NDL 10/15/20/25/30).
- **Code:** wind design / attachment, HVHZ or not, product approval, reuse of flashing, ventilation (steep slope),
  roof-to-wall connections, and **which FBC edition applies** (see §F).
- **Logistics:** staging, power, water, crane access, working hours, occupied building or not.
- **Commercial:** bid due date and time, delivery method (sealed / email), pre-bid meeting, funding source
  (private vs. public/federal), bond, retainage, insurance limits, required forms.

Measure in **squares** (1 sq = 100 SF) by roof section, apply the pitch factor, and say "estimated — field-verify".

---

## C · OWNER BID PACKETS AND THEIR FORMS

Many owners (property managers, nonprofits, public bodies) send **their own bid form**. Then:
1. Our branded bid PDF becomes the **attachment / proposal documents** the packet asks for.
2. Their form is filled in **exactly as written** (bid in words AND figures if asked, per-building lines,
   per-unit prices) and **signed by Company, not by us**. Signing an owner's form or affidavit can bind Company:
   flag it to the owner/Company, and send any contract or indemnity wording (e.g. attorney-fee clauses) to counsel.
3. Build a **bid-package checklist** in `PM["submittals"]` from the packet. Missing one item can make the bid non-responsive.

Typical items seen in the sources:
- COI meeting stated limits. *Sharing Center example:* WC statutory; EL $1M each accident / $1M disease
  aggregate / $1M disease each employee; CGL $1M occurrence / $2M aggregate / $2M products-completed ops;
- Copies of state and local licenses; manufacturer literature and spec sheets; vendor information sheet; W-9.
- **Non-collusion affidavit, notarized.** *Sharing Center:* leaving it out = disqualification.
- Sealed opaque envelope labelled with project and bidder name; **1 original + 1 copy**; late bids returned unopened.
- Price stated **in words**; the total must include permits, bonds, equipment and incidentals.
- A bid in a different format from the one asked for, such as single-building pricing when the form wants it per building, can be thrown out.

---

## D · PUBLIC / FEDERALLY FUNDED JOBS (HUD CDBG, etc.)

Find these on page 1 of the packet and set `PM["compliance"]` from them:
- **SAM.gov registration + Unique Entity ID** must be provided with the bid. Confirm Company is registered and active.
- **Davis-Bacon prevailing wage + CWHSSA.** Pull the wage decision named in the packet; it is "modified up to
  10 days before bid opening", so re-check it then. Labor must be priced at **≥ the decision rate + fringe**:
  pass a per-job `RATES_OVERRIDE` with the burdened Davis-Bacon $/mh. Do not change global RATES.
  Executive Order minimums ($17.75/hr in the Sharing Center decision) can set a floor above listed rates.
  Paid sick leave (EO 13706) applies. Certified payroll is a PM cost; put it in general conditions.
- ⚠ **Classification trap:** the Sharing Center packet attached a **"Heavy" construction** decision
  (FL20250134, Seminole) that **has no Roofer classification**. Roofing on a building normally falls
  under a **Building** decision, and a missing class needs a **conformance request** (29 CFR 5.5(a)(1)(iii)).
  Always RFI this before pricing. Don't guess a wage.
- **BABA (Build America, Buy America):** applies to federally funded infrastructure above $250,000 that uses iron/steel,
  construction materials or manufactured products → domestic membrane, insulation, metal, fasteners. Confirm
  manufacturer BABA letters during bidding. Price may rise; note it.
- **Section 3** (projects > $200,000): benchmarks **25 %** of labor hours by Section 3 workers and **5 %** by Targeted
  Section 3 workers. Hours must be tracked and reported, and outreach/training documented if benchmarks are missed. PM cost.
- **WMBE** participation is encouraged. Note the company's status if certified.
- Liquidated damages, owner-set schedule (Sharing Center: complete within **2 months** of contract), owner may
  reject all / split awards. Flag LDs to the owner.

---

## E · STANDARD UNIT PRICES & ALTERNATES LIBRARY

Every commercial bid carries an Alternates & Unit Prices table. Choose from this list and price each one with Company data
(seed until calibrated), never by hand-waving:

| Item | Unit | Where it came from |
|---|---|---|
| Steel deck replacement (match gauge) | $/SF | master prompt |
| Wet insulation beyond survey | $/SF | master prompt |
| Plywood sheathing R&R, 4×8 × ½" (or ⅝") CDX, **labor & material** | $/sheet | U-1 (owner requires per-sheet L&M price) |
| Wood nailer / blocking R&R | $/LF | proposal reference |
| Fascia / sub-fascia / drip cap R&R | $/LF | U-1, proposal reference |
| Gypsum / cementitious deck panel R&R | $/ea or $/SF | proposal reference |
| Additional curb / pipe / drain | $/ea | master prompt |
| Membrane upgrade (60 → 80 mil), walkway pads | lump / $/LF | sample bid |
| Time & material rate for unforeseen work | $/man-hour + material | proposal reference |

Unit prices apply only to verified, photo-documented quantities, approved in writing before work proceeds.

---

## F · CODE & SPEC TRAPS TO CHECK

- **FBC edition:** the **9th Edition (2026) FBC takes effect 31 Dec 2026**. The edition in force on the day the
  **permit application** is filed governs. Permits filed on/after 12/31/2026 → 2026 FBC. New **Section 1711**
  sets corrosion-resistance rules for fasteners, connectors and plates **within 3,000 ft of a saltwater coastline**
  (relevant to coastal jobs). Specs citing an old edition (U-1 cites "5th Edition 2014 FBC")
  → qualify: "work per the FBC edition in force at permit application."
- **HVHZ** (Miami-Dade, Broward): Miami-Dade NOA assemblies, RAS/TAS protocols, engineering. Estimator `hvhz: True`.
- **Steep-slope owner specs (U-1 pattern):** named shingle and underlayment (no substitutes, *no synthetic*), 6-nail
  pattern, nail spec (11–12 ga, ⅜–7⁄16" head, ~1¼"), no staples, shingle color approved in writing,
  re-nail existing sheathing to current code, roof-to-wall connections inspected **with photos for every
  building**, daily magnet sweep, 5-yr labor + 30-yr mfr warranty, payment only after municipal (and lender,
  e.g. Rural Development) inspection approval, contractor pays sales tax and permits. Copy each one into scope and
  qualifications, and add photo documentation and inspection timing to the PM milestones.
- Interior damage from roofing work is often the contractor's responsibility by spec (U-1 §C.5). Price protection and dry-in.

---

## G · STANDARD QUALIFICATIONS / EXCLUSIONS LIBRARY (commercial)

Pick the ones that apply. Wording is ours. Exclusions go in `excluded[]`, conditions in `clarifications[]`:
- HVAC/RTU disconnect, lift and reconnect by owner's trades; electrical, plumbing, gas work excluded.
- Conduit, piping or wiring inside deck flutes or directly under the deck: owner to identify before work. Damage from
  fasteners to unidentified lines is excluded.
- Ponding caused by structural deflection or insufficient structural slope is excluded unless tapered insulation is in scope.
- Existing skylights not replaced are excluded from warranty.
- Lightning protection R&R, satellite or antenna R&R and re-aim, interior protection beyond standard, asbestos testing or abatement.
- Pre-existing conditions (cracked walls, nail pops, prior flashing defects) are not the company's responsibility.
- Work area made watertight at the end of each day. Daily cleanup and magnet sweep. Owner provides staging, power and water.
- Warranty issued after final inspection and payment in full. Allow time for manufacturer processing.

Our documents stay a **quote**: no signature lines, no T&C, no cancellation notice. The reference proposal's
contract terms (liquidated damages, attorney fees, liability caps) belong to **counsel** if Company wants a contract.

---

## H · ESTIMATING METHOD REMINDERS (from the sources)

- Burdened labor = wage + payroll taxes + roofing WC + GL + benefits. RoofSnap's "+20 %" is a residential rule of thumb, too
  low for Florida roofing WC. Use the company's real burden.
- Overhead = annual indirect cost ÷ revenue (rent, insurance, vehicles/fuel, software, office and owner salary).
- Profit: the public rule of thumb is 15–20 % for residential. The estimator uses `profit_pct` from RATES. Calibrate.
- Keep an **assemblies library** (system + insulation + attachment + flashing as one reusable unit). The
  estimator's `SYSTEMS` table is that library, so add assemblies there when Company confirms them.
- Change orders and alternates: re-run the estimator with the changed `JOB`. Never patch a price by hand.
- Supplier quotes: send a Deliverable G RFQ to 2–3 distributors and record which one is used in the PM sheet.
- **Assemblies available (estimator `SYSTEMS`, v1.1):** low-slope TPO-60-MF/FA, TPO-80-FA, PVC-60-MF/FA,
  EPDM-60-FA, SBS-2PLY, BUR-4PLY · coatings SILICONE, ACRYLIC · metal SSMR-24GA · steep-slope **SHINGLE-ARCH**,
  **TILE-CONCRETE**. Tear-off types: none, singleply, bur_gravel, modbit, shingle, tile. Steep-slope details:
  `vent`, `ridge_lf`, `drip_lf`, `valley_lf`. Use the real pitch in `slope` (e.g. 5 for 5/12). All v1.1 additions
  are **seed** values (version seed-2026-12b).
- **Per-building pricing:** `by_section(est, job)` splits the bid price across sections/buildings, and the parts add up exactly to the
  base bid. Use it for owner forms that ask for per-building amounts (see `projects/SAMPLE-STEEP`).
- **Seed sanity bands (public, pre-calibration):** low-slope replacement ~$5–15/SF · coatings ~$1.5–4/SF ·
  shingle re-roof ~$4.50–8/SF · concrete tile re-roof ~$10–16/SF. Explain any price outside its band.
- Still missing (add only with Company pricing): clay tile, metal retrofit/recover, SPF foam, PVC/TPO recover boards, gutters.

---

## I · DELIVERY EMAIL (Deliverable A–F)

Draft one with every bid: clear subject (`Example Roofing — Proposal PA-YYYY-MMDD-## — [Project]`), short intro,
what is attached and how to view it, the price-validity date, and the next step (PO / NTP / questions).
the owner or Company sends it. Never send it from here without their go-ahead.

---

## J · PROJECT-INSTRUCTIONS LINE TO ADD (paste into Project Instructions)

> PER-PROJECT OUTPUT: every job produces TWO branded PDFs via build_project.py — the client bid
> (EST-Bid-[SLUG].pdf) and the INTERNAL PM summary (EST-PM-Summary-[SLUG].pdf) — plus the
> internal estimate .md. Rules: WORKFLOW-ADDENDUM.md.

---

## K · BLUEPRINT-TO-BID PIPELINE (v1.2 — the demo runbook)

```
1. python3 plan_intake.py projects/<SLUG>/intake <plans.pdf> [specs.pdf ...] --slug <SLUG>
      -> intake.md (sheet index, cited facts, geometry check, RFI starter list)
      -> pages/*.png (roof plans, details, scanned pages to review visually)
      -> draft_project.py (JOB/BID/PM skeleton, every unknown = TODO)
2. Claude reviews every pages/*.png + intake.md and completes the takeoff by roof section in
   projects/<SLUG>/project.py (copy SAMPLE / SAMPLE-STEEP for BID + PM wording).
   Geometry is verified two ways: stated areas vs. drawn shapes × scale. A conflict becomes an RFI,
   and the job is priced on the conservative figure with a clarification on the bid.
3. python3 build_project.py projects/<SLUG>/project.py projects/<SLUG>/out <logo.png>
      -> EST-Bid-<SLUG>.pdf · EST-PM-Summary-<SLUG>.pdf · Internal-Estimate-<SLUG>.md · QA: PASS
4. Claude shows the estimate breakdown, explains anything outside the sanity band, and lists the RFIs and assumptions.
```
Limits to state honestly in a demo: scanned sheets have no text layer, so Claude reads them visually (no OCR
installed). Vector geometry only works when the CAD export has closed outlines. Every quantity is
"estimated — field-verify". Prices are only as good as the calibrated RATES (`CALIBRATION-INTAKE.md`).
