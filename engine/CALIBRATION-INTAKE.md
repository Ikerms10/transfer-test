# Company CALIBRATION INTAKE — fill the 'Company value' column

Paste this back filled in (or send the spreadsheet/job-cost report it comes from). Claude updates RATES in
`roofing_estimator.py`, bumps the version, logs every change in CALIBRATION-LOG.md, and back-tests against the

## 1 · Labor, markup, general conditions
| Key | What it means | Seed (current) | Company value | Source |
|---|---|---:|---|---|
| crew_size | Typical commercial crew (men) | 5 | | |
| hours_per_day | Productive hours per crew-day | 8 | | |
| overhead_pct | Overhead = indirect cost / revenue (%) | 0.12 | | |
| profit_pct | Target profit (%) | 0.1 | | |
| super_per_day | Superintendent / foreman premium ($/day) | 420 | | |
| safety_per_day | Fall protection / safety consumables ($/day) | 85 | | |
| mobilization | Mobilization + demob ($/job) | 1500 | | |
| crane_day | Crane day rate incl. operator ($/day) | 1950 | | |
| dumpster_haul | 30-yd roll-off haul incl. tipping ($/haul) | 685 | | |
| hvhz_engineering | HVHZ wind design + NOA package ($/job) | 1800 | | |
| noa_premium_pct | HVHZ assembly material premium (%) | 0.06 | | |
| wind_mult.mat_perim | Fastener/adhesive multiplier, perimeter (Zone 2) vs field | 2.0 | | |
| wind_mult.mat_corner | Fastener/adhesive multiplier, corner (Zone 3) vs field | 3.0 | | |
| wind_mult.labor_perim | Install labor multiplier, perimeter | 1.15 | | |
| wind_mult.labor_corner | Install labor multiplier, corner | 1.3 | | |

## 2 · Production — squares per crew-day (crew = crew_size)
| Key | Seed | Company value | Source |
|---|---:|---|---|
| prod.tearoff_singleply | 30 | | |
| prod.tearoff_bur_gravel | 14 | | |
| prod.tearoff_modbit | 20 | | |
| prod.tpo_mf | 22 | | |
| prod.tpo_adhered | 15 | | |
| prod.pvc_mf | 20 | | |
| prod.pvc_adhered | 14 | | |
| prod.epdm_adhered | 15 | | |
| prod.bur_4ply | 9 | | |
| prod.coating_silicone | 45 | | |
| prod.tearoff_shingle | 30 | | |
| prod.tearoff_tile | 12 | | |
| prod.shingle_install | 20 | | |
| prod.tile_install | 6 | | |
| prod.coating_acrylic | 50 | | |
| prod.underlayment_sa | 40 | | SEED v1.10 - NO public source, placeholder (SA underlayment install, sq/crew-day) |

## 3 · Detail labor — man-hours per unit
| Key | Seed | Company value | Source |
|---|---:|---|---|
| detail_mh.scupper | 4.0 | | |
| detail_mh.vent | 0.75 | | |
| detail_mh.ridge_lf | 0.05 | | |
| detail_mh.drip_lf | 0.03 | | |
| detail_mh.valley_lf | 0.1 | | |

## 4 · Materials — $ per SF of field area (distributor pricing, before waste)
| Key | Seed | Company value | Distributor / date |
|---|---:|---|---|
| mat_sf.tpo_60 | 1.25 | | |
| mat_sf.tpo_80 | 1.65 | | |
| mat_sf.pvc_60 | 1.8 | | |
| mat_sf.epdm_60 | 1.15 | | |
| mat_sf.bur_4ply | 2.4 | | |
| mat_sf.silicone_coating | 0.95 | | |
| mat_sf.tapered_premium | 0.35 | | |
| mat_sf.fasteners_plates | 0.3 | | |
| mat_sf.adhesive | 0.55 | | |
| mat_sf.shingle_arch | 1.3 | | |
| mat_sf.tile_concrete | 2.25 | | |
| mat_sf.underlayment_sa | 0.55 | | |
| mat_sf.underlayment_tile | 0.85 | | |
| mat_sf.acrylic_coating | 0.55 | | |
| mat_sf.underlayment_sa_ht | 0.77 | | SEED v1.10 - Polyglass MTS Plus HT $154 / 2-sq roll |

## 5 · Sheet metal & accessories — $ per unit (material)
| Key | Seed | Company value | Source |
|---|---:|---|---|
| mat_unit.curb | 180 | | |
| mat_unit.scupper | 220 | | |
| mat_unit.vent | 35 | | |
| mat_unit.ridge_lf | 2.5 | | |
| mat_unit.drip_lf | 1.2 | | |
| mat_unit.valley_lf | 3.0 | | |

## 5b · Subcontract scopes — $ per SF of roof area, installed (v1.10)
| Key | Seed | Company value | Source |
|---|---:|---|---|

## 6 · Waste, debris, warranty fees
| Key | Seed | Company value | Source |
|---|---:|---|---|
| waste.steep | 0.12 | | |
| debris_sq_per_haul.singleply | 28 | | |
| debris_sq_per_haul.bur_gravel | 12 | | |
| debris_sq_per_haul.modbit | 18 | | |
| debris_sq_per_haul.shingle | 25 | | |
| debris_sq_per_haul.tile | 8 | | |
| mfr_warranty_per_sq.10yr | 0 | | |
| mfr_warranty_per_sq.15yr | 8 | | |
| mfr_warranty_per_sq.20yr | 12 | | |
| mfr_warranty_per_sq.25yr | 18 | | |
| mfr_warranty_per_sq.30yr | 25 | | |

## 7 · Also send (for back-testing and the PM sheet)
- The won proposal (PDF) **and** its internal estimate / job-cost sheet if available (actual cost vs. bid).
- Sales tax by county they work in · permit fee schedule for their main AHJs.
- Standard workmanship warranty term(s) · payment terms · retainage norms · bond capacity.
- Which license number belongs to which qualifier · COI limits (GL / umbrella / WC / auto).
- Manufacturer certifications (exact program & tier) they're allowed to print.

| Item | Engine pack | Company / supplier actual |
|---|---|---|
| TPO / PVC / EPDM membrane | 10'x100' roll = 1,000 SF | |
| Polyiso / HD cover board | 4'x8' board = 32 SF | |
| Mod-bit / BUR / tile / underlayments | per square (100 SF) | |
| Architectural shingles | 3 bundles per square | |
| Fasteners/plates, adhesive, coatings | coverage-based — supplier converts | |
| SA high-temp underlayment (v1.10) | 2-square roll = 200 SF | |
| Gutter / downspout (v1.10) | 10' stick (or roll-formed) | |
| Walkway pads (v1.10) | 30" x 50' roll = 125 SF | |

Filled from the company's own the calibration job estimate. Seed column = '—' (no seed existed). Confirm or correct.
| Key | Seed | Company value | Source |
|---|---:|---|---|
| markup_model | seed (OH on cost, profit on cost+OH) | ohp_on_cost | Switch: use the company's markup chain (OH&P on cost, permit on contract) - matches both the calibration job Edge recaps |
| scope_cost_scaling.band | — | 0.65-1.50 x | Part of `scope_cost_scaling` above (judgment) |
| scope_cost_scaling.floor | — | 0.25 | Part of `scope_cost_scaling` above (judgment) |
| scope_cost_scaling.ceiling | — | 3.0 | Part of `scope_cost_scaling` above (judgment) |
| scope_cost_scaling.fixed_items | — | setup labor, engineering, shop drawings, seamer rental | Part of `scope_cost_scaling` above (judgment) |

## Kit · starter rows (no company value yet)
| Key | What it means | Seed (current) | Company value | Source |
|---|---|---:|---|---|
| labor_rate_mh | SEED v1.10 starter value (kit) - fill with the company's own figure | 38.0 | | |
| prod.insulation_per_layer | SEED v1.10 starter value (kit) - fill with the company's own figure | 40 | | |
| prod.coverboard | SEED v1.10 starter value (kit) - fill with the company's own figure | 45 | | |
| prod.modbit_2ply | SEED v1.10 starter value (kit) - fill with the company's own figure | 11 | | |
| prod.metal_standing_seam | SEED v1.10 starter value (kit) - fill with the company's own figure | 6 | | |
| detail_mh.pipe | SEED v1.10 starter value (kit) - fill with the company's own figure | 1.0 | | |
| detail_mh.drain | SEED v1.10 starter value (kit) - fill with the company's own figure | 3.0 | | |
| detail_mh.edge_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.08 | | |
| detail_mh.coping_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.15 | | |
| detail_mh.wall_flash_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.2 | | |
| detail_mh.gutter_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.25 | | |
| detail_mh.downspout_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.12 | | |
| detail_mh.walkway_sf | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.02 | | |
| mat_sf.modbit_2ply | SEED v1.10 starter value (kit) - fill with the company's own figure | 2.1 | | |
| mat_sf.metal_standing_seam_24ga | SEED v1.10 starter value (kit) - fill with the company's own figure | 6.5 | | |
| mat_sf.polyiso_per_inch | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.62 | | |
| mat_sf.coverboard_half_hd | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.8 | | |
| mat_sf.base_sheet | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.45 | | |
| waste.insulation | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.05 | | |
| mat_unit.pipe | SEED v1.10 starter value (kit) - fill with the company's own figure | 45 | | |
| mat_unit.drain | SEED v1.10 starter value (kit) - fill with the company's own figure | 325 | | |
| mat_unit.edge_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 6.5 | | |
| mat_unit.coping_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 14.0 | | |
| mat_unit.wall_flash_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 4.5 | | |
| mat_unit.gutter_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 9.0 | | |
| mat_unit.downspout_lf | SEED v1.10 starter value (kit) - fill with the company's own figure | 5.0 | | |
| mat_unit.walkway_sf | SEED v1.10 starter value (kit) - fill with the company's own figure | 7.54 | | |
| sub_sf.lwic | SEED v1.10 starter value (kit) - fill with the company's own figure | 3.0 | | |
| permit_pct | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.012 | | |
| contingency_pct | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.03 | | |
| bond_pct | SEED v1.10 starter value (kit) - fill with the company's own figure | 0.015 | | |
