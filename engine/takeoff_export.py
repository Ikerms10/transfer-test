#!/usr/bin/env python3
"""takeoff_export.py - engine 1.31 (Gaizka): the takeoff as a flat file an estimating system can import.

    python3 takeoff_export.py <release dir>

Writes INTERNAL-Takeoff-Export-<slug>.csv beside the release: one row per measured / read quantity, straight from the
release's project/takeoff.json (nothing retyped): roof, field, value, unit, pitch, system, basis, confidence, sheet, page,
evidence. "edge_item" is left blank on purpose: the company's Edge import layout (item codes, column order) is AWAITING Company DATA -
send one Edge import file and the mapping goes in EDGE_MAP below; until then the file is for review / hand entry.
"""
import csv, json, sys
from pathlib import Path

QTY = ["plan_sf", "slope", "head_wall_lf", "gutter_lf", "edge_lf", "rake_plan_lf", "coping_lf", "wall_flash_lf",
       "high_wall_flash_lf", "blocking_lf", "walkway_sf", "curb", "pipe", "drain", "overflow_drain", "scupper",
       "equip_supports", "ladder_post", "hatch", "coping_corner", "coping_end", "insul_avg_in"]
EDGE_MAP = {}   # field -> Company Edge item code: AWAITING Company DATA (one Edge import sample)
COLS = ["roof", "field", "value", "unit", "pitch", "system", "basis", "confidence", "sheet", "page", "evidence", "edge_item"]


def rows(T):
    out = []
    for s in T.get("sections", []):
        pitch = (s.get("slope") or {}).get("value")
        sysv = (s.get("system") or {}).get("value")
        for k in QTY:
            v = s.get(k)
            if not isinstance(v, dict) or not isinstance(v.get("value"), (int, float)) or isinstance(v.get("value"), bool):
                continue
            src = (v.get("sources") or [{}])[0] or {}
            out.append({"roof": s["name"], "field": k, "value": v["value"], "unit": v.get("unit") or "",
                        "pitch": pitch if k != "slope" else "", "system": sysv or "", "basis": v.get("basis") or "",
                        "confidence": v.get("conf") or "", "sheet": src.get("sheet", ""), "page": src.get("page", ""),
                        "evidence": str(src.get("evidence") or v.get("note") or "")[:120], "edge_item": EDGE_MAP.get(k, "")})
    return out


def build(rel, slug=None):
    rel = Path(rel)
    T = json.loads((rel / "project" / "takeoff.json").read_text())
    slug = slug or T.get("slug") or "JOB"
    R = rows(T)
    f = rel / f"INTERNAL-Takeoff-Export-{slug}.csv"
    with open(f, "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=COLS); w.writeheader(); w.writerows(R)
    return {"file": str(f), "rows": len(R)}


if __name__ == "__main__":
    r = build(sys.argv[1])
    print(f"{r['rows']} rows -> {r['file']}")
