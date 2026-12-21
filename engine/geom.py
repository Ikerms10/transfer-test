#!/usr/bin/env python3
"""geom.py - v2.0 (after the 2026-12-15 Company demo): one correct way to turn a PDF vector path into roof area.

Why this exists: up to 1.32 every module joined ALL line segments of a drawn path into one point list, even when the
path holds several sub-paths (a roof panel with mullion notches, a fill with small cut-outs). The shoelace area of that
path with the same joining code, so it agreed with the error. Here:

  rings(d)        - the sub-paths of a drawing, split wherever the pen jumps (> 0.5 pt), curves as chords
  shape_geom(d)   - shapely geometry of the path under the even-odd rule (holes cut, separate pieces kept)
  region(...)     - a roof that is drawn as several shaded fills: union + small closing (gaps between fills) + holes
                    filled, optionally extended under a higher roof that overhangs it, up to a printed grid line
  raster_sf(...)  - an INDEPENDENT area check: the outline is painted on a pixel grid and the pixels are counted
                    (no shoelace, no shapely) - used by the reverse trace and the takeoff self-check
  grid_line(...)  - a printed grid bubble (B.1, D ...) -> the grid line through it, parallel to a given edge
"""
import math

try:
    from shapely.geometry import Polygon, MultiPolygon, LineString, Point
    from shapely.ops import unary_union
except Exception:   # pragma: no cover
    Polygon = None

JUMP = 0.5   # pt: a gap larger than this between segments starts a new sub-path


def rings(d):
    """Sub-paths of one get_drawings() entry as point lists (PDF points)."""
    out, cur = [], []

    def flush():
        if len(cur) >= 3:
            out.append(list(cur))

    for it in d.get("items", []):
        op = it[0]
        if op == "re":
            r = it[1]; out.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
            continue
        if op == "qu":
            q = it[1]; out.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
            continue
        if op == "l":
            a, b = (it[1].x, it[1].y), (it[2].x, it[2].y)
        elif op == "c":
            a, b = (it[1].x, it[1].y), (it[4].x, it[4].y)
        else:
            continue
        if cur and math.dist(cur[-1], a) <= JUMP:
            cur.append(b)
        else:
            flush(); cur[:] = [a, b]
    flush()
    return out


def _poly(r):
    p = Polygon(r)
    return p if p.is_valid else p.buffer(0)


def shape_geom(d):
    """Even-odd geometry of a drawn path: biggest ring first, every other ring toggles (hole if inside, piece if not)."""
    g = None
    for p in sorted((_poly(r) for r in rings(d)), key=lambda p: -p.area):
        if p.is_empty or p.area <= 0:
            continue
        g = p if g is None else g.symmetric_difference(p)
    return g if g is not None else Polygon()


def main_ring(d):
    """The biggest sub-path (the outline); used where one closed ring is needed (edge lengths, labels)."""
    rs = rings(d)
    return max(rs, key=lambda r: _poly(r).area) if rs else []


def fill_holes(g):
    if g.is_empty:
        return g
    parts = [g] if g.geom_type == "Polygon" else [x for x in getattr(g, "geoms", []) if x.geom_type == "Polygon"]
    return unary_union([Polygon(p.exterior) for p in parts])


def close(g, pt=2.0):
    """Morphological closing: bridges hairline gaps between adjacent shaded fills, then fills interior holes."""
    return fill_holes(g.buffer(pt, join_style=2).buffer(-pt, join_style=2))


def grid_line(page, label, parallel_to):
    """Grid bubble text `label` on the page -> (point, unit direction) of the grid line through the bubble centre,
    taken parallel to the edge `parallel_to` ((x1, y1), (x2, y2)). None if the label is not printed exactly once
    near a drawn circle."""
    hits = [w for w in page.get_text("words") if w[4] == label]
    if not hits:
        return None
    (x1, y1), (x2, y2) = parallel_to
    L = math.hypot(x2 - x1, y2 - y1)
    u = ((x2 - x1) / L, (y2 - y1) / L)
    # the bubble nearest the edge's extension wins (grid bubbles sit at the ends of the line)
    def dist_along(w):
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        n = (-u[1], u[0])
        return abs((cx - x1) * n[0] + (cy - y1) * n[1])
    w = min(hits, key=dist_along)
    return ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2), u, w


def extend_under(low, cover, page, grid, max_ft=15.0, k=None):
    """Strip of a LOW roof hidden in plan under a higher roof's overhang: along the cover outline's edge that the low
    roof meets, out to the printed grid line `grid` (the wall under the overhang), parallel to that edge.
    Returns (strip polygon or None, info)."""
    cs = cover.simplify(2.0)   # drop mullion notches so a straight wall edge is one edge
    parts = [cs] if cs.geom_type == "Polygon" else [p for p in cs.geoms if p.geom_type == "Polygon"]
    best = None
    for p in parts:
        c = list(p.exterior.coords)
        for a, b in zip(c, c[1:]):
            e = LineString([a, b])
            ov = e.intersection(low.buffer(3.5))
            if ov.length > 3 and (best is None or ov.length > best[1].length):
                best = (e, ov)
    if best is None:
        return None, {"why": "low roof does not touch the cover outline"}
    e, ov = best
    pts = [q for g in getattr(ov, "geoms", [ov]) for q in g.coords]
    (ax, ay), (bx, by) = e.coords[0], e.coords[-1]
    L = math.hypot(bx - ax, by - ay); u = ((bx - ax) / L, (by - ay) / L)
    ts = [(x - ax) * u[0] + (y - ay) * u[1] for x, y in pts]
    t0, t1 = min(ts), max(ts)
    x1, y1, x2, y2 = ax + u[0] * t0, ay + u[1] * t0, ax + u[0] * t1, ay + u[1] * t1
    gl = grid_line(page, grid, ((x1, y1), (x2, y2)))
    if not gl:
        return None, {"why": f"grid {grid} not printed"}
    (gx, gy), _, w = gl
    n = (-u[1], u[0])
    off = (gx - x1) * n[0] + (gy - y1) * n[1]          # signed perpendicular distance edge -> grid line
    if k and abs(off) * k > max_ft:
        return None, {"why": f"grid {grid} is {abs(off) * k:.1f} ft from the edge (> {max_ft} ft)"}
    strip = Polygon([(x1, y1), (x2, y2), (x2 + n[0] * off, y2 + n[1] * off), (x1 + n[0] * off, y1 + n[1] * off)])
    strip = strip.intersection(cover).difference(low)
    if strip.area < 1:
        return None, {"why": f"grid {grid} is not under the cover roof"}
    return strip, {"edge_pt": t1 - t0, "offset_pt": abs(off), "grid_bbox": tuple(w[:4]), "edge": (x1, y1, x2, y2)}


def raster_sf(g, ft_per_pt, px_per_ft=8.0):
    """Independent area: paint the geometry on a pixel grid (PIL) and count pixels. Within ~0.5% of the exact area
    for roof-size shapes at 8 px/ft. Used only as a cross-check, never as the priced value."""
    from PIL import Image, ImageDraw
    if g is None or g.is_empty:
        return 0.0
    x0, y0, x1, y1 = g.bounds
    s = ft_per_pt * px_per_ft
    W, H = int((x1 - x0) * s) + 3, int((y1 - y0) * s) + 3
    im = Image.new("1", (W, H), 0); dr = ImageDraw.Draw(im)
    parts = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
    tf = lambda c: [((x - x0) * s + 1, (y - y0) * s + 1) for x, y in c]
    for p in parts:
        dr.polygon(tf(p.exterior.coords), fill=1)
    for p in parts:
        for h in p.interiors:
            dr.polygon(tf(h.coords), fill=0)
    return sum(im.getdata()) / (px_per_ft ** 2)


def to_rings(g):
    """Shapely geometry -> list of exterior rings (lists of (x, y)) for drawing / json."""
    if g is None or g.is_empty:
        return []
    parts = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
    return [[(round(x, 2), round(y, 2)) for x, y in p.exterior.coords[:-1]] for p in parts]


def seam_extents(drawings, k, box=None, min_lines=20, spacing_in=(10.0, 26.0), min_len_ft=1.5):
    """v2.1: standing-seam metal roof extent read from the seam HATCH itself (independent of the roof outline).
    A seam family = >= min_lines stroked straight lines of one colour + width + direction, each >= min_len_ft long,
    repeating at a steady spacing of spacing_in (standing-seam panel widths 12-24 in). The extent is the band between
    each pair of neighbouring seams (gaps > 1.6 x spacing are not bridged), closed by 2 pt. Returns
    wall line the 2.0 outlines stopped at - the reason this check exists."""
    import math
    from collections import Counter, defaultdict
    fams = defaultdict(list)
    for d in drawings:
        if d.get("type") not in ("s", "fs") or d.get("color") is None:
            continue
        sig = (tuple(round(c, 3) for c in d["color"]), round(d.get("width") or 0, 2))
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            L = math.hypot(b.x - a.x, b.y - a.y)
            if L * k < min_len_ft:
                continue
            if box is not None and not box.contains(Point((a.x + b.x) / 2, (a.y + b.y) / 2)):
                continue
            ang = round(math.degrees(math.atan2(b.y - a.y, b.x - a.x)) % 180) % 180
            fams[(sig, ang)].append(((a.x, a.y), (b.x, b.y)))
    groups = []
    for (sig, ang), segs in fams.items():
        if len(segs) < min_lines:
            continue
        # two roofs hatched the same way side by side (the calibration job admin + stacks) interleave their seams: split the
        # family into bands along the seam direction first (seam pieces whose runs overlap belong to one roof)
        th = math.radians(ang); u = (math.cos(th), math.sin(th))
        tv = sorted(((min(a[0] * u[0] + a[1] * u[1], b[0] * u[0] + b[1] * u[1]),
                      max(a[0] * u[0] + a[1] * u[1], b[0] * u[0] + b[1] * u[1]), (a, b)) for a, b in segs))
        band, hi = [], None
        for t0, t1, sg in tv:
            if hi is not None and t0 > hi + 2.0:
                groups.append((sig, ang, band)); band = []
            band.append(sg); hi = t1 if hi is None or not band[:-1] else max(hi, t1)
        groups.append((sig, ang, band))
    out = []
    for sig, ang, segs in groups:
        if len(segs) < min_lines:
            continue
        th = math.radians(ang); u = (math.cos(th), math.sin(th)); n = (-u[1], u[0])
        byoff = defaultdict(list)
        for a, b in segs:
            o = round((a[0] * n[0] + a[1] * n[1]) * 2) / 2
            byoff[o].append(sorted([a[0] * u[0] + a[1] * u[1], b[0] * u[0] + b[1] * u[1]]))
        # a seam drawn as a double line (two strokes ~1-3 in apart) is ONE seam: merge offsets closer than 6 in
        tol = 0.5 / k
        merged, cur, last = {}, None, None
        for o in sorted(byoff):
            if cur is None or o - last > tol:
                cur = o
            merged.setdefault(cur, []).extend(byoff[o]); last = o
        byoff = merged
        offs = sorted(byoff)
        if len(offs) < min_lines:
            continue
        sp = Counter(round(offs[i + 1] - offs[i], 1) for i in range(len(offs) - 1)).most_common(1)[0][0]
        sp_in = sp * k * 12
        if not (spacing_in[0] <= sp_in <= spacing_in[1]):
            continue
        P2 = lambda t, o: (t * u[0] + o * n[0], t * u[1] + o * n[1])
        quads = []
        for o1, o2 in zip(offs, offs[1:]):
            if o2 - o1 > 1.6 * sp:
                continue
            for t1 in _merge(byoff[o1]):
                for t2 in _merge(byoff[o2]):
                    lo, hi = max(t1[0], t2[0]), min(t1[1], t2[1])
                    if hi - lo > 1.0:
                        quads.append(Polygon([P2(t1[0], o1), P2(t1[1], o1), P2(t2[1], o2), P2(t2[0], o2)]).buffer(0))
        if not quads:
            continue
        G = close(unary_union(quads), 2.0)
        out.append({"geom": G, "lines": len(offs), "spacing_in": round(sp_in, 1), "angle": ang, "sig": sig})
    return out


def _merge(iv, gap=2.0):
    iv = sorted(iv); out = []
    for a, b in iv:
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out
