---
module: 03 · Florida code & wind
status: FBC facts = sourced. FM DS 1-28 / 1-29 = SOURCE NOT YET INGESTED (verify before quoting).
---
# 03 · Florida Code & Wind — what it means for the bid

Plain rule: **the code sets the minimum, the wind plan sets the attachment, the attachment sets the cost.**
Never assume wind zones or pressures. Read them from the engineer's wind/roof plan or the spec. If missing → RFI.

## 1. Which code governs
- FBC 8th Ed. (2023) is in force until **12/31/2026**. FBC 9th Ed. (2026) applies to permits **applied for** on or after that date.
  The edition in force when the permit application is filed governs (addendum §F). Note it in qualifications.
- 2026 edition adds §1711 corrosion rules within 3,000 ft of saltwater: check fastener/metal coatings on coastal jobs.
- HVHZ = Miami-Dade + Broward. HVHZ uses §1512–1525, RAS/TAS standards, and Miami-Dade NOA instead of FL#.

## 2. FBC Chapter 15 facts that change scope or price
| Section | Rule | Bid impact |
|---|---|---|
| 1503.2 / T1503.2 | Metal flashing min: aluminum 0.024", galvanized 26 ga G90, copper 16 oz | Price at least these gauges; spec may be heavier |
| 1503.3 | Coping noncombustible, at least the parapet width | Coping LF × parapet width sets stock size |
| 1503.4.2.1 | Overflow scuppers 2–4" above finished roof | New insulation height may force scupper rework → line item or RFI |
| 1503.4.3 | Exterior gutters/leaders noncombustible (except R-3, private garages, Type V) | Commercial gutters: metal only |
| 1504.3 / 1504.3.1 | Wind resistance per §1609 C&C pressures; membrane systems tested to FM 4474, UL 580 or UL 1897 | Assembly must have a tested rating ≥ design pressure |
| 1504.3.2 | Metal panel roofs (through-fastened or standing seam) tested to UL 580, ASTM E1592 or TAS 125 | SSMR: confirm panel + clip spacing test covers zone pressures |
| 1504.9 | 2:1 margin of safety on uplift tests | Tested rating ÷ 2 must still meet design pressure |
| 1507.2.2 / 1507.2.7 | Shingles min 2:12; ≥ 4 fasteners per strip (more in high wind per mfr) | Steep-slope labor/material |
| 1507.10.1 / 1507.12.1 | BUR and single-ply min ¼:12 slope | New construction: tapered insulation required |
| 1511.1 exc. | Reroof exempt from ¼:12 if positive drainage exists | Tapered may be optional on reroof — offer as alternate if ponding |
| 1511.1.1 | **Statewide 25% rule:** >25% of a roof or roof section repaired/replaced/recovered in 12 months → whole section to current code (exception: roofs built to 2007 FBC or later) | Flag on every repair/partial job, not only HVHZ |
| 1511.3 | Tear-off required if: water-soaked/deteriorated; wood shake, slate, clay, cement or asbestos-cement tile; **2+ existing layers**; blisters not cut and secured; or existing cover can't meet §1504.1 securement. Exception: separate SSMR retrofit systems carried to structure | Cores decide recover vs tear-off. No cores → RFI + unit price |
| 1511.5 | No reinstalling rusted/damaged vent flashing, edge metal, drain outlets, collars or counterflashing; never reinstall aggregate surfacing | Price new metal/ballast |
| 1511.6 | Flashings replaced per mfr or RAS 111 | Include all flashings in reroof scope |
| HVHZ 1521.2 | Repairs need product approval | Repair bids in HVHZ: approved products only |
| HVHZ 1521.4 | HVHZ version of the 25% rule | Flag on repair/partial jobs |
| HVHZ 1521.5 | Deteriorated sheathing must be replaced | Unit price per sheet/SF of deck |
| HVHZ 1521.7 / 1521.7.1 | TAS 105 fastener pull test on LWIC, gypsum, cementitious wood fiber; < 80% of required → engineer | Allowance for pull tests + engineering |

## 3. Product approval check (every bid)
1. Outside HVHZ: confirm the full assembly has a **Florida Product Approval (FL#)** at floridabuilding.org → Product Approval search.
2. Inside HVHZ: confirm a current **Miami-Dade NOA** for the exact assembly (deck + insulation + membrane + attachment).
3. Record FL#/NOA, design pressure rating, and expiration on the PM summary (Compliance). Missing or expired → RFI. Never print an FL# you did not verify.

## 4. Wind zones (ASCE 7, low-slope roofs)
- Zones: **1′ (interior), 1 (field), 2 (perimeter), 3 (corner)**. Higher number = higher uplift = denser attachment.
- Zone widths depend on building height and the ASCE 7 edition. **Take them from the engineer's wind plan or the roof plan's
  wind table. Do not compute or assume them.** If the plans give pressures but no zone dimensions → RFI.
- FM Global DS 1-28 (wind design) and 1-29 (roof deck securement) apply only if the owner/insurer is FM-insured or the spec says
  "FM approved / FM 1-90" etc. **Status: the FM data sheets are not in the knowledge base yet.** Until ingested, flag FM jobs as
  "FM rating required — verify assembly in RoofNav" and do not quote FM ratios.

## 5. How wind drives cost (sourced ratios)
Adhered systems (Carlisle, module 02):
- Flexible FAST bead spacing (Carlisle Supplement G-02 §C.1): **12" o.c. common in the field · 6" o.c. typical at the
  perimeter · 4" o.c. where higher wind-speed coverage requires**. Coverage per 5-gal jug (G-03 table): 12" = 2,000–2,500 SF,
  6" = 1,000–1,250 SF, 4" = 670–900 SF → perimeter ≈ **2.0×** field adhesive, 4" spacing ≈ **2.8–3.0×** field.
Mechanically fastened insulation/cover board (Elevate minimums, module 02):
- Polyiso 2–4": **4 fasteners/board field → 8 perimeter/corner** (2×). Thin boards and gypsum cover boards start higher (6–8 per board).
- Membrane fastening in perimeter/corner: tighter seam spacing or half-sheets → more fasteners **and** more seams/labor.
Engine rule (seed, see §6): fastener/plate and adhesive material lines are multiplied by zone factors; perimeter labor bumped.

## 6. Engine implementation (roofing_estimator.py)
Optional per section: `"wind_zones": {"perim_pct": 0.20, "corner_pct": 0.05}` = share of section SF in Zone 2 and Zone 3,
**read from the wind plan**. RATES `wind_mult` (SEED, from §5 ratios): perimeter 2.0, corner 3.0 on fasteners/plates and adhesive;
labor_perim 1.15, labor_corner 1.30 on install labor. No `wind_zones` key → no escalation (prices unchanged). Calibrate with the company's history.

## 7. RFIs this module usually triggers
- Design wind speed / exposure / risk category not shown. · Zone dimensions not shown. · Required FL#/NOA or FM rating not stated.
- Spec attachment conflicts with the manufacturer's tested assembly. · Deck type unknown (LWIC/gypsum → TAS 105 in HVHZ).

---
## 8. Perimeter edge metal — ANSI/SPRI/FM 4435 ES-1 & GT-1 (Phase 2, GAF guide Sept 2023, upload e36c1959)
- ES-1 = edge-securement test standard (Texas Tech research 1997 → editions 1998…2022, now ANSI/SPRI/FM 4435 ES-1). GT-1 = external gutters.
- IBC 2021 §1504.6: **all** edge metal (except gutters and counterflashing) on BUR / mod-bit / single-ply < 2:12 must be ES-1 tested —
  including edge metal that does **not** secure the membrane (earlier IBCs exempted that). Not applicable to metal panel or SPF roofs.
  Florida: FBC 1504.5 (above) — ES-1 **or RAS 111**.
- Governing pressures: **fascia/drip edge → wall Zones 4/5; copings and membrane-securing gutters → wall Zones 4/5 and roof Zones 2/3.**
  GAF suggests designing the whole edge to corner values (roof Zone 3 / wall Zone 5).
- Rule: **tested capacity ≥ design load**, where design load = ASD pressure × safety factor (NRCA Roof Wind Designer and SPRI calculator use **2**).
- Tests: RE-1 (membrane pull, seldom used), **RE-2 (fascia/edge ≤ 4" horizontal)**, **RE-3 (coping > 4" horizontal, vertical + horizontal at once)**;
  GT-1 G-1 horizontal, G-2 vertical, G-3 water/ice (G-3 not required by IBC).
- Capacity sources: manufacturer data, UL Product iQ (TGJZ), Miami-Dade NOA, FM RoofNav. **Shop-fabricated** metal: only NRCA-tested
  profiles fabricated by an NRCA-authorized fabricator (UL or Intertek program) are certified — otherwise price a pre-manufactured tested system.
- Example capacities (GAF Appendix C, for scale only — never substitute for the specified product): EverGuard coping 24 ga, 12" wall,
  clips 4' o.c. = 97 psf horizontal / 167 vertical; same at 3' o.c. = 123 / 213. Narrower walls and tighter clip spacing raise capacity.
- **Wood blocking** must resist the same loads as the metal: fastening schedule with corner densification, anchors per ACI 318 (concrete),
  TMS 402/602 (masonry), AISI S100 (steel), NDS (wood); FM DS 1-49 = minimums. Stacked blocking fastened through.
**ES-1 audit (Part 1 of bid output):** for each edge type list LF, product, tested capacity source, zone pressure used, clip spacing at corners,
blocking attachment. Missing pressure or product → RFI; shop-bent generic without NRCA certification → do not price as compliant.
