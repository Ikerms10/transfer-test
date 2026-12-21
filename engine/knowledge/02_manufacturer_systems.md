# 02 · Manufacturer Systems & NDL Warranty Accessories

Sources: Carlisle *Product Reference Guide* and *Spec Supplements (July 2026)* (the owner upload 2026-12-09) · Elevate
(Holcim, formerly Firestone) insulation attachment technical notes · JM RS-9403 · GAF fastening guides (web, 2026-12-09).
**Use the manufacturer's current spec for the specific warranty.** These are estimating defaults, not install instructions.

## Systems the estimator prices (`roofing_estimator.SYSTEMS`)
TPO-60-MF/FA, TPO-80-FA, PVC-60-MF/FA, EPDM-60-FA, SBS-2PLY, BUR-4PLY, SILICONE, ACRYLIC, SSMR-24GA, SHINGLE-ARCH, TILE-CONCRETE.

## Carlisle (SynTec): facts from the uploaded sources
- **Sure-Weld TPO:** 45 / 60 / 80 mil. Widths 4–12 ft and **16 ft** (fewer seams, faster adhered and induction-welded installs). White / gray / tan.
  APEEL protective film option (no final wash). Warranties up to **30 yr**, wind up to **120 mph**, hail up to 3".
- **Adhesive coverage (finished surface):** bonding adhesives such as 90-8-30A EPDM and EPDM X-23 cover **60 SF/gal** (5-gal pail ≈ 300 SF ≈ 3 sq).
  Aqua Base 120 water-based: **120 SF/gal**. CCW-702LV primer (for FAST / 725TR): 300–350 SF/gal. CAV-GRIP aerosol: ~1,320–1,760 SF/cylinder.
  Cut-edge sealant: 225–275 LF per 16-oz bottle (⅛" bead). Lap sealant: 22–25 LF per tube.
- **Flexible FAST low-rise foam (insulation / FleeceBACK attachment):** bead spacing **12" o.c. field, 6" o.c. perimeter, 4" o.c.
  for higher wind-speed warranties**. Full spray ≈ **1 gal per 100 SF**, up to **2 gal/sq over gravel BUR**. 5-gal jug coverage:
  12" o.c. 2,000–2,500 SF · 6" o.c. 1,000–1,250 SF · 4" o.c. 670–900 SF.
  → **Perimeter adhesive ≈ 2× field, high-wind ≈ 3× field.** Use this for wind-zone escalation (module 03).
  No application below 25°F without heated equipment. Un-weathered asphalt residue → prime, full spray, or fasten the first layer.
- **Insulation attachment patterns:** Carlisle U-27A…H = 18/9 … 32/16 fasteners (per 4×8 / 4×4 board) by warranty and wind. Read the
  detail for the warranty being bid.
- **NDL accessories to carry in every single-ply estimate:** pressure-sensitive (PS) T-joint covers (required at T-joints on
  reinforced TPO/PVC and EPDM splices), PS or molded pipe seals (¾"–8"), split pipe seals, molded sealant pockets (pitch pans),
  curb-wrap corners, PS curb flashing, walkway pads/rolls (heat-weldable or PS), termination bar (aluminum) + water block,
  seam plates / Piranha plates + HP-X / HP-XTRA / InsulFast fasteners, cut-edge sealant, cover strip, primer.

## Elevate (Holcim) minimum fasteners per board (4×4 / 4×8)
- Mechanically fastened membrane systems, any approved insulation: **4 / 5**.
- Adhered systems: polyiso 0.5–1.4" **8 / 16** · 1.5–1.9" **6 / 12** · 2–4" **4 / 8**. ISOGARD HD cover board 0.5–1" **6 / 12**.
  DensDeck/Securock single-ply ¼" **8 / 16**, ½" **6 / 12**, ⅝" **4 / 8**. DensDeck Prime ¼" 6 / 12, ½" 5 / 10.
- Perimeter and corner densities are higher per the specific spec. Use the wind-zone multipliers in module 03 until Company confirms.

## JM / GAF
- JM RS-9403 and GAF's polyiso fastening guide publish board patterns by warranty. Pull the one for the bid warranty. The JM table
  text was unreadable in the web copy (verify from the PDF).

## Warranty cost drivers (put them in the estimate, never forget them)
NDL fee $/sq (RATES `mfr_warranty_per_sq`, seed), mfr inspections, wind/hail riders (more fasteners/adhesive, thicker cover board),
certified-installer requirements, warranty-period service visits (Div 07 / 01).

---
## Phase 2 merge (2026-12-09) — tapered insulation, Sika Sarnafil AT
### PIMA Technical Bulletin #108 (2022, upload 030d4976) — tapered polyiso
- Standard tapered slopes: **1/8, 1/4 and 1/2 in/ft**; systems combine tapered panels with flat fill layers.
- **Crickets/saddles** divert water around curbs, between drains and at walls; typically diamond-shaped, built from tapered pieces.
- Assembly must still meet the **energy-code R-value/U-factor** (average thickness, not just minimum at drain) and fire ratings.
- Manufacturers/suppliers provide tapered design services → get the supplier layout (board count, avg thickness) before pricing.
- Ponding shortens membrane life and adds structural load — the reason FBC 1507 requires ¼:12 on new low-slope work (module 03).
**Missing-tapered audit (every low-slope section, Part 1 of the bid output):**
1. New work and structure is flat (or slope < ¼:12 shown) → tapered package required; none drawn → RFI + allowance.
2. Every curb > 24" wide on the upslope side, every wall between drains, every valley between drains → cricket/saddle counted.
3. Drain sumps and tapered edge strips counted. 4. Max thickness at high points vs flashing heights (8" min base flashing,
   coping/counterflashing heights, door thresholds) → conflict = RFI. 5. Average thickness × SF must deliver the specified R/LTTR.
6. Price from the supplier layout's board list, not from flat-SF × thickness (waste already included, module 05 §1).

### Sika Sarnafil AT handbook (2021 global ed., upload 84c7db69)
**Correction to brief:** Sarnafil **AT is a hybrid TPO**, not PVC (handbook labels its assemblies "Sarnafil AT TPO"; "welding works like PVC").
Use these facts for Sarnafil AT; Sarnafil G/S (PVC) data is **not in this source**.
- Seams: homogeneous **hot-air welded**, no open flame. Overlap **80 mm (≈3.1") loose-laid · 120 mm (≈4.7") mechanically fastened**.
- Hand weld in 3 steps: spot-weld; pre-weld rear leaving 35 mm open; final weld and roll the seam. **Test weld before work and when site
  conditions change during the day.** T-joints chamfered; cross joints avoided. All seams checked after cooling.
- Wind: "loads at corners and perimeter can be **two or three times** higher than the field" — consistent with engine `wind_mult`
  perimeter 2.0 / corner 3.0 (module 03 §6, still SEED). Sika RoofCalculator works to EN 1991-1-4 + FM DS 1-28 — **US jobs use ASCE 7 /
  FBC; this handbook is the global (metric) edition, so do not quote its fastener spacings on a Florida bid.**
- Handbook slope note "generally 1.5% required" (≈3/16 in/ft) is **below FBC ¼:12 for new single-ply** → FBC governs in Florida.
- Perimeter securement: Sarnabar bar + welding cord at perimeter/angle changes; prefabricated inside/outside corners.

### Soprema (SBS fastening patterns, PMMA flashing) — **SOURCE NOT PROVIDED.** Do not quote Soprema rules. PMMA/liquid flashing:
price only from the project spec or a supplier quote; flag in Part 1 as "PMMA scope — verify system + manufacturer warranty acceptance".
