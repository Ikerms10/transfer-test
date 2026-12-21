
One rule holds the whole system together: **one data source, many checked views.** Every number on every sheet is
computed once (takeoff -> estimate) and every sheet is a view of that same estimate. Independent auditors then re-read
the finished PDFs and re-add them in integer cents; a release that fails any gate is not a release.

## 1. Pipeline (blueprints in -> released package out)

```
 ITB zip / PDFs
      |
  [1 INTAKE]      new_job.py ........ unzip, de-duplicate, reading order (current > superseded > specs), doctor check
      |           plan_intake.py .... sheet index, roof plan / details / structural / MEP / Div 07 / Div 01
      v
  [2 READ]        takeoff_run.py .... every quantity WITH its source (file, sheet, page, bbox, evidence, confidence)
                  geom.py ........... vector paths -> areas (sub-paths, shaded regions, overhang strips, pixel re-count)
                  auto_measure.py ... symbol counts, outline lengths, OCR (scanned sheets), pitch from sections
                  map_assist.py ..... MAP NEEDED step: shape ids + SF pictures so the estimator confirms the roof map
                  edge_report.py .... optional: the company's own Edge takeoff report for comparison
      |
      v           takeoff.json  (the single source of quantities; unknown -> RFI, never a guess)
  [3 PRICE]       roofing_estimator.py  estimate() -> lines, categories, markup chain, schedule, scope split,
                  RATES = Company the calibration job calibration (CAL_SOURCES) + intake (calibration/rates_intake.json)
                        + SEED_SOURCES (labelled starter values / judgment rules, flagged on every sheet)
      |
  [4 WRITE]       autobid.py ........ bid + PM wording from the takeoff (scope, exclusions, RFIs, design basis)
                  build_project.py .. builds every sheet from ONE estimate:
                     client:   EST-Bid (4 pp, roof plan key on p.3, timeline on p.4)
                     internal: PM Summary, Material List (+xlsx), Supplier RFQ, Finance Dashboard, Project Check List,
                               AI Justification, Please Trace, Takeoff Export csv, Internal Estimate md
      |
  [5 PROVE]       autofix.py ........ build -> QA -> sourced fix only -> rebuild (max 3 rounds)
                  verify_bid.py ..... blind re-read of the drawings vs the finished PDFs (Mismatch Report)
                  reverse_trace.py .. printed result -> estimate -> rates -> drawings (5 layers)
                  penny_audit.py .... every sheet re-added in integer cents (incl. v2.2 G2 breakdown)
                  independent_audit.py (v2.2b) second auditor: imports no engine code, re-derives every
                                    number from the released files (arithmetic, markup chain, tax, areas, schedule)
                  confidential_gate.py (v2.2) no confidential benchmark price on any released file
      |
  [6 SHIP]        package.py ........ one bookmarked PDF + EST-Bid-<slug>.zip (1 send / 2 package / 3 sheets)
```

Exit codes of `new_job.py`: 0 RELEASED · 2 MAP NEEDED · 3 NO DRAWINGS / NO ROOF PLAN · 4 SETUP NEEDED · 1 NOT RELEASED.

## 2. Release gates (all must pass, in this order)

| Gate | Module | Fails when |
|---|---|---|
| Setup | doctor.py | fonts, Chrome, tesseract, logo or rates missing |
| Drawing coverage | takeoff_run / geom | seamed or shaded roof outside every priced roof; roof not outlined; pixel re-count off |
| Sheet QA | build_project | overflow (< 40 px above footer), SOV != bid != cover, license line missing, bare "TBD" |
| Reverse check | verify_bid | a printed quantity the drawings do not support |
| Reverse trace | reverse_trace | any printed number that does not trace back to estimate, rate and drawing |
| Penny audit | penny_audit | any sheet total off by one cent; zip not byte-identical |
| Independent audit (v2.2b) | independent_audit (run with `python3 -I`, no engine imports) | any line, roll-up, tax, OH&P/permit/bond/rounding, SOV, by-roof, area x pitch x waste, schedule or cross-sheet number that does not re-derive from the printed files |
| Confidential | confidential_gate | a fingerprinted confidential amount or "vs Company final" wording on any file |

## 3. Data provenance rules (why a number is allowed on a sheet)

1. **Quantities** come only from the drawings (takeoff.json, each with a source). Missing -> RFI or a named allowance.
2. **Rates** are Company numbers (CAL_SOURCES, re-found in the company's documents by source_audit.py), Company intake entries with a
   source document, or labelled SEED / STARTER / JUDGMENT values. A job that uses any non-Company rate says so on the PM,
   the Justification, the Material List and the Dashboard.
3. **Facts** (GC, site, terms) come from bid_facts.json with a source; unconfirmed company facts print as `[ITEM TBD]`.
4. **Nothing is typed by hand into a sheet.** Alternates are engine-computed or Company unit prices.

## 4. Judgment rules currently in force (decided by Gaizka under the owner's delegation; confirm with Company)

| Rule | Where | Effect |
|---|---|---|
| Pitch policy | takeoff_run | printed pitch priced; conflict -> higher + RFI; none -> lowest same-system pitch + RFI |
| Client RFI lines (v2.2) | autobid._short | never cut mid-sentence; subject + what is NOT priced, or "(details per RFI)" |

## 5. Continuous verification (the nightly process)

`OMP_THREAD_LIMIT=1 python3 nightly_audit.py --loops 2 [--full]` runs, in one go:
doctor -> system stress (14 systems x 8 job shapes + mixed jobs) -> source audit -> gate self-tests ->
the calibration job cold run from the zip (twice) -> penny / trace / confidential on the fresh release ->
diff vs the baseline release (price, roof SF, every estimate line) -> determinism diff -> [full QA suite].
Output: `nightly/<date>/NIGHTLY-AUDIT-<date>.md` (+ json and every stage log). Exit 0 only when every stage passed.

After any code or rate change: nightly_audit.py --full must pass, then publish (copy the file list, rebuild the zip,
clean-install QA).

## 5b. Reading aids and team rules (2.4)

- `map_assist.auto_roofs` -> `takeoff_map.AUTO.json`: roofs found from the drawing (seam hatch / fills / hidden strips
  to a drawn grid line); the estimator confirms it, the engine never prices a draft on its own.
- `spec_reader` and `revisions` run inside `takeoff_run` and write internal logs only (spec schedule + K1-K5
  spec-vs-drawing RFIs; addenda + re-issued sheets). They never change a quantity or a price.
- `team`: job-folder lock in `new_job` (BUSY, exit 5), company-data lock in `company_data`, `runs/RUN-LOG.jsonl` in the
  company folder, bid desk `engine_price` per run.

## 5c. Accuracy checks and office team (2.5)

- `repeat_check`: release gate in `new_job` - the job is taken off again in a fresh process; fingerprints (every roof
  SF, every line, the price) must be identical, else NOT RELEASED "NOT REPEATABLE".
- Inside `takeoff_run`: two-method area check (outline vs shading/hatch, >1% = RFI), `spec_pick` (spec fixes the system
  only when one section fits; cited, RFI), `detail_reader` (D1-D4), `wind_zones` (W1/W2, P1/P2). All four are
  internal checks: they add RFIs and logs, never a quantity or a price.
- `price_band` (pilot blind gaps, min 3 jobs) -> PM line. `team` roles (chief-only: load_data, mark_sent, set_roles;
  exit 6). `roof_review` (writes takeoff_map.json from AUTO rows + printed slopes only, job lock, REVIEW-LOG.jsonl).
- `open_jobs` (A1 rates drift, A2 penny, A3 trace, A4 independent, A5 repeat) = nightly stage 10. `briefing`.
  `office_feed` = read-only JSON for the office UI (work / board / briefing / whoami).

## 6. Extending the engine

- **New roof system:** add the assembly to `SYSTEMS` (+ alias if it is a true synonym), material/production keys to
  RATES with a SEED_SOURCES line, run `system_stress.py` (it picks the new key up automatically), then the QA suite.
- **New Company data:** fill `est-engine/calibration-intake/Calibration-Intake.xlsx` (value + source document per slot)
  -> `python3 calibration_map.py apply <xlsx>` -> nightly_audit --full. Never edit RATES by hand.
- **New sheet:** build it from `estimate()` output only, add it to package.py and to penny_audit's sheet list.

## 7. Module map (2.5)

Intake: new_job, plan_intake, doctor · Reading: takeoff_run, geom, auto_measure, map_assist, edge_report, roof_key, spec_reader, revisions, detail_reader, wind_zones, roof_review ·
Pricing: roofing_estimator, service_estimator, lcca, references · Writing: autobid, build_project,
proposal_template, pm_summary_template, material_list, rfq, dashboard, checklist, justification,
trace_list, takeoff_export, package · Proving: autofix, verify_bid, reverse_trace, penny_audit, source_audit,
independent_audit, confidential_gate, release_diff, repeat_check, open_jobs, system_stress, nightly_audit, qa_suite, blind_test, actual_compare ·
Business: bid_desk, job_accounting, calibration_map, kb, team, company_data, pilot, price_band, briefing, office_feed · Fixtures: make_test_sheets, e2e_run.
