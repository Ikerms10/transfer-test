# 15-minute walkthrough - script for training a new estimator

Use any job the trainee has not seen. Narrate, let them drive. Times are a guide.

## 0:00 - Why this exists (1 min)
"The engine reads the drawings and specs the same way every time, prices with the company's own rates, and audits itself to
the penny before it lets a bid out. Your job moves from typing numbers to checking judgment: roofs, slopes, scope,
RFIs. Nothing it produces is a guess: every number points to a sheet, page and place on the page."

## 1:00 - Start a job (2 min)
- Trainee runs `new_job.py <zip> --name ... --slug ...`.
- Point out: it sorts current vs old drawings and spec books, skips unreadable files and names them.
- While it runs, open the zip and find the roof plan together. Ask: "how many roofs do you see?"

## 3:00 - The roof map (4 min)
- Status MAP NEEDED. Open `MAP-ASSIST.md` -> "Automatic roof map - START HERE" and the AUTO picture.
- Compare with their count. Each roof shows how it was found (seam hatch, shaded fill, hidden strip to a grid line)
  and its confidence. Medium = look closer.
- Rename roofs, confirm slopes, save `takeoff_map.json`. Stress: pointers only, no typed numbers.
- Run again.

## 7:00 - Read the release (4 min)
- Status RELEASED. Open the bid: cover price = SOV total = price by roof. Roof plan picture on page 3.
- Open the PM Summary: takeoff by roof, RFI log, schedule.
- Open `INTERNAL-Spec-Schedule`: products, basis of design, warranties; the spec-vs-drawing findings.
- Open `INTERNAL-Addenda-Log`: what changed between issues; every addendum gets acknowledged on the bid.
- Open the AI Justification: pick any number on the bid and trace it to the sheet together.

## 11:00 - What you may and may not do (2 min)
- May: answer RFIs, fill `bid_facts.json` with sourced facts, correct the map, log disagreements.
- May not: type numbers, edit PDFs, send INTERNAL files, remove `[TBD]`s without written Company confirmation.
- Show the Exit Codes card.

## 13:00 - Feedback loop (2 min)
- Log one remark together: `pilot.py log ... --kind quantity --note "..."`.
- Explain: remarks go to the chief estimator; a rate change only happens through `company_data.py` with a source document,
  and every test job is re-priced before it is saved.

## 15:00 - Done
Trainee runs a second job alone; you review only the map and the final package.
