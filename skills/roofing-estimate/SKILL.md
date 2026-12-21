---
name: roofing-estimate
description: Run the reference roofing engine on a new invitation to bid (plans + specs) and deliver the released bid package.
---

# Roofing estimate (reference engine)

1. Read `engine/CLAUDE.md` (full rule book) and `agents/GAIZKA.md`.
2. `cd engine && OMP_THREAD_LIMIT=1 python3 new_job.py <zip|folder|pdfs> --name "Job" [--slug S]`.
3. Exit 2 MAP NEEDED: open projects/<SLUG>/map/, look at the sheet pictures, write takeoff_map.json with POINTERS only
   (shape ids, printed text, legend counts), run new_job again.
4. Release only when reverse trace, penny audit, independent audit, confidential gate and repeat check all PASS.
5. Self-review every page before delivery (empty pages, generic text, anything a client would question). Fix, then deliver.
6. Starter rates print the calibration warning; a client bid needs the company's calibrated rates.
