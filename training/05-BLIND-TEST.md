# 05 · Blind test: is the engine close to the company's own prices?

1. Take 3 or more past jobs the company priced (won or lost) **that the rates were not built from**.
2. For each: the bid documents, the company's final price and its source document.
3. Run each job through the engine with the company calibration file.
4. Compare: gap % = (engine - company) / company. Target: mean within +/-5 %, every job within -10 % / +15 %.
5. A job the rates came from is NOT BLIND and never counts. A synthetic job is TEST and never counts.
6. Large gaps: rank the drivers (which quantities, which rates) and fix the source, never the result.

The roofing engine automates this: `engine/blind_test.py` and `engine/pilot.py` (pilot go / no-go report).
Keep the company's prices out of the repo (calibration/private/ is git-ignored).
