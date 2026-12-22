# CALIBRATION LOG - roofing_estimator.py RATES

Every change to RATES or to estimating rules gets one row. Newest on top. A company number is never typed into
roofing_estimator.py: it arrives through `calibration_map.py apply <workbook>` with its source document and is logged here.

| Date | Version | Item | Old → New | Source (doc / job / person) | Back-test result |
|---|---|---|---|---|---|
| 2026-12-20 | 2.5-kit | Kit baseline | company calibration removed → SEED_RATES (public starter values) | Starter kit build | engine QA fast lane |
| 2026-12-22 | 2.5-kit | County surtax table | 19 counties → all 67 counties of the 2026 form (no RATE changed) | Florida Department of Revenue, form DR-15DSS, Calendar Year 2026 (R. 11/25) | engine QA fast lane; training job unchanged |
