---
name: oil-gas-estimate
description: Price an oil & gas construction job (piping MTO, tanks, tie-ins) with the kit's oil & gas module and release it only when every gate passes.
---

# Oil & gas estimate

1. Read `CLAUDE.md`, `agents/GAIZKA.md` and `training/02-RUN-A-BID.md`.
2. Build the job folder like `domains/oil_gas/sample_job/`: job.json, mto.csv (every row with its isometric /
   drawing source), tanks.json. Never type a quantity you did not read from a document; missing -> RFI.
3. Run `python3 -m domains.oil_gas.run <job dir> --out out/<SLUG> [--calibration <company file>]`.
4. Any FAIL: find the cause, fix it the sourced way, re-run (max 3 rounds). Unsourceable -> RFI. Never change a rate
   to hit a number.
5. Client quote only with `--client` on company rates; the Calibration gate refuses placeholders.
6. Report: price, direct cost, rate status counts, RFIs, gates - 3 to 5 lines, every assumption flagged.
