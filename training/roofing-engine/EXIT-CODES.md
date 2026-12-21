# Exit Codes - cheat sheet (keep next to your screen)

| Code | Status | What it means | What you do |
|---|---|---|---|
| 0 | RELEASED | Every audit passed. The package is in `projects/<SLUG>/BID-<date>/`. | Review, answer RFIs, send `1 - SEND TO CLIENT` only. |
| 1 | NOT RELEASED | An audit found a problem the engine would not hide (wrong area, total mismatch, missing roof). | Read `AUTOFIX-LOG.md`. A disputed quantity becomes an RFI. If it is an engine problem, log it as `bug` and tell your chief estimator. Never send. |
| 1 | ERROR | The run crashed. | Open `ERROR.txt` in the job folder, log it as `bug`. |
| 2 | MAP NEEDED | The drawings have no printed roof-area tags; the engine drafted the roof map for you. | Review `map/MAP-ASSIST.md` + the AUTO picture, save `takeoff_map.json`, run again. |
| 3 | NO DRAWINGS | The files are specs / forms only. | Ask the GC for the drawing set. |
| 3 | NO ROOF PLAN | Drawings, but no roof plan sheet. | Ask for the roof plan. Never price from specs alone. |
| 4 | SETUP NEEDED | Something is missing on this machine. | `bash setup.sh`, then read `python3 doctor.py`. |
| 1 | NOT REPEATABLE | The job was priced twice and the two runs differ. | Never send. Log it as `bug`; the chief estimator checks `REPEAT-CHECK.json`. |
| 5 | BUSY | Someone else is running this same job right now (the message says who). | Wait for them to finish. Never delete the lock file. |
| 6 | NOT ALLOWED | Your role cannot do this (only a chief estimator loads company data, marks a bid sent or sets roles). | Ask your chief estimator. |

**HELD** (data upload, chief estimator only): a test job moved more than 15% or a rate more than 50%. Check the
numbers. Accept only after review, and say why.

**What is never OK:** typing a number into a bid, editing a generated PDF, sending an `INTERNAL-*` file, removing an
`[ITEM TBD]` that Company has not confirmed in writing.
