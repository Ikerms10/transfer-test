#!/usr/bin/env python3
"""auto_measure.py — AUTOMATIC COUNTS, LENGTHS AND OCR (v1.9 · Master Prompt 4 · Phase 2).

Used by takeoff_run.py (locators auto_count / equip_count / auto_lengths) and plan_intake.py (OCR of scanned pages).

  legend(page)            -> the plan legend: each row's roof item, abbreviation tag, drawn symbol and line style
  count_item(page, item)  -> every occurrence of that item on the plan: drawn symbol (same shape as the legend's) or
                             tag text (legend abbreviation), each with bbox + confidence
  equipment(page)         -> unique rooftop equipment tags (RTU-1, EF-1 ...) on a (mechanical) roof plan
  edges(page, polys, k)   -> every outline edge of each roof section, measured x drawing scale and classified
                             gutter / shared-wall / parapet (legend line style or note) / edge, each with confidence
  ocr_page(pdf, page)     -> words + bbox (PDF points) + confidence from Tesseract for scanned / raster pages

CONFIDENCE (every count and length carries one):
  high   = drawn symbol identical to the legend symbol, or a standalone legend tag; length of a drawn line x printed scale
           with an unambiguous type (legend line style, >= 2 downspout tags on the edge)
  medium = printed "TYP. N" counts, unique equipment tags, edges typed by a general note or by adjacency (wall)
           -> counted, with a FIELD-VERIFY note
  low    = weak evidence (one downspout tag near an edge, OCR word confidence < 60, no legend) -> NOT counted, becomes an RFI
"""
import math
import re
from pathlib import Path

import pymupdf

try:
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
except ImportError:  # lengths need shapely; counts and OCR do not
    Polygon = None

ITEMS = [  # legend description -> roof item key (first match wins)
    (r"OVERFLOW", "overflow_drain"), (r"ROOF\s*DRAIN|\bDRAIN\b", "drain"), (r"SCUPPER", "scupper"),
    (r"DOWNSPOUT|\bD\.?S\.?\b", "downspout"), (r"HATCH", "hatch"), (r"SKYLIGHT", "skylight"),
    (r"CURB|ROOF\s*TOP\s*UNIT|\bRTU\b", "curb"), (r"PIPE|VENT\s*STACK|\bVTR\b|PENETRATION", "pipe"),
    (r"WALK", "walkway"), (r"PARAPET|COPING", "coping"), (r"GUTTER", "gutter"),
    (r"WALL\s*FLASH|BASE\s*FLASH", "wall_flash"), (r"ROOF\s*EDGE|EDGE\s*METAL|FASCIA|DRIP", "edge"),
]
LINE_ITEMS = {"coping", "gutter", "wall_flash", "edge"}
EQUIP = r"^(RTU|AHU|EF|ERV|DOAS|MAU|ACCU|CU|HP|SS|EX|GRV)-?\d+[A-Z]?$"
CURB_EQUIP = {"RTU", "AHU", "EF", "ERV", "DOAS", "MAU", "EX", "GRV"}     # set on curbs
SUPPORT_EQUIP = {"CU", "ACCU", "HP", "SS"}                                # set on equipment supports


def norm_tag(t):
    return re.sub(r"[().\s\-]", "", t.upper())


def item_of(text):
    T = text.upper()
    for rx, key in ITEMS:
        if re.search(rx, T):
            return key
    return None


def _style(d):
    return (round(d.get("width") or 0, 2), d.get("dashes") or "", tuple(round(c, 2) for c in (d.get("color") or ())))


def _sig(d):
    r = d["rect"]
    return ("".join(it[0] for it in d["items"]), round(r.width), round(r.height))


# v1.14: one text extraction + one drawings read per page, shared by legend / count / edges / title strip
# (the same page used to be re-parsed 5-10 times per run). Small LRU so big sets do not hold every page.
_CACHE = {}


def _key(page):
    return (getattr(page.parent, "name", id(page.parent)), page.number, id(page))


def _cached(page, kind, make):
    k = _key(page) + (kind,)
    hit = _CACHE.get(k)
    if hit is None or hit[0] is not page:   # the entry holds the page itself, so a reused id can never match
        if len(_CACHE) > 24:
            _CACHE.pop(next(iter(_CACHE)))
        hit = _CACHE[k] = (page, make())
    return hit[1]


def _tp(page):
    return _cached(page, "tp", page.get_textpage)


def _drawings(page):
    return _cached(page, "dr", page.get_drawings)


def _words(page):
    return _cached(page, "words", lambda: page.get_text("words", textpage=_tp(page)))


def _blocks_wordcount(page):
    n = {}
    for w in _words(page):
        n[w[5]] = n.get(w[5], 0) + 1
    return n


# ------------------------------------------------------------------ legend
def legend(page):
    """Find 'LEGEND' headings and read each row: item, abbreviation tag, drawn symbol signature, line style."""
    W, H = page.rect.width, page.rect.height
    words = _words(page)
    drawings = _drawings(page)
    out = []
    for h in [w for w in words if "LEGEND" in w[4].upper()]:
        hb = pymupdf.Rect(h[:4])
        # heading box (a drawn rect/quad around the heading) gives the table width
        hc = pymupdf.Point((hb.x0 + hb.x1) / 2, (hb.y0 + hb.y1) / 2)
        boxes = [d["rect"] for d in drawings if d["rect"].contains(hc) and hb.width < d["rect"].width < 0.4 * W and 8 < d["rect"].height < 60]
        if boxes:
            hbox = min(boxes, key=lambda r: r.width * r.height)
            x0, x1, ytop = hbox.x0, hbox.x1, hbox.y1
            vert = [d["rect"] for d in drawings if abs(d["rect"].x0 - x0) < 2 and d["rect"].width < 2 and abs(d["rect"].y0 - ytop) < 4]
            ybot = max((r.y1 for r in vert), default=ytop + 0.2 * H)
        else:
            x0, x1, ytop, ybot = hb.x0 - 150, hb.x1 + 450, hb.y1, hb.y1 + 0.2 * H
        region = pymupdf.Rect(x0, hb.y0 - 2, x1, ybot + 2)
        inner = [d for d in drawings if region.contains(d["rect"])]
        vlines = sorted({round(d["rect"].x0) for d in inner if d["rect"].width < 2 and d["rect"].height > 0.5 * (ybot - ytop)
                         and x0 + 5 < d["rect"].x0 < x1 - 5})
        hlines = sorted({round(d["rect"].y0) for d in inner if d["rect"].height < 2 and d["rect"].width > 0.8 * (x1 - x0)})
        col = vlines[0] if vlines else None
        rows = []
        if len(hlines) >= 2:
            ys = [ytop] + [y for y in hlines if y > ytop + 3] + [ybot]
            rows = [(a, b) for a, b in zip(ys, ys[1:]) if b - a > 6]
        else:   # no grid: one row per text line
            lines = sorted({round((w[1] + w[3]) / 2) for w in words if region.contains(pymupdf.Rect(w[:4])) and w[1] > ytop})
            rows = [(y - 6, y + 6) for y in lines]
        for (ya, yb) in rows:
            rw = [w for w in words if x0 <= w[0] <= x1 and ya - 1 <= (w[1] + w[3]) / 2 <= yb + 1]
            if not rw:
                continue
            rw.sort(key=lambda w: (round(w[1] / 4), w[0]))
            if col is None:   # split on the first big x gap
                xs = sorted(rw, key=lambda w: w[0]); col_x = None
                for a, b in zip(xs, xs[1:]):
                    if b[0] - a[2] > 14:
                        col_x = b[0] - 1; break
            else:
                col_x = col
            left = [w for w in rw if col_x and w[2] <= col_x + 1]
            right = [w for w in rw if not col_x or w[0] >= col_x - 1]
            desc = " ".join(w[4] for w in right)
            key = item_of(desc)
            if not key:
                continue
            abbr = " ".join(w[4] for w in left) if left and len(left) <= 2 else None
            lim = col_x if col_x else min(w[0] for w in right)
            sym = [d for d in inner if d["rect"].x1 <= lim + 1 and d["rect"].x0 >= x0 + 1 and ya <= (d["rect"].y0 + d["rect"].y1) / 2 <= yb
                   and d["rect"].width < 80 and not (d["rect"].width < 2 and d["rect"].height > 20)]
            e = {"item": key, "label": desc, "abbr": abbr, "row_bbox": [x0, ya, x1, yb], "symbol": None, "line_style": None}
            if sym:
                lines_only = all(set(it[0] for it in d["items"]) <= {"l"} for d in sym)
                ur = pymupdf.Rect(sym[0]["rect"])
                for d in sym[1:]:
                    ur |= d["rect"]
                if lines_only and ur.height < 4 and ur.width >= 15:
                    e["line_style"] = _style(max(sym, key=lambda d: d["rect"].width))
                elif ur.width >= 4 and ur.height >= 4 and not abbr:   # a real drawn symbol (not a stray tick)
                    sym.sort(key=lambda d: -d["rect"].width * d["rect"].height)
                    c0 = ((sym[0]["rect"].x0 + sym[0]["rect"].x1) / 2, (sym[0]["rect"].y0 + sym[0]["rect"].y1) / 2)
                    e["symbol"] = [_sig(d) for d in sym]
                    e["symbol_offsets"] = [((d["rect"].x0 + d["rect"].x1) / 2 - c0[0], (d["rect"].y0 + d["rect"].y1) / 2 - c0[1])
                                           for d in sym]
                e["symbol_bbox"] = [ur.x0, ur.y0, ur.x1, ur.y1]
            out.append(e)
        out.append({"item": "_region", "bbox": [region.x0, region.y0, region.x1, region.y1]})
    return out


def legend_regions(leg):
    return [pymupdf.Rect(e["bbox"]) for e in leg if e["item"] == "_region"]


def title_strip(page):
    """Title block area: from the sheet-number span (largest sheet-like span, bottom-right) to the right edge."""
    W, H = page.rect.width, page.rect.height
    best = None
    for b in _cached(page, "dict", lambda: page.get_text("dict", textpage=_tp(page)))["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                t = s["text"].strip()
                if re.fullmatch(r"[A-Z]{1,2}-?\d{2,3}(?:\.\d{1,2})?[A-Z]?", t) and s["bbox"][0] > 0.72 * W \
                        and s["bbox"][1] > 0.72 * H and (best is None or s["size"] > best[0]):
                    best = (s["size"], s["bbox"])
    if not best:
        return pymupdf.Rect(0.9 * W, 0.8 * H, W, H)
    bb = best[1]
    return pymupdf.Rect(bb[0] - 60, bb[1] - 0.15 * H, W, H)


# ------------------------------------------------------------------ counts
def count_item(page, item, leg=None, region=None, exclude=()):
    """Occurrences of a legend item on the plan. Returns (hits, how). Each hit: bbox, conf, evidence, n."""
    leg = leg if leg is not None else legend(page)
    regs = legend_regions(leg) + [pymupdf.Rect(x) for x in exclude]
    tb = title_strip(page)
    def ok(r):
        r = pymupdf.Rect(r)
        c = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        if any(g.contains(c) for g in regs) or tb.contains(c):
            return False
        return region is None or pymupdf.Rect(region).contains(c)
    entries = [e for e in leg if e["item"] == item]
    hits = []
    for e in entries:
        if e.get("symbol"):
            # drawn symbol: the legend's WHOLE group (every part, same type + size, same relative position)
            ds = [d for d in _drawings(page) if ok(d["rect"])]
            for m in _group_matches(ds, e):
                hits.append({"bbox": m, "conf": "high", "n": 1,
                             "evidence": f"symbol = legend '{e['label'][:40]}' ({len(e['symbol'])}-part, "
                                         f"{e['symbol'][0][1]}x{e['symbol'][0][2]} pt)"})
            # a match that is only a PART of another legend symbol (e.g. the inner ring of an overflow drain) is not one
            bigger = [pymupdf.Rect(b) for o in leg if o is not e and o.get("symbol") and
                      o["symbol"][0][1] * o["symbol"][0][2] > e["symbol"][0][1] * e["symbol"][0][2]
                      for b in _group_matches(ds, o)]
            hits = [h for h in hits if not any(B_.contains(pymupdf.Rect(h["bbox"]).tl) and B_.contains(pymupdf.Rect(h["bbox"]).br)
                                               for B_ in bigger)]
        if e.get("abbr") and not e.get("symbol"):
            want = norm_tag(e["abbr"])
            bw = _blocks_wordcount(page)
            for w in _words(page):
                if norm_tag(w[4]) == want and ok(w[:4]):
                    standalone = bw.get(w[5], 0) <= 3
                    hits.append({"bbox": list(w[:4]), "conf": "high" if standalone else "low", "n": 1,
                                 "evidence": f"tag {w[4]!r} = legend '{e['abbr']} {e['label'][:40]}'"
                                             + ("" if standalone else " (inside a note - not counted)")})
    how = "legend" if entries else None
    return hits, how


def _group_matches(ds, e, tol=1.5):
    first = e["symbol"][0]
    rest = list(zip(e["symbol"][1:], e.get("symbol_offsets", [(0, 0)] * len(e["symbol"]))[1:]))
    cent = [((d["rect"].x0 + d["rect"].x1) / 2, (d["rect"].y0 + d["rect"].y1) / 2, _sig(d), d["rect"]) for d in ds]
    out = []
    for cx, cy, sg, r in cent:
        if sg != first:
            continue
        if all(any(s2 == sg2 and abs(x2 - cx - ox) <= tol and abs(y2 - cy - oy) <= tol for x2, y2, s2, _ in cent)
               for (sg2, (ox, oy)) in rest):
            out.append([r.x0, r.y0, r.x1, r.y1])
    return out


TYP_RX = re.compile(r"\b(RD|OD|SC|PP|DS|ROOF\s+DRAINS?|OVERFLOW\s+DRAINS?|SCUPPERS?|PIPES?)\b[^\n]{0,30}?TYP\.?\s*(\d+)")
TYP_KEY = {"RD": "drain", "OD": "overflow_drain", "SC": "scupper", "PP": "pipe", "DS": "downspout"}


def typ_counts(page):
    """Printed 'XX ... TYP. N' notes (no symbols drawn): medium confidence, field-verify."""
    out = []
    for b in page.get_text("blocks", textpage=_tp(page)):
        t = b[4].replace("\xa0", " ").upper()
        for m in TYP_RX.finditer(t):
            k = m.group(1).split()[0]
            key = TYP_KEY.get(k) or ("overflow_drain" if k.startswith("OVERFLOW") else
                                     "drain" if k.startswith("ROOF") else "scupper" if k.startswith("SCUP") else "pipe")
            r = page.search_for(m.group(0)) or [pymupdf.Rect(b[:4])]
            out.append({"item": key, "n": int(m.group(2)), "bbox": list(r[0]), "conf": "medium",
                        "evidence": f"printed '{m.group(0)}' (symbols not drawn - field verify)"})
    return out


def equipment(page, region=None):
    """Unique rooftop equipment tags. Curbs vs supports by tag family; medium confidence (schedule decides)."""
    seen = {}
    for w in _words(page):
        t = w[4].strip(".,;:()")
        if re.match(EQUIP, t) and (region is None or pymupdf.Rect(region).contains(pymupdf.Rect(w[:4]).tl)):
            seen.setdefault(t, list(w[:4]))
    curbs = {t: b for t, b in seen.items() if re.match(r"[A-Z]+", t).group(0) in CURB_EQUIP}
    supports = {t: b for t, b in seen.items() if re.match(r"[A-Z]+", t).group(0) in SUPPORT_EQUIP}
    return curbs, supports


# ------------------------------------------------------------------ lengths
def section_polygon(pts_list):
    if Polygon is None:
        raise RuntimeError("shapely not installed: pip install shapely")
    P = unary_union([Polygon(p).buffer(0) for p in pts_list]).buffer(1.5, join_style=2).buffer(-1.5, join_style=2)
    return P.simplify(1.0)   # Polygon, or MultiPolygon for a section of separate roofs (e.g. two canopies)


def _comps(P):
    return [P] if P.geom_type == "Polygon" else [g for g in P.geoms if g.geom_type == "Polygon"]


def _parallel(S, g, deg=8):
    import math
    (x1, y1), (x2, y2) = S.coords[0], S.coords[-1]
    (u1, v1), (u2, v2) = g.coords[0], g.coords[-1]
    a = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180
    b = math.degrees(math.atan2(v2 - v1, u2 - u1)) % 180
    d = abs(a - b)
    return min(d, 180 - d) <= deg


def edges(page, polys, k, leg=None, notes_rule=None, min_ft=2.0, over=(), parapet=()):
    """Measure and type every outline edge of every section (lengths = PDF linework x printed scale).

    polys: {section: shapely Polygon (PDF points)}; k = feet per PDF point. Each outline edge is split into pieces:
      shared  - where it touches another section: WALL FLASHING on the smaller roof (medium), not counted on the larger
      styled  - covered by a line drawn in a legend line style (coping / gutter / edge / wall_flash)        -> high
                general-note rule (e.g. COPING AT ALL PARAPETS) -> that item (medium);
                else 'edge' = perimeter trim (rake / ridge / high side / edge metal), medium, field-verify the trim type
              low roof): the shared line is wall flashing on the low roof AND still the cover's own eave / gutter / edge
    Returns pieces: section, type, lf, conf, bbox, why.
    """
    over = set(over or ())
    parapet = set(parapet or ())   # v2.0: internally drained low roofs - an open edge is a parapet (coping + base flashing)
    leg = leg if leg is not None else legend(page)
    ds_abbr = [norm_tag(e["abbr"]) for e in leg if e["item"] == "downspout" and e.get("abbr")] or ["DS"]
    regs = legend_regions(leg)
    bw = _blocks_wordcount(page)
    ds = [pymupdf.Rect(w[:4]) for w in _words(page) if norm_tag(w[4]) in ds_abbr and bw.get(w[5], 0) <= 3
          and not any(g.contains(pymupdf.Rect(w[:4]).tl) for g in regs)]
    styles = {e["line_style"]: e["item"] for e in leg if e.get("line_style")}
    sty_segs = []   # (LineString, item) drawn in a legend line style
    if styles:
        for d in _drawings(page):
            if any(pymupdf.Rect(g).contains(d["rect"]) for g in regs):
                continue
            it = styles.get(_style(d))
            if it:
                for x in d["items"]:
                    if x[0] == "l":
                        sty_segs.append((LineString([(x[1].x, x[1].y), (x[2].x, x[2].y)]), it))
    def parallel_cover(g, segs, tol):
        """part of g covered by segments PARALLEL to it within tol (corners of perpendicular lines don't count)"""
        if g.is_empty or g.geom_type != "LineString":
            return g.intersection(g.buffer(-1))
        bufs = [S.buffer(tol, cap_style=2) for S in segs if S.length > 0 and _parallel(S, g) and S.distance(g) <= tol]
        return g.intersection(unary_union(bufs)) if bufs else g.intersection(g.buffer(-1))
    area = {n: P.area for n, P in polys.items()}
    pieces = []
    def parts(g):
        if g.is_empty:
            return []
        return [g] if g.geom_type == "LineString" else [x for x in getattr(g, "geoms", []) if x.geom_type == "LineString"]
    osegs = {n: [LineString([a, b]) for C in _comps(Q) for a, b in zip(list(C.exterior.coords), list(C.exterior.coords)[1:])]
             for n, Q in polys.items()}
    for name, P in polys.items():
        for a, b in [(a, b) for C in _comps(P) for a, b in zip(list(C.exterior.coords), list(C.exterior.coords)[1:])]:
            L = LineString([a, b])
            if L.length * k < 0.5:
                continue
            rest = [L]
            nb = [n for n in polys if n != name and not parallel_cover(L, osegs[n], 4).is_empty
                  and parallel_cover(L, osegs[n], 4).length > 1]
            for n in [n for n in nb if (name, n) in over]:      # v2.0: a higher roof overhangs this one
                for g in parts(parallel_cover(L, osegs[n], 4)):
                    if g.length * k >= 0.5:
                        pieces.append({"section": name, "geom": g, "type": "wall_flash", "conf": "medium", "counted": True,
                                       "why": f"meets the wall under the {n} overhang - base flashing (FIELD-VERIFY)"})
                rest = parts(L.difference(unary_union([S.buffer(4, cap_style=2) for S in osegs[n] if _parallel(S, L)])))
                L = unary_union(rest) if rest else L.intersection(L.buffer(-1))
            nb = [n for n in nb if (name, n) not in over and (n, name) not in over]   # the cover keeps its own edge
            if L.is_empty or L.geom_type != "LineString":
                rest = parts(L)
                for g2 in rest:
                    if g2.length * k >= min_ft:
                        pieces.append({"section": name, "geom": g2, "type": None, "ds": 0})
                continue
            if nb:
                sh = unary_union([parallel_cover(L, osegs[n], 4) for n in nb])
                oth = unary_union([S.buffer(4, cap_style=2) for n in nb for S in osegs[n] if _parallel(S, L)])
                smaller = all(area[name] <= area[n] for n in nb)
                for g in parts(sh):
                    if g.length * k >= 0.5:
                        pieces.append({"section": name, "geom": g, "type": "wall_flash" if smaller else "shared",
                                       "conf": "medium", "counted": smaller,
                                       "why": f"abuts {', '.join(nb)} - " + ("wall flashing on the smaller roof"
                                                                            if smaller else "wall belongs to the smaller roof")})
                rest = parts(L.difference(oth))
            for it in sorted({i for _, i in sty_segs}):
                segs = [S for S, i in sty_segs if i == it]
                nxt = []
                for g in rest:
                    cov = parallel_cover(g, segs, 5)
                    for cg in parts(cov):
                        if cg.length * k >= 0.5:
                            pieces.append({"section": name, "geom": cg, "type": it, "conf": "high", "counted": True,
                                           "why": "drawn in the legend line style for " + it})
                    nxt += parts(g.difference(cov.buffer(0.5, cap_style=2))) if not cov.is_empty else [g]
                rest = nxt
            for g2 in rest:
                if g2.length * k >= min_ft:
                    pieces.append({"section": name, "geom": g2, "type": None, "ds": 0})
    # each downspout tag belongs to ONE untyped piece: the nearest (no double counting between roofs)
    untyped = [p for p in pieces if p["type"] is None]
    for r in ds:
        pt = Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        near = min(untyped, key=lambda p: p["geom"].distance(pt), default=None)
        if near is not None and near["geom"].distance(pt) < 40:
            near["ds"] += 1
    extra = []
    for p in untyped:
        if p["ds"] >= 2:
            p.update(type="gutter", conf="high", counted=True, why=f"{p['ds']} downspout tags on this edge")
        elif p["ds"] == 1:
            # gutter - 954.78 LF) -> counted as gutter, medium confidence (field-verify), no longer dropped as an RFI
            p.update(type="gutter", conf="medium", counted=True,
                     why="1 downspout tag on this edge - gutter per Company practice (field-verify)")
        elif p["section"] in parapet:
            p.update(type="coping", conf="medium", counted=True,
                     why="open outline edge of an internally drained low roof = parapet - coping (FIELD-VERIFY)")
            extra.append({**p, "type": "wall_flash", "why": "base flashing up the parapet (coping line) - FIELD-VERIFY"})
        elif notes_rule:
            p.update(type=notes_rule[0], conf="medium", counted=True, why=f"general note: {notes_rule[1]}")
        else:
            p.update(type="edge", conf="medium", counted=True,
                     why="outline edge, no gutter/parapet evidence - trim type to field-verify")
    pieces += extra
    out = []
    for p in pieces:
        g = p.pop("geom")
        (x1, y1), (x2, y2) = g.coords[0], g.coords[-1]
        out.append({**p, "lf": round(g.length * k, 1), "bbox": [round(v, 1) for v in g.bounds],
                    "ang": round(math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180, 1)})   # v1.17: rake detection
    return out


# ------------------------------------------------------------------ v1.17 roof-plane breaks + pitch from sections
def solid_strokes(page, min_w=0.3):
    """v2.1: every solid (undashed) stroked straight segment on a page -> [((x0,y0),(x1,y1), width)]."""
    out = []
    for d in page.get_drawings():
        if d.get("type") not in ("s", "fs") or (d.get("width") or 0) < min_w:
            continue
        ds = d.get("dashes")
        if ds and ds.strip() and not ds.strip().startswith("[] "):
            continue
        for it in d["items"]:
            if it[0] == "l":
                out.append(((it[1].x, it[1].y), (it[2].x, it[2].y), d.get("width") or 0))
            elif it[0] == "re":
                r = it[1]
                for a, b in (((r.x0, r.y0), (r.x1, r.y0)), ((r.x1, r.y0), (r.x1, r.y1)),
                             ((r.x1, r.y1), (r.x0, r.y1)), ((r.x0, r.y1), (r.x0, r.y0))):
                    out.append((a, b, d.get("width") or 0))
    return out


def _stroke_cover(X, strokes, long_):
    """Share of a boundary strip X (shapely, ~4 pt thick) that drawn solid strokes run along."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    hits = []
    x0, y0, x1, y1 = X.bounds
    for a, b, _w in strokes:
        if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
            continue
        L = LineString([a, b])
        if L.length < 1:
            continue
        seg = L.intersection(X)
        if not seg.is_empty and seg.length > 0.5:
            hits.append(seg); _stroke_cover.w = max(_stroke_cover.w, _w)
    if not hits:
        return 0.0
    return min(1.0, unary_union(hits).length / max(long_, 1e-6))


_stroke_cover.w = 0.0


def plane_breaks(pts_list, k, min_ft=2.0, thin_pt=6.0, strip_ft=5.0, strokes=None, min_cover=0.5):
    """Boundaries shared by two drawn panels of ONE roof section (ridge / roof step / head wall / high eave).
    section_polygon() unions the panels, so these internal lines are lost to edges(); on a sloped metal roof each one
    is real trim. A boundary = the thin strip where two panels (each grown 2 pt) overlap; a fat overlap is the same
    region drawn twice (fill + border) and is ignored. Returns [{"a", "b", "lf", "bbox"}] (a, b = panel indexes).
    south overhang and 4.3 ft end overhangs) is the wall line under the overhang, not a roof-plane break - skipped.
    v2.1: with strokes (solid_strokes(page)), a boundary counts only when a solid drawn line runs along >= min_cover
    of it. A seam between two fills with no line drawn on it is a deck-type / fill change, not a ridge or a step
    (the calibration job stacks: the 1.8 pt clerestory step line is drawn; the TYPE B deck edge 8 ft south of it is not)."""
    if Polygon is None:
        raise RuntimeError("shapely not installed: pip install shapely")
    Ps = [Polygon(p).buffer(0) for p in pts_list]
    def _narrow(P):
        if P.is_empty:
            return True
        c = list(P.minimum_rotated_rectangle.exterior.coords)
        return min(math.dist(c[0], c[1]), math.dist(c[1], c[2])) * k < strip_ft
    thin = [_narrow(P) for P in Ps]
    out = []
    for i in range(len(Ps)):
        for j in range(i + 1, len(Ps)):
            if Ps[i].is_empty or Ps[j].is_empty or thin[i] or thin[j]:
                continue
            X = Ps[i].buffer(2, join_style=2).intersection(Ps[j].buffer(2, join_style=2))
            if X.is_empty or X.area <= 0:
                continue
            R = X.minimum_rotated_rectangle
            c = list(R.exterior.coords)
            s1, s2 = math.dist(c[0], c[1]), math.dist(c[1], c[2])
            long_, short = max(s1, s2), min(s1, s2)
            if short > thin_pt:          # overlap, not a shared boundary
                continue
            lf = (long_ - 4.0) * k       # minus the 2 pt growth at each end
            _stroke_cover.w = 0.0
            if strokes is not None and _stroke_cover(X, strokes, long_ - 4.0) < min_cover:
                continue
            if lf >= min_ft:
                out.append({"a": i, "b": j, "lf": round(lf, 1), "bbox": [round(v, 1) for v in X.bounds],
                            "line_w": round(_stroke_cover.w, 2) if strokes is not None else None})
    return out


_LABEL_RX = re.compile(r"^[TB]\.?\s?O\.?\s?S\.?\s")


def section_pitch(page, min_weight=1500.0, min_share=0.75):
    """Roof pitch measured on a wall / building SECTION sheet (drawn true to scale, so angle = pitch).
    Every 'T.O.S. <roof name>' / 'B.O.S. <roof name>' level label owns the sloped linework nearest to it (window 300 pt
    left/right, 220 pt above, 80 pt below); the dominant pitch (to 1/4 in per 12) is accepted only when it carries
    >= min_weight pt of drawn line and >= min_share of the label's linework (else ambiguous -> not used).
    Returns [{"label", "pitch", "share", "weight", "bbox"}] for accepted labels."""
    import collections
    lines = collections.defaultdict(list)
    for w in _words(page):
        lines[(w[5], w[6])].append(w)
    labs = []
    for ws in lines.values():
        t = " ".join(w[4] for w in ws).upper()
        if _LABEL_RX.match(t):
            labs.append((t, [min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)]))
    if not labs:
        return []
    H = [collections.Counter() for _ in labs]
    T = [0.0] * len(labs)
    for d in _drawings(page):
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            dx, dy = b.x - a.x, b.y - a.y
            L = math.hypot(dx, dy)
            if L <= 30 or abs(dx) <= 2 or not (0.04 < abs(dy) / abs(dx) < 1.5):
                continue
            mx, my = (a.x + b.x) / 2, (a.y + b.y) / 2
            best = None
            for i, (_, bb) in enumerate(labs):
                cx, cy = (bb[0] + bb[2]) / 2, bb[3]
                if abs(mx - cx) < 300 and -220 < my - cy < 80:
                    dd = math.hypot(mx - cx, my - cy)
                    if best is None or dd < best[0]:
                        best = (dd, i)
            if best:
                H[best[1]][round(abs(dy) / abs(dx) * 12 * 4) / 4] += L
                T[best[1]] += L
    out = []
    for i, (t, bb) in enumerate(labs):
        if not H[i]:
            continue
        p, w = H[i].most_common(1)[0]
        if w >= min_weight and w / T[i] >= min_share:
            out.append({"label": t, "pitch": p, "share": round(w / T[i], 2), "weight": round(w), "bbox": [round(v, 1) for v in bb]})
    return out


# ------------------------------------------------------------------ OCR (scanned / raster pages)
def is_scanned(page):
    return len(page.get_text().split()) < 15 and bool(page.get_images())


def ocr_page(pdf, page_no, dpi=300):
    """Tesseract words for a raster page: [(x0,y0,x1,y1,text,conf,line_id)] in PDF points (same space as vector
    pages). 300 dpi + 3x3 median filter (removes scanner speckle), automatic page layout (psm 3)."""
    import io
    import pytesseract
    from PIL import Image, ImageFilter
    doc = pymupdf.open(str(pdf)); pg = doc[page_no - 1]
    pix = pg.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).filter(ImageFilter.MedianFilter(3))
    d = pytesseract.image_to_data(img, config="--psm 3", output_type=pytesseract.Output.DICT)
    s = 72.0 / dpi
    out = []
    for i, t in enumerate(d["text"]):
        t = t.strip()
        c = float(d["conf"][i])
        if t and c >= 0:
            x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            out.append((x * s, y * s, (x + w) * s, (y + h) * s, t, c,
                        (d["block_num"][i], d["par_num"][i], d["line_num"][i])))
    doc.close()
    return out


def ocr_lines(words):
    """Group OCR words into Tesseract's own text lines: [(bbox, text, min_conf)], top-to-bottom."""
    rows = {}
    for w in words:
        rows.setdefault(w[6] if len(w) > 6 else round(w[1] / 8), []).append(w)
    out = []
    for ws in rows.values():
        ws = sorted(ws, key=lambda w: w[0])
        out.append(([min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)],
                    " ".join(w[4] for w in ws), min(w[5] for w in ws)))
    return sorted(out, key=lambda x: (round(x[0][1] / 8), x[0][0]))


def conf_of_ocr(c):
    return "high" if c >= 85 else ("medium" if c >= 60 else "low")
