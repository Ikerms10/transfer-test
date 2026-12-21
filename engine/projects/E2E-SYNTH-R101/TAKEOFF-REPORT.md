# Takeoff run - E2E-SYNTH-R101

`takeoff_run 1.9` - every number below is read or measured from the PDFs; the full source list (file, sheet, page, bbox, evidence) is in `takeoff.json`. All quantities estimated - field-verify.

**Confidence:** high = drawn symbol / legend tag / measured line; medium = printed count, general note or adjacency - counted, FIELD-VERIFY; low = not counted, listed as an RFI.

**Source check:** 24 values, 0 unsourced, 0 counts/lengths without confidence -> **PASS**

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
| plan_sf | 46,379 sf | geometry | high | R-101 p.1 @[146, 146, 1444, 868] - vector shape 2: area 46,379 SF at 1/16" = 1'-0" (+2) |
| slope | 0.25 in/12 | text | high | R-101 p.1 @[636, 452, 753, 470] - 1/4" PER FOOT |
| system | TPO-60-FA  | text | high | R-101 p.1 @[1241, 936, 1468, 954] - 60 MIL TPO FULLY ADHERED |
| deck | steel deck  | text | high | R-101 p.1 @[910, 936, 1012, 954] - STEEL DECK |
| insulation | tapered polyiso R-25 min  | text | high | R-101 p.1 @[322, 956, 519, 974] - TAPERED POLYISO, R-25 |
| tapered | True  | text | high | R-101 p.1 @[322, 956, 519, 974] - TAPERED POLYISO, R-25 |
| coverboard | True  | text | high | R-101 p.1 @[144, 956, 266, 974] - COVER BOARD |
| tearoff | bur_gravel  | text | high | R-101 p.1 @[502, 936, 855, 954] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| tearoff_layers | 2 layers | text | high | R-101 p.1 @[502, 936, 855, 954] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| drain | 12 ea | count | medium | R-101 p.1 @[288, 288, 484, 306] - RD TYP. 6 (printed count, symbols not drawn) [me (+1) |
| curb | 3 ea | count | medium | R-101 p.1 @[864, 648, 993, 666] - RTU-1 ON CURB (printed tag) [medium] (+2) |
| coping_lf | 705 lf | geometry | medium | R-101 p.1 @[146, 146, 1444, 868] - vector shape 2: perimeter 898.7 LF at 1/16" = 1' (+2) |
| wall_flash_lf | 705 lf | geometry | medium | R-101 p.1 @[146, 146, 1444, 868] - vector shape 2: perimeter 898.7 LF at 1/16" = 1' (+2) |

### Roof B

| Item | Value | Basis | Confidence | Source |
|---|---|---|---|---|
| plan_sf | 12,438 sf | geometry | high | R-101 p.1 @[1442, 290, 2020, 724] - vector shape 5: area 12,438 SF at 1/16" = 1'-0" (+2) |
| slope | 0.25 in/12 | text | high | R-101 p.1 @[636, 452, 753, 470] - 1/4" PER FOOT |
| system | TPO-60-FA  | text | high | R-101 p.1 @[1241, 936, 1468, 954] - 60 MIL TPO FULLY ADHERED |
| deck | steel deck  | text | high | R-101 p.1 @[910, 936, 1012, 954] - STEEL DECK |
| insulation | tapered polyiso R-25 min  | text | high | R-101 p.1 @[322, 956, 519, 974] - TAPERED POLYISO, R-25 |
| tapered | True  | text | high | R-101 p.1 @[322, 956, 519, 974] - TAPERED POLYISO, R-25 |
| coverboard | True  | text | high | R-101 p.1 @[144, 956, 266, 974] - COVER BOARD |
| tearoff | bur_gravel  | text | high | R-101 p.1 @[502, 936, 855, 954] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| tearoff_layers | 2 layers | text | high | R-101 p.1 @[502, 936, 855, 954] - TWO LAYERS BUILT-UP ROOF WITH GRAVEL |
| coping_lf | 451 lf | geometry | medium | R-101 p.1 @[1442, 290, 2020, 724] - vector shape 5: perimeter 450.7 LF at 1/16" = 1' (+1) |
| wall_flash_lf | 451 lf | geometry | medium | R-101 p.1 @[1442, 290, 2020, 724] - vector shape 5: perimeter 450.7 LF at 1/16" = 1' (+1) |

## 4 - RFIs (anything not found)

1. Roof A: drawn area 46,379 SF vs printed tag 28,800 SF (-38%) - architect to confirm (priced on drawn geometry)
2. Roof B: drawn area 12,438 SF vs printed tag 7,680 SF (-38%) - architect to confirm (priced on drawn geometry)
3. Roof A: tapered polyiso average thickness not shown on the drawings or spec - tapered insulation NOT priced; provide the tapered layout / average thickness (RFI)
4. Roof B: tapered polyiso average thickness not shown on the drawings or spec - tapered insulation NOT priced; provide the tapered layout / average thickness (RFI)
5. Roof A - confirm quantity or 'none': edge_lf (not shown); gutter_lf (not shown); scupper (not shown); pipe (not shown)
6. Roof B - confirm quantity or 'none': edge_lf (not shown); gutter_lf (not shown); drain (not shown); scupper (not shown); curb (not shown); pipe (not shown)
7. No roof details sheets found in the set - provide or confirm not applicable
8. No structural deck sheets found in the set - provide or confirm not applicable
9. No mep roof items sheets found in the set - provide or confirm not applicable
10. No div 07 specs sheets found in the set - provide or confirm not applicable
11. No div 01 specs sheets found in the set - provide or confirm not applicable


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
- **wind_speed**: 140 (R-101 p.1)
- **exposure**: C (R-101 p.1)
- **risk_category**: II (R-101 p.1)
- **fl_approval**: FLORIDA PRODUCT APPROVAL (R-101 p.1)
- **asbestos**: ASBESTOS (R-101 p.1)
