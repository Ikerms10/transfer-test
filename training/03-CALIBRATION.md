# 03 · Calibration: turning starter rates into the company's rates

Every rate is a slot with **value, unit, status, source**.

| Status | Meaning | On a client quote? |
|---|---|---|
| COMPANY | the company's own number, with its source document (name, date, page) | yes |
| PLACEHOLDER | kit starter value so the machine runs | **never** (the Calibration gate refuses) |
| JUDGMENT | an estimator rule (e.g. 40 ft pipe joints) | yes, disclosed on the Justification |

## How to calibrate (oil & gas)
1. Copy `domains/oil_gas/rates.placeholder.json` keys you have data for into a file kept **outside the repo**,
   e.g. `~/company-data/company_rates.json`:
   `{"labor.pipefitter": {"value": 0, "unit": "$/MH", "source": "Payroll burden sheet 2027-01, p.2"}}`
2. Run with it: `python3 -m domains.oil_gas.run <job> --out out/X --calibration ~/company-data/company_rates.json`.
   A value without a source, a negative value or an unknown key is refused.
3. Add a row to `domains/oil_gas/CALIBRATION-LOG.md` (date, key, old -> new, source). The log holds no prices if the
   repo is shared - write "see company file" instead.
4. When no PLACEHOLDER rate is used by a job, `--client` releases a sendable quote.

## Where the numbers come from
Past won and lost bids (with the final price), payroll burden per craft, crew production logs (MH per diameter-inch,
MH per LF), supplier quotes (pipe, fittings, valves, steel), rental rates, NDE / hydrotest sub quotes, HSE costs,
markup policy (contingency, overhead, profit, bond).

## Roofing engine
Same idea: `engine/calibration_map.py build` makes the intake workbook; fill value + source; `apply` it.
See engine/CALIBRATION-INTAKE.md.
