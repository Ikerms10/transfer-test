Read this first on every job. It indexes everything the engine knows. **Merge, never overwrite:** new sources are added to the
modules below; existing rules, RATES, templates and reference data stay unless the owner/Company corrects them (log in CALIBRATION-LOG.md).

## Order of authority
1. the owner's message in the conversation · 2. Project instructions · 3. Estimating-Engine-MASTER-PROMPT.md · 4. WORKFLOW-ADDENDUM.md
· 5. knowledge/ modules · 6. lessons_learned.md. Where they conflict, the higher one wins; note the conflict.

## Knowledge modules (knowledge/)
| # | File | Use it for |
|---|---|---|
| 01 | 01_csi_div07_specs.md | Reading Div 07 + Div 00/01 specs; what each section changes in scope/price; UFGS 07 54 23 institutional QA; CRCA/IIBEC/NRCA submittal checklist |
| 02 | 02_manufacturer_systems.md | Carlisle/Elevate system facts, adhesive coverages, fastener patterns, warranty cost drivers; PIMA TB108 tapered/cricket audit; Sarnafil AT (TPO) seams + corner/perimeter 2–3× |
| 03 | 03_florida_code_and_wind.md | FBC Ch.15, FL#/NOA checks, HVHZ, ASCE 7 zones, how wind escalates cost; §8 ES-1/GT-1 edge metal + blocking (FM 1-28/1-29: not yet ingested) |
| 04 | 04_blueprint_reading_protocol.md | Cross-sheet takeoff: A (roof/slopes/drains/parapets/details), S (deck → attachment), M/P (curbs/vents/drains missed) |
| 05 | 05_bid_strategy_and_qa.md | Waste, productivity adjustments, benchmark rule (>10%), RFI rules, scope protection, QA checklist; §7 GC bid leveling + addendum log |
| 06 | 06_commercial_sales_and_lcca.md | Discovery questions, LCCA/NPV method (lcca.py), Part 5 one-pager, scheduled maintenance plan upsell |
| — | ../lessons_learned.md | Every past mistake and the rule it created. Read before estimating; add a row after every job |

## Engine files
roofing_estimator.py (RATES, estimate, report_md, to_sov, by_section, benchmark) · lcca.py (NPV / compare / sensitivity) · material_list.py (Material List PDF + XLSX, Master Prompt 1) · rfq.py (Supplier RFQ + quote intake/comparison, Master Prompt 2) · takeoff_run.py (fixed, sourced takeoff run, Master Prompt 3) · auto_measure.py (legend symbol counts, edge/gutter/coping/wall-flash lengths, OCR — Master Prompt 4) · make_test_sheets.py (test plans with known answers) · verify_bid.py (reverse-check QA + Mismatch Report, Master Prompt 6) · references.py (Company reference jobs — empty until supplied)
· proposal_template.py (client bid; never restyle) · pm_summary_template.py (internal PM summary)
· build_project.py (one command, QA) · qa_suite.py (independent verification suite, 668+ checks)
· new_job.py (FRONT DOOR for any new job) · edge_report.py · trace_list.py · actual_compare.py · justification.py · package.py · roof_key.py · kb.py (knowledge library) · checklist.py · dashboard.py · autofix.py · autobid.py · map_assist.py · plan_intake.py (plan PDF intake + geometry check) · CALIBRATION-INTAKE.md / CALIBRATION-LOG.md.

## Pipeline (blueprints → bid)
1. `python3 plan_intake.py <out> <plan PDFs> --slug X` → intake.md, pages/*.png, draft_project.py
1b. `python3 takeoff_run.py ...` (v1.8) → sourced takeoff.json + project.py (see "Takeoff run")
2. Claude reads pages + specs using modules 01–04 → writes the takeoff map / projects/X/project.py (every section has `ref`, and `wind_zones` if the wind plan gives them)
3. `python3 build_project.py projects/X/project.py <out> ../brand/logo.png` → must print **QA: PASS**
   Outputs: Bid PDF · PM Summary PDF · **Material List PDF + XLSX (internal)** · **Supplier RFQ PDF (to suppliers)**
   · Quote Comparison PDF (internal, when quotes exist) · Internal-Estimate .md
   (math reconciliation + footer clearance + content QA: acceptance section, 30-day validity, licenses, no internal words,
   no unverified claims, no seed rates on a real client bid).
3b. `python3 qa_suite.py --build` after ANY change to RATES, templates, rules or knowledge → must print **QA SUITE: PASS**.
3c. (v2.2) Overnight / before any release of the engine: `OMP_THREAD_LIMIT=1 python3 nightly_audit.py --loops 2 --full` → one report `nightly/<date>/NIGHTLY-AUDIT-<date>.md`, must be ALL PASS. Architecture and gates: ARCHITECTURE.md.
4. Review benchmark flags + RFIs, then deliver.

## The 5-part bid output → where each part lives (Phase 2, the owner 2026-12-09)
| # | Part | Output | Mandatory audits |
|---|---|---|---|
| 1 | Master Takeoff & Assembly Breakdown | PM Summary "Takeoff by roof section" (Sheet ref.) + Internal-Estimate .md line items | Tapered/crickets/saddles (02), ES-1 edge + blocking (03 §8), PMMA/complex flashing (02 — spec or quote only), wind zones/multipliers (03 §5–6) |
| 2 | Cost Estimate & Margin Check | PM Summary budget + Benchmark note; Internal-Estimate .md "Benchmark & margin check" | Variance > 10% vs band/references flagged; seed-rate warning |
| 3 | Strategic RFI & Addendum Risk Log | PM Summary "Risks, RFIs & open items" (incl. addendum log + open placeholders) + intake.md RFIs | Every addendum acknowledged by number (05 §7) |
| 4 | Commercial Proposal & Submittal-Ready Scope | Client bid PDF: scope, clarifications, exclusions, unit prices, How to Accept; submittal checklist on PM Summary "Submittals" | CRCA contractor checklist (01) mapped to spec SD items |
| 5 | Value-Based Sales & LCCA Executive Summary | OPTIONAL client-facing one-pager + maintenance plan option (06 §3–4) | Only with sourced inputs (estimator, Company/mfr, client); else omitted |

## Bid = send-ready template (the owner 2026-12-09)
- Company facts not yet confirmed by Company are SHOWN as bracketed tokens, never removed and never invented:
  `STANDARD_CREDENTIALS` in proposal_template.py → [WORKMANSHIP WARRANTY TERM TBD], [INSURANCE CARRIER & LIMITS TBD],
  [YEARS IN BUSINESS TBD], [REFERENCE PROJECTS TBD], [MANUFACTURER CERTIFICATION TBD]; unit prices without a Company figure → [Company UNIT PRICE TBD].
- Format: `[ITEM TBD]` (brackets + TBD). A bare "TBD" on a bid fails QA. Every open token is listed on the PM summary.
- Template/demo build: QA PASS with "TEMPLATE — N placeholders open, NOT send-ready". Real send: set `SEND_READY = True` in project.py →
  QA FAILS while any token remains. Claim words (Insured, years in Florida, COI) stay blocked until Company confirms in writing.

## One product (v1.6, the owner 2026-12-09 — shown to a possible buyer)
- One design system: client bid = proposal_template (never restyled); every INTERNAL document uses
  `house_css()` / `band()` / `footer()` from pm_summary_template (same colors from BRAND/C, logo tile, INTERNAL chip).
- One data source: every document is generated from project.py + estimate(); nothing is retyped.
- Cross-document check (build_project.cross_doc_check): title, client, proposal no., bid price, material total, roof SF,
  each section's system and plan SF must appear identically in bid / PM summary / material list, or QA fails.
- Material list: extended cost = estimator line, total = Material category to the cent; price source per row
  (SEED avg / Company figure / supplier quote); order packs = standard sizes in material_list.PACKS (confirm with supplier, not priced).

## Supplier quotes (v1.7)
- A supplier quote arrives → Claude turns it into the quote format in rfq.py and calls `rfq.add_quote(project.py, quote, lines)`
  (validates: RFQ line keys only, numeric prices, estimate unit or RFQ pack unit) → saved in projects/<SLUG>/quotes.json.
- Rebuild: chosen prices (default "lowest" = lowest COMPLETE supplier, gaps from next-lowest quote; or CHOSEN_QUOTE per item)
  replace SEED averages in a per-job RATES copy (RATES itself never changes); price source shows "Supplier quote (name, date)".
- RFQ never shows a $ amount, SEED, unit cost or margin (rfq_text_qa). TEST quotes are blocked on real projects.

## Takeoff run (v1.8, Master Prompt 3)
- One command: `python3 takeoff_run.py --name X [--map takeoff_map.json] [--base projects/B/project.py] [--hold "reason"]
  [--compare <existing takeoff>] <plan + spec PDFs>` → projects/X/takeoff.json + project.py + TAKEOFF-REPORT.md. Must print **TAKEOFF: PASS**.
- Fixed read order: 1 roof plan → 2 roof details → 3 structural deck → 4 MEP roof items → 5 Div 07 specs → 6 Div 01 specs.
  Sheet numbers come from the title block; the same sheet in two files → newest file date read, older listed as superseded.
- Every number carries file + sheet + PDF page + bbox + evidence, and is READ or MEASURED by the tool (printed text, table cells,
  tag counts, vector shapes × the printed scale, rise/run from printed elevations). A map (Claude's visual review) only says WHERE
  to look; a locator with a bare number is rejected. Not found → value None + RFI. Never guess.
- Auto mode (no map) handles plans with printed area tags: tag ↔ drawn shape, conflict >2% → drawn geometry + RFI; "TYP. N" tags,
  "RTU-n ON CURB", "ROOF HATCH" counted; coping/wall flashing = outer outline (shared edges deducted from the larger roof).
- Estimator inputs that are not drawing quantities (crews, crane days, undimensioned insulation thickness) come from --base and
  are labelled ESTIMATOR INPUT. `--hold` → build_project validates the JOB and prices/builds nothing (CAL until Company numbers arrive).

## Automatic counts, lengths, OCR (v1.9, Master Prompt 4)
- **Counts** (auto_measure.count_item): the plan legend is read (heading box → rows → symbol or abbreviation). A drawn symbol must
  match the WHOLE legend group (shape types + size + offsets), so an overflow drain's inner ring is never a pipe. Tags = standalone
  abbreviation outside the legend and title strip; a tag inside a sentence/note is listed, not counted. Mechanical curbs/supports =
  unique equipment tags (RTU/EF/AHU… → curb; SS → support) on the MEP roof plan. Map locators: `auto_count {sheet,item,region}`,
  `equip_count {sheet,kind}`; map block `lengths {sheet, scale, sections: {name: [shape ids]}}`.
- **Lengths** (auto_measure.edges): roof outline × printed scale, split into pieces: shared with another roof → wall flashing on
  the smaller roof; covered by a legend line style → that item; ≥2 downspout tags nearest → gutter; 1 tag → RFI (gutter or not?);
  otherwise roof edge (rake / high side).
- **Confidence on every count and length:** high = drawn symbol / standalone legend tag / measured styled line or ≥2 downspouts;
  medium = printed "TYP. N", equipment tag, general note, wall adjacency (counted, FIELD-VERIFY); low = NOT counted → RFI.
  source_check fails a count/length without high/medium confidence.
- **OCR** (scanned pages): Tesseract at 300 dpi, median filter, psm 3, line ids; word conf ≥85 high, ≥60 medium, else low; any value
  read off a raster page is capped at medium and carries ocr_conf + raster:true. A scan gives printed tags only → area RFI.
  Needs `apt-get install tesseract-ocr` + `pip install pytesseract shapely` (qa T24 fails clearly if missing).
- Tests: R-102 symbols fixture vs R-102-known.json (counts equal, lengths ≤1%) · scanned R-101 (sheet, scale, both tags) ·
  Cross-doc QA now also checks every takeoff quantity in the material list and every RFQ quantity (D16). qa_suite T18–T26.

## Missing assemblies (v1.10, Master Prompt 5)
- New estimator assemblies (new RATES keys only; every existing rate and regression price unchanged):
  `SSMR-24GA-SA` standing seam over polyiso on SA high-temp underlayment (no base sheet) · section key `underlayment`
  ("sa_ht" | "sa") = its own material + labor line · section key `lwic: True` = LWIC + EPS base as a Subcontract line
  (roof SF x sub_sf.lwic, SOV "Insulation") with the SBS base sheet · `gutter_lf`, `walkway_sf` per section ·
  job-level `downspout_lf`.
- Every new value is SEED with a source note in roofing_estimator.SEED_SOURCES and a row in CALIBRATION-INTAKE.md.
  prod.underlayment_sa and detail_mh.walkway_sf have NO public source (placeholders); sub_sf.lwic is derived (no
  public installed price) - replace with the LWIC applicator's quote first.
- Metal sanity band: none sourced (public 2026 data found is residential, panel-only) - benchmark says "no band yet".
- takeoff_run.assemblies(): estimator system key, polyiso thickness, LWIC, tapered and cover board come only from the
  printed system / insulation text (cited); downspout LF = count x highest printed eave T.O.S. (medium, RFI);
  tapered without a thickness and equipment supports = RFI, NOT priced.
- `build_project.py <HOLD project.py> <out> <logo> --internal` -> INTERNAL-ESTIMATE-<slug>.md only (no bid/PM/RFQ).

## Reverse check (v1.11, Master Prompt 6)
- `verify_bid.py <bid.pdf> <pm.pdf> --plans <PDFs> [--specs <PDFs>]`; also runs inside build_project whenever the project
  lists its drawings (`PLANS` / `SPECS` in project.py, paths relative to it; takeoff_run writes them).
- Claims come ONLY from the finished Bid + PM PDFs (PM takeoff table read by column position): areas, lengths, counts,
  systems, warranty, wind, R-value, scale, sheet refs, spec sections, exclusions.
- Blind reading never opens takeoff.json / project.py / the estimate (qa V2): outlines re-measured x printed scale,
  legend symbols or "TYP. N" notes re-counted, lengths from legend line styles or the parapet note, system/warranty/wind
  re-read from the notes, spec sections searched in the spec book.
- Result per claim: MATCH / MISMATCH (areas 2%, lengths 3%, counts + systems exact) / NOT FOUND; drawings item with no
  quantity in the bid = MISSING FROM BID; exclusions = NOTED. Any MISMATCH / NOT FOUND / MISSING fails QA like an open
  placeholder. PM "drains" may include overflow drains and "curbs" the roof hatch (estimator flashes them alike).
- Output: EST-Mismatch-Report-<slug>.pdf (house design). Bids without drawings: check not run, QA note printed.
- Known limits: counts/lengths compared as job totals (areas per section); scanned plans give no outline -> area claims
  NOT FOUND. qa_suite V1-V8.

## Finance dashboard + job cost tracker (v1.12, Master Prompt 8) - INTERNAL ONLY
- dashboard.py, run by build_project for every priced job (and by `--internal` on a HOLD job):
  INTERNAL-Finance-Dashboard-<slug>.pdf + .html. One source: the same estimate + material list as the bid.
  Page 1: KPIs (price, cost, OH+profit/price, markup on cost, $/SF, $/sq), cost breakdown chart + table that sums to the
  bid price (incl. "Rounding to bid"), price per roof section, $/SF vs sanity band and Company references (none loaded
  yet - says so), bid status (send-ready, rates, quotes, reverse check, tracker).
- Job handoff: set `WON = True` in project.py (or put tracker.json beside it) -> INTERNAL-Job-Cost-Tracker-<slug>.xlsx
  (budget = estimate COST by cost code: 01-MAT-<group> from the material list, 02-LABOR, 03-EQUIP, 04-GC, 05-SUB,
  06-SOFT, 07-CONT; live formulas for earned, cost variance, projected, variance at completion, retainage, net billed,
  uncommitted; budget-vs-actual chart) + a budget-vs-actual page on the dashboard. OH and profit are not cost codes.
- tracker.json: {"status", "retainage_pct", "lines": {code: {committed, actual, pct, billed}}}. TEST data is allowed
  only on SAMPLE/TEST slugs (projects/SAMPLE/tracker.json = made-up TEST actuals).
- Never attachable to a bid: "INTERNAL - NOT FOR CLIENT" on every page; bid content QA fails on "finance dashboard",
  "cost tracker", "not for client", "budget vs actual". Charts: brand blue/gold stepped to #3A6EA5 / #C08C00
  (validated), thin rounded bars, one axis, hover titles, table under every chart. qa_suite F1-F17 (XLSX recalculated
  in LibreOffice and compared to an independent recompute).

## Blueprints only, end to end (v1.13, Master Prompt 7)
- `python3 takeoff_run.py --auto --name X [--slug S] [--map takeoff_map.json] <PDFs>` - no base project: autobid.py writes
  the bid + PM wording from the takeoff (every number from JOB / takeoff; unknowns = [ITEM TBD]); project.py gets
  TEMPLATE = True, SEND_READY = False. content_qa lets a TEMPLATE with open placeholders carry SEED pricing; SEND_READY
  or a non-template still blocks SEED (D5 unchanged).
  project zip exists) and writes each package + Demo-Readiness-Report.pdf/.md (numbers read from the runs).
- Reverse check on real sets: geometry/symbols only from sheets titled ROOF PLAN / MECHANICAL ROOF (first copy in PLANS
  order = newest first); a section = 1 outline, 2-4 touching panels or identical areas, or a run of printed schedule
  notes; curbs = equipment tags on the mechanical roof plan (+ HATCH tag). Unmatched outlines on a real set = NOTED.
- Crickets required by roof-plan notes -> takeoff RFI "NOT priced" -> named on the bid. PLANS paths are relative when
  inside the engine/project, else absolute; a missing drawing file FAILS QA (re-extract the set).

## Auto-fix loop, PRACTICE runs, brand check (v1.14, audit 2026-12-09)
- Start every new plan set with `python3 autofix.py <pdfs> --name N --out DIR [--slug S] [--map M] [--practice] [--zip SRC]`.
  It runs takeoff_run --auto + build_project in a STAGING folder, reads every QA failure (build_project.LAST), fixes it
  the sourced way, re-runs (max 3 rounds), and copies documents to DIR ONLY when QA prints PASS (+ AUTOFIX-LOG.md).
- Allowed fixes (each cites knowledge/ + lessons lines and adds a lessons_learned row):
  disputed quantity on the Drawing Check -> named "Quantity RFI - <section> <item>" on the bid, RFI row (amber) on the
  Drawing Check with both values; drawing files missing -> re-extract the source zip; bid page overflow -> fewer/shorter
  general RFI lines on the bid (bid_rfi_cap / bid_clar_chars; all stay on the PM). Anything else = engine bug ->
  FAIL, nothing released, reason in the log. Never a typed quantity, rate or code rule.
- `--practice`: proposal no. "PRACTICE-...", title "PRACTICE - ...", a PRACTICE clarification; QA fails if any PDF lacks it.
- brand_check: every page of every EST-* / INTERNAL-* PDF has the Company footer + both licenses; page 1 has the logo.
- The reverse-check PDF is titled "Drawing Check Report" (file name kept: EST-Mismatch-Report-<slug>.pdf).
- qa_suite V1-V6 (unit) + A1-A5 (auto-fix end to end on R-101, incl. a planted 10% area error and a not-released run).

  roofing labor, metal labor, metal/mod-bit/insulation production, sheet metal, LWIC sub, waste, supervision % of
  labor MD, per-scope job costs. Every key + source: `roofing_estimator.CAL_SOURCES`, CALIBRATION-LOG.md, intake form.
  The old seed table is frozen as `SEED_RATES` (regression kept: SAMPLE priced on seed).
- Metal and membrane roofs are separate scopes, each with its own setup + misc labor, equipment, freight, warranty,
  engineering and supervision (as Company runs two Edge files).
- A job is "seed" only if it uses a key Company has not given (`est["seed_keys"]`): TPO/PVC/EPDM/BUR/coatings/shingle/tile,
  tear-off, tapered, crane, dumpster, SA HT underlayment... Those still print the calibration warning (internal only).
  scope. Internal "Calibration & Comparison Report" PDF shows it + our takeoff gaps.
- New: `checklist.py` = the company's Project Check List (intake form) filled from the takeoff, internal PDF.
- Bid: Company standard exclusions merged in (curbs/stands/drain bodies, sheathing/EIFS/non-roof metal, FM Global, Textura,
  bond priced separately), one-mobilization note (extra mobilizations at a unit price), SBS worded "3-ply (base sheet + interply + cap)", 2-year
  Company workmanship warranty (Company proposal). Insurance / years / certifications stay [TBD].
  section, clerestory head wall, Ladder-Up post, blocking).
  Printed pitch (slope_text reads 6"/12") beats T.O.S.-derived; eave trim at every metal gutter

## New invitation to bid - one command (v1.16, 2026-12-09)
- START HERE for every new job: `OMP_THREAD_LIMIT=1 python3 new_job.py <zip|folder|pdfs> --name "Job" [--slug S]`.
  1) unzips into /mnt/project-files/projects/<SLUG>/source/, orders files: current drawings -> OLD/SUPERSEDED folders
     -> spec books (takeoff_run also lets an OLD-folder sheet always lose, then newest file date wins).
  2) No ROOF AREA tags + no map -> exit 2 "MAP NEEDED": `map_assist.py` wrote projects/<SLUG>/map/ (MAP-ASSIST.md,
     sheet pictures with shape ids + SF, takeoff_map.SKELETON.json, printed slope/system/deck/insulation/metal text).
     Claude looks at the pictures, writes projects/<SLUG>/takeoff_map.json (POINTERS only: shape ids, printed text,
     legend counts, equip tags, rfi) using projects/CAL-JOB/takeoff_map.json as the pattern, runs new_job again.
  3) autofix -> 7 PDFs in projects/<SLUG>/BID-<date>/ (Bid, PM, Material List+xlsx, RFQ, Drawing Check, INTERNAL
- Takeoff now fills what Company prices but plans don't draw: Div 07 hatch / ladder post, MEP VTR pipe flashings, walk pad
  allowance (spec_accessories); a drained low-slope roof with no measurable outline gets a parapet ALLOWANCE
  (P = 6*sqrt(SF/2) coping + base flashing, 2P blocking) + RFI (perimeter_allowance). Never $0 for real work.
- Reverse check separates off-plan quantities (allowance / spec / other sheet) and still checks the drawn part.
- Material List and RFQ measure their own page fit (RFQ continues on page 2 when needed).

## Pitch, roof-plane breaks, rakes, downspouts (v1.17, Gaizka 2026-12-09)
- Pitch from SECTION sheets: `auto_measure.section_pitch(page)` measures the drawn roof line nearest each
  "T.O.S./B.O.S. <roof>" label on wall/building sections (accepted only with >= 1,500 pt of line and >= 75% share).
  `takeoff_run.section_pitch_check` matches labels to roofs by name word (ADMIN, STACK, CANOPY...): printed pitch stays
  the priced value; measured pitch is kept as `slope_section` (corroborates) or raises an RFI (disagrees); a roof with
- Roof-plane breaks: on a sloped roof (>= 2/12 or SSMR/shingle/tile) every boundary between two drawn panels of the same
  metal rate; Edge SMR consolidated). The Drawing Check re-measures it blind (`verify_bid._blind_breaks`). PM/bid wording
  "LF head-wall trim" (never "wall flashing").
- Rakes: outline edges within 20 deg of perpendicular to the roof's gutter = `rake_plan_lf`; edge_lf stays plan length
  (reverse check); the estimator adds the sloped excess (x pitch factor - 1) at edge-metal rates.
  (drawings 6/12), canopy pitch (not drawn), admin area. qa_suite G1-G9.

  reads every Edge "Drawing Report" table (Legend | Pitch | Description | SF | LF | EA) from the text layer or, on a
  scan, Tesseract 300 dpi + a 400 dpi pitch-cell crop. Each row keeps page, bbox, OCR confidence.
- Reverse-read inside the same PDF: area rows must sum to the recap "Total SQ"; each LF/EA must be printed again on
  the consolidated pages, else the row is flagged CHECK (still used, shown on the report).
- Mapping (edge_report.MAP, first match wins): standing seam -> metal area (Edge SF is SLOPED); SBS/TPO... ->
  membrane; gable/rake + high eave -> edge_lf; head wall -> head_wall_lf; side/base/high wall -> wall_flash_lf;
  eave -> not added (engine eave trim = gutter LF); 20' downspout EA x 20; overflow drains on the drain line;
  Parapro -> pipe; curb flashing EA/4; walkway LF x 2.5 ft; coping miters/ends listed, NOT priced (no rate yet);
  unknown rows listed "not mapped", never dropped. Blocking / ladder post are not on the Drawing Report: carried from
  our takeoff with a note.
- INTERNAL "Edge vs Drawing Takeoff" PDF: both prices on the same Company rates (difference = quantities only), item table

## Please Trace list (v1.17 upgrade 3, Gaizka 2026-12-09)
- `trace_list.py <project.py> <out>`; built on every released `new_job.py` run (INTERNAL-Please-Trace-<SLUG>.pdf, 1 page).
- Lists every takeoff quantity with conf medium/low (geometry, legend counts, allowances) and every sloped roof whose
  pitch is not printed or conflicts with the sections, with sheet/page and the reason.
- "$ riding" = engine price_raw with vs without that one quantity (same job RATES; overflow comes off the drain line,
  hatch off curb flashing); pitch = $ for +1/12. Ranked high to low. Never typed: qa T1-T5 recompute it independently.
- A traced value goes back as a takeoff-map pointer or an RFI answer, never typed over the engine number.

## Pitch policy + coping accessories (v1.17b, Gaizka; the owner 2026-12-09: "as close as we can justify; missing details
## are assumed professionally and recommended")
- Price only a pitch a document supports. Printed and drawn (sections) agree -> that pitch. They disagree -> the HIGHER
  documented pitch (more panel and trim is the defensible side for a sub) + RFI; the other value is kept on record.
  No pitch anywhere on a sloped-system roof -> ASSUMED = the job's lowest documented pitch for the same system (conf low)
  qa_suite P1, C1-C2, E11.

## Rules that never change
- Seed rates (`RATES.meta.seed=True`) → calibration warning on every internal doc; no Company reference data exists yet — say so.
- Never invent quantities, rates, wind zones, FL#/NOA numbers, credentials or reference projects. Unknown → RFI, allowance or unit price.
- Client documents: simple, professional language; no margin; license line LICENSE-NO-1 · LICENSE-NO-2 on every bid.
- BRAND and RATES change only when the owner says so.
- Sales tax: set `county` on the job (6% + DOR 2026 surtax table) or `tax_exempt: True` for owner direct purchases.
- Alternates/unit prices on a bid come from the estimator or from Company — never typed by hand.
- Every number in a deliverable carries a source: a sheet/spec reference, a Company figure, a sourced table, or "SEED".
- Sources not provided are declared "SOURCE NOT PROVIDED" in the module (Soprema, UFGS 07 52 00, B2B sales guide, FM 1-28/1-29) — never filled from memory.

## Tools
- Cloud: PyMuPDF vector geometry (plan_intake, auto_measure) + shapely + Tesseract OCR (v1.9) + visual page review.
- opentakeoff-mcp: works only with the OpenTakeoff desktop app running on the owner's computer. pdf2takeoff: clone + run on the owner's computer (Remote Control).

## v1.17c — robustness + house design (Gaizka round 2, 2026-12-10)
- new_job: unreadable/password PDFs are skipped and named (status NO PDFS lists why); a set with no drawing-size pages and
  no map stops at once with status NO DRAWINGS (exit 3) instead of OCR-ing a spec book; any crash → status ERROR + ERROR.txt.
- Estimator: `system_key()` accepts exact keys, SYSTEM_ALIASES and "KEY (note)" forms; anything else raises UnknownSystem
  with the list of valid keys (never a silent KeyError). HVHZ is set automatically for Miami-Dade / Broward
  (knowledge/03, FBC 1502 HVHZ definition) unless the job sets `hvhz`. Unknown county → error; no county and not tax_exempt → RFI.
- project.py written by takeoff_run is portable ($EST_ENGINE → writer path → shared engine).
- DESIGN SYSTEM (the owner 2026-12-10 asked for a high-end look; overrides "never restyle" for this pass): Inter / Inter Display,
  tabular numerals, navy band (#12304f) with gold rule, logo blue #1F4E79 + yellow #E0A526 unchanged, hairline tables,
  KPI strips, "proposal no · Page X of N" footers. Client bid + every internal sheet share the same tokens.
- PARSED-TEXT RULE: verify_bid / cross-doc QA read PDF text. Never use CSS text-transform on labels/values and never
  letter-spacing > 0.6px — uppercase changes the words, wide spacing splits letters ("I N V E S T").

## v1.18 — Tuesday readiness (Gaizka round 3, 2026-12-10)
- `new_job.py ... --actual[private benchmark] [--actual-scopes metal=[private benchmark],roofing=[private benchmark]]` → INTERNAL Bid vs Actual (actual_compare.py):
  investigate), gap drivers ranked by $ riding (trace_list.rows), $ on SEED rates listed. Never changes the bid.
- Knowledge library (kb.py): `kb.py ingest <pdf|folder> --kind course|manual|code|spec|plans --source ...`, `kb.py search "..."`.
  Library at /mnt/project-files/est-engine/knowledge-library/ (drop files in INBOX/, then ingest INBOX). Cite "<title>, p.<n>"
  when a decision needs a source; read the page before quoting. A library page alone never changes RATES (CALIBRATION-LOG rule).
- Demo honesty: RATES were calibrated on the calibration job, so a the calibration job rerun shows the automation, not a blind price. Say so.

## v1.19 — AI Justification + unified package (the owner 2026-12-10)
- Every release now also writes INTERNAL-AI-Justification-<slug>.pdf (justification.py): root-cause guide, documents read,
  facts, every quantity (method / sheet / evidence / confidence), decisions with the rule behind each, every priced line
  with its rate source, every rate with status (Company / starter / NO SOURCE), markup chain reconciled to the cent, RFIs,
  checks + audit findings. Chrome paginates it (rows move to the next page with their header).
- Then INTERNAL-Bid-Package-<slug>.pdf (package.py): cover + contents + every released sheet copied page for page,
  bookmarked. The client still gets the Bid PDF alone.
- Open audit findings shown on every justification: mat_sf.fasteners_plates and mat_unit.curb have no recorded source.

## v1.20 — bid page 3 + self-review rule (the owner 2026-12-10)
- Bid page 3 (process_page_break bids): roof plan key (roof_key.py: the roof plan sheet cropped, each priced roof's measured
  vector outline tinted blue = metal / gold = membrane, labeled R1..; roofs without an outline are named in the caption),
  design basis read off the documents (code, wind, product approval, uplift testing - each with its sheet), price by roof
  area (estimator.by_section, sums to the bid exactly) + scope subtotals; process shown as a 4-across strip. Same price
  table on PM page 2. autobid.roof_overview builds the data; build_project wires it.
- GAIZKA SELF-REVIEW RULE: before delivering, render every page of every sheet and ask: is any page under ~60% full, is
  anything generic where job data exists, is anything a client would question? Fix it, then deliver. Don't send idea lists.

## v1.23 — final audit (Gaizka, 2026-12-10)
- One release number: roofing_estimator.ENGINE_VERSION ("1.23"), stamped in takeoff.json, new_job output, AI Justification.
- Zip layout: engine/ + brand/ (logo + fonts) + engine/INSTALL.md, requirements.txt, doctor.py. new_job runs the doctor
  first: a machine missing anything stops in seconds with status SETUP NEEDED (exit 4) and the exact fix.
- Scanned plan sets: verify_bid OCRs raster sheets (sheet number, facts, system, ROOF AREA tags); an area confirmed by a
  printed tag is reported "printed tag read by OCR", never "measured". Before 1.23 every scanned set failed release.
- QA F15 now really checks the tracker TOTAL row (the flag was set but never tested).

## v1.24 — Tuesday polish (Gaizka, 2026-12-10)
- bid_facts.json beside takeoff_map.json: client / site / terms facts (keys: client_name, client_addr, site_address,
  payment_terms, warranty_years, bid_date, estimator, gc_contact), each {"value", "source"}. A fact without a source
  document is refused; anything not given stays [TBD]. Shown in AI Justification section B. The drawing check still
- Estimator audit: on LWIC roofs the SBS base sheet is fastened with the Zonotite fasteners (Company rate); the generic
- The 2 seed rates with no recorded source (mat_sf.fasteners_plates, mat_unit.curb) now carry an honest STARTER
  ALLOWANCE source line; QA V4 fails if any rate an estimate uses has no source.
- Bid vs Actual: --actual-source TEXT and --same-job-rates (says the test compares the takeoff, not the rates, when the
  rate table was calibrated on the same job).
- Owner-grade pass (the owner: "the company's owner will verify every number"): every estimate line amount = printed qty (2 dp) x
  unit cost, and unit costs / rates print in full (fmt_uc: full precision, e.g. $0.123, 0.4567) - any line checks by hand. $/SF labelled
  "on slope" on PM / material list / dashboard (bid page 3 is $/SF of plan). Benchmark lines name the largest costs
  instead of "explain". Internal sheets carry the bid's proposal number and today's date (check list was hard-coded).
  Check list fills GC + city from bid_facts. Drawing Check ignores terms quoted inside RFI / "vs" lines. Material list
  labels repeated edge-metal lines (eave trim, rake on slope). Bid "Not included" dash glyph fixed (CSS escape).

- calibration_map.py: every number the engine prices with is a SLOT (112: 14 roof systems probed at their widest job +
  service, maintenance, accounting). Status Company / STARTER (public) / AWAITING Company DATA + the Company document that fills it.
  `python3 calibration_map.py build` -> CALIBRATION-MAP.md (readiness, what to send per system) + Calibration-Intake.xlsx.
- New Company numbers are NEVER typed into roofing_estimator.py: fill the workbook (value + source document), then
  `python3 calibration_map.py apply <xlsx>` -> calibration/rates_intake.json (loaded on top of RATES at import,
  status Company, source shown on AI Justification) + a CALIBRATION-LOG row each. No source / unknown slot / structured slot /
  negative value -> refused. Then run the QA suite; re-run affected jobs.
- Fail-safe: AWAITING slots price only on TEMPLATE bids (content QA blocks a sendable bid with them) and are listed on
  the PM calibration warning + AI Justification (status AWAITING Company DATA, check I = NOTE). Module slots are blank (None):
  the module returns status AWAITING Company DATA, total None, and names each blocking slot - never a price.
- service_estimator.py: price_service_call (crew-hours, minimum hours, marked-up materials each with its own source,
  trip, after-hours, minimum invoice, round up $100) and price_maintenance (inspection speed, drains, report, included
  repairs, visits/yr, escalation by year). job_accounting.py: WIP cost-to-cost (earned, over/under billing, GP, loss
  flag), schedule totals, pay app G702/G703 math with retainage (contract term slot). Lien waivers: counsel, not drafted.

## 1.26 — audits on every release + rate source audit (Gaizka, 2026-12-10)
- **Penny Audit** (penny_audit.py) runs on every new_job release, before the package: re-adds every line in whole cents,
  re-runs the markup chain, re-reads every PDF + the Material List workbook, checks price / SOV / price-by-roof /
  material total on every sheet, internal words off the client bid, non-Company rates disclosed; after the package: page
  count and zip byte identity. Any FAIL = NOT RELEASED. Sheet INTERNAL-Penny-Audit-<slug>.pdf (+ .json) is in the package.
- **Rate source audit** (source_audit.py): every calibrated rate recomputed from the figures of the company's documents and each
  figure found in the OCR of the company's package (est-engine/calibration-sources/ocr/). QA Y7 requires 0 FAIL. New Company data:
  add its derivation to source_audit.D in the same change.
- **Line keys**: estimate()["line_keys"][i] = every RATES key that priced line i (material + production/detail keys).
  calibration_map.line_status / non_pa / disclosure = the one vocabulary for every sheet: Company · starter (public price)
  · awaiting Company data. Never "SEED (public)" on a Company job.
  re-snapshot + CALIBRATION-LOG row with the reason.
- Rate fixes from the recap (all logged): trim material/labor from all five trim items, zee closure counted once,


## 1.27 — audit pass 2 (Gaizka, 2026-12-10)
- Tapered polyiso with no printed average thickness is priced at the polyiso printed for the largest other roof on the
  same job (assumed, conf low, + RFI) instead of $0 (takeoff_run.assume_tapered_thickness). Nothing printed -> RFI.
  panel production includes the eave/ridge zee closure labor.
- Penny audit sheet paginates; reverse check ignores sheet-like tokens in the project name; the bid scope names the
  tear-off when the SOV bills one; design basis says "sheet" vs "spec" correctly.

## 1.28 — reverse-engineering pass (Gaizka, 2026-12-11)
- **reverse_trace.py <release dir>** walks a released package backwards with no trust in the engine's own reports:
  L1 sheets (cover, SOV, price by roof, scope subtotals = Bid vs Actual, price on every sheet, client words, license),
  L2 arithmetic (lines, roll-up, OH&P, permit, round-up, tax), L3 project.py re-priced line for line + unit cost = RATES +
  labor rate by scope + qty = takeoff x pitch x waste, L4 every rate's source (source audit / written note / disclosed),
  L5 takeoff vs project.py, printed text re-found on the cited page, every roof area re-measured from its PDF vector
- **scope_split(est, job)**: one function gives the scope prices the bid subtotals, price-by-roof and Bid vs Actual all
  use (they disagreed by $2,492 on 1.27).
  bid wording says so per roof - autobid.sys_text); one fastener set on SBS only; sheet metal inside a membrane
  scope at the recap's own rates (coping, wall flashing, gutter, membrane-only downspouts); new field high_wall_flash_lf; hand-written overflow_drain priced with the drains.

## 1.29 — surprise-job drill (Gaizka, 2026-12-11)
- **Reverse trace is a release gate**: new_job runs reverse_trace.build before the penny audit; any FAIL = NOT RELEASED.
  Sheet INTERNAL-Reverse-Trace-<slug>.pdf is in the package (after the Penny Audit); the penny audit checks it prints the
  bid and that the trace record has no fail. Sources are found from new_job's inputs or project.py PLANS/SPECS.
- The trace reads scanned sheets with the same OCR as the takeoff, checks printed ROOF AREA tags when no area was
  measured, compares the words printed on the sheet (not the takeoff's notes: "[medium]", "(printed tag)", "symbol =
  legend 'X'"), and accepts starter / awaiting rates only when they are named on the Justification and the bid is a TEMPLATE.
- Two buildings whose plans both print ROOF AREA A get the sheet number in the roof name ("R-101 Roof A"); validate_job
  refuses two roofs with one name (the Material List had double-counted them).
- Drill: R-101 vector, R-102 legend symbols, R-101 scanned and a two-building job all release with trace + penny audit

## 1.30 — audit pass 3: what each sheet says (Gaizka, 2026-12-11)
- **Material List / RFQ order packs**: polyiso boards = ceil(SF x layers / 32) (6in = 2 x 3in boards; was 1 layer, half
  the boards); tapered polyiso = "per supplier tapered layout"; every priced key has a pack or a coverage note (QA Z19);
  an SBS roof with no base sheet says "torched to cover board, no base sheet"; the rake slope add rides on the edge-metal
  RFQ line. The xlsx waste % is rounded (no 0.05000000000000004).
  "Approx. 76 working days (metal roofing 62 + membrane roofing 14)"; PM shows MD per scope. Schedule only: no price change.
  The 5-man crew_size stays as the prod (SQ per crew-day) conversion constant; it never sets the schedule on Company jobs.
- **AI Justification** names the labor rate key the estimator recorded on each line (4 SBS sheet-metal lines named the
  base rate while priced at the recap rates). Reverse trace L4 now checks every priced line's named key.
- **Bad inputs**: a byte-identical PDF sent twice is read once and named ("duplicate of ...", AUTOFIX-LOG "Input files
  not read"); a roof plan with no printed scale still counts symbols per roof (outline found by relative size), lengths
  are not measured and an RFI asks for the scale; legend symbols outside every outline become an RFI (were dropped);
  drawings with no roof plan stop with status NO ROOF PLAN (exit 3) instead of MAP NEEDED. QA Z15-Z22.

- **Price confidence** (PM Summary, rate-status box): share of the price on printed / high-confidence quantities vs the
  the $ on medium/low-confidence items, biggest item named. Advisory only, never blocks a release. QA Z23.
- **Drawing check without a scale**: verify_bid still counts legend symbols on a roof plan with no printed scale (areas /
  lengths skipped) -> the no-scale drill releases in round 1 with no quantity RFIs. QA Z31.
- **Map draft**: map_assist writes takeoff_map.DRAFT.json (top 16 shapes; system / deck pointer only where the sheet
- **blind_test.py <dir>**: each <JOB>/job.json (template via --template) -> full new_job with --actual; refused without
  the company's price + source document; a job the RATES came from = NOT BLIND, synthetic = TEST, neither scored; report
  BLIND-TEST-REPORT.md (gap re-derived from both prices). Z25, Z26, Z32.
- **Rates from several jobs**: calibration_map apply keeps every (value, source) per slot as an observation; rate =
  median, spread_pct logged; a calibrated Company rate (CAL_SOURCES) is observation #1; same source again = that row
  corrected. Z27.
- **Suppliers**: calibration/suppliers.json (template suppliers.TEMPLATE.json); only named + sourced rows address the
  RFQ, else [SUPPLIER TBD]. Z28.
- **Company facts**: calibration/company_facts.json (template company_facts.TEMPLATE.json) fills the four credential
  [TBD]s on every bid (escaped) and lists each with its source on the AI Justification; no source / TEST source /
  unknown token refused. Z29.
- **Takeoff export**: INTERNAL-Takeoff-Export-<slug>.csv on every release (= takeoff.json value for value, penny-audited,


## 1.31a (2026-12-11) — roof plan picture is a standing rule
- the owner: every client bid shows the marked-up roof plan (roofs outlined, areas, SF) on page 3, beside the design basis.
- PLANS resolve against project.py's folder (build_project.reverse_check_inputs), never the cwd. A roof-key error = QA FAIL
- 1.32: roof_key.make = one panel per roof plan sheet (side by side when wide, max 3); scanned/printed-tag areas →
  _tag_key boxes the tag the price came from (caption says so); labels "Roof A" → A. QA Z34 on scan + two-building drills.

## 2.4 — automatic roof map, spec reader, addenda log, team safety (Gaizka, 2026-12-18)
- map_assist.auto_roofs: metal = seam-hatch field covered by drawn shapes (+ overhang strips >= 60% inside, touching);
  membrane = same-colour fills joined, kept if >= 2,000 SF or touching a roof; small fills inside a membrane outline
  merge into it; hidden strip under a metal roof = extend_under to a grid line that is DRAWN parallel along >= 30% of
  the edge. Writes takeoff_map.AUTO.json + <sheet>-AUTO.png; every roof re-measured from its locator. QA N7b.
- spec_reader.py (run inside takeoff_run): SPEC-SCHEDULE.json + INTERNAL-Spec-Schedule-<slug>.md; checks K1-K5; RFQ
  manufacturers = spec basis of design when Company gave none. Never changes a quantity or the price. QA N9, R4.
- revisions.py (inside takeoff_run): ADDENDA-LOG.json + INTERNAL-Addenda-Log-<slug>.md. QA N10.
- team.py: new_job job-folder lock (BUSY exit 5), company_data lock, runs/RUN-LOG.jsonl, bid desk engine_price. QA R3.


## 2.5 — accuracy checks + office team (Gaizka, 2026-12-19)
- repeat_check (release gate): fresh-process re-run must match to the cent, else NOT REPEATABLE. QA N11, W7.
- detail_reader D1-D4 + RFQ details line (QA N13, W5); spec_pick + K6 (QA W6); wind_zones = CHECK only, the
  engineer's split governs (knowledge/03) (QA N14, W1); price_band min 3 blind jobs (W2).
- team roles chief/estimator/viewer, exit 6 (W3); roof_review typed numbers refused (W4); briefing (W8);
  open_jobs = nightly stage 10; office_feed for the office UI.
