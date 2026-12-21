---
module: 05 · Bid strategy & QA
merges: RATES (roofing_estimator.py), addendum §E unit prices, §G qualifications, §H method/sanity bands, project-instructions QA rules
status: kit - waste, production and labor rates are SEED (public starter) values until the company calibrates them (CALIBRATION-LOG.md)
---
# 05 · Bid Strategy & QA

Plain rule: **price what is drawn, protect what is not, and explain both in plain words.**

## 1. Waste factors (from RATES — single source of truth)
| Material | Waste | Note |
|---|---|---|
| Membrane (single-ply, mod-bit, BUR) | 10% | Raise to 12–15% on cut-up roofs (many curbs/small areas) — note why |
| Insulation / cover board | 5% | SEED starter value; calibrate from the company's order history. Tapered: supplier layout already includes cuts |
| Sheet metal (LF items) + metal panels | 8% | SEED starter value; calibrate from the company's order history |
| Steep slope (shingle/tile) | 12% | Hips/valleys heavy → 15% |
Change waste only in RATES or with a per-job `RATES_OVERRIDE` and a stated reason. Never hand-adjust a line.

## 2. Crew productivity adjustments (SEED — confirm with Company)
Base production is in RATES `prod` (squares per crew-day). Apply per-job via `RATES_OVERRIDE` and state it:
| Condition | Suggested factor on production | Why |
|---|---|---|
| Occupied building / phased work | × 0.85 | Daily dry-in, noise limits, short days |
| Height > 3 stories or no crane access | × 0.85–0.90 | Material handling |
| Cut-up roof (> 1 penetration per 1,000 SF) | × 0.85 | Detail time |
| Central FL summer (Jun–Sep afternoon rain) | add 10–15% weather days to schedule | Not to unit labor |
| HVHZ inspections / NOA attachment | × 0.90 | Inspections hold points, denser attachment |
| Large open roof > 50,000 SF, simple | × 1.05–1.10 | Efficiency (use with care) |
These are seed judgments, not Company data. Log any Company correction in CALIBRATION-LOG.md.

## 3. Benchmark & margin check (deliverable 2)
- Engine prints $/SF and $/sq per section and total, and compares to the **seed sanity band** per system (addendum §H;
  commercial replacement ~$5–15/SF). Outside band → explain in the estimate.
- When reference projects exist (Company won proposal), compare $/SF to them: **flag any variance > 10%** and explain it
  (scope, height, wind zone, deck, schedule). Until then the PM summary says "No Company reference projects loaded yet."
- Never show margin, overhead or floor price on client documents.

## 4. RFI rules (deliverable 3)
Raise an RFI when:
1. Plan vs spec disagree (system, thickness, warranty, attachment, metal gauge).
2. Plan vs plan disagree (A vs MEP counts, stated vs measured SF, section vs detail parapet height).
3. A price driver is missing: wind data, deck type, existing layers/cores, moisture survey, FL#/NOA, warranty term.
4. Scope ownership is unclear: curbs/equipment, lightning protection, gutters/downspouts, wood blocking, deck repair.
Each RFI: number, sheet/spec ref, question (one sentence), what we priced meanwhile, cost impact if answered otherwise.

## 5. Scope protection (deliverable 4) — merges addendum §G library
- Every unknown becomes one of: **qualification** (what we assumed), **allowance** (fixed $ carried), or **unit price**
  (deck repair $/SF, wet insulation $/SF, LWIC repair, extra layers, sheathing $/sheet).
- Standard exclusions unless drawn/specified: structural/deck repair beyond unit prices, MEP disconnect/reconnect, lightning
  protection, asbestos testing/abatement, interior protection beyond tarps, permits if owner-pulled, bond unless required.
- Write clarifications in plain language: one idea per line, no legal phrasing, no jargon without a short explanation.
- Contracts, lien and recovery-fund notices: counsel's job — flag, don't draft.

## 6. QA checklist (must pass before delivery)
- [ ] `qa_suite.py --build` prints **QA SUITE: PASS** (independent recomputation of every total, markup step, tax, waste,
      wind add, SOV and per-building split; RATES integrity; knowledge vs RATES consistency).
- [ ] build_project.py prints **QA: PASS** (SOV sum = base bid = cover total; license line LICENSE-NO-1 · LICENSE-NO-2; qa_overflow ≥ 40 px).
- [ ] Every takeoff section has a sheet `ref`; measured vs stated SF conflicts carried as RFIs.
- [ ] Wind zones from the wind plan (or RFI raised); FL#/NOA verified or RFI raised.
- [ ] Seed warning shown on internal docs while `seed=True`.
- [ ] Benchmark flag reviewed and explained.
- [ ] No unverified credential, manufacturer certification or reference project printed on the bid.
- [ ] Sales tax set correctly: `county` (DOR surtax table) or `tax_exempt` for owner direct purchases.
- [ ] Every alternate / unit price is engine-computed or a Company number (build prints a QA note listing them).
- [ ] Every page rendered and viewed. Language simple and professional.

---
## 7. GC bidding, bid leveling & addendum tracking (Phase 2 — Procore guide upd. Sep 2026, upload c7b8e729; CRCA guidelines c7269d96)
What the source actually says (no more): ~**5:1 hit ratio** is considered successful; GCs prequalify subs on financial stability,
similar-project experience, licenses, **safety record (OSHA logs)**, insurance, technical capability and **QC process**; owners/GCs
**level bids** by standardizing formats to compare "apples to apples"; beyond price they weigh experience, safety record and scheduling
approach; on public work lowest responsive bid usually wins; delivery method (DBB, DB, CMAR/GMP, IPD) changes how bids are solicited.
**How the company's bid is built to level cleanly (engine rules derived from the above):**
1. Base bid = SOV that reconciles to the cover total; materials and labor identifiable per CRCA (SOV "break out materials and labor").
2. Scope list mirrors the spec sections/sheets so the GC can tick line-by-line; every exclusion explicit (module 05 §5).
3. Alternates and unit prices separate from base, engine-computed. 4. Bond / tax / permit status stated (included, excluded, or exempt).
5. **Addendum log** on the PM summary: addendum #, date, sheets/sections changed, price impact, acknowledged on bid (Y/N).
   Bid must acknowledge every addendum by number; an addendum received < 2 working days before bid → flag (CRCA norm).
6. Track every bid outcome (won/lost, low number if known) in lessons_learned to tune hit ratio — Procore: "keep track of unsuccessful bids."
7. Go/no-go: skip jobs that don't fit (Procore pro tip) — record the reason.
