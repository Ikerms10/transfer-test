"""
map_assist.py - v1.16 (2026-12-09): help Claude write a takeoff map for a NEW bid set fast.

A real plan set rarely prints "ROOF AREA X - 12,345 SF" tags, so takeoff_run.py needs a takeoff_map.json that
POINTS at things (vector shape ids, printed text). This tool never types a quantity. It finds, for every live
roof-plan sheet:
  - the printed drawing scale
  - every closed vector shape big enough to be a roof (area at scale, perimeter) -> candidate roof sections
  - printed text that a map usually points to: slopes, roof systems, deck, insulation, hatch, drains, gutters,
    coping, crickets, warranty
and for MEP roof plans the equipment tags. It writes:
  MAP-ASSIST.md                - the list above, sheet by sheet
  map_assist/<sheet>.png       - the sheet with every candidate shape outlined and labelled with its id
  takeoff_map.SKELETON.json    - one section per candidate shape (shape pointer for area + length block),
                                 every other field an RFI. Claude reviews the PNG, merges/renames shapes, points
                                 system/slope/deck/insulation at the printed text listed, saves takeoff_map.json.
Usage:  python3 map_assist.py <pdf ...> --out DIR
"""
import math
import argparse, json, re
from pathlib import Path
import pymupdf
import takeoff_run as TR

KEYS = [("slope", r"(\d+(?:\.\d+)?\s*\"?\s*/\s*12\b|\d/\d+\"?\s*PER\s*(?:FT|FOOT)|SLOPE[^\n]{0,40})"),
        ("system", r"(STANDING SEAM|SSMR|TPO|PVC|EPDM|SBS|MODIFIED BIT|BUILT-UP|BUR\b|SHINGLE|TILE|COATING|"
                   r"SIPLAST|CARLISLE|GAF|JOHNS MANVILLE|FIRESTONE|BERRIDGE|SOPREMA|SARNAFIL)"),
        ("deck", r"(METAL DECK|STEEL DECK|CONCRETE DECK|WOOD DECK|PLYWOOD|GYPSUM DECK|TECTUM|DECKING)"),
        ("insulation", r"(POLYISO|ISO\b|LIGHTWEIGHT|LWIC|TAPERED|COVER ?BOARD|R-\d{2})"),
        ("edge/metal", r"(GUTTER|DOWNSPOUT|COPING|DRIP EDGE|FASCIA|GRAVEL STOP|COUNTER ?FLASH|RAKE|RIDGE|EAVE)"),
        ("drains", r"(ROOF DRAIN|OVERFLOW|SCUPPER|\bRD\b|\bOD\b)"),
        ("accessories", r"(HATCH|LADDER|WALKWAY|WALK PAD|SKYLIGHT|CURB|CRICKET|PIPE ?(?:BOOT|PORTAL)|VTR)"),
        ("warranty", r"(\d{2}[- ]YEAR|NDL|WARRANTY)")]


def candidates(D, rec, min_sf=150):
    try:
        fpi, stxt, sbb = D.scale(rec)
    except TR.TakeoffError:
        return None, []
    k = fpi / 72.0
    W, H = rec["W"], rec["H"]
    out = []
    for sid, P in D.shapes(rec).items():
        bb = TR.bbox_of(P)
        if bb[0] > 0.72 * W and bb[1] > 0.72 * H:      # title block
            continue
        if (bb[2] - bb[0]) > 0.9 * W or (bb[3] - bb[1]) > 0.9 * H:   # border / frame
            continue
        a = TR.poly_area(P) * k * k
        if a >= min_sf:
            per = TR.poly_perim(P) * k
            box = 2 * ((bb[2] - bb[0]) + (bb[3] - bb[1])) * k
            # a closed roof outline never runs longer than its bounding box; a longer path is a set of loose lines
            out.append({"id": sid, "sf": round(a), "perim_lf": round(per, 1), "bbox": TR.rnd(bb),
                        "closed": per <= 1.25 * box})
    out.sort(key=lambda c: (not c["closed"], -c["sf"]))   # a closed outline wins over its loose-line twin
    # drop near-duplicates (same outline stroked twice)
    keep = []
    for c in out:
        if not any(abs(c["sf"] - q["sf"]) <= 0.005 * q["sf"] and
                   all(abs(a - b) < 3 for a, b in zip(c["bbox"], q["bbox"])) for q in keep):
            keep.append(c)
    keep.sort(key=lambda c: -c["sf"])
    return stxt, keep[:40]


def text_hits(D, rec):
    hits = {}
    for bb, t in TR.blocks(D, rec):
        u = t.upper()
        for key, rx in KEYS:
            for m in re.finditer(rx, u):
                line = next((l for l in t.split("\n") if m.group(0)[:12].upper() in l.upper()), t)[:90].strip()
                L = hits.setdefault(key, [])
                if line and line not in L and len(L) < 12:
                    L.append(line)
    return hits


def _fresh_page(rec):
    """2.4: a private copy of the sheet to draw on - the cached page in Doc is read again by later steps (drawing on it
    would add our own lines to its drawings)."""
    return pymupdf.open(rec["file"])[rec["page"] - 1]


def render(D, rec, cands, path, zoom=1.2):
    pg = _fresh_page(rec)
    shape = pg.new_shape()
    S = D.shapes(rec)
    for c in cands:      # the real outline (a rotated roof is not its bounding box)
        if not c["closed"]:
            continue                 # loose line sets: label only (joining them draws false diagonals)
        P = S[c["id"]]
        shape.draw_polyline([pymupdf.Point(*q) for q in P] + [pymupdf.Point(*P[0])])
    shape.finish(color=(0.12, 0.21, 0.73), width=1.5)
    shape.commit()
    for c in cands:
        pg.insert_text((c["bbox"][0] + 3, c["bbox"][1] + 12),
                       f"#{c['id']} {c['sf']:,} SF" + ("" if c["closed"] else " (lines)"), fontsize=9,
                       color=(0.85, 0.1, 0.1) if c["closed"] else (0.55, 0.35, 0.0))
    pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).save(str(path))
    # the drawing on the page object is only in memory - the source PDF is never saved


def render_auto(D, rec, rows, path, zoom=1.2):
    """2.4: picture of the roofs auto_roofs found - outline + name + SF, metal blue, membrane orange."""
    pg = _fresh_page(rec)
    for r in rows:
        if r["sheet"] != rec["sheet"]:
            continue
        col = (0.12, 0.21, 0.73) if r["kind"] == "metal" else (0.9, 0.45, 0.0)
        G = r["geom"]
        for P in ([G] if G.geom_type == "Polygon" else list(getattr(G, "geoms", []))):
            if P.geom_type != "Polygon":
                continue
            sh = pg.new_shape()
            sh.draw_polyline([pymupdf.Point(*q) for q in P.exterior.coords])
            sh.finish(color=col, width=2.2); sh.commit()
        c = G.representative_point()
        lab = f"{r['name'].split(' ')[0]} {r.get('sf_resolved', r['sf']):,} SF" if isinstance(r.get('sf_resolved', r['sf']), (int, float)) \
            else f"{r['name'].split(' ')[0]} ?"
        box = pymupdf.Rect(c.x - 4, c.y - 15, c.x + 8.5 * len(lab), c.y + 5)
        pg.draw_rect(box, color=col, fill=(1, 1, 1), width=1.2)
        pg.insert_text((c.x, c.y), lab, fontsize=14, color=col)
    pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).save(str(path))


def skeleton(plans):
    secs, lengths = [], None
    for sheet, stxt, cands in plans:
        if not cands:
            continue
        top = cands[:16]   
        if lengths is None:
            lengths = {"sheet": sheet, "scale": stxt, "sections": {}}
        for i, c in enumerate(top, 1):
            name = f"R{len(secs) + 1} (shape {c['id']} on {sheet}) - RENAME"
            f = {"plan_sf": {"shape": {"sheet": sheet, "ids": [c["id"]], "scale": stxt}}}
            for fld in TR.REQUIRED:
                if fld != "plan_sf":
                    f[fld] = {"rfi": "POINT ME: printed text / shape / legend count - or leave as RFI"}
            secs.append({"name": name, "fields": f})
            if sheet == lengths["sheet"]:
                lengths["sections"][name] = [c["id"]]
    M = {"_about": "SKELETON from map_assist.py - Claude reviews map_assist/*.png, merges shapes that are one roof, "
                   "drops shapes that are not roof, renames sections, points system/slope/deck/insulation at the "
                   "printed text in MAP-ASSIST.md. Never type a quantity here.",
         "sections": secs, "rfis": []}
    if lengths and lengths["sections"]:
        M["lengths"] = lengths
    return M


def draft(sk, hits_by_sheet):
    """1.31: first-draft map for the estimator to CONFIRM (never used by new_job on its own). Fills system / deck only
    where the sheet names exactly one choice; everything else stays a POINT ME RFI. Pointers only, no quantity."""
    import copy as _c
    from verify_bid import system_key
    M = _c.deepcopy(sk)
    M["_about"] = ("DRAFT from map_assist.draft (1.31) - unconfirmed. The estimator checks map_assist/*.png, merges / drops "
                   "shapes, renames roofs, then saves it as takeoff_map.json. Filled only where the sheet names one choice.")
    M["_draft"] = True
    filled = 0
    for sec in M["sections"]:
        f = sec["fields"]; sheet = f["plan_sf"]["shape"]["sheet"]; H = hits_by_sheet.get(sheet, {})
        sysl = {}
        for line in H.get("system", []):
            k = system_key(line)
            if k and "?" not in k:
                sysl.setdefault(k, line)
        if len(sysl) == 1 and "rfi" in f.get("system", {}):
            k, line = next(iter(sysl.items()))
            f["system"] = {"label": k, "evidence": [{"sheet": sheet, "find": line[:60]}], "note": "DRAFT - only system named on the sheet"}
            filled += 1
        elif len(sysl) > 1 and "rfi" in f.get("system", {}):
            f["system"]["rfi"] = "POINT ME: sheet names several systems: " + " | ".join(sysl)
        decks = {re.search(KEYS[2][1], d).group(1): d for d in H.get("deck", []) if re.search(KEYS[2][1], d)}
        if len(decks) == 1 and "rfi" in f.get("deck", {}):
            d, line = next(iter(decks.items()))
            f["deck"] = {"label": d.lower(), "evidence": [{"sheet": sheet, "find": line[:60]}], "note": "DRAFT - only deck named"}
            filled += 1
    return M, filled


def score(draft_map, confirmed):
    """How close the draft is to a confirmed map: roofs whose outline shape is among the draft's candidates, and
    systems the draft filled that agree with the confirmed label."""
    from verify_bid import system_key
    dshape = {}
    for s in draft_map["sections"]:
        sh = s["fields"]["plan_sf"].get("shape") or {}
        for i in sh.get("ids", []):
            dshape[(sh.get("sheet"), str(i))] = s
    hit, sysok, sysn, rows = 0, 0, 0, []
    for s in confirmed["sections"]:
        sh = s["fields"].get("plan_sf", {}).get("shape") or {}
        ids = [str(i) for i in sh.get("ids", [])]
        found = [dshape[(sh.get("sheet"), i)] for i in ids if (sh.get("sheet"), i) in dshape]
        hit += bool(found)
        cl = (s["fields"].get("system") or {}).get("label")
        dl = (found[0]["fields"].get("system") or {}).get("label") if found else None
        if dl:
            sysn += 1
            sysok += bool(cl) and (system_key(cl) or cl).split("-")[0] == (system_key(dl) or dl).split("-")[0]
        rows.append((s["name"], ",".join(ids) or "-", "yes" if found else "no", cl or "-", dl or "RFI"))
    return {"roofs": len(confirmed["sections"]), "outline_found": hit, "system_filled": sysn, "system_agree": sysok,
            "rows": rows}


# ---------------------------------------------------------------- 2.4 automatic roof finder (drawing truth, no typing)
GRID_RX = re.compile(r"^(?:[A-Z](?:\.\d)?|\d{1,2}(?:\.\d)?)$")


def _same(g, h, k):
    return abs(g.area - h.area) <= 0.005 * max(h.area, 1e-9) and all(abs(a - b) < 3 for a, b in zip(g.bounds, h.bounds))


def _line_segments(page):
    """All straight drawn line segments on the page as a numpy array (x1, y1, x2, y2)."""
    import numpy as np
    out = [(it[1].x, it[1].y, it[2].x, it[2].y) for d in page.get_drawings() for it in d["items"] if it[0] == "l"]
    return np.array(out, dtype=float).reshape(-1, 4)


def _grid_support(segs, info):
    """Share of the cover edge along which a drawn line runs parallel to it at the grid line's offset (0..1)."""
    import numpy as np
    x1, y1, x2, y2 = info["edge"]
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 1 or not len(segs):
        return 0.0
    u = np.array([(x2 - x1) / L, (y2 - y1) / L]); n = np.array([-u[1], u[0]])
    gb = info["grid_bbox"]; g = np.array([(gb[0] + gb[2]) / 2 - x1, (gb[1] + gb[3]) / 2 - y1])
    off = g @ n
    A = segs[:, :2] - (x1, y1); B = segs[:, 2:] - (x1, y1)
    d = B - A; ln = np.hypot(d[:, 0], d[:, 1])
    ok = ln >= 1
    par = np.abs((d @ u)[ok] / ln[ok]) >= 0.999
    A, B = A[ok][par], B[ok][par]
    at = (np.abs(A @ n - off) <= 0.6) & (np.abs(B @ n - off) <= 0.6)
    ta, tb = A[at] @ u, B[at] @ u
    lo, hi = np.minimum(ta, tb).clip(0, L), np.maximum(ta, tb).clip(0, L)
    iv = sorted(zip(lo, hi)); tot, cur = 0.0, None
    for a, b in iv:                       # union of covered intervals (dashes and duplicates counted once)
        if cur is None or a > cur[1]:
            if cur: tot += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    if cur:
        tot += cur[1] - cur[0]
    return tot / L


def auto_roofs(D, rec, min_sf=150.0):
    """2.4: find every roof on a roof plan from the drawing itself and say how it would be located - never a typed number.
      metal roofs    = standing-seam hatch fields (geom.seam_extents); located by the drawn closed shapes that lie inside
                       the field (greedy cover, duplicates dropped) -> a "shape" locator
      membrane roofs = shaded fills of one colour merged into clusters (geom.close) that touch the building (another
                       roof) or are >= 2,000 SF; isolated swatches (legend chips) are dropped -> a "region" locator;
                       where the cluster meets a metal roof, the strip hidden under that roof's overhang is proposed to
                       the nearest printed grid line (geom.extend_under, <= 15 ft) - FIELD-VERIFY
    Returns [{"kind", "sf", "loc", "coverage", "confidence", "why"}] sorted by area."""
    try:
        fpi, stxt, _ = D.scale(rec)
    except TR.TakeoffError:
        return []
    import geom as GM, auto_measure as AM
    k = fpi / 72.0; W, H = rec["W"], rec["H"]
    dr = AM._drawings(D.pg(rec))
    shp = {}
    for sid in D.shapes(rec):
        try:
            g = D.geom(rec, sid)
        except Exception:
            continue
        if g.is_empty or g.area * k * k < 10:
            continue
        bb = g.bounds
        if (bb[2] - bb[0]) > 0.9 * W or (bb[3] - bb[1]) > 0.9 * H or (bb[0] > 0.72 * W and bb[1] > 0.72 * H):
            continue
        shp[str(sid)] = g
    out, metal_geoms = [], []
    for f in sorted(GM.seam_extents(dr, k), key=lambda f: -f["geom"].area):
        F = f["geom"]
        if F.area * k * k < min_sf:
            continue
        inside = sorted(((sid, g) for sid, g in shp.items() if g.intersection(F).area >= 0.9 * g.area), key=lambda x: -x[1].area)
        pick, U = [], None
        for sid, g in inside:
            if any(_same(g, shp[q], k) for q in pick):
                continue
            new = g.area if U is None else g.difference(U).area
            if new >= 0.5 * g.area:
                pick.append(sid); U = g if U is None else GM.unary_union([U, g])
        if not pick:
            continue
        # overhang / eave strips drawn as their own small shapes poke past the hatch (seams stop at the wall line):
        # take a shape that is >= 60% inside the field, touches what is already picked and adds mostly new area
        for sid, g in sorted(shp.items(), key=lambda x: -x[1].area):
            if sid in pick or g.area > 0.15 * U.area or g.distance(U) > 1.0:
                continue
            if g.intersection(F).area < 0.6 * g.area or any(_same(g, shp[q], k) for q in pick):
                continue
            if g.difference(U).area >= 0.5 * g.area:
                pick.append(sid); U = GM.unary_union([U, g])
        cov = U.intersection(F).area / F.area
        over = U.area / F.area
        conf = "high" if cov >= 0.97 and over <= 1.03 else ("medium" if cov >= 0.9 else "low")
        metal_geoms.append((pick, U))
        out.append({"kind": "metal", "sf": round(U.area * k * k), "geom": U,
                    "loc": {"shape": {"sheet": rec["sheet"], "ids": pick, "scale": stxt}},
                    "coverage": round(cov, 3), "confidence": conf,
                    "why": f"standing-seam hatch field {F.area * k * k:,.0f} SF ({f['lines']} seams at {f['spacing_in']} in); "
                           f"{len(pick)} drawn shape(s) cover {cov:.1%} of it"})
    metalU = GM.unary_union([u for _, u in metal_geoms]) if metal_geoms else None
    from collections import defaultdict
    byc = defaultdict(list)
    for d in dr:
        fl = d.get("fill")
        if not fl or min(fl) > 0.97:
            continue
        try:
            g = GM.shape_geom(d)
        except Exception:
            continue
        if g.is_empty or g.area * k * k < 20:
            continue
        if metalU is not None and metalU.buffer(1.0).contains(g.representative_point()):
            continue
        byc[tuple(round(c, 2) for c in fl)].append((str(d["seqno"]), g))
    clusters = []
    for col, items in byc.items():
        U = GM.close(GM.unary_union([g for _, g in items]), 2.0)
        for part in getattr(U, "geoms", [U]):
            if part.area * k * k < min_sf:
                continue
            ids = [sid for sid, g in items if part.buffer(1.0).contains(g.representative_point())]
            clusters.append({"geom": part, "ids": ids, "color": col})
    keep, changed = [], True
    roofs_now = [u for _, u in metal_geoms]
    while changed:
        changed = False
        for c in clusters:
            if c in keep:
                continue
            big = c["geom"].area * k * k >= 2000
            touch = any(c["geom"].distance(r) <= 5.0 for r in roofs_now)
            if big or touch:
                keep.append(c); roofs_now.append(c["geom"]); changed = True
    # a small fill cluster lying inside a bigger membrane roof's outline (equipment pad, walkway, cricket shading in
    # another colour) is part of that roof, not a roof of its own
    from shapely.geometry import Polygon as _P
    keep.sort(key=lambda c: -c["geom"].area)
    merged = []
    for c in keep:
        host = next((h for h in merged if c["geom"].area * k * k < 2000 and
                     _P(h["geom"].exterior).buffer(2.0).contains(c["geom"].representative_point())), None)
        if host is None:
            merged.append(dict(c, ids=list(c["ids"])))
        else:
            host["ids"] += [i for i in c["ids"] if i not in host["ids"]]
            host["geom"] = GM.close(GM.unary_union([host["geom"], c["geom"]]), 2.0)
            if host["geom"].geom_type != "Polygon":
                host["geom"] = max(host["geom"].geoms, key=lambda q: q.area)
    keep = merged
    segs = _line_segments(D.pg(rec))
    words = [w for w in D.pg(rec).get_text("words") if GRID_RX.match(w[4])]
    labels = sorted({w[4] for w in words})
    for c in keep:
        ext, notes = [], []
        for pick, MU in metal_geoms:
            if c["geom"].distance(MU) > 3.5:
                continue
            best = None
            for lab in labels:
                strip, info = GM.extend_under(c["geom"], MU, D.pg(rec), lab, k=k)
                if strip is None or info["offset_pt"] * k < 0.5:
                    continue
                # the grid line must really be drawn there: a line parallel to the edge at that offset along >= 30%
                # of the edge (a bubble of a perpendicular grid only lines up by accident)
                if _grid_support(segs, info) < 0.3:
                    continue
                if best is None or info["offset_pt"] < best[1]["offset_pt"]:
                    best = (lab, info, strip)
            if best:
                ext.append({"cover": pick, "grid": best[0]})
                notes.append(f"+{best[2].area * k * k:,.0f} SF under the roof of shapes {'+'.join(pick)} to grid {best[0]}")
        G = c["geom"]
        loc = {"region": {"sheet": rec["sheet"], "fills": c["ids"], "close_pt": 2.0, "scale": stxt}}
        if ext:
            loc["region"]["extend_under"] = ext
        out.append({"kind": "membrane", "sf": round(G.area * k * k), "geom": G, "loc": loc, "coverage": 1.0,
                    "confidence": "medium" if ext else "high",
                    "why": f"{len(c['ids'])} shaded fill(s) of one colour joined into one roof, {G.area * k * k:,.0f} SF visible"
                           + (f"; hidden strip proposed: {'; '.join(notes)} (FIELD-VERIFY)" if notes else "")})
    out.sort(key=lambda r: -r["sf"])
    return out


def auto_map(D, plans_recs, hits_by_sheet):
    """2.4: a takeoff-map DRAFT whose roofs come from auto_roofs (locators only) and whose system is filled where the
    sheet names exactly one system of that kind (metal vs membrane). Everything else stays a POINT ME RFI."""
    from verify_bid import system_key
    secs, rows = [], []
    for rec in plans_recs:
        H = hits_by_sheet.get(rec["sheet"], {})
        keys = {}
        for line in H.get("system", []):
            kk = system_key(line)
            if kk and "?" not in kk:
                keys.setdefault(kk, line)
        metal = {kk: v for kk, v in keys.items() if kk.startswith(("SSMR", "METAL"))}
        memb = {kk: v for kk, v in keys.items() if kk not in metal and not kk.startswith(("SHINGLE", "TILE"))}
        decks = {re.search(KEYS[2][1], d).group(1): d for d in H.get("deck", []) if re.search(KEYS[2][1], d)}
        for r in auto_roofs(D, rec):
            n = len(secs) + 1
            name = f"R{n} {'Metal' if r['kind'] == 'metal' else 'Membrane'} roof ({rec['sheet']}) - RENAME"
            f = {"plan_sf": dict(r["loc"], note=f"AUTO ({r['confidence']}): {r['why']}")}
            pool = metal if r["kind"] == "metal" else memb
            if len(pool) == 1:
                kk, line = next(iter(pool.items()))
                f["system"] = {"label": kk, "evidence": [{"sheet": rec["sheet"], "find": line[:60]}],
                               "note": f"AUTO - the only {r['kind']} system named on the sheet"}
            if len(decks) == 1:
                d, line = next(iter(decks.items()))
                f["deck"] = {"label": d.lower(), "evidence": [{"sheet": rec["sheet"], "find": line[:60]}],
                             "note": "AUTO - the only deck named on the sheet"}
            for fld in TR.REQUIRED:
                if fld not in f:
                    f[fld] = {"rfi": "POINT ME: printed text / shape / legend count - or leave as RFI"}
            secs.append({"name": name, "fields": f})
            rows.append({"name": name, "kind": r["kind"], "sf": r["sf"], "confidence": r["confidence"],
                         "system": (f["system"].get("label") if "label" in f["system"] else "RFI"), "why": r["why"],
                         "geom": r["geom"], "sheet": rec["sheet"]})
    M = {"_about": "AUTO DRAFT (map_assist 2.4): every roof found from the drawing (seam hatch / shaded fills), located by "
                   "drawn shape ids - no typed number. The estimator confirms names, slopes, lengths and the hidden strips, "
                   "then saves it as takeoff_map.json.", "_draft": True, "sections": secs, "rfis": []}
    return M, rows


def match(rows, confirmed_geoms):
    """Pair auto roofs with confirmed roofs by overlap (IoU) -> [(confirmed name, confirmed SF, auto name, auto SF, IoU)]."""
    res = []
    for name, (sf, G) in confirmed_geoms.items():
        best = max(rows, key=lambda r: (r["geom"].intersection(G).area / max(r["geom"].union(G).area, 1e-9)), default=None)
        iou = best["geom"].intersection(G).area / max(best["geom"].union(G).area, 1e-9) if best else 0
        res.append((name, sf, best["name"] if best and iou > 0.5 else None, best["sf"] if best and iou > 0.5 else None, round(iou, 3)))
    return res


def score_auto(pdfs, auto_M, confirmed_M, D=None):
    """2.4: re-measure the AUTO map and a confirmed map from their locators and pair the roofs by overlap.
    -> [(confirmed name, confirmed SF, auto name or None, auto SF, IoU)]."""
    import geom as GM
    if D is None:
        pages, _ = TR.index(pdfs); D = TR.Doc(pages)

    def geoms(M):
        out = {}
        for sec in M["sections"]:
            loc = {kk: x for kk, x in sec["fields"]["plan_sf"].items() if kk != "note"}
            if "rfi" in loc:
                continue
            v = TR.resolve(D, loc); o = v.get("outline")
            if o:
                out[sec["name"]] = (v["value"], GM.unary_union([GM.Polygon(r).buffer(0) for r in o["rings"]]))
        return out
    A = geoms(auto_M)
    rows = [{"name": n, "sf": sf, "geom": g} for n, (sf, g) in A.items()]
    return match(rows, geoms(confirmed_M))


def run(pdfs, out):
    out = Path(out); (out / "map_assist").mkdir(parents=True, exist_ok=True)
    pages, order = TR.index(pdfs)
    D = TR.Doc(pages)
    md = ["# MAP ASSIST - pointers for the takeoff map (no quantities typed)", "",
          f"{len(pdfs)} files, {len(pages)} pages; {sum(1 for p in pages if p['superseded_by'])} superseded sheets "
          "(older date lost to a newer sheet with the same number).", "",
          "| # | Step | Sheet | File | Page |", "|---|---|---|---|---|"]
    for i, p in enumerate(order[:60], 1):
        md.append(f"| {i} | {TR.ORDER_LABEL[p['cls']]} | {p['sheet']} | {Path(p['file']).name} | {p['page']} |")
    plans, hits_by_sheet = [], {}
    for rec in [p for p in order if p["cls"] == "roof_plan"]:
        stxt, cands = candidates(D, rec)
        md += ["", f"## Roof plan {rec['sheet']} ({Path(rec['file']).name} p.{rec['page']})",
               f"Scale: {stxt or 'NOT PRINTED -> areas cannot be measured; point plan_sf at printed numbers or RFI'}"]
        if cands:
            md += ["", "| Shape id | Area SF (at scale) | Perimeter LF | Outline | bbox (PDF points) |", "|---|---|---|---|---|"]
            md += [f"| {c['id']} | {c['sf']:,} | {c['perim_lf']:,} | {'closed' if c['closed'] else 'loose lines (label only)'}"
                   f" | {c['bbox']} |" for c in cands]
            png = out / "map_assist" / f"{rec['sheet']}.png"
            render(D, rec, cands, png)
            md.append(f"\nPicture: map_assist/{png.name}")
        th = text_hits(D, rec); hits_by_sheet[rec["sheet"]] = th
        for k, L in th.items():
            md.append(f"\n**{k}:** " + " · ".join(f"`{x}`" for x in L))
        plans.append((rec["sheet"], stxt, cands))
    for rec in [p for p in order if p["cls"] == "mep"][:6]:
        md += ["", f"## MEP {rec['sheet']} - equipment tags (use equip_count kind curb / support)"]
        tags = sorted({m.group(0) for _, t in TR.blocks(D, rec)
                       for m in re.finditer(r"\b(RTU|AHU|EF|ERV|DOAS|CU|HP|ACCU|MAU|VTR)-?\d{1,2}\b", t.upper())})
        md.append(", ".join(tags) if tags else "(none found)")
    if not plans:
        md += ["", "**No roof plan sheet found.** Check the set has drawings (not only the spec book)."]
    (out / "HITS.json").write_text(json.dumps(hits_by_sheet, indent=1), encoding="utf-8")   # 2.5: printed text per sheet
    sk = skeleton(plans)
    (out / "takeoff_map.SKELETON.json").write_text(json.dumps(sk, indent=1), encoding="utf-8")
    dm, nfill = draft(sk, hits_by_sheet)   # 1.31: draft for the estimator to confirm (never used automatically)
    (out / "takeoff_map.DRAFT.json").write_text(json.dumps(dm, indent=1), encoding="utf-8")
    md += ["", f"Draft map: takeoff_map.DRAFT.json ({nfill} system / deck pointers filled where the sheet names one choice) - "
               "confirm shapes and names, then save as takeoff_map.json."]
    # 2.4: automatic roof map - every roof found from the drawing (seam hatch / shaded fills), located by drawn ids
    recs = [p for p in order if p["cls"] == "roof_plan"]
    try:
        AMAP, rows = auto_map(D, recs, hits_by_sheet)
    except Exception as e:      # never block the assist step; the manual skeleton is still there
        AMAP, rows = None, []
        md += ["", f"Automatic roof map failed ({type(e).__name__}: {e}) - use the skeleton."]
    auto_ok = 0
    if rows:
        md += ["", "## Automatic roof map (2.4) - START HERE", "",
               "Each roof below was found on the drawing and is located by drawn shape ids (no typed number). The SF is "
               "what the engine re-measures from that locator. Confirm names, slopes and lengths; check hidden strips "
               "(FIELD-VERIFY); save as takeoff_map.json.", "",
               "| Roof | Kind | SF (re-measured) | Confidence | System | How it was found |", "|---|---|---|---|---|---|"]
        for sec, r in zip(AMAP["sections"], rows):
            try:
                v = TR.resolve(D, {kk: x for kk, x in sec["fields"]["plan_sf"].items() if kk != "note"})
                sf = v["value"]; auto_ok += 1
            except Exception as e:
                sf = f"NOT RE-MEASURED ({type(e).__name__})"
                sec["fields"]["plan_sf"] = {"rfi": f"POINT ME: auto locator failed to re-measure ({e})"[:160]}
            r["sf_resolved"] = sf
            md.append(f"| {r['name']} | {r['kind']} | {sf:,} | {r['confidence']} | {r['system']} | {r['why']} |"
                      if isinstance(sf, (int, float)) else
                      f"| {r['name']} | {r['kind']} | {sf} | low | {r['system']} | {r['why']} |")
        for rec in recs:
            png = out / "map_assist" / f"{rec['sheet']}-AUTO.png"
            try:
                render_auto(D, rec, rows, png)
                md.append(f"\nPicture: map_assist/{png.name}")
            except Exception:
                pass
        AMAP["_rows"] = [{k: r.get(k) for k in ("name", "kind", "confidence", "system", "why", "sheet")} |
                         {"sf": r.get("sf_resolved")} for r in rows]   # 2.5: roof review in the office reads these
        (out / "takeoff_map.AUTO.json").write_text(json.dumps(AMAP, indent=1), encoding="utf-8")
        md += ["", f"Automatic map: takeoff_map.AUTO.json ({auto_ok} of {len(rows)} roofs re-measured from their locator)."]
    (out / "MAP-ASSIST.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return {"roof_plans": [p[0] for p in plans], "candidates": sum(len(p[2]) for p in plans), "draft_filled": nfill,
            "skeleton_sections": len(sk["sections"]), "auto_roofs": len(rows), "auto_remeasured": auto_ok,
            "auto_sf": [r.get("sf_resolved") for r in rows], "md": str(out / "MAP-ASSIST.md")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("pdfs", nargs="+"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(json.dumps(run(a.pdfs, a.out), indent=1))
