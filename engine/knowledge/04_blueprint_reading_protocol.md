---
module: 04 · Blueprint reading protocol
ties to: plan_intake.py (sheet index, cited facts, vector geometry check) + visual takeoff + addendum §K runbook
---
# 04 · Blueprint Reading Protocol — cross-sheet, every job

Plain rule: **every quantity carries a sheet/detail reference, and every roof item is confirmed on two sheets.**
If two sheets disagree, price the larger/safer reading, state it, and raise an RFI.

## Step 0 · Intake (automatic)
`python3 plan_intake.py <out> <pdfs> --slug X` → sheet index, key-fact table (with page cites), pages/*.png, geometry check, RFI starter list.
Keyword hits are leads, not facts: open the cited page and confirm (lesson: Davis-Bacon flagged on 4826 but grant page said it did not apply).

## Step 1 · A sheets (architectural) — the roof itself
| Look at | Capture | Ref format |
|---|---|---|
| Roof plan | Each roof area/section, SF (plan), slope arrows, crickets/saddles, high/low points | A-xxx |
| Slopes | Pitch per area → pitch factor; < ¼:12 on new work → tapered required (FBC 1507) | A-xxx |
| Drains/scuppers | Count primary + overflow drains, scuppers, conductor heads, gutters/downspouts | A-xxx |
| Edges | Edge metal LF, coping LF, wall flashing LF (parapet perimeter), expansion joints | A-xxx |
| Building sections / wall sections | **Parapet heights** (sets base-flash height, coping width, wall-flash material) | A-3xx |
| Wall/roof wind plan (or S/G sheet) | Wind speed, exposure, zone dims (module 03) | sheet # |
Geometry check: intake measures drawn vector areas × scale and compares to stated SF. Conflict > 5% → price measured, RFI the difference
(lesson: TEST-SYNTH drawn 58,817 SF vs tagged 36,480 SF).

## Step 2 · S sheets (structural) — the deck sets the attachment
| Deck | Attachment consequence |
|---|---|
| Steel (22/20/18 ga) | Mechanically fastened or adhered over MF insulation; check gauge for fastener pull-out |
| Concrete (structural) | Adhered systems; fasteners need pre-drilling — labor up |
| LWIC / gypsum / cementitious wood fiber | Special fasteners or base sheet; **TAS 105 pull test (HVHZ)**; wet LWIC = drying/replacement allowance |
| Wood plank / plywood / OSB | Fastened; check thickness and deterioration → sheathing unit price (HVHZ 1521.5) |
Also capture: new framing for curbs, openings, deck replacement notes, roof-top unit dunnage. Deck not shown → RFI before final attachment.

## Step 3 · M / P / E sheets — find what the roof plan missed
Cross-check counts against the roof plan. Anything on MEP but not on A → add to takeoff and RFI who owns the flashing.
| Item | Sheet | Roof scope |
|---|---|---|
| RTUs / AHUs (new, relocated, removed) | M | Curbs (new/raise/infill), crane picks, curb height vs new insulation |
| Exhaust fans, relief hoods, intake | M | Curbs or pitch pockets |
| Plumbing vents, stacks | P | Pipe boots/flashings |
| Roof drains, overflow drains, leaders | P | Drain count, sumps, drain inserts/clamping rings |
| Gas lines, conduit, pipe supports | M/P/E | Pipe supports, pitch pockets (sealant pockets), walkway pads |
| Lightning protection, solar | E | Coordination; attachment pads; exclude unless specified |
Rule: count = max(A count, MEP count). Note both counts in the takeoff when they differ.

## Step 4 · Specs (Div 07 + Div 00/01) — module 01
Spec wins over a plan note only if the contract says so (check Div 00 order of precedence). Otherwise RFI and price the costlier.

## Step 5 · Write the takeoff (project.py)
Each section: `name`, `sf`, `pitch`, `system`, `tearoff`, `layers`, `insul_in`, counts, LF, `wind_zones` (if wind plan gives them),
and `ref` = sheet/detail list (e.g. `"A-201; det 5/A-501; S-101"`). The PM summary prints `ref` in the takeoff table.
All quantities: "estimated — field-verify."

## Step 6 · Visual QA before pricing
Open pages/*.png for the roof plan and details. Confirm: every section accounted for, no double count where areas overlap,
penetrations counted once, scale bar matches stated scale.
