# Takeoff run - TEST-SYNTH-SCAN

`takeoff_run 1.9` - every number below is read or measured from the PDFs; the full source list (file, sheet, page, bbox, evidence) is in `takeoff.json`. All quantities estimated - field-verify.

**Confidence:** high = drawn symbol / legend tag / measured line; medium = printed count, general note or adjacency - counted, FIELD-VERIFY; low = not counted, listed as an RFI.

**Source check:** 20 values, 0 unsourced, 0 counts/lengths without confidence -> **PASS**

## 1 - Fixed read order (page-by-page list in takeoff.json)

| Step | Pages | Sheets read, in order |
|---|---:|---|
| 1 Roof plan | 1 | R-101 |
| 2 Roof details | 0 | **none found - RFI** |
| 3 Structural deck | 0 | **none found - RFI** |
| 4 MEP roof items | 0 | **none found - RFI** |
| 5 Div 07 specs | 0 | **none found - RFI** |
| 6 Div 01 specs | 0 | **none found - RFI** |

## 2 - Sections

### Roof A

| Item | Value | Basis | Confidence | Source |
|---|---|---|---|---|
| plan_sf | 28,800 sf | text | medium | R-101 p.1 @[574, 438, 783, 456] - ROOF AREA A — 28,800 SF |
| slope | 0.25 in/12 | text | medium | R-101 p.1 @[634, 459, 750, 471] - 1/4" PER FOOT |
| system | TPO-60-FA  | text | medium | R-101 p.1 @[1242, 938, 1468, 951] - 60 MIL TPO FULLY ADHERED |
| deck | steel deck  | text | medium | R-101 p.1 @[912, 941, 1016, 954] - STEEL DECK |
| insulation | tapered polyiso R-25 min  | text | medium | R-101 p.1 @[323, 965, 519, 978] - TAPERED POLYISO, R-25 |
| tapered | True  | text | medium | R-101 p.1 @[323, 965, 519, 978] - TAPERED POLYISO, R-25 |
| coverboard | True  | text | medium | R-101 p.1 @[145, 966, 266, 979] - COVER BOARD |
| tearoff | bur_gravel  | text | medium | R-101 p.1 @[503, 942, 855, 956] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| tearoff_layers | 2 layers | text | medium | R-101 p.1 @[503, 942, 855, 956] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| insul_avg_in | 4.5 in | estimator_input | - | insul_avg_in in base project.py (thickness not dimensioned on drawings) |

### Roof B

| Item | Value | Basis | Confidence | Source |
|---|---|---|---|---|
| plan_sf | 7,680 sf | text | medium | R-101 p.1 @[1547, 468, 1748, 482] - ROOF AREA B — 7,680 SF |
| slope | 0.25 in/12 | text | medium | R-101 p.1 @[634, 459, 750, 471] - 1/4" PER FOOT |
| system | TPO-60-FA  | text | medium | R-101 p.1 @[1242, 938, 1468, 951] - 60 MIL TPO FULLY ADHERED |
| deck | steel deck  | text | medium | R-101 p.1 @[912, 941, 1016, 954] - STEEL DECK |
| insulation | tapered polyiso R-25 min  | text | medium | R-101 p.1 @[323, 965, 519, 978] - TAPERED POLYISO, R-25 |
| tapered | True  | text | medium | R-101 p.1 @[323, 965, 519, 978] - TAPERED POLYISO, R-25 |
| coverboard | True  | text | medium | R-101 p.1 @[145, 966, 266, 979] - COVER BOARD |
| tearoff | bur_gravel  | text | medium | R-101 p.1 @[503, 942, 855, 956] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| tearoff_layers | 2 layers | text | medium | R-101 p.1 @[503, 942, 855, 956] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| insul_avg_in | 4.5 in | estimator_input | - | insul_avg_in in base project.py (thickness not dimensioned on drawings) |

## 3 - Estimator inputs (not drawing quantities)

- crews: 2 - crews in base project.py
- crane_days: 4 - crane_days in base project.py
- hvhz: False - hvhz in base project.py
- bond: False - bond in base project.py
- warranty_years: 20 - warranty_years in base project.py

## 4 - RFIs (anything not found)

1. Roof A: scanned plan - area 28,800 SF is the printed tag (OCR); drawn outline could not be measured - field-verify or provide the CAD/vector PDF
2. Roof B: scanned plan - area 7,680 SF is the printed tag (OCR); drawn outline could not be measured - field-verify or provide the CAD/vector PDF
3. Printed count 'RD (ROOF DRAIN) TYP. 6' on R-101 @[285, 297, 479, 313] could not be assigned to a roof (no measurable outline - scanned plan)
4. Printed count 'OD OVERFLOW DRAIN TYP. 6' on R-101 @[494, 295, 725, 309] could not be assigned to a roof (no measurable outline - scanned plan)
5. Printed tag 'RTU-1 ON CURB' on R-101 @[864, 654, 991, 666] could not be assigned to a roof (no measurable outline - scanned plan)
6. Printed tag 'RTU-2 ON CURB' on R-101 @[1007, 653, 1133, 665] could not be assigned to a roof (no measurable outline - scanned plan)
7. Printed tag 'ROOF HATCH' on R-101 @[1149, 642, 1256, 664] could not be assigned to a roof (no measurable outline - scanned plan)
8. Roof A - confirm quantity or 'none': edge_lf (not shown); coping_lf (not shown); gutter_lf (not shown); wall_flash_lf (not shown); drain (not shown); scupper (not shown); curb (not shown); pipe (not shown)
9. Roof B - confirm quantity or 'none': edge_lf (not shown); coping_lf (not shown); gutter_lf (not shown); wall_flash_lf (not shown); drain (not shown); scupper (not shown); curb (not shown); pipe (not shown)
10. No roof details sheets found in the set - provide or confirm not applicable
11. No structural deck sheets found in the set - provide or confirm not applicable
12. No mep roof items sheets found in the set - provide or confirm not applicable
13. No div 07 specs sheets found in the set - provide or confirm not applicable
14. No div 01 specs sheets found in the set - provide or confirm not applicable


## 6 - Facts found (job level, first hits, positioned)

- **roof_area**: 28,800 (R-101 p.1); 7,680 (R-101 p.1)
- **slope**: 1/4" PER FOOT (R-101 p.1)
- **scale**: 1/16" = 1'-0" (R-101 p.1)
- **deck**: STEEL (R-101 p.1)
- **existing_system**: BUILT-UP (R-101 p.1)
- **new_system**: BUILT-UP (R-101 p.1); 60 MIL TPO (R-101 p.1)
- **attachment**: FULLY ADHERED (R-101 p.1)
- **insulation**: COVER BOARD (R-101 p.1); TAPERED POLYISO (R-101 p.1)
- **r_value**: 25 (R-101 p.1)
- **layers**: TWO (R-101 p.1)
- **manufacturer**: CARLISLE (R-101 p.1); GAF (R-101 p.1)
- **warranty**: 20 (R-101 p.1)
- **wind_code**: ASCE 7-22 (R-101 p.1)
- **exposure**: C (R-101 p.1)
- **risk_category**: II (R-101 p.1)
- **fl_approval**: FLORIDA PRODUCT APPROVAL (R-101 p.1)
- **asbestos**: ASBESTOS (R-101 p.1)
