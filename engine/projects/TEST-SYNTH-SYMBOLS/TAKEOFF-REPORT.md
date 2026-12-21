# Takeoff run - TEST-SYNTH-SYMBOLS

`takeoff_run 1.9` - every number below is read or measured from the PDFs; the full source list (file, sheet, page, bbox, evidence) is in `takeoff.json`. All quantities estimated - field-verify.

**Confidence:** high = drawn symbol / legend tag / measured line; medium = printed count, general note or adjacency - counted, FIELD-VERIFY; low = not counted, listed as an RFI.

**Source check:** 32 values, 0 unsourced, 0 counts/lengths without confidence -> **PASS**

**Area match vs `R-102-known.json` (+/-2%):** **PASS**

## 1 - Fixed read order (page-by-page list in takeoff.json)

| Step | Pages | Sheets read, in order |
|---|---:|---|
| 1 Roof plan | 1 | R-102 |
| 2 Roof details | 0 | **none found - RFI** |
| 3 Structural deck | 0 | **none found - RFI** |
| 4 MEP roof items | 0 | **none found - RFI** |
| 5 Div 07 specs | 0 | **none found - RFI** |
| 6 Div 01 specs | 0 | **none found - RFI** |

## 2 - Sections

### Roof A

| Item | Value | Basis | Confidence | Source |
|---|---|---|---|---|
| plan_sf | 46,279 sf | geometry | high | R-102 p.1 @[146, 146, 1444, 868] - vector shape 0: area 46,279 SF at 1/16" = 1'-0" (+2) |
| slope | 0.25 in/12 | text | high | R-102 p.1 @[619, 457, 705, 474] - 1/4" PER FOOT |
| system | TPO-60-FA  | text | high | R-102 p.1 @[881, 948, 1034, 963] - 60 MIL TPO FULLY ADHERED |
| deck | steel deck  | text | high | R-102 p.1 @[659, 948, 728, 963] - STEEL DECK |
| insulation | tapered polyiso R-25 min  | text | high | R-102 p.1 @[1231, 948, 1364, 963] - TAPERED POLYISO, R-25 |
| tapered | True  | text | high | R-102 p.1 @[1231, 948, 1364, 963] - TAPERED POLYISO, R-25 |
| coverboard | True  | text | high | R-102 p.1 @[1112, 948, 1194, 963] - COVER BOARD |
| tearoff | bur_gravel  | text | high | R-102 p.1 @[383, 948, 622, 963] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| tearoff_layers | 2 layers | text | high | R-102 p.1 @[383, 948, 622, 963] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| curb | 2 ea | count | high | R-102 p.1 @[281, 361, 297, 373] - symbol = legend 'RTU ON CURB' (1-part, 16x12 pt) (+1) |
| drain | 6 ea | count | high | R-102 p.1 @[297, 251, 309, 263] - symbol = legend 'ROOF DRAIN' (3-part, 12x12 pt)  (+5) |
| hatch | 1 ea | count | high | R-102 p.1 @[864, 726, 878, 740] - symbol = legend 'ROOF HATCH' (2-part, 14x14 pt)  |
| overflow_drain | 6 ea | count | high | R-102 p.1 @[877, 615, 893, 631] - symbol = legend 'OVERFLOW DRAIN' (2-part, 16x16  (+5) |
| pipe | 4 ea | count | high | R-102 p.1 @[480, 486, 486, 492] - symbol = legend 'PIPE PENETRATION' (1-part, 6x6  (+3) |
| coping_lf | 801.2 lf | geometry | high | R-102 p.1 @[146, 146, 146, 868] - 160.4 LF coping [high] - drawn in the legend lin (+5) |
| insul_avg_in | 4.5 in | estimator_input | - | insul_avg_in in base project.py (thickness not dimensioned on drawings) |

### Roof B

| Item | Value | Basis | Confidence | Source |
|---|---|---|---|---|
| plan_sf | 12,345 sf | geometry | high | R-102 p.1 @[1444, 290, 2020, 724] - vector shape 1: area 12,345 SF at 1/16" = 1'-0" (+2) |
| slope | 0.25 in/12 | text | high | R-102 p.1 @[619, 457, 705, 474] - 1/4" PER FOOT |
| system | TPO-60-FA  | text | high | R-102 p.1 @[881, 948, 1034, 963] - 60 MIL TPO FULLY ADHERED |
| deck | steel deck  | text | high | R-102 p.1 @[659, 948, 728, 963] - STEEL DECK |
| insulation | tapered polyiso R-25 min  | text | high | R-102 p.1 @[1231, 948, 1364, 963] - TAPERED POLYISO, R-25 |
| tapered | True  | text | high | R-102 p.1 @[1231, 948, 1364, 963] - TAPERED POLYISO, R-25 |
| coverboard | True  | text | high | R-102 p.1 @[1112, 948, 1194, 963] - COVER BOARD |
| tearoff | bur_gravel  | text | high | R-102 p.1 @[383, 948, 622, 963] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| tearoff_layers | 2 layers | text | high | R-102 p.1 @[383, 948, 622, 963] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| drain | 2 ea | count | high | R-102 p.1 @[1595, 395, 1607, 407] - symbol = legend 'ROOF DRAIN' (3-part, 12x12 pt)  (+1) |
| pipe | 3 ea | count | high | R-102 p.1 @[1792, 520, 1798, 526] - symbol = legend 'PIPE PENETRATION' (1-part, 6x6  (+2) |
| coping_lf | 128.0 lf | geometry | high | R-102 p.1 @[1444, 724, 2020, 724] - 128.0 LF coping [high] - drawn in the legend lin (+1) |
| gutter_lf | 128.0 lf | geometry | high | R-102 p.1 @[1444, 290, 2020, 290] - 128.0 LF gutter [high] - drawn in the legend lin (+1) |
| edge_lf | 96.4 lf | geometry | high | R-102 p.1 @[2020, 290, 2020, 724] - 96.4 LF edge [high] - drawn in the legend line s (+1) |
| wall_flash_lf | 96.4 lf | geometry | medium | R-102 p.1 @[1444, 290, 1444, 724] - 96.4 LF wall_flash [medium] - abuts Roof A - wal (+1) |
| insul_avg_in | 4.5 in | estimator_input | - | insul_avg_in in base project.py (thickness not dimensioned on drawings) |

## 3 - Estimator inputs (not drawing quantities)

- crews: 2 - crews in base project.py
- crane_days: 4 - crane_days in base project.py
- hvhz: False - hvhz in base project.py
- bond: False - bond in base project.py
- warranty_years: 20 - warranty_years in base project.py

## 4 - RFIs (anything not found)

1. Roof A - confirm quantity or 'none': edge_lf (not shown); gutter_lf (not shown); wall_flash_lf (not shown); scupper (not shown)
2. Roof B - confirm quantity or 'none': scupper (not shown); curb (not shown)
3. No roof details sheets found in the set - provide or confirm not applicable
4. No structural deck sheets found in the set - provide or confirm not applicable
5. No mep roof items sheets found in the set - provide or confirm not applicable
6. No div 07 specs sheets found in the set - provide or confirm not applicable
7. No div 01 specs sheets found in the set - provide or confirm not applicable

## 5 - Comparison with the existing takeoff (R-102-known.json)

| Section | Item | takeoff_run | Existing | Diff | Check |
|---|---|---:|---:|---:|---|
| Roof A | coping_lf | 801.2 | 801.3 | -0.0% | PASS |
| Roof A | curb | 2 | 2 | +0.0% | PASS |
| Roof A | drain | 6 | 6 | +0.0% | PASS |
| Roof A | hatch | 1 | 1 | +0.0% | PASS |
| Roof A | insul_avg_in | 4.5 | - | - | info |
| Roof A | overflow_drain | 6 | 6 | +0.0% | PASS |
| Roof A | pipe | 4 | 4 | +0.0% | PASS |
| Roof A | plan_sf | 46,279 | 46,279 | +0.0% | PASS |
| Roof A | slope | 0.25 | - | - | info |
| Roof A | tearoff_layers | 2 | - | - | info |
| Roof B | coping_lf | 128.0 | 128.0 | +0.0% | PASS |
| Roof B | drain | 2 | 2 | +0.0% | PASS |
| Roof B | edge_lf | 96.4 | 96.4 | +0.0% | PASS |
| Roof B | gutter_lf | 128.0 | 128.0 | +0.0% | PASS |
| Roof B | insul_avg_in | 4.5 | - | - | info |
| Roof B | pipe | 3 | 3 | +0.0% | PASS |
| Roof B | plan_sf | 12,345 | 12,345 | +0.0% | PASS |
| Roof B | slope | 0.25 | - | - | info |
| Roof B | tearoff_layers | 2 | - | - | info |
| Roof B | wall_flash_lf | 96.4 | 96.4 | +0.0% | PASS |

## 6 - Facts found (job level, first hits, positioned)

- **roof_area**: 46,279 (R-102 p.1); 12,345 (R-102 p.1)
- **slope**: 1/4" PER FOOT (R-102 p.1)
- **scale**: 1/16" = 1'-0" (R-102 p.1)
- **deck**: STEEL (R-102 p.1)
- **existing_system**: BUILT-UP (R-102 p.1)
- **new_system**: BUILT-UP (R-102 p.1); 60 MIL TPO (R-102 p.1)
- **attachment**: FULLY ADHERED (R-102 p.1)
- **insulation**: COVER BOARD (R-102 p.1); TAPERED POLYISO (R-102 p.1)
- **r_value**: 25 (R-102 p.1)
- **layers**: TWO (R-102 p.1)
