# Porting guide: from the roofing engine to a new industry

The roofing engine (`engine/`) is the proven pattern: ~70 modules, ~700 automated checks. Do not rewrite it; copy
its patterns into a domain module on `kit/core.py`, one capability at a time, each with tests.

## Map: roofing module -> oil & gas equivalent

| Capability | Roofing (reference) | Oil & gas (kit) | State |
|---|---|---|---|
| Intake (zip, de-dup, reading order, setup check) | `new_job.py`, `plan_intake.py`, `doctor.py` | `run.py` (job folder) | basic; add zip intake + revisions |
| Takeoff with sources | `takeoff_run.py`, `auto_measure.py`, `geom.py`, `map_assist.py` | `estimator.read_takeoff` (MTO csv, tank json) | MTO done; P&ID / iso PDF reading = next |
| Spec reader, addenda log | `spec_reader.py`, `revisions.py` | - | next |
| Rates with status + source | `roofing_estimator.RATES`, `SEED_SOURCES`, `CAL_SOURCES` | `rates.placeholder.json` + `kit.core.Rates` | done |
| Calibration intake | `calibration_map.py` (workbook, apply, median of jobs) | `Rates.overlay(file)` | basic; add workbook + log |
| Estimate | `roofing_estimator.estimate` | `estimator.estimate` | done |
| Markup chain | `company_markup`, seed chain | `kit.core.markup_chain` | done |
| Client document | `proposal_template.py` (PDF, never restyled) | `run.quote_html` | draft; port the PDF template |
| Internal sheets | `pm_summary_template.py`, `material_list.py`, `dashboard.py`, `checklist.py` | `estimate_md` | port as needed |
| Supplier RFQ + quotes | `rfq.py` | `run.rfq_md` | RFQ done; quote intake next |
| AI Justification | `justification.py` | `run.justification_md` | done |
| Penny audit | `penny_audit.py` | `kit.core.gates` | done (lines + chain) |
| Reverse check / trace | `verify_bid.py`, `reverse_trace.py` | - | next (re-read released files) |
| Independent audit | `independent_audit.py` (no engine imports) | - | next |
| Repeatability | `repeat_check.py` | `run.py` fresh-process re-price | done |
| Confidential gate | `confidential_gate.py`, `repo_confidential_scan.py` | `tools/confidential_scan.py` | done |
| Nightly audit | `nightly_audit.py`, `system_stress.py`, `release_diff.py` | `tools/kit_check.py` | basic |
| Auto-fix loop | `autofix.py` | Gaizka rules | next |
| Team / locks / queue / bid desk | `team.py`, `bid_desk.py`, `open_jobs.py` | - | next |
| Job cost / WIP / pay apps | `job_accounting.py`, `dashboard.py` | - | next |
| Blind test + pilot scoring | `blind_test.py`, `pilot.py` | - | next (use before go-live) |
| Office UI | `office-ui/` | `agents/oil_gas.agents.json` | point the office at the new roster |

## Adding an assembly (example: a pig launcher)
1. Rates: add keys to `domains/oil_gas/rates.placeholder.json` (status PLACEHOLDER, unit, source text).
2. Takeoff: accept the item in `read_takeoff` (validate size / units, keep the source).
3. Estimate: one block in `estimate()` that adds lines with `rate_keys` and `qty_source`. Unknown inputs -> `E.rfis`.
4. Test: in `tests/test_oil_gas.py`, recompute the new lines independently and assert to the cent.
5. Run `python3 tools/kit_check.py`. Commit with a one-line rule note.

## Adding a whole new domain
Copy `domains/oil_gas/` to `domains/<name>/`, keep the `estimate(job_dir, calibration) -> (Estimate, Rates, meta)`
contract, write its rate table and training job, add its tests and a line in `tools/kit_check.py`.
