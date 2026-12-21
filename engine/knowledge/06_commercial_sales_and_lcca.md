---
module: 06 · Commercial sales, LCCA & maintenance plans
sources: P. Kalinger (CRCA), "Applying Life Cycle Cost Analysis to Roofing Decisions", NA Conf. on Roofing Technology (upload d2a22d13);
  GAF Scheduled Maintenance Checklist (upload d0bc30c0); CRCA/IIBEC/NRCA Submittal Guidelines 2023 closeout items (upload c7269d96)
status: LCCA method + maintenance checklist = sourced. **B2B sales/outbound guide = SOURCE NOT PROVIDED** (positioning for REITs etc. not
  ingested; discovery questions below come from the LCCA paper). The LCCA paper is CRCA/Kalinger, **not an NRCA LCCA document**.
---
# 06 · Commercial Sales, LCCA & Maintenance Plans (bid output Part 5)

## 1. Discovery questions (ask before any LCCA — Kalinger: an LCCA that ignores client objectives "serves no useful purpose")
1. What are your main concerns about the roof? 2. How long will you own the building/roof? 3. Source of capital (borrowed, retained, grant)?
4. Tax position (what can be expensed/depreciated)? 5. Time constraints (value of fast completion)? 6. Budget limits?
7. Occupancy needs (e.g. a library/school/hospital can't tolerate odor, noise or shutdowns)? 8. Other constraints (local labor, materials)?
GC version: bid date, delivery method (DBB/CMAR-GMP), leveling format, bond, who carries builder's risk, schedule window.

## 2. LCCA method (ASTM E917, per Kalinger)
- **Study period** = how long the client owns/uses the roof — not the roof's life. If a building retrofit is planned in 10 yrs, use 10.
- **ESL (expected service life)** is the basis; it is uncertain (published low-slope estimates range ~12 to 20+ yrs) and depends on
  maintenance. **Never invent an ESL**: use the manufacturer warranty term as the documented floor and say so, or Company history once it exists.
- **Discount rate**: borrowed funds → cost of borrowing; own capital → owner's opportunity cost. Too high favors cheap-first-cost roofs.
  Use **constant dollars + real discount rate**; apply differential escalation only where a cost stream clearly differs (labor, disposal).
- Costs: initial (material, install, construction) + running (maintenance, financing, decanting/downtime, replacement, disposal net of
  salvage, insurance). Residual value counts only if inside the study period (e.g. owner sells before roof end of life).
- Intangibles (odor, disruption, rentability): list separately, never mixed into NPV — ask "how big would this have to be to change the decision?"
- Uncertainty: present low / most-likely / high on the 1–2 inputs that matter (ESL, discount rate) — sensitivity, not 27-case matrices.
- Communicate assumptions transparently; compare options on the same functional unit (same SF, same R-value, same study period).
- Engine: `lcca.py` → `npv_cost(option, years, rate)` and `compare(options, years, rate)`; inputs must come from the estimator
  (initial cost), Company/manufacturer (warranty/ESL, maintenance cost) and the client (study period, rate). Missing input → leave Part 5 out.

## 3. Part 5 one-pager (client-facing, OPTIONAL section of the bid)
Title "Long-Term Value of This Roof". Contents: option table (initial cost from estimator, documented service life basis, maintenance plan
cost, NPV over study period), assumptions box (study period, discount rate, source of each number), intangibles list, recommendation in
plain language. **No margin, no seed-rate numbers on a real client bid** (content QA enforces). Never claim energy savings without a sourced calc.

## 4. Scheduled Maintenance Plan (upsell, from GAF checklist + CRCA "Repair/Service Agreement")
Why (GAF): neglected inspection/maintenance "may be the biggest cause of premature roof failure"; maintenance is **required under many
manufacturer guarantees**. Inspect **at least yearly, twice a year optimal (spring and fall)**, and after severe weather (hail, high wind, heavy rain).
Owner-side rules: keep records (warranty, reports, repair bills, drawings); limit roof access + keep an access log; repairs only by the
manufacturer-approved contractor with approved materials; walkway pads at traffic routes; check roof after any trade's service call.
**Inspection checklist (Yes / No / N/A per item, one sheet per visit):**
| Area | Check |
|---|---|
| Interior | Roof deck deterioration; ceiling and interior walls — signs of leaks |
| Exterior walls | Leaks, staining, missing mortar, cracks |
| Field of roof | Substrate firmness; damage/deficiencies; loose fasteners; ballast redistributed over bare spots |
| Drainage | Gutters and drains cleaned; downspouts; scuppers; drain bolts; strainers; drains working |
| Base/curb flashing | Top securement, termination/counterflashing; signs of movement |
| Roof edges | Deterioration and securement |
| Penetrations | Pitch pans filled; penetration flashings; recaulk; draw bands |
| Expansion joints | Leaks, excessive movement, deterioration |
| Fascia/coping/metalwork | Leaks, staining, attachment, rust painted, recaulk |
| HVAC units | Ductwork, doors attached, lines, pipes, top flashing/counterflashing, gaskets, equipment base tie-in |
| Other | Oil deposits, surface contamination, soft areas, vandalism, vegetative area, solar mounting damage, ponding, debris, physical damage, cleaning needed, walkway pads needed |
**Service agreement terms (CRCA list):** length of agreement, areas covered, owner responsibilities + owner checklist, contractor
responsibilities + contractor checklist. Price per visit / per year: **[MAINTENANCE PRICE TBD — Company rate]** until Company supplies it.
Do not print GAF guarantee-extension programs or any manufacturer program unless Company holds that status (project instructions).
