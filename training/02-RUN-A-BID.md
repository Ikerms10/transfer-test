# 02 · Running a bid, step by step (training job)

The sample job `domains/oil_gas/sample_job/` is a made-up well-pad tie-in: three pipe lines (MTO), two shop tanks and
one field-erected tank.

## The inputs
- `job.json` - name, slug, service class, bond, workers on site, mobilizations, permits, regulatory flags.
- `mto.csv` - the material take-off: line, item (pipe / elbow / tee / flange / valve...), NPS, schedule, material,
  qty, unit, service, coat, insulate, **source** (isometric sheet). A row without a source is refused.
- `tanks.json` - tag, type (shop / field), size, source.

## What the estimator does (domains/oil_gas/estimator.py)
1. Reads and validates the take-off (bad units, negative qty, unknown NPS -> refused with the row number).
2. Pipe: material $/LF x material factor x schedule factor; erect MH/LF; field welds = ceil(LF / joint length) - 1
   (JUDGMENT rule, disclosed + RFI to confirm from isometrics); coating area = pi x OD x LF; insulation; hydrotest.
3. Fittings and valves: material $/inch-NPS; butt welds in diameter-inches; bolt-ups with a minimum; gasket sets.
4. NDE: radiography share of welds by service class; one hydrotest package per line.
5. Tanks: shop tanks per bbl + set MH; field tanks steel tons from geometry (shell + bottom + roof).
6. Equipment days from the schedule, HSE, permits, general conditions, consumables.
7. Markup chain: direct -> contingency -> overhead -> profit -> bond -> round UP to the step.
8. Regulatory checklist -> RFIs (PSM, pipeline jurisdiction, confined space, H2S, code editions).

## Read the result like a reviewer
- Pick any line in INTERNAL-ESTIMATE: qty x unit cost must equal the amount (to the cent).
- Find the same line in INTERNAL-JUSTIFICATION: its rate keys, their status (COMPANY / PLACEHOLDER / JUDGMENT),
  and the quantity source.
- Check the chain: the summary table re-adds to the price.

## Training job answers (starter rates)
Direct cost **$528,467.23** · contingency $26,423.36 · overhead $55,489.06 · profit $61,037.97 · bond $0 ·
rounding $82.38 · **price $671,500.00** · 62 placeholder rates · 5 RFIs.
