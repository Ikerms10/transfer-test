#!/usr/bin/env python3
"""roof_key.py - v1.20 (Gaizka): roof plan key for the client bid - the roof plan sheet itself, cropped to the roofs,
with each priced roof area tinted and labeled (R1, R2 ...). Every outline is the vector shape the takeoff measured
(takeoff.json plan_sf sources "vector shape N"), so the picture shows exactly what was priced. Roofs whose area came
from a schedule (no outline) are named in the caption instead of being drawn by guess.

    make(T, plans, out_png) -> {"png", "drawn": [...], "not_drawn": [...], "sheet"}
"""
import re
from pathlib import Path

import geom as GM

METAL = (30, 54, 187)       # logo blue #1F4E79
MEMBRANE = (247, 199, 20)   # logo yellow #E0A526


def _label(name):
    m = re.match(r"\s*(R\d+[A-Z]?)\b", name)
    if m:
        return m.group(1)
    m = re.search(r"\b(?:ROOF(?: AREA)?)\s+([A-Z0-9]{1,3})\s*$", name.upper())   # 1.31a: "Roof A" / "R-101 Roof A" -> A
    return m.group(1) if m else name.split()[0][:4]


def _make_one(T, plans, out_png, width_px=1500, is_metal=None):
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont
    import auto_measure as AM
    is_metal = is_metal or (lambda s: str((s.get("system_key") or {}).get("value") if isinstance(s.get("system_key"), dict)
                                         else s.get("system_key") or "").upper().startswith("SSMR")
                            or "METAL" in str((s.get("system") or {}).get("label") or (s.get("system") or {}).get("value") or "").upper())
    byname = {Path(p).name: p for p in plans}
    want, sheet, rec = [], None, None
    outl = {}   # v2.0: measured outline stored by the takeoff (exactly the priced polygon, incl. regions + hidden strips)
    for s in T.get("sections", []):
        o = (s.get("plan_sf") or {}).get("outline")
        if o and o.get("rings"):
            outl[s["name"]] = o
            if rec is None:
                rec, sheet = (o["file"], o["page"]), o.get("sheet")
    for s in T.get("sections", []):
        if s["name"] in outl:
            if (outl[s["name"]]["file"], outl[s["name"]]["page"]) == rec:
                want.append((s, None))
            continue
        srcs = [x for x in (s.get("plan_sf") or {}).get("sources", []) if str(x.get("evidence", "")).startswith("vector shape")]
        if not srcs:
            continue
        r0 = (srcs[0]["file"], srcs[0]["page"])
        if rec is None:
            rec, sheet = r0, srcs[0].get("sheet")
        if r0 != rec:
            continue   # one picture = one roof plan sheet
        ids = [re.match(r"vector shape (\S+?):", x["evidence"]).group(1) for x in srcs]
        want.append((s, ids))
    if not rec or rec[0] not in byname:
        return _tag_key(T, byname, out_png, width_px, is_metal)
    doc = pymupdf.open(byname[rec[0]])
    page = doc[rec[1] - 1]
    dr = {str(d["seqno"]): d for d in AM._drawings(page)}
    polys = []
    for s, ids in want:
        if ids is None:   # v2.0: outline from the takeoff
            polys.append((s, [list(map(tuple, r)) for r in outl[s["name"]]["rings"]]))
            continue
        P = []
        for i in ids:
            d = dr.get(i.split(".")[0])
            if not d:
                continue
            P += [q for q in GM.rings(d) if len(q) >= 3]   # v2.0: sub-paths split (1.x joined every line)
        if P:
            polys.append((s, P))
    if not polys:
        return _tag_key(T, byname, out_png, width_px, is_metal)
    xs = [x for _, P in polys for poly in P for x, _ in poly]; ys = [y for _, P in polys for poly in P for _, y in poly]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    m = 0.025 * max(x1 - x0, y1 - y0)   # v2.0: tighter crop (6 roofs + table fit page 3)
    clip = pymupdf.Rect(x0 - m, y0 - m, x1 + m, y1 + m) & page.rect
    zoom = width_px / clip.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
    # soften the drawing so the tinted roofs read first
    img = Image.blend(img, Image.new("RGBA", img.size, (255, 255, 255, 255)), 0.35)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); g = ImageDraw.Draw(ov)
    tf = lambda p: ((p[0] - clip.x0) * zoom, (p[1] - clip.y0) * zoom)
    font = None
    for f in ("/usr/share/fonts/opentype/inter/Inter-Bold.otf", str(Path.home() / ".fonts/Inter-Bold.otf")):
        if Path(f).exists():
            font = ImageFont.truetype(f, int(width_px / 42)); break
    font = font or ImageFont.load_default()
    labels = []
    polys.sort(key=lambda sp: is_metal(sp[0]))   # v2.0: membrane first, metal on top (a higher metal roof overhangs)
    from shapely.geometry import Polygon as _P
    from shapely.ops import unary_union as _U
    metal_cover = _U([_P(q).buffer(0) for s, P in polys if is_metal(s) for q in P if len(q) >= 3])
    for s, P in polys:
        col = METAL if is_metal(s) else MEMBRANE
        big = max(P, key=lambda q: (max(x for x, _ in q) - min(x for x, _ in q)) * (max(y for _, y in q) - min(y for _, y in q)))
        for poly in P:
            pts = [tf(p) for p in poly]
            g.polygon(pts, fill=col + (78,), outline=col + (235,))
            g.line(pts + [pts[0]], fill=col + (235,), width=max(2, int(width_px / 500)))
        bb = lambda q: (min(x for x, _ in q), min(y for _, y in q), max(x for x, _ in q), max(y for _, y in q))
        ar = lambda q: (bb(q)[2] - bb(q)[0]) * (bb(q)[3] - bb(q)[1])
        near = lambda a, b, d=60: not (a[2] + d < b[0] or b[2] + d < a[0] or a[3] + d < b[1] or b[3] + d < a[1])
        done = []
        for q in sorted(P, key=ar, reverse=True):   # separate pieces (two canopies) each get a label
            if done and (ar(q) < 0.25 * ar(big) or any(near(bb(q), bb(o)) for o in P if o is not q and any(o is d for d in done))):
                continue
            cx, cy = _label_pt(q, None if is_metal(s) else metal_cover)
            labels.append((_label(s["name"]), tf((cx, cy)), col)); done.append(q)
    img = Image.alpha_composite(img, ov)
    g = ImageDraw.Draw(img)
    rr = int(width_px / 48)
    for lab, (cx, cy), col in labels:
        g.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(11, 19, 64, 255), outline=(255, 255, 255, 255), width=3)
        tw = g.textlength(lab, font=font)
        g.text((cx - tw / 2, cy - rr * 0.62), lab, fill=(255, 255, 255, 255), font=font)
    img.convert("RGB").save(out_png, optimize=True)
    drawn = [s["name"] for s, _ in polys]
    return {"png": str(out_png), "drawn": drawn, "sheet": sheet,
            "not_drawn": [s["name"] for s in T.get("sections", []) if s["name"] not in drawn]}


def _label_pt(q, cover=None):
    """v2.0: label at the pole of inaccessibility of the VISIBLE part (a low roof partly under a higher roof's
    overhang keeps its label on the part you can see)."""
    from shapely.geometry import Polygon
    from shapely.ops import polylabel
    g = Polygon(q).buffer(0)
    if cover is not None and not cover.is_empty:
        v = g.difference(cover)
        if not v.is_empty:
            g = v
    if g.geom_type != "Polygon":
        g = max(g.geoms, key=lambda x: x.area)
    p = polylabel(g, tolerance=1.0)
    return p.x, p.y


def _font(px):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/opentype/inter/Inter-Bold.otf", str(Path.home() / ".fonts/Inter-Bold.otf")):
        if Path(f).exists():
            return ImageFont.truetype(f, px)
    return ImageFont.load_default()


def _tag_key(T, byname, out_png, width_px=1500, is_metal=None):
    """1.31a fallback (the owner 2026-12-11: every bid shows the roof plan): no measured vector outline (scanned sheet, or an
    area read from a printed ROOF AREA tag) -> the roof plan sheet itself with each priced roof's printed tag boxed and
    labeled where the takeoff read it. Nothing is drawn by guess: only the tag the price came from is marked."""
    import pymupdf
    from PIL import Image, ImageDraw
    is_metal = is_metal or (lambda s: False)
    want, rec, sheet = [], None, None
    for s in T.get("sections", []):
        srcs = [x for x in (s.get("plan_sf") or {}).get("sources", []) if x.get("bbox") and x.get("file") in byname]
        if not srcs:
            continue
        r0 = (srcs[0]["file"], srcs[0].get("page", 1))
        if rec is None:
            rec, sheet = r0, srcs[0].get("sheet")
        if r0 == rec:
            want.append((s, srcs[0]["bbox"]))
    if not want:
        return None
    page = pymupdf.open(byname[rec[0]])[rec[1] - 1]
    clip = page.rect
    try:   # crop to the drawing: drop blank margins. Row/column ink counts, so scanner speckle (1-2 dots) is not ink
        W = 800
        sm = page.get_pixmap(matrix=pymupdf.Matrix(W / clip.width, W / clip.width), alpha=False, colorspace=pymupdf.csGRAY)
        im = Image.frombytes("L", (sm.width, sm.height), sm.samples)
        px = im.load()
        cols = [sum(1 for y in range(sm.height) if px[x, y] < 160) for x in range(sm.width)]
        rows = [sum(1 for x in range(sm.width) if px[x, y] < 160) for y in range(sm.height)]
        xs = [i for i, c in enumerate(cols) if c >= 4]; ys = [i for i, c in enumerate(rows) if c >= 4]
        if xs and ys:
            k = clip.width / sm.width; m = 10
            clip = pymupdf.Rect((xs[0] - m) * k, (ys[0] - m) * k, (xs[-1] + m) * k, (ys[-1] + m) * k) & page.rect
    except Exception:
        pass
    zoom = width_px / clip.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
    img = Image.blend(img, Image.new("RGBA", img.size, (255, 255, 255, 255)), 0.30)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); g = ImageDraw.Draw(ov)
    tf = lambda x, y: ((x - clip.x0) * zoom, (y - clip.y0) * zoom)
    pad, lw = width_px / 150, max(3, int(width_px / 400))
    pins = []
    for s, b in want:
        col = METAL if is_metal(s) else MEMBRANE
        (ax, ay), (bx, by) = tf(b[0], b[1]), tf(b[2], b[3])
        g.rectangle([ax - pad, ay - pad, bx + pad, by + pad], fill=col + (70,), outline=col + (240,), width=lw)
        pins.append((_label(s["name"]), (ax - pad, (ay + by) / 2)))
    img = Image.alpha_composite(img, ov); g = ImageDraw.Draw(img)
    font, rr = _font(int(width_px / 42)), int(width_px / 48)
    for lab, (x, cy) in pins:
        cx = max(rr + 2, x - rr - 6)
        g.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(11, 19, 64, 255), outline=(255, 255, 255, 255), width=3)
        tw = g.textlength(lab, font=font)
        g.text((cx - tw / 2, cy - rr * 0.62), lab, fill=(255, 255, 255, 255), font=font)
    img.convert("RGB").save(out_png, optimize=True)
    drawn = [s["name"] for s, _ in want]
    return {"png": str(out_png), "drawn": drawn, "sheet": sheet, "mode": "tags",
            "not_drawn": [s["name"] for s in T.get("sections", []) if s["name"] not in drawn]}


def _rec(s):
    """the roof plan sheet (file, page) a section's area was read or measured on, or None"""
    srcs = (s.get("plan_sf") or {}).get("sources", [])
    x = next((x for x in srcs if str(x.get("evidence", "")).startswith("vector shape")), None) or next(
        (x for x in srcs if x.get("bbox") and x.get("file")), None)
    return (x["file"], x.get("page", 1), x.get("sheet")) if x else None


def make(T, plans, out_png, width_px=1500, is_metal=None, max_sheets=3):
    """1.31a (the owner 2026-12-11: every bid shows the plans like the calibration job): one panel per roof plan sheet the takeoff
    used (multi-building jobs get every building), measured outlines where vector, printed tags where scanned."""
    from PIL import Image, ImageDraw
    groups = {}
    for s in T.get("sections", []):
        r = _rec(s)
        if r:
            groups.setdefault(r, []).append(s)
    vec = lambda s: any(str(x.get("evidence", "")).startswith("vector shape") for x in (s.get("plan_sf") or {}).get("sources", []))
    if any(vec(s) for secs in groups.values() for s in secs):   # measured outlines exist: a tag read off another sheet
        groups = {r: secs for r, secs in groups.items() if any(vec(s) for s in secs)}   # (e.g. a plumbing plan) is
    res = []                                                                            # named in the caption, not drawn
    for i, (r, secs) in enumerate(list(groups.items())[:max_sheets]):
        k = _make_one({**T, "sections": secs}, plans, f"{out_png}.{i}.png", width_px, is_metal)
        if k:
            res.append(k)
    if not res:
        return None
    drawn = [n for k in res for n in k["drawn"]]
    out = {"png": str(out_png), "drawn": drawn, "sheet": ", ".join(str(k["sheet"]) for k in res),
           "sheets": [k["sheet"] for k in res], "mode": "tags" if all(k.get("mode") == "tags" for k in res) else
           ("mixed" if any(k.get("mode") == "tags" for k in res) else "vector"),
           "not_drawn": [s["name"] for s in T.get("sections", []) if s["name"] not in drawn]}
    ims = [Image.open(k["png"]).convert("RGB") for k in res]
    if len(ims) == 1:
        ims[0].save(out_png, optimize=True)
    else:   # 1.31a: sheets side by side (fits bid page 3), each under a navy band naming its sheet; tall sheets stack
        side = all(im.width > 1.2 * im.height for im in ims)
        gap = 12
        cw = (width_px - gap * (len(ims) - 1)) // len(ims) if side else width_px
        ims = [im.resize((cw, int(im.height * cw / im.width))) for im in ims]
        band = int(width_px / (30 if side else 22))
        font = _font(int(band * 0.6))
        if side:
            H = band + max(im.height for im in ims)
            canvas = Image.new("RGB", (width_px, H), (255, 255, 255)); g = ImageDraw.Draw(canvas)
            for n, (k, im) in enumerate(zip(res, ims)):
                x = n * (cw + gap)
                g.rectangle([x, 0, x + cw, band], fill=(11, 19, 64))
                g.text((x + band * 0.4, band * 0.18), f"Sheet {k['sheet']}", fill=(255, 255, 255), font=font)
                canvas.paste(im, (x, band))
        else:
            H = sum(im.height + band for im in ims) + gap * (len(ims) - 1)
            canvas = Image.new("RGB", (width_px, H), (255, 255, 255)); g = ImageDraw.Draw(canvas); y = 0
            for k, im in zip(res, ims):
                g.rectangle([0, y, width_px, y + band], fill=(11, 19, 64))
                g.text((band * 0.4, y + band * 0.18), f"Sheet {k['sheet']}", fill=(255, 255, 255), font=font)
                canvas.paste(im, (0, y + band)); y += band + im.height + gap
        canvas.save(out_png, optimize=True)
    for k in res:
        Path(k["png"]).unlink(missing_ok=True)
    return out


if __name__ == "__main__":
    import runpy, sys
    ns = runpy.run_path(sys.argv[1])
    print(make(ns["TAKEOFF"], ns.get("PLANS") or [], sys.argv[2]))
