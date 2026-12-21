#!/usr/bin/env python3
"""make_test_sheets.py — SYNTHETIC TEST FIXTURES for Master Prompt 4 (v1.9). Not real drawings.

  R-102-synthetic-symbols.pdf : the TEST-SYNTH warehouse drawn the way a real CAD roof plan is - a ROOF LEGEND with drawn
                                symbols and line styles, symbols placed on the roofs, edges drawn in the legend line styles.
                                KNOWN values are written to R-102-known.json from the generator's own coordinates
                                (independent of auto_measure.py).
  R-101-scanned.pdf           : sheet R-101 printed to a 150-dpi grayscale image with noise and a 0.4 deg skew, i.e. a
                                scanned plan with no text layer (OCR test). Its known text is R-101's own text.

    python3 make_test_sheets.py projects/TEST-SYNTH/plans
"""
import json, math, random, sys
from pathlib import Path

import pymupdf

K = 16 / 72          # 1/16" = 1'-0"  ->  feet per PDF point
A = (146, 146, 1444, 868)
B = (1444, 290, 2020, 724)
RED, BLUE, GREEN, BLACK = (0.85, 0.1, 0.1), (0.1, 0.2, 0.8), (0.1, 0.55, 0.2), (0, 0, 0)
STY = {"coping": dict(color=RED, width=2.5), "gutter": dict(color=BLUE, width=1.5, dashes="[6 3] 0"),
       "edge": dict(color=GREEN, width=1.0, dashes="[2 2] 0")}


def sym(page, kind, x, y):
    if kind == "drain":
        page.draw_circle((x, y), 6, color=BLACK, width=0.8)
        page.draw_line((x - 6, y), (x + 6, y), color=BLACK, width=0.5)
        page.draw_line((x, y - 6), (x, y + 6), color=BLACK, width=0.5)
    elif kind == "overflow_drain":
        page.draw_circle((x, y), 8, color=BLACK, width=0.8)
        page.draw_circle((x, y), 3, color=BLACK, width=0.5)
    elif kind == "curb":
        page.draw_rect(pymupdf.Rect(x - 8, y - 6, x + 8, y + 6), color=BLACK, width=0.8)
    elif kind == "pipe":
        page.draw_circle((x, y), 3, color=BLACK, fill=BLACK, width=0.5)
    elif kind == "hatch":
        page.draw_rect(pymupdf.Rect(x - 7, y - 7, x + 7, y + 7), color=BLACK, width=0.8)
        page.draw_line((x - 7, y - 7), (x + 7, y + 7), color=BLACK, width=0.5)


def text(page, x, y, s, size=11):
    page.insert_text((x, y), s, fontsize=size, fontname="helv")


def make_symbols(out):
    doc = pymupdf.open(); page = doc.new_page(width=2592, height=1728)
    for r in (A, B):
        page.draw_rect(pymupdf.Rect(r), color=(0.6, 0.6, 0.6), width=0.6)   # roof outline (thin, unstyled)
    text(page, 72, 70, 'NEW ROOF PLAN   SCALE: 1/16" = 1\'-0"', 18)
    text(page, 576, 450, "ROOF AREA A - 46,279 SF", 16); text(page, 1600, 480, "ROOF AREA B - 12,345 SF", 16)
    text(page, 576, 470, 'SLOPE 1/4" PER FOOT (TAPERED)', 12)
    notes = ("GENERAL ROOF NOTES: 1. EXISTING ROOF: TWO LAYERS BUILT-UP ROOF WITH GRAVEL OVER STEEL DECK. REMOVE TO DECK. "
             "2. NEW 60 MIL TPO FULLY ADHERED OVER 1/2\" HD COVER BOARD OVER TAPERED POLYISO, R-25 MIN.")
    text(page, 144, 960, notes, 11)
    # ---- legend (grid table, symbol column | description column)
    x0, x1, xc, y0 = 2060, 2540, 2110, 100
    page.draw_rect(pymupdf.Rect(x0, y0, x1, y0 + 26), color=BLACK, width=1.2)
    text(page, x0 + 170, y0 + 18, "ROOF LEGEND", 14)
    rows = [("drain", "ROOF DRAIN"), ("overflow_drain", "OVERFLOW DRAIN"), ("curb", "RTU ON CURB"),
            ("pipe", "PIPE PENETRATION"), ("hatch", "ROOF HATCH"), ("coping", "PARAPET WITH COPING"),
            ("gutter", "GUTTER"), ("edge", "ROOF EDGE METAL")]
    ytop = y0 + 26; rh = 30; ybot = ytop + rh * len(rows)
    page.draw_line((x0, ytop), (x0, ybot), color=BLACK, width=1.2)
    page.draw_line((x1, ytop), (x1, ybot), color=BLACK, width=1.2)
    page.draw_line((xc, ytop), (xc, ybot), color=BLACK, width=0.24)
    for i, (k, label) in enumerate(rows):
        ya = ytop + i * rh; cy = ya + rh / 2
        page.draw_line((x0, ya + rh), (x1, ya + rh), color=BLACK, width=0.24)
        if k in STY:
            page.draw_line((x0 + 8, cy), (xc - 8, cy), **STY[k])
        else:
            sym(page, k, (x0 + xc) / 2, cy)
        text(page, xc + 10, cy + 4, label, 11)
    # ---- symbols on the plan (known counts by roof)
    random.seed(7)
    placed = {"Roof A": {"drain": 6, "overflow_drain": 6, "curb": 2, "pipe": 4, "hatch": 1},
              "Roof B": {"drain": 2, "pipe": 3}}
    for roof, items in placed.items():
        R = A if roof == "Roof A" else B
        n = 0
        for k, cnt in items.items():
            for j in range(cnt):
                n += 1
                x = R[0] + 60 + (n * 97) % (R[2] - R[0] - 120)
                y = R[1] + 50 + ((n * 61) % (R[3] - R[1] - 100))
                sym(page, k, x, y)
    # ---- edges in legend line styles
    segs = [("Roof A", "coping", (A[0], A[1]), (A[2], A[1])), ("Roof A", "coping", (A[0], A[1]), (A[0], A[3])),
            ("Roof A", "coping", (A[0], A[3]), (A[2], A[3])), ("Roof A", "coping", (A[2], A[1]), (A[2], B[1])),
            ("Roof A", "coping", (A[2], B[3]), (A[2], A[3])),
            ("Roof B", "gutter", (B[0], B[1]), (B[2], B[1])), ("Roof B", "edge", (B[2], B[1]), (B[2], B[3])),
            ("Roof B", "coping", (B[0], B[3]), (B[2], B[3]))]
    known_len = {}
    for roof, k, p, q in segs:
        page.draw_line(p, q, **STY[k])
        known_len.setdefault(roof, {}).setdefault(k + "_lf", 0.0)
        known_len[roof][k + "_lf"] += math.dist(p, q) * K
    known_len["Roof B"]["wall_flash_lf"] = (B[3] - B[1]) * K     # B's west edge abuts the larger roof A
    # ---- title block
    page.draw_rect(pymupdf.Rect(2031, 1455, 2555, 1691), color=BLACK, width=2.25)
    text(page, 2041, 1490, "TEST SHEET - SYNTHETIC (SYMBOLS)", 14)
    text(page, 2041, 1515, "SAMPLE WAREHOUSE RE-ROOF", 14); text(page, 2041, 1540, "ROOF PLAN", 14)
    text(page, 2041, 1600, "R-102", 36)
    doc.save(str(out / "R-102-synthetic-symbols.pdf"))
    known = {"sheet": "R-102", "plan_sf": {"Roof A": round((A[2] - A[0]) * (A[3] - A[1]) * K * K),
                                          "Roof B": round((B[2] - B[0]) * (B[3] - B[1]) * K * K)},
             "counts": placed, "lengths": {r: {k: round(v, 1) for k, v in d.items()} for r, d in known_len.items()}}
    (out / "R-102-known.json").write_text(json.dumps(known, indent=1))
    return known


def make_scanned(src, out):
    s = pymupdf.open(str(src)); pg = s[0]
    pix = pg.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    from PIL import Image, ImageFilter
    import io
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
    img = img.rotate(0.4, resample=Image.BICUBIC, expand=False, fillcolor=255)
    random.seed(11)
    px = img.load(); w, h = img.size
    for _ in range(w * h // 60):                     # salt-and-pepper speckle, like a copier scan
        x, y = random.randrange(w), random.randrange(h)
        px[x, y] = random.choice((0, 200, 255))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    buf = io.BytesIO(); img.save(buf, format="PNG")
    d = pymupdf.open(); p = d.new_page(width=pg.rect.width, height=pg.rect.height)
    p.insert_image(p.rect, stream=buf.getvalue())
    d.save(str(out / "R-101-scanned.pdf"))


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "projects/TEST-SYNTH/plans")
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps(make_symbols(out), indent=1))
    make_scanned(out / "R-101-synthetic-roof-plan.pdf", out)
    print("written:", out / "R-102-synthetic-symbols.pdf", out / "R-101-scanned.pdf")
