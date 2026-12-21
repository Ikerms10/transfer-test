# Calibration map - engine 2.5-kit (2026-12-21)

Every number the engine prices with, per roof system and module. **Company** = from a Company document on record. **STARTER (public)** = a recorded public price, allowed only on TEMPLATE bids. **AWAITING Company DATA** = placeholder or blank: any job that uses it is flagged on every sheet and can only be released as a TEMPLATE. Fill a slot by writing the Company number and its source document in Calibration-Intake.xlsx, then `python3 calibration_map.py apply <file>` (refused without a source; logged in CALIBRATION-LOG.md).

## Readiness

System-specific = the slots that make the system itself (membrane, install production, tear-off, its accessories). Shared = labor rates, markup, details and job costs every system uses.

| System / module | Slots | Company | Starter (public) | Awaiting Company | System-specific on Company |
|---|---:|---:|---:|---:|---:|
| TPO 60-mil, mech. fastened | 53 | 0 | 5 | 48 | 0 of 12 |
| TPO 60-mil, fully adhered | 54 | 0 | 5 | 49 | 0 of 13 |
| TPO 80-mil, fully adhered | 54 | 0 | 5 | 49 | 0 of 13 |
| PVC 60-mil, mech. fastened | 53 | 0 | 5 | 48 | 0 of 12 |
| PVC 60-mil, fully adhered | 54 | 0 | 5 | 49 | 0 of 13 |
| EPDM 60-mil, fully adhered | 54 | 0 | 5 | 49 | 0 of 13 |
| SBS modified bitumen (3-ply) | 54 | 0 | 5 | 49 | 0 of 13 |
| Built-up roof, 4-ply | 53 | 0 | 5 | 48 | 0 of 12 |
| Silicone coating | 50 | 0 | 5 | 45 | 0 of 9 |
| Standing seam metal 24 ga | 51 | 0 | 6 | 45 | 0 of 10 |
| Architectural shingles | 55 | 0 | 5 | 50 | 0 of 14 |
| Concrete tile | 55 | 0 | 5 | 50 | 0 of 14 |
| Acrylic coating | 50 | 0 | 5 | 45 | 0 of 9 |
| Standing seam metal 24 ga over SA HT underlayment | 51 | 0 | 6 | 45 | 0 of 10 |
| Repair / service calls | 6 | 0 | 0 | 6 | 0 of 6 |
| Maintenance programs | 8 | 0 | 0 | 8 | 0 of 8 |
| Project accounting (pay apps, retainage) | 2 | 0 | 0 | 2 | 0 of 2 |

## What to send

### Shared by every roof system (one document fills it for all)
- **Company bonding rate (surety):** Bond (fraction) `bond_pct`
- **Company markup policy:** Contingency (fraction) `contingency_pct`; Overhead (seed model) (fraction) `overhead_pct`; Permit (fraction of contract) `permit_pct`; Profit (seed model) (fraction) `profit_pct`
- **Crane rental invoice or quote to Company:** Crane / hoist day ($/day) `crane_day`
- **Company Edge recap: man-days for the detail / count or LF:** Labor per detail: coping lf (man-hours per unit) `detail_mh.coping_lf`; Labor per detail: curb (man-hours per unit) `detail_mh.curb`; Labor per detail: downspout lf (man-hours per unit) `detail_mh.downspout_lf`; Labor per detail: drain (man-hours per unit) `detail_mh.drain`; Labor per detail: edge lf (man-hours per unit) `detail_mh.edge_lf`; Labor per detail: gutter lf (man-hours per unit) `detail_mh.gutter_lf`; Labor per detail: pipe (man-hours per unit) `detail_mh.pipe`; Labor per detail: scupper (man-hours per unit) `detail_mh.scupper`; Labor per detail: walkway sf (man-hours per unit) `detail_mh.walkway_sf`; Labor per detail: wall flash lf (man-hours per unit) `detail_mh.wall_flash_lf`
- **Engineer invoice on a Company HVHZ job:** HVHZ engineering ($/job) `hvhz_engineering`
- **Company Edge recap: labor $ per man-day / 8:** Roofing labor rate ($/man-hour) `labor_rate_mh`
- **Company Edge material line or supplier quote:** Material per unit: coping lf ($/LF, $/EA or $/SF) `mat_unit.coping_lf`; Material per unit: curb ($/LF, $/EA or $/SF) `mat_unit.curb`; Material per unit: downspout lf ($/LF, $/EA or $/SF) `mat_unit.downspout_lf`; Material per unit: drain ($/LF, $/EA or $/SF) `mat_unit.drain`; Material per unit: edge lf ($/LF, $/EA or $/SF) `mat_unit.edge_lf`; Material per unit: gutter lf ($/LF, $/EA or $/SF) `mat_unit.gutter_lf`; Material per unit: pipe ($/LF, $/EA or $/SF) `mat_unit.pipe`; Material per unit: scupper ($/LF, $/EA or $/SF) `mat_unit.scupper`; Material per unit: walkway sf ($/LF, $/EA or $/SF) `mat_unit.walkway_sf`; Material per unit: wall flash lf ($/LF, $/EA or $/SF) `mat_unit.wall_flash_lf`
- **Manufacturer warranty fee schedule:** Manufacturer NDL fee: 10 ($/SQ) `mfr_warranty_per_sq.10`; Manufacturer NDL fee: 15 ($/SQ) `mfr_warranty_per_sq.15`; Manufacturer NDL fee: 20 ($/SQ) `mfr_warranty_per_sq.20`; Manufacturer NDL fee: 25 ($/SQ) `mfr_warranty_per_sq.25`; Manufacturer NDL fee: 30 ($/SQ) `mfr_warranty_per_sq.30`
- **Company Edge recap:** Mobilization ($/job) `mobilization`
- **Supplier quote HVHZ vs non-HVHZ:** HVHZ NOA product premium (fraction) `noa_premium_pct`
- **Company job-cost history:** Safety (seed model) ($/day) `safety_per_day`; Superintendent (seed model) ($/day) `super_per_day`
- **Company high-wind / HVHZ job recap (fastening + labor increase):** High-wind perimeter / corner factor: labor corner (x) `wind_mult.labor_corner`; High-wind perimeter / corner factor: labor perim (x) `wind_mult.labor_perim`; High-wind perimeter / corner factor: mat corner (x) `wind_mult.mat_corner`; High-wind perimeter / corner factor: mat perim (x) `wind_mult.mat_perim`

### TPO 60-mil, mech. fastened - 12 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`; Material: tpo 60 ($/SF) `mat_sf.tpo_60`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: tearoff singleply (SQ per crew-day) `prod.tearoff_singleply`; Install production: tpo mf (SQ per crew-day) `prod.tpo_mf`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### TPO 60-mil, fully adhered - 13 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: adhesive ($/SF) `mat_sf.adhesive`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`; Material: tpo 60 ($/SF) `mat_sf.tpo_60`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: tearoff singleply (SQ per crew-day) `prod.tearoff_singleply`; Install production: tpo adhered (SQ per crew-day) `prod.tpo_adhered`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### TPO 80-mil, fully adhered - 13 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: adhesive ($/SF) `mat_sf.adhesive`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`; Material: tpo 80 ($/SF) `mat_sf.tpo_80`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: tearoff singleply (SQ per crew-day) `prod.tearoff_singleply`; Install production: tpo adhered (SQ per crew-day) `prod.tpo_adhered`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### PVC 60-mil, mech. fastened - 12 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: pvc 60 ($/SF) `mat_sf.pvc_60`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: pvc mf (SQ per crew-day) `prod.pvc_mf`; Install production: tearoff singleply (SQ per crew-day) `prod.tearoff_singleply`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### PVC 60-mil, fully adhered - 13 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: adhesive ($/SF) `mat_sf.adhesive`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: pvc 60 ($/SF) `mat_sf.pvc_60`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: pvc adhered (SQ per crew-day) `prod.pvc_adhered`; Install production: tearoff singleply (SQ per crew-day) `prod.tearoff_singleply`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### EPDM 60-mil, fully adhered - 13 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: adhesive ($/SF) `mat_sf.adhesive`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: epdm 60 ($/SF) `mat_sf.epdm_60`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: epdm adhered (SQ per crew-day) `prod.epdm_adhered`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: tearoff singleply (SQ per crew-day) `prod.tearoff_singleply`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### SBS modified bitumen (3-ply) - 13 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: base sheet ($/SF) `mat_sf.base_sheet`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: fasteners plates ($/SF) `mat_sf.fasteners_plates`; Material: modbit 2ply ($/SF) `mat_sf.modbit_2ply`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: modbit 2ply (SQ per crew-day) `prod.modbit_2ply`; Install production: tearoff modbit (SQ per crew-day) `prod.tearoff_modbit`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### Built-up roof, 4-ply - 12 system-specific open
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: base sheet ($/SF) `mat_sf.base_sheet`; Material: bur 4ply ($/SF) `mat_sf.bur_4ply`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: bur 4ply (SQ per crew-day) `prod.bur_4ply`; Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: tearoff bur gravel (SQ per crew-day) `prod.tearoff_bur_gravel`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### Silicone coating - 9 system-specific open
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: silicone coating ($/SF) `mat_sf.silicone_coating`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coating silicone (SQ per crew-day) `prod.coating_silicone`; Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### Standing seam metal 24 ga - 10 system-specific open
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: metal standing seam 24ga ($/SF) `mat_sf.metal_standing_seam_24ga`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: underlayment sa ht ($/SF) `mat_sf.underlayment_sa_ht`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: metal standing seam (SQ per crew-day) `prod.metal_standing_seam`; Install production: underlayment sa (SQ per crew-day) `prod.underlayment_sa`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: metal (fraction) `waste.metal`

### Architectural shingles - 14 system-specific open
- **Company Edge recap: man-days for the detail / count or LF:** Labor per detail: drip lf (man-hours per unit) `detail_mh.drip_lf`; Labor per detail: ridge lf (man-hours per unit) `detail_mh.ridge_lf`; Labor per detail: valley lf (man-hours per unit) `detail_mh.valley_lf`; Labor per detail: vent (man-hours per unit) `detail_mh.vent`
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: shingle arch ($/SF) `mat_sf.shingle_arch`; Material: underlayment sa ($/SF) `mat_sf.underlayment_sa`
- **Company Edge material line or supplier quote:** Material per unit: drip lf ($/LF, $/EA or $/SF) `mat_unit.drip_lf`; Material per unit: ridge lf ($/LF, $/EA or $/SF) `mat_unit.ridge_lf`; Material per unit: valley lf ($/LF, $/EA or $/SF) `mat_unit.valley_lf`; Material per unit: vent ($/LF, $/EA or $/SF) `mat_unit.vent`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: shingle install (SQ per crew-day) `prod.shingle_install`; Install production: tearoff shingle (SQ per crew-day) `prod.tearoff_shingle`
- **Company Edge: ordered qty vs net qty:** Waste / overage: steep (fraction) `waste.steep`

### Concrete tile - 14 system-specific open
- **Company Edge recap: man-days for the detail / count or LF:** Labor per detail: drip lf (man-hours per unit) `detail_mh.drip_lf`; Labor per detail: ridge lf (man-hours per unit) `detail_mh.ridge_lf`; Labor per detail: valley lf (man-hours per unit) `detail_mh.valley_lf`; Labor per detail: vent (man-hours per unit) `detail_mh.vent`
- **Hauler invoice to Company (haul + dump fee):** 30-yd debris haul ($/haul) `dumpster_haul`
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: tile concrete ($/SF) `mat_sf.tile_concrete`; Material: underlayment tile ($/SF) `mat_sf.underlayment_tile`
- **Company Edge material line or supplier quote:** Material per unit: drip lf ($/LF, $/EA or $/SF) `mat_unit.drip_lf`; Material per unit: ridge lf ($/LF, $/EA or $/SF) `mat_unit.ridge_lf`; Material per unit: valley lf ($/LF, $/EA or $/SF) `mat_unit.valley_lf`; Material per unit: vent ($/LF, $/EA or $/SF) `mat_unit.vent`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: tearoff tile (SQ per crew-day) `prod.tearoff_tile`; Install production: tile install (SQ per crew-day) `prod.tile_install`
- **Company Edge: ordered qty vs net qty:** Waste / overage: steep (fraction) `waste.steep`

### Acrylic coating - 9 system-specific open
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: acrylic coating ($/SF) `mat_sf.acrylic_coating`; Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: tapered premium ($/SF) `mat_sf.tapered_premium`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coating acrylic (SQ per crew-day) `prod.coating_acrylic`; Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: membrane (fraction) `waste.membrane`

### Standing seam metal 24 ga over SA HT underlayment - 10 system-specific open
- **Supplier quote or Company Edge material line ($ per roll/box / coverage):** Material: coverboard half hd ($/SF) `mat_sf.coverboard_half_hd`; Material: metal standing seam 24ga ($/SF) `mat_sf.metal_standing_seam_24ga`; Material: polyiso per inch ($/SF) `mat_sf.polyiso_per_inch`; Material: underlayment sa ht ($/SF) `mat_sf.underlayment_sa_ht`
- **Company Edge recap for a job with this system: man-days / squares (or crew production log):** Install production: coverboard (SQ per crew-day) `prod.coverboard`; Install production: insulation per layer (SQ per crew-day) `prod.insulation_per_layer`; Install production: metal standing seam (SQ per crew-day) `prod.metal_standing_seam`; Install production: underlayment sa (SQ per crew-day) `prod.underlayment_sa`
- **Company Edge: ordered qty vs net qty:** Waste / overage: insulation (fraction) `waste.insulation`; Waste / overage: metal (fraction) `waste.metal`

### Repair / service calls - 6 system-specific open
- **Company service rate sheet:** After-hours / emergency labor multiplier (x (1.5 = time and a half)) `service.after_hours_mult`; Service technician billable rate ($/tech-hour) `service.labor_rate_hr`; Minimum invoice per call ($/call) `service.minimum_ticket`; Trip / truck charge per call ($/call) `service.trip_charge`
- **Company service policy:** Markup on service materials (fraction (0.25 = 25%)) `service.material_markup_pct`
- **Company service policy / rate sheet:** Minimum billable hours per call (hours) `service.min_hours`

### Maintenance programs - 8 system-specific open
- **Company maintenance crew log:** Drain / scupper / gutter outlet cleaning (man-hours each) `maintenance.drain_clean_mh`
- **Company maintenance agreement:** Annual escalation in multi-year agreements (fraction (0.03 = 3%)) `maintenance.escalation_pct`
- **Company maintenance crew log (SF inspected / hours):** Inspection speed (SF per tech-hour) `maintenance.inspect_sf_per_hr`
- **Company maintenance program price sheet:** Maintenance technician rate ($/tech-hour) `maintenance.labor_rate_hr`; Inspection report with photos ($/visit) `maintenance.report_fee`
- **Company maintenance program terms:** Minimum hours per visit (hours) `maintenance.min_hours_visit`; Minor repairs included per visit ($/visit) `maintenance.repair_allowance`; Visits per year in the standard program (visits) `maintenance.visits_per_year`

### Project accounting (pay apps, retainage) - 2 system-specific open
- **Company standard subcontract terms / the job's subcontract:** Retainage on materials stored (fraction) `accounting.retainage_on_stored_pct`; Retainage withheld on progress payments (default when the subcontract is silent) (fraction (0.10 = 10%)) `accounting.retainage_pct`

## Every slot

| Slot | What | Unit | Value now | Status | Source on record | Fill from | Used by |
|---|---|---|---:|---|---|---|---|
| `accounting.retainage_on_stored_pct` | Retainage on materials stored | fraction | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company standard subcontract terms / the job's subcontract | 1 |
| `accounting.retainage_pct` | Retainage withheld on progress payments (default when the subcontract is silent) | fraction (0.10 = 10%) | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company standard subcontract terms / the job's subcontract | 1 |
| `bond_pct` | Bond | fraction | 0.015 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company bonding rate (surety) | 14 |
| `contingency_pct` | Contingency | fraction | 0.03 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company markup policy | 14 |
| `crane_day` | Crane / hoist day | $/day | 1950 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Crane rental invoice or quote to Company | 14 |
| `detail_mh.coping_lf` | Labor per detail: coping lf | man-hours per unit | 0.15 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.curb` | Labor per detail: curb | man-hours per unit | 3.5 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.downspout_lf` | Labor per detail: downspout lf | man-hours per unit | 0.12 | STARTER (public) | see mat_unit.downspout_lf | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.drain` | Labor per detail: drain | man-hours per unit | 3.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.drip_lf` | Labor per detail: drip lf | man-hours per unit | 0.03 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 2 |
| `detail_mh.edge_lf` | Labor per detail: edge lf | man-hours per unit | 0.08 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.gutter_lf` | Labor per detail: gutter lf | man-hours per unit | 0.25 | STARTER (public) | see mat_unit.gutter_lf (split of the public installed band) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.pipe` | Labor per detail: pipe | man-hours per unit | 1.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.ridge_lf` | Labor per detail: ridge lf | man-hours per unit | 0.05 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 2 |
| `detail_mh.scupper` | Labor per detail: scupper | man-hours per unit | 4.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.valley_lf` | Labor per detail: valley lf | man-hours per unit | 0.1 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 2 |
| `detail_mh.vent` | Labor per detail: vent | man-hours per unit | 0.75 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 2 |
| `detail_mh.walkway_sf` | Labor per detail: walkway sf | man-hours per unit | 0.02 | AWAITING Company DATA | NO PUBLIC SOURCE - placeholder 0.02 mh/SF; replace with Company production log (priced only on TEMPLATE bids,  | Company Edge recap: man-days for the detail / count or LF | 14 |
| `detail_mh.wall_flash_lf` | Labor per detail: wall flash lf | man-hours per unit | 0.2 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: man-days for the detail / count or LF | 14 |
| `dumpster_haul` | 30-yd debris haul | $/haul | 685 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Hauler invoice to Company (haul + dump fee) | 10 |
| `hvhz_engineering` | HVHZ engineering | $/job | 1800 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Engineer invoice on a Company HVHZ job | 14 |
| `labor_rate_mh` | Roofing labor rate | $/man-hour | 38.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap: labor $ per man-day / 8 | 14 |
| `maintenance.drain_clean_mh` | Drain / scupper / gutter outlet cleaning | man-hours each | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance crew log | 1 |
| `maintenance.escalation_pct` | Annual escalation in multi-year agreements | fraction (0.03 = 3%) | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance agreement | 1 |
| `maintenance.inspect_sf_per_hr` | Inspection speed | SF per tech-hour | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance crew log (SF inspected / hours) | 1 |
| `maintenance.labor_rate_hr` | Maintenance technician rate | $/tech-hour | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance program price sheet | 1 |
| `maintenance.min_hours_visit` | Minimum hours per visit | hours | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance program terms | 1 |
| `maintenance.repair_allowance` | Minor repairs included per visit | $/visit | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance program terms | 1 |
| `maintenance.report_fee` | Inspection report with photos | $/visit | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance program price sheet | 1 |
| `maintenance.visits_per_year` | Visits per year in the standard program | visits | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company maintenance program terms | 1 |
| `mat_sf.acrylic_coating` | Material: acrylic coating | $/SF | 0.55 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.adhesive` | Material: adhesive | $/SF | 0.55 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 4 |
| `mat_sf.base_sheet` | Material: base sheet | $/SF | 0.45 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 2 |
| `mat_sf.bur_4ply` | Material: bur 4ply | $/SF | 2.4 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.coverboard_half_hd` | Material: coverboard half hd | $/SF | 0.8 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 12 |
| `mat_sf.epdm_60` | Material: epdm 60 | $/SF | 1.15 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.fasteners_plates` | Material: fasteners plates | $/SF | 0.3 | AWAITING Company DATA | STARTER ALLOWANCE - engine seed table, no published or Company reference: insulation / base-sheet fasteners +  | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 7 |
| `mat_sf.metal_standing_seam_24ga` | Material: metal standing seam 24ga | $/SF | 6.5 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 2 |
| `mat_sf.modbit_2ply` | Material: modbit 2ply | $/SF | 2.1 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.polyiso_per_inch` | Material: polyiso per inch | $/SF | 0.62 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 12 |
| `mat_sf.pvc_60` | Material: pvc 60 | $/SF | 1.8 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 2 |
| `mat_sf.shingle_arch` | Material: shingle arch | $/SF | 1.3 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.silicone_coating` | Material: silicone coating | $/SF | 0.95 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.tapered_premium` | Material: tapered premium | $/SF | 0.35 | AWAITING Company DATA | STARTER ALLOWANCE - engine seed table, no published or Company reference: $0.35/SF added over flat polyiso sto | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 10 |
| `mat_sf.tile_concrete` | Material: tile concrete | $/SF | 2.25 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.tpo_60` | Material: tpo 60 | $/SF | 1.25 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 2 |
| `mat_sf.tpo_80` | Material: tpo 80 | $/SF | 1.65 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.underlayment_sa` | Material: underlayment sa | $/SF | 0.55 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_sf.underlayment_sa_ht` | Material: underlayment sa ht | $/SF | 0.77 | STARTER (public) | Polyglass Polystick MTS Plus HT, $154.00 per 2-square roll (superarbor.io) = $0.77/SF | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 2 |
| `mat_sf.underlayment_tile` | Material: underlayment tile | $/SF | 0.85 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote or Company Edge material line ($ per roll/box / coverage) | 1 |
| `mat_unit.coping_lf` | Material per unit: coping lf | $/LF, $/EA or $/SF | 14.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 14 |
| `mat_unit.curb` | Material per unit: curb | $/LF, $/EA or $/SF | 180 | AWAITING Company DATA | STARTER ALLOWANCE - engine seed table, no published or Company reference: curb flashing materials (membrane wr | Company Edge material line or supplier quote | 14 |
| `mat_unit.downspout_lf` | Material per unit: downspout lf | $/LF, $/EA or $/SF | 5.0 | STARTER (public) | homeguide.com: galvanized steel downspouts $2-8/LF material, $5-11/LF installed; seed $5.00 material + 0.12 mh | Company Edge material line or supplier quote | 14 |
| `mat_unit.drain` | Material per unit: drain | $/LF, $/EA or $/SF | 325 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 14 |
| `mat_unit.drip_lf` | Material per unit: drip lf | $/LF, $/EA or $/SF | 1.2 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 2 |
| `mat_unit.edge_lf` | Material per unit: edge lf | $/LF, $/EA or $/SF | 6.5 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 14 |
| `mat_unit.gutter_lf` | Material per unit: gutter lf | $/LF, $/EA or $/SF | 9.0 | STARTER (public) | inchcalculator.com 2026: steel gutters $18-27/LF installed; seed = $9.00 material + 0.25 mh/LF labor (= ~$18.5 | Company Edge material line or supplier quote | 14 |
| `mat_unit.pipe` | Material per unit: pipe | $/LF, $/EA or $/SF | 45 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 14 |
| `mat_unit.ridge_lf` | Material per unit: ridge lf | $/LF, $/EA or $/SF | 2.5 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 2 |
| `mat_unit.scupper` | Material per unit: scupper | $/LF, $/EA or $/SF | 220 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 14 |
| `mat_unit.valley_lf` | Material per unit: valley lf | $/LF, $/EA or $/SF | 3.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 2 |
| `mat_unit.vent` | Material per unit: vent | $/LF, $/EA or $/SF | 35 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 2 |
| `mat_unit.walkway_sf` | Material per unit: walkway sf | $/LF, $/EA or $/SF | 7.54 | STARTER (public) | Johns Manville TPO walkway pad 30 in x 50 ft roll (125 SF), $942.84 (superarbor.io) = $7.54/SF | Company Edge material line or supplier quote | 14 |
| `mat_unit.wall_flash_lf` | Material per unit: wall flash lf | $/LF, $/EA or $/SF | 4.5 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge material line or supplier quote | 14 |
| `mfr_warranty_per_sq.10` | Manufacturer NDL fee: 10 | $/SQ | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Manufacturer warranty fee schedule | 14 |
| `mfr_warranty_per_sq.15` | Manufacturer NDL fee: 15 | $/SQ | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Manufacturer warranty fee schedule | 14 |
| `mfr_warranty_per_sq.20` | Manufacturer NDL fee: 20 | $/SQ | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Manufacturer warranty fee schedule | 14 |
| `mfr_warranty_per_sq.25` | Manufacturer NDL fee: 25 | $/SQ | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Manufacturer warranty fee schedule | 14 |
| `mfr_warranty_per_sq.30` | Manufacturer NDL fee: 30 | $/SQ | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Manufacturer warranty fee schedule | 14 |
| `mobilization` | Mobilization | $/job | 1500 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap | 14 |
| `noa_premium_pct` | HVHZ NOA product premium | fraction | 0.06 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Supplier quote HVHZ vs non-HVHZ | 14 |
| `overhead_pct` | Overhead (seed model) | fraction | 0.12 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company markup policy | 14 |
| `permit_pct` | Permit | fraction of contract | 0.012 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company markup policy | 14 |
| `prod.bur_4ply` | Install production: bur 4ply | SQ per crew-day | 9 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.coating_acrylic` | Install production: coating acrylic | SQ per crew-day | 50 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.coating_silicone` | Install production: coating silicone | SQ per crew-day | 45 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.coverboard` | Install production: coverboard | SQ per crew-day | 45 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 12 |
| `prod.epdm_adhered` | Install production: epdm adhered | SQ per crew-day | 15 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.insulation_per_layer` | Install production: insulation per layer | SQ per crew-day | 40 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 12 |
| `prod.metal_standing_seam` | Install production: metal standing seam | SQ per crew-day | 6 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 2 |
| `prod.modbit_2ply` | Install production: modbit 2ply | SQ per crew-day | 11 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.pvc_adhered` | Install production: pvc adhered | SQ per crew-day | 14 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.pvc_mf` | Install production: pvc mf | SQ per crew-day | 20 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.shingle_install` | Install production: shingle install | SQ per crew-day | 20 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.tearoff_bur_gravel` | Install production: tearoff bur gravel | SQ per crew-day | 14 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.tearoff_modbit` | Install production: tearoff modbit | SQ per crew-day | 20 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.tearoff_shingle` | Install production: tearoff shingle | SQ per crew-day | 30 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.tearoff_singleply` | Install production: tearoff singleply | SQ per crew-day | 30 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 6 |
| `prod.tearoff_tile` | Install production: tearoff tile | SQ per crew-day | 12 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.tile_install` | Install production: tile install | SQ per crew-day | 6 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.tpo_adhered` | Install production: tpo adhered | SQ per crew-day | 15 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 2 |
| `prod.tpo_mf` | Install production: tpo mf | SQ per crew-day | 22 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 1 |
| `prod.underlayment_sa` | Install production: underlayment sa | SQ per crew-day | 40 | AWAITING Company DATA | NO PUBLIC SOURCE - placeholder 40 sq/crew-day; replace with Company production log (priced only on TEMPLATE bi | Company Edge recap for a job with this system: man-days / squares (or crew production log) | 2 |
| `profit_pct` | Profit (seed model) | fraction | 0.1 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company markup policy | 14 |
| `safety_per_day` | Safety (seed model) | $/day | 85 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company job-cost history | 14 |
| `service.after_hours_mult` | After-hours / emergency labor multiplier | x (1.5 = time and a half) | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company service rate sheet | 1 |
| `service.labor_rate_hr` | Service technician billable rate | $/tech-hour | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company service rate sheet | 1 |
| `service.material_markup_pct` | Markup on service materials | fraction (0.25 = 25%) | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company service policy | 1 |
| `service.min_hours` | Minimum billable hours per call | hours | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company service policy / rate sheet | 1 |
| `service.minimum_ticket` | Minimum invoice per call | $/call | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company service rate sheet | 1 |
| `service.trip_charge` | Trip / truck charge per call | $/call | (blank) | AWAITING Company DATA | blank - no value until Company sends it | Company service rate sheet | 1 |
| `super_per_day` | Superintendent (seed model) | $/day | 420 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company job-cost history | 14 |
| `waste.insulation` | Waste / overage: insulation | fraction | 0.05 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge: ordered qty vs net qty | 12 |
| `waste.membrane` | Waste / overage: membrane | fraction | 0.1 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge: ordered qty vs net qty | 10 |
| `waste.metal` | Waste / overage: metal | fraction | 0.08 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge: ordered qty vs net qty | 2 |
| `waste.steep` | Waste / overage: steep | fraction | 0.12 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company Edge: ordered qty vs net qty | 2 |
| `wind_mult.labor_corner` | High-wind perimeter / corner factor: labor corner | x | 1.3 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company high-wind / HVHZ job recap (fastening + labor increase) | 14 |
| `wind_mult.labor_perim` | High-wind perimeter / corner factor: labor perim | x | 1.15 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company high-wind / HVHZ job recap (fastening + labor increase) | 14 |
| `wind_mult.mat_corner` | High-wind perimeter / corner factor: mat corner | x | 3.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company high-wind / HVHZ job recap (fastening + labor increase) | 14 |
| `wind_mult.mat_perim` | High-wind perimeter / corner factor: mat perim | x | 2.0 | AWAITING Company DATA | placeholder from the engine's seed table - no recorded source (priced only on TEMPLATE bids, flagged) | Company high-wind / HVHZ job recap (fastening + labor increase) | 14 |
