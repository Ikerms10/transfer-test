#!/usr/bin/env python3
"""wind_zones.py - 2.5 ASCE 7 roof wind-zone CHECK from the measured roof outline + Florida product-approval check.

knowledge/03 rule stays: the ENGINEER's wind plan sets the zones and the attachment. This module never prices a zone.
It computes what ASCE 7 says the zones are for each low-slope roof (outline measured from the drawing, mean roof height
from printed T.O.S. elevations) so the estimator sees, before bid day, how much of each roof is perimeter / corner:
  ASCE 7-16 / 7-22, h <= 60 ft, slope <= 7 deg (Fig. 30.3-2A): Zone 2 = strip 0.6h wide along every roof edge;
      Zone 3 = L at each outside corner, legs 0.6h long, 0.2h wide; the rest is field (Zone 1 / 1').
  ASCE 7-10 (Fig. 30.4-2A): a = min(0.1 x least horizontal dimension, 0.4h), not less than 0.04 x least dimension or 3 ft;
      Zone 2 strip width a, Zone 3 = a x a at each outside corner.
  Source: SPRI "ASCE 7 for Beginners" (2024), slides "Design Pressures (Zonal Pressures)" / "ASCE 7-16 & 7-22 Roof Zone
  Layout". FBC 2023 (8th ed.) references ASCE 7-22. Every outline edge is treated as a roof edge (conservative: an edge
  against a taller wall is listed, not removed).
Rows (internal): roof, h, edition, zone widths, Zone 2 / Zone 3 / field SF and %. Then:
  W1 roof with a wind_zones split from the wind plan: computed vs given perimeter+corner share > 10 points apart -> RFI
  W2 no wind zones on the documents -> one RFI with the computed split (the attachment is priced at field rates)
  W3 slope > 7 deg / no mean roof height / no measured outline -> 'not computed' with the reason
  P1 HVHZ (Miami-Dade / Broward) job and the specs never name a Miami-Dade NOA -> RFI
  P2 outside HVHZ and the specs never name a Florida Product Approval (FL#) -> RFI (knowledge/03 sec. 3)
Outputs WIND-ZONES.json + INTERNAL-Wind-Zones-<slug>.md.
"""
import json, math, re
from pathlib import Path

HVHZ = ("miami-dade", "miami dade", "broward")
SRC = "SPRI 'ASCE 7 for Beginners' 2024 (ASCE 7-16/7-22 Fig. 30.3-2A; ASCE 7-10 Fig. 30.4-2A)"


def zones(poly, h, edition="7-22"):
    """poly = shapely Polygon in FEET, h = mean roof height ft -> {"z2_sf", "z3_sf", "field_sf", "w2", "w3"}."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    P = poly.buffer(0)
    if edition in ("7-16", "7-22"):
        w2, leg, w3 = 0.6 * h, 0.6 * h, 0.2 * h
    else:
        mr = P.minimum_rotated_rectangle
        c = list(mr.exterior.coords)
        least = min(math.dist(c[0], c[1]), math.dist(c[1], c[2]))
        a = max(min(0.1 * least, 0.4 * h), 0.04 * least, 3.0)
        w2, leg, w3 = a, a, a
    strip = P.difference(P.buffer(-w2))
    parts = [P] if P.geom_type == "Polygon" else list(P.geoms)
    Ls = []
    for part in parts:
        pts = list(part.exterior.coords)[:-1]
        n = len(pts)
        for i in range(n):
            v, a_, b_ = pts[i], pts[i - 1], pts[(i + 1) % n]
            u1 = _unit(v, a_); u2 = _unit(v, b_)
            if u1 is None or u2 is None:
                continue
            bis = (u1[0] + u2[0], u1[1] + u2[1])
            if math.hypot(*bis) < 1e-6:
                continue   # straight run, not a corner
            probe = (v[0] + bis[0] * 0.01, v[1] + bis[1] * 0.01)
            from shapely.geometry import Point
            if not part.contains(Point(probe)):
                continue   # inside (re-entrant) corner: no Zone 3
            for u in (u1, u2):
                nn = (-u[1], u[0])
                q = [(v[0] + nn[0] * w3, v[1] + nn[1] * w3), (v[0] + u[0] * leg + nn[0] * w3, v[1] + u[1] * leg + nn[1] * w3),
                     (v[0] + u[0] * leg - nn[0] * w3, v[1] + u[1] * leg - nn[1] * w3), (v[0] - nn[0] * w3, v[1] - nn[1] * w3)]
                Ls.append(Polygon(q).buffer(0))
    z3 = unary_union(Ls).intersection(P) if Ls else Polygon()
    z2 = strip.difference(z3)
    return {"w2": round(w2, 2), "w3": round(w3, 2), "leg": round(leg, 2), "z3_sf": round(z3.area, 1),
            "z2_sf": round(z2.area, 1), "field_sf": round(P.area - z2.area - z3.area, 1), "sf": round(P.area, 1)}


def _unit(v, w):
    d = math.dist(v, w)
    return None if d < 1e-9 else ((w[0] - v[0]) / d, (w[1] - v[1]) / d)


def _val(x):
    return x.get("value") if isinstance(x, dict) else x


def _ft(ev):
    m = re.search(r"(\d+)\s*'\s*-?\s*(\d+)?(?:\s+(\d+)/(\d+))?", ev or "")
    if not m:
        return None
    return int(m.group(1)) + (int(m.group(2) or 0) + (int(m.group(3)) / int(m.group(4)) if m.group(3) else 0)) / 12


def mean_height(sec):
    """Mean roof height from printed T.O.S. 'high:' / 'low:' elevations on the slope sources (ft), else None."""
    hi = lo = None
    for k in ("slope_tos", "slope"):
        for s in (sec.get(k) or {}).get("sources", []):
            ev = s.get("evidence", "")
            if ev.startswith("high:"):
                hi = _ft(ev[5:]) or hi
            elif ev.startswith("low:"):
                lo = _ft(ev[4:]) or lo
    if hi and lo:
        return (hi + lo) / 2
    return hi or lo


def run(sections, job, sched, out_dir, slug="JOB", edition="7-22"):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    rows, rfis = [], []
    for sec in sections:
        name, sf = sec["name"], _val(sec.get("plan_sf"))
        slope = _val(sec.get("slope"))
        o = (sec.get("plan_sf") or {}).get("outline") if isinstance(sec.get("plan_sf"), dict) else None
        h = mean_height(sec)
        row = {"section": name, "plan_sf": sf, "slope_in12": slope, "h_ft": round(h, 2) if h else None, "edition": edition}
        if isinstance(slope, (int, float)) and math.degrees(math.atan(slope / 12)) > 7:
            row.update(status="NOT COMPUTED", why=f"slope {slope:g}/12 > 7 deg (gable/hip figures; engineer's plan only)")
        elif not o or not sf:
            row.update(status="NOT COMPUTED", why="no measured outline")
        elif not h:
            row.update(status="NOT COMPUTED", why="no printed T.O.S. elevation for the mean roof height")
        elif h > 60:
            row.update(status="NOT COMPUTED", why=f"mean roof height {h:.1f} ft > 60 ft (other ASCE 7 figure)")
        else:
            G = unary_union([Polygon(r) for r in o["rings"]])
            k = math.sqrt(sf / G.area)
            from shapely import affinity
            Gf = affinity.scale(G, k, k, origin=(0, 0))
            z = zones(Gf, h, edition)
            pz, cz = z["z2_sf"] / z["sf"], z["z3_sf"] / z["sf"]
            row.update(status="COMPUTED", **z, perim_pct=round(pz, 4), corner_pct=round(cz, 4))
            given = sec.get("wind_zones")
            if isinstance(given, dict) and "perim_pct" in given:
                gp = given.get("perim_pct", 0) + given.get("corner_pct", 0)
                ok = abs(gp - (pz + cz)) <= 0.10
                row.update(given=given, given_ok=ok)
                if not ok:
                    rfis.append(f"{name}: wind plan puts {gp:.0%} in Zones 2+3; ASCE {edition} outline check gives "
                                f"{pz + cz:.0%} (h {h:.1f} ft) - confirm the zone layout with the EOR")
            else:
                rfis.append(f"{name}: no wind-zone plan; ASCE {edition} check (h {h:.1f} ft): Zone 2 {z['z2_sf']:,.0f} SF, "
                            f"Zone 3 {z['z3_sf']:,.0f} SF of {z['sf']:,.0f} SF - attachment priced at field rates, confirm")
        rows.append(row)
    county = str(_val(job.get("county")) or "").lower()
    hvhz = bool(_val(job.get("hvhz"))) or any(c in county for c in HVHZ)
    appr = [x for s in (sched or {}).get("sections", {}).values() for x in s.get("approval", [])]
    noa = [x for x in appr if x["value"] == "NOA"]
    fl = [x for x in appr if x["value"] == "FL"]
    checks = []
    if sched is not None:
        if hvhz:
            checks.append({"id": "P1", "ok": bool(noa), "cites": [[x["file"], x["page"]] for x in noa[:1]],
                           "text": "HVHZ job: Miami-Dade NOA " + ("named in the specs" if noa else
                                   "not named in the Div 07 specs - confirm NOA for the exact assembly before bid")})
        else:
            checks.append({"id": "P2", "ok": bool(fl or noa), "cites": [[x["file"], x["page"]] for x in (fl or noa)[:1]],
                           "text": "Florida Product Approval " + ("named in the specs" if (fl or noa) else
                                   "not named in the Div 07 specs - list the FL# for each assembly on the submittals")})
    rfis += [c["text"] for c in checks if not c["ok"]]
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    rep = {"edition": edition, "source": SRC, "hvhz": hvhz, "roofs": rows, "checks": checks, "rfis": rfis}
    (out / "WIND-ZONES.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    L = ["# WIND ZONES + PRODUCT APPROVAL CHECK", "", f"Internal. ASCE {edition} zone geometry from the measured outline "
         f"and printed T.O.S. heights ({SRC}). The engineer's wind plan governs; nothing here is priced.", "",
         "| Roof | h (ft) | Zone 2 width | Zone 3 L (leg x width) | Zone 2 SF | Zone 3 SF | Field SF | Status |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["status"] == "COMPUTED":
            L.append(f"| {r['section']} | {r['h_ft']} | {r['w2']} ft | {r['leg']} x {r['w3']} ft | {r['z2_sf']:,.0f} | "
                     f"{r['z3_sf']:,.0f} | {r['field_sf']:,.0f} | computed |")
        else:
            L.append(f"| {r['section']} | {r['h_ft'] or '-'} | - | - | - | - | - | not computed: {r['why']} |")
    L += ["", "## Checks", ""] + [f"- {'OK ' if c['ok'] else 'RFI'} {c['id']}: {c['text']}" for c in checks]
    (out / f"INTERNAL-Wind-Zones-{slug}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return {"computed": sum(r["status"] == "COMPUTED" for r in rows), "roofs": len(rows), "hvhz": hvhz, "rfis": rfis}
