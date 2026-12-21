# Example Roofing Engine - Quick Start (one page)

For Company estimators. The engine reads the bid documents and prices the job. You check its work, answer what it asks,
and send the bid. You never type a quantity, rate or price.

## Before your first job (once)
1. Open your cloud workspace (or terminal) in the engine folder and run `bash setup.sh`. It must end with `READY`.
2. Your admin has set `EST_DATA_DIR` (job folders) and `EST_COMPANY_DIR` (Company rates, facts, suppliers). Don't change them.
3. Set your name once so the run log knows who you are: `export EST_USER="First Last"`.

## Every new invitation to bid
1. Save the GC's zip (or folder of PDFs) somewhere you can read it.
2. Run:
   `cd engine && OMP_THREAD_LIMIT=1 python3 new_job.py <zip or folder> --name "<Project name>" --slug <SHORT-NAME>`
3. Wait. A large set takes several minutes. The engine reads every sheet, checks itself, and only releases a bid that
   passes every audit.
4. Read the last lines. The status tells you what to do next (see the Exit Codes card).

## If it says MAP NEEDED (most real jobs, first run)
1. Run `python3 roof_review.py show <SLUG>` (or open "Review roofs" in the office) and look at the AUTO picture.
2. Check every outlined roof: right shape? right system? anything missed?
3. Keep / name each roof (e.g. "R1 Admin roof") and pick its slope from the pitches printed on the drawings, then
   `python3 roof_review.py apply <SLUG> <decisions.json>` (or Save in the office). Typed numbers are refused.
4. Run the same command again.

## Client facts
Put the GC name, addresses, bid date and terms in `projects/<SLUG>/bid_facts.json`, each with the document it came
from. No source = it stays `[ITEM TBD]` on the bid. That is correct, not an error.

## Before you send
- Send ONLY the file in `1 - SEND TO CLIENT`. Everything named `INTERNAL-*` stays inside Company.
- Read `INTERNAL-Spec-Schedule-<SLUG>.md` (spec vs drawing conflicts) and `INTERNAL-Addenda-Log-<SLUG>.md`
  (acknowledge every addendum by number on the bid).
- Answer or carry every RFI. If you disagree with a quantity, log it (below). Don't edit the PDF.

## Tell us what went wrong (pilot)
`python3 pilot.py log --estimator "<you>" --job <SLUG> --kind quantity|rate|bug|wording|other --note "<what>"`

## Every morning
`python3 briefing.py` - bids due, yesterday's runs, open RFIs, audit flags. The nightly audit re-checks every open job.

## Help
`python3 doctor.py` (setup problems) · `python3 team.py runs` (who ran what) · `python3 team.py roles` (who is chief) · your chief estimator (rates, data).
