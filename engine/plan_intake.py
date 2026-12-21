#!/usr/bin/env python3
"""
=======================================================================
Step 1 of the automated pipeline:

    plans + specs (PDF)  ->  plan_intake.py  ->  intake report + page images + draft project.py
                         ->  Claude reviews images, completes the takeoff in project.py
                         ->  build_project.py  ->  Bid PDF + PM Summary PDF + internal estimate

    python3 plan_intake.py <out_dir> <file1.pdf> [file2.pdf ...] [--slug NAME] [--dpi 110]

What it does (deterministic, every fact cited to file + page):
  * Sheet index: sheet number, title, page size, text/no-text, discipline classification
    (roof plan, roof details, specs, structural, mechanical/MEP, general, bid/contract forms).
  * Fact extraction by pattern: roof areas, slopes, deck type, existing system & layers, new system,
    insulation/R-value, manufacturers, warranty, wind design (ASCE 7, Vult, exposure, risk cat.),
    HVHZ / NOA / FL product approval, spec sections (Div 07 + Div 01), bid date, pre-bid, bonds,
    prevailing wage / federal funding flags, counts of roof items mentioned (drains, scuppers, curbs...).
  * Renders roof plans, details and image-only (scanned) pages to PNG for visual takeoff.
  * Writes intake.md (human report + RFI starter list), intake.json, and draft_project.py
    (JOB / BID / PM skeleton with every unknown marked TODO).

It never invents quantities. Counts of words are NOT quantities: the takeoff is completed from
the drawings (visual review) and marked "estimated - field-verify".
"""
import json, re, sys, argparse
from pathlib import Path
from collections import defaultdict

import pdfplumber
import pypdfium2 as pdfium

# ------------------------------------------------------------------ classification
CLASSES = [  # (class, weight patterns) - first match by score wins
    ("roof_plan",   [r"\broof\s*plan\b", r"\broofing\s*plan\b", r"\bdemo(lition)?\s*roof\s*plan\b", r"\bnew\s*roof\s*plan\b",
                     r"\bexisting\s*roof\s*plan\b", r"\bkey\s*plan\b"]),
    ("roof_details", [r"\broof(ing)?\s*details?\b", r"\bflashing\b", r"\bcoping\b", r"\bparapet\b", r"\bscupper\b",
                      r"\bcurb\b", r"\bedge\s*metal\b", r"\bpenetration\b", r"\bcricket\b"]),
    ("specs",       [r"\bsection\s*0[0-9]\s?\d{2}\s?\d{2}\b", r"\bpart\s*1\s*-?\s*general\b", r"\bsubmittals\b",
                     r"\bquality\s*assurance\b", r"\bproduct\s*data\b"]),
    ("structural",  [r"\bstructural\b", r"\bjoist\b", r"\bsteel\s*deck\b", r"\bframing\s*plan\b", r"\bbeam\b"]),
    ("mep",         [r"\bmechanical\b", r"\bplumbing\b", r"\belectrical\b", r"\bRTU\b", r"\bexhaust\s*fan\b", r"\bductwork\b"]),
    ("bid_forms",   [r"\binvitation\s*to\s*bid\b", r"\bbid\s*form\b", r"\binstructions\s*to\s*bidders\b", r"\baffidavit\b",
                     r"\binsurance\s*requirements\b", r"\bdavis[\s-]*bacon\b", r"\bwage\s*(rate|determination)\b"]),
    ("general",     [r"\bcover\s*sheet\b", r"\bsheet\s*index\b", r"\bgeneral\s*notes\b", r"\bcode\s*(summary|analysis)\b",
                     r"\bsite\s*plan\b", r"\blife\s*safety\b"]),
]
SHEET_NO = re.compile(r"\b((?:R|A|S|M|P|E|G|T|C|D|AR|RF)[-\s]?\d{1,3}(?:\.\d{1,2})?[A-Z]?)\b")

# ------------------------------------------------------------------ fact patterns (label, regex, group)
FACTS = [
    ("roof_area",      r"(\d{1,3}(?:,\d{3})+|\d{4,6})\s*(?:\+/-\s*)?(?:S\.?F\.?|SQ\.?\s*F(?:EE)?T|SQUARE\s*FEET)\b", 1),
    ("roof_squares",   r"(\d{1,4}(?:\.\d)?)\s*(?:ROOFING\s*)?SQUARES\b", 1),
    ("slope",          r"(\d+/\d+\s*(?:\"|IN(?:CH)?)?\s*(?:PER|/)\s*(?:FOOT|FT|')|\d{1,2}(?:\.\d+)?\s*[:/]\s*12\b|\d{1,2}\s*\"\s*/\s*12\s*\")", 1),
    ("scale",          r"SCALE\s*:?\s*(\d+/\d+\"?\s*=\s*1'\s*-?\s*0\"?|1\"?\s*=\s*\d+'\s*-?\s*0?\"?|NTS|NOT\s*TO\s*SCALE)", 1),
    ("deck",           r"\b(STEEL|METAL|CONCRETE|GYPSUM|WOOD|PLYWOOD|OSB|TECTUM|CEMENTITIOUS|LIGHTWEIGHT\s*(?:INSULATING\s*)?CONCRETE|LWIC)\s*(?:ROOF\s*)?(?:DECK|SHEATHING)", 1),
    ("existing_system", r"\b(?:EXISTING|REPLACEMENT\s*OF\s*ALL|REMOVE\s*(?:ALL\s*)?(?:EXISTING\s*)?)\s+(?:ROOF(?:ING)?[^.\n]{0,40}?)?(BUILT[\s-]*UP|BUR|MODIFIED\s*BITUMEN|MOD\s*BIT|SBS|APP|TPO|PVC|EPDM|SINGLE[\s-]*PLY|COMPOSITION\s*SHINGLES?|SHINGLES?|TILE|METAL|GRAVEL|COAL\s*TAR|SPF|SPRAY\s*FOAM)", 1),
    ("new_system",     r"\b(\d{2,3}[\s-]*MIL\s*(?:TPO|PVC|EPDM|KEE)|TPO|PVC|EPDM|SBS\s*MODIFIED|MODIFIED\s*BITUMEN|BUILT[\s-]*UP|STANDING\s*SEAM|SILICONE\s*COATING|ACRYLIC\s*COATING|ARCHITECTURAL\s*SHINGLES?|CONCRETE\s*TILE|CLAY\s*TILE|(?:COMPOSITION|FIBERGLASS|ASPHALT|DIMENSIONAL)\s*SHINGLES?)\b", 1),
    ("attachment",     r"\b(FULLY[\s-]*ADHERED|MECHANICALLY[\s-]*(?:ATTACHED|FASTENED)|INDUCTION[\s-]*WELD(?:ED)?|RHINOBOND|BALLASTED|LOW[\s-]*RISE\s*FOAM|HOT[\s-]*MOPPED|TORCH(?:[\s-]*APPLIED)?|SELF[\s-]*ADHERED)\b", 1),
    ("insulation",     r"\b((?:TAPERED\s*)?POLYISO(?:CYANURATE)?|EPS|XPS|PERLITE|WOOD\s*FIBER|MINERAL\s*WOOL|COVER\s*BOARD|HD\s*ISO|DENSDECK|GYPSUM\s*COVER\s*BOARD)\b", 1),
    ("r_value",        r"\bR[\s-]?(\d{1,2}(?:\.\d)?)\b(?!\s*-?\s*\d{3})", 1),
    ("layers",         r"\b(ONE|TWO|THREE|1|2|3)\s*(?:\(\d\)\s*)?(?:EXISTING\s*)?(?:ROOF(?:ING)?\s*)?LAYERS?\b", 1),
    ("manufacturer",   r"\b(GAF|CARLISLE|FIRESTONE|HOLCIM|ELEVATE|JOHNS\s*MANVILLE|JM|SIKA|SARNAFIL|VERSICO|MULE[\s-]*HIDE|SOPREMA|TREMCO|GARLAND|POLYGLASS|IKO|OWENS\s*CORNING|CERTAINTEED|ATLAS|TAMKO|BORAL|EAGLE\s*ROOFING|WESTLAKE|DUROLAST|DURO[\s-]*LAST|FIBERTITE|GACO|HENRY|APOC|KARNAK)\b", 1),
    ("warranty",       r"\b(\d{1,2})[\s-]*(?:YEAR|YR)\.?\s*(?:MANUFACTURER'?S?\s*)?(?:NDL|NO[\s-]*DOLLAR[\s-]*LIMIT|TOTAL\s*SYSTEM|SYSTEM|WATERTIGHT|ROOF(?:ING)?|LABOR\s*(?:AND|&)\s*MATERIAL|WORKMANSHIP|CONTRACTOR'?S?)?\s*WARRANTY", 1),
    ("wind_code",      r"\b(ASCE\s*7[\s-]*\d{2})\b", 1),
    ("wind_speed",     r"\b(?:V\s*ULT|ULTIMATE\s*(?:DESIGN\s*)?WIND\s*SPEED|BASIC\s*WIND\s*SPEED|DESIGN\s*WIND\s*SPEED)\s*[=:]?\s*(\d{3})\s*MPH", 1),
    ("exposure",       r"\bEXPOSURE\s*(?:CATEGORY\s*)?[:=]?\s*([BCD])\b", 1),
    ("risk_category",  r"\bRISK\s*CATEGORY\s*[:=]?\s*(I{1,3}V?|IV|[1-4])\b", 1),
    ("fbc",            r"\b((?:20\d{2})\s*FLORIDA\s*BUILDING\s*CODE[^.\n]{0,40}|FBC\s*(?:20\d{2}|\d(?:st|nd|rd|th)\s*ED(?:ITION)?))", 1),
    ("hvhz",           r"\b(HVHZ|HIGH[\s-]*VELOCITY\s*HURRICANE\s*ZONE|MIAMI[\s-]*DADE\s*NOA|NOA\s*(?:NO\.?|#)?\s*[\d-]+)\b", 1),
    ("fl_approval",    r"\b(FL\s*#\s*\d{4,6}(?:\.\d+)?(?:-R\d+)?|FL\s*\d{4,6}\.\d+(?:-R\d+)?|FLORIDA\s*PRODUCT\s*APPROVAL)\b", 1),
    ("fm_ul",          r"\b(FM\s*(?:1-\d{2,3}|4470|GLOBAL)|UL\s*(?:580|1897|790)|CLASS\s*A\s*FIRE)\b", 1),
    ("spec_section",   r"\b(?:SECTION\s*)?(0[17]\s?\d{2}\s?\d{2})\b", 1),
    ("bid_date",       r"\b(?:BIDS?\s*(?:ARE\s*)?(?:DUE|MUST\s*BE\s*RECEIVED|OPENING|SHALL\s*BE\s*RECEIVED)[^.\n]{0,40}?)((?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\.?\s*\d{1,2}(?:ST|ND|RD|TH)?,?\s*\d{4})", 1),
    ("pre_bid",        r"\b(PRE[\s-]*BID\s*(?:MEETING|CONFERENCE)[^.\n]{0,90})", 1),
    ("bond",           r"\b(BID\s*BOND|PERFORMANCE\s*(?:AND|&)\s*PAYMENT\s*BONDS?|PAYMENT\s*(?:AND|&)\s*PERFORMANCE\s*BONDS?|BID\s*SECURITY)\b", 1),
    ("retainage",      r"\bRETAINAGE[^.\n]{0,30}?(\d{1,2}\s*%)", 1),
    ("liquidated",     r"\b(LIQUIDATED\s*DAMAGES[^.\n]{0,60})", 1),
    ("schedule",       r"\b(\d{1,3})\s*(?:CONSECUTIVE\s*|CALENDAR\s*|WORKING\s*)?DAYS\b", 1),
    ("federal",        r"\b(DAVIS[\s-]*BACON|PREVAILING\s*WAGE|CDBG|HUD|BUILD\s*AMERICA|BABA|SECTION\s*3|SAM\.GOV|CWHSSA|FEMA)\b", 1),
    ("asbestos",       r"\b(ASBESTOS|ACM|HAZARDOUS\s*MATERIALS?\s*(?:SURVEY|REPORT))\b", 1),
    ("moisture",       r"\b(INFRARED|IR\s*SCAN|MOISTURE\s*SURVEY|CORE\s*(?:CUT|SAMPLE)S?|WET\s*INSULATION)\b", 1),
]
COUNT_WORDS = {  # mentions only - NOT quantities
    "drain": r"\bROOF\s*DRAINS?\b|\bDRAINS?\b", "overflow": r"\bOVERFLOW\b", "scupper": r"\bSCUPPERS?\b",
    "curb": r"\bCURBS?\b", "rtu": r"\bRTUS?\b|\bROOF\s*TOP\s*UNITS?\b|\bROOFTOP\s*UNITS?\b",
    "hatch": r"\bROOF\s*HATCH(?:ES)?\b", "skylight": r"\bSKYLIGHTS?\b", "pipe": r"\bPIPE\s*(?:PENETRATIONS?|BOOTS?|FLASHINGS?)\b|\bVENT\s*STACKS?\b",
    "coping": r"\bCOPINGS?\b", "edge": r"\b(?:EDGE\s*METAL|GRAVEL\s*STOP|DRIP\s*EDGE|FASCIA)\b", "gutter": r"\bGUTTERS?\b",
    "expansion_joint": r"\bEXPANSION\s*JOINTS?\b", "walkway": r"\bWALK(?:WAY)?\s*PADS?\b", "lightning": r"\bLIGHTNING\s*PROTECTION\b",
    "parapet": r"\bPARAPETS?\b", "cricket": r"\bCRICKETS?\b|\bSADDLES?\b", "equipment_support": r"\bEQUIPMENT\s*SUPPORTS?\b|\bPIPE\s*SUPPORTS?\b",
}


def scale_ft_per_in(scale_txt):
    """'1/16" = 1'-0"' -> 16.0 ft per paper inch; '1" = 20'' -> 20.0; NTS -> None."""
    t = scale_txt.upper().replace(" ", "")
    m = re.match(r"(\d+)/(\d+)\"?=1'", t)
    if m:
        return float(m.group(2)) / float(m.group(1))
    m = re.match(r"1\"?=(\d+)'", t)
    if m:
        return float(m.group(1))
    return None


def vector_shapes(page, ft_per_in, min_in=1.5):
    """Best-effort: closed rectangles / polygons drawn on a roof plan, converted to feet.
    CAD exports often draw outlines as loose segments, so absence of shapes proves nothing."""
    out = []
    W, H = page.width, page.height
    polys = [[(r["x0"], r["top"]), (r["x1"], r["top"]), (r["x1"], r["bottom"]), (r["x0"], r["bottom"])] for r in page.rects]
    for c in page.curves:
        pts = c.get("pts") or []
        if len(pts) >= 4 and abs(pts[0][0] - pts[-1][0]) < 2 and abs(pts[0][1] - pts[-1][1]) < 2:
            polys.append(pts)
    for pts in polys:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        w_in, h_in = (max(xs) - min(xs)) / 72, (max(ys) - min(ys)) / 72
        if w_in < min_in or h_in < min_in:
            continue
        if min(xs) > 0.7 * W and min(ys) > 0.65 * H:   # title block
            continue
        a = 0.0; per = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1; per += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        k = ft_per_in / 72.0
        out.append({"w_ft": round(w_in * ft_per_in, 1), "h_ft": round(h_in * ft_per_in, 1),
                    "area_sf": round(abs(a) / 2 * k * k), "perimeter_lf": round(per * k)})
    return sorted(out, key=lambda d: -d["area_sf"])[:12]


def vector_shapes_mupdf(pdf_path, page_no, ft_per_in, min_in=1.5):
    """PyMuPDF path reader (more complete on CAD exports): closed paths + rectangles, in feet."""
    try:
        import pymupdf
    except ImportError:
        return None
    doc = pymupdf.open(str(pdf_path)); pg = doc[page_no - 1]
    W, H = pg.rect.width, pg.rect.height
    polys = []
    import geom as GM
    for d in pg.get_drawings():   # v2.0: sub-paths split (geom.rings); 1.x joined every line of a path into one list
        for r in GM.rings(d):
            if len(r) >= 4 and abs(r[0][0] - r[-1][0]) < 2 and abs(r[0][1] - r[-1][1]) < 2 or len(r) == 4:
                polys.append(r)
    out, seen = [], set()
    for pts in polys:
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        w_in, h_in = (max(xs) - min(xs)) / 72, (max(ys) - min(ys)) / 72
        if w_in < min_in or h_in < min_in or (min(xs) > 0.7 * W and min(ys) > 0.65 * H):
            continue
        a = per = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
            a += x1 * y2 - x2 * y1; per += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        k = ft_per_in / 72.0
        key = (round(min(xs)), round(min(ys)), round(w_in, 1), round(h_in, 1))
        if key in seen: continue
        seen.add(key)
        out.append({"w_ft": round(w_in * ft_per_in, 1), "h_ft": round(h_in * ft_per_in, 1),
                    "area_sf": round(abs(a) / 2 * k * k), "perimeter_lf": round(per * k)})
    return sorted(out, key=lambda d: -d["area_sf"])[:12]


def classify(text):
    t = text.upper()
    scores = {}
    for cls, pats in CLASSES:
        scores[cls] = sum(len(re.findall(p, t, re.I)) * (3 if i == 0 else 1) for i, p in enumerate(pats))
    best = max(scores, key=scores.get)
    return (best if scores[best] > 0 else "other"), scores


def sheet_title(words_text):
    m = re.search(r"\b((?:EXISTING|NEW|DEMO(?:LITION)?|PARTIAL|OVERALL)?\s*ROOF(?:ING)?\s*(?:PLAN|DETAILS?)[A-Z \-&]{0,25})", words_text, re.I)
    return m.group(1).strip() if m else ""


def analyze(paths, out_dir, slug, dpi):
    out = Path(out_dir); (out / "pages").mkdir(parents=True, exist_ok=True)
    sheets, facts, counts, geometry = [], defaultdict(list), defaultdict(int), []
    for path in paths:
        path = Path(path)
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                w_in, h_in = page.width / 72, page.height / 72
                image_only = len(text.split()) < 15
                ocr = None
                if image_only and page.images:   # v1.9 Master Prompt 4: scanned / raster page -> Tesseract OCR
                    try:
                        import auto_measure as AM
                        ow = AM.ocr_page(path, i)
                        ocr = AM.ocr_lines(ow)
                        text = "\n".join(t for _, t, _ in ocr)
                    except Exception as e:  # OCR missing -> still flagged for visual review
                        ocr = []; print(f"OCR unavailable on {path.name} p.{i}: {e}")
                cls, _ = classify(text)
                big = max(w_in, h_in) >= 17  # large-format drawing sheet
                # sheet number: prefer bottom-right corner (title block)
                crop = page.crop((page.width * 0.6, page.height * 0.75, page.width, page.height))
                tb = (crop.extract_text() or "") if not image_only else ""
                if ocr:   # title block = OCR lines in the bottom-right corner
                    tb = " ".join(t for bb, t, c in ocr if bb[0] > page.width * 0.6 and bb[1] > page.height * 0.75)
                sn = SHEET_NO.findall(tb) or SHEET_NO.findall(text[-400:] if big else "")
                blank = image_only and not page.images and not page.curves and not page.rects and not page.lines
                rec = {"file": path.name, "page": i, "size_in": f"{w_in:.0f}x{h_in:.0f}", "large_format": big,
                       "words": len(text.split()), "image_only": image_only and not blank,
                       "class": "blank" if blank else ("scanned" if image_only else cls),
                       "ocr": (None if ocr is None else {"lines": len(ocr), "class": cls,
                               "mean_conf": round(sum(c for _, _, c in ocr) / len(ocr), 1) if ocr else 0}),
                       "sheet_no": sn[0] if sn else "", "title": sheet_title(text)}
                sheets.append(rec)
                up = text.upper()
                for label, pat, g in FACTS:
                    for m in re.finditer(pat, up, re.I):
                        val = re.sub(r"\s+", " ", m.group(g)).strip()
                        ctx = re.sub(r"\s+", " ", up[max(0, m.start() - 60): m.end() + 60]).strip()
                        facts[label].append({"value": val, "file": path.name, "page": i, "context": ctx})
                for k, pat in COUNT_WORDS.items():
                    counts[k] += len(re.findall(pat, up))
                if cls == "roof_plan" and not image_only:
                    sc = re.search(FACTS[3][1], up, re.I)
                    fpi = scale_ft_per_in(sc.group(1)) if sc else None
                    if fpi:
                        shapes = vector_shapes_mupdf(path, i, fpi)
                        if shapes is None:
                            shapes = vector_shapes(page, fpi)
                        if shapes:
                            geometry.append({"file": path.name, "page": i, "scale": sc.group(1), "shapes": shapes})
        # render the pages Claude must look at
        doc = pdfium.PdfDocument(str(path))
        for rec in sheets:
            if rec["file"] != path.name:
                continue
            if rec["class"] in ("roof_plan", "roof_details", "scanned", "structural") or (rec["large_format"] and rec["class"] != "specs"):
                pg = doc[rec["page"] - 1]
                scale = dpi / 72 if not rec["large_format"] else min(dpi, 90) / 72
                img = pg.render(scale=scale).to_pil()
                fn = f"{path.stem[:40]}_p{rec['page']:03d}_{rec['class']}.png"
                img.save(out / "pages" / fn)
                rec["image"] = f"pages/{fn}"
    # de-duplicate facts by value, keep first 6 citations each
    summary = {}
    for label, lst in facts.items():
        seen, keep = {}, []
        for f in lst:
            if f["value"] not in seen:
                seen[f["value"]] = 1
                keep.append(f)
        summary[label] = keep[:12]
    result = {"slug": slug, "files": [Path(p).name for p in paths], "sheets": sheets,
              "facts": summary, "mention_counts": dict(counts), "geometry": geometry}
    (out / "intake.json").write_text(json.dumps(result, indent=1))
    (out / "intake.md").write_text(report_md(result))
    (out / "draft_project.py").write_text(draft_project(result))
    return result


def _vals(r, k, n=6):
    return ", ".join(sorted({f["value"] for f in r["facts"].get(k, [])})[:n]) or "—"


def _cite(r, k):
    f = r["facts"].get(k)
    return f"{f[0]['file']} p.{f[0]['page']}" if f else ""


RFI_RULES = [  # (fact key missing -> RFI text)
    ("deck", "Confirm roof deck type and condition (structural sheets / cores)."),
    ("existing_system", "Confirm existing roof system and number of layers (core cuts)."),
    ("moisture", "Provide moisture / IR survey or core results; base bid will carry a wet-insulation unit price."),
    ("asbestos", "Confirm asbestos survey status for existing roofing (abatement excluded unless provided)."),
    ("wind_speed", "Provide wind design criteria (Vult, exposure, risk category) or confirm contractor-provided uplift design."),
    ("new_system", "Confirm specified roof system / basis-of-design and approved equals."),
    ("warranty", "Confirm required manufacturer warranty type and term."),
    ("roof_area", "Confirm roof areas by section (no areas stated on drawings; takeoff measured from plans)."),
]


def report_md(r):
    r = dict(r); r["sheets"] = [x for x in r["sheets"] if x["class"] != "blank"]
    o = [f"# Blueprint Intake — {r['slug']}\n",
         f"Files: {', '.join(r['files'])} · {len(r['sheets'])} pages · "
         f"{sum(s['image_only'] for s in r['sheets'])} image-only (need visual review)\n",
         "> Automated extraction. Every value is cited to file/page and must be confirmed against the drawings. "
         "Mention counts are NOT quantities.\n",
         "## 1 · Sheet index\n| File | Pg | Sheet | Class | Title | Size (in) | Words | Image |\n|---|---:|---|---|---|---|---:|---|"]
    for s in r["sheets"]:
        o.append(f"| {s['file'][:34]} | {s['page']} | {s['sheet_no']} | {s['class'] + (f" (OCR {s['ocr']['lines']} lines, conf {s['ocr']['mean_conf']}, reads as {s['ocr']['class']})" if s.get('ocr') else '')} | {s['title'][:30]} | {s['size_in']} | {s['words']} | {s.get('image','')} |")
    o.append("\n## 2 · Key facts found\n| Item | Values found | First citation |\n|---|---|---|")
    labels = [("Roof area (SF)", "roof_area"), ("Squares", "roof_squares"), ("Slope", "slope"), ("Scale", "scale"),
              ("Deck", "deck"), ("Existing system", "existing_system"), ("Layers", "layers"), ("New system", "new_system"),
              ("Attachment", "attachment"), ("Insulation", "insulation"), ("R-value", "r_value"), ("Manufacturers", "manufacturer"),
              ("Warranty (yr)", "warranty"), ("Wind code", "wind_code"), ("Wind speed (mph)", "wind_speed"), ("Exposure", "exposure"),
              ("Risk category", "risk_category"), ("FBC edition", "fbc"), ("HVHZ / NOA", "hvhz"), ("FL approval", "fl_approval"),
              ("FM / UL", "fm_ul"), ("Spec sections", "spec_section"), ("Bid date", "bid_date"), ("Pre-bid", "pre_bid"),
              ("Bonds", "bond"), ("Retainage", "retainage"), ("Liquidated damages", "liquidated"), ("Schedule (days)", "schedule"),
              ("Federal / prevailing wage", "federal"), ("Asbestos", "asbestos"), ("Moisture / cores", "moisture")]
    for lab, k in labels:
        o.append(f"| {lab} | {_vals(r, k, 8)} | {_cite(r, k)} |")
    o.append("\n## 3 · Roof items mentioned (word counts — verify on plans)\n" +
             " · ".join(f"{k}: {v}" for k, v in sorted(r["mention_counts"].items()) if v))
    o.append("\n## 3b · Geometry check (vector shapes x drawing scale — best effort)")
    stated = [float(f["value"].replace(",", "")) for f in r["facts"].get("roof_area", [])]
    if not r.get("geometry"):
        o.append("No closed vector outlines found on roof plans (common for CAD exports or scans): measure from images / dimension strings.")
    for g in r.get("geometry", []):
        o.append(f"**{g['file']} p.{g['page']}** at {g['scale']}:\n\n| Shape | W × H (ft) | Area (SF) | Perimeter (LF) | Matches stated area? |\n|---|---|---:|---:|---|")
        for j, sh in enumerate(g["shapes"], 1):
            match = next((a for a in stated if abs(a - sh["area_sf"]) / max(a, 1) <= 0.05), None)
            flag = f"yes ({match:,.0f})" if match else ("**NO — conflict, RFI**" if stated else "no stated area")
            o.append(f"| {j} | {sh['w_ft']} × {sh['h_ft']} | {sh['area_sf']:,} | {sh['perimeter_lf']:,} | {flag} |")
    o.append("\n## 4 · Takeoff worklist (Claude visual review)\n"
             "1. Open each `roof_plan` image: identify roof sections, read stated areas or dimension strings × scale; record plan SF + slope per section.\n"
             "2. Count drains, overflow drains/scuppers, curbs/RTUs, pipes, hatches, skylights per section from the plan legend/tags.\n"
             "3. Perimeter: edge metal LF, coping LF, wall-flashing LF (parapet lengths × height noted).\n"
             "4. `roof_details`: confirm assembly (deck → insulation → cover board → membrane), attachment, metal gauges.\n"
             "5. `specs` Div 07 / Div 01: warranty, submittals, approved manufacturers, bonds, retainage, schedule, LDs.\n"
             "6. Record every quantity as *estimated — field-verify*; anything unreadable becomes an RFI or unit price.")
    o.append("\n## 5 · RFI starter list (facts not found in the documents)")
    n = 0
    for k, txt in RFI_RULES:
        if not r["facts"].get(k):
            n += 1; o.append(f"{n}. {txt}")
    if r["facts"].get("federal"):
        n += 1; o.append(f"{n}. Federal funding flags found ({_vals(r,'federal')}): confirm wage decision incl. Roofer classification, BABA, Section 3, SAM.gov (addendum §D).")
    if r["facts"].get("hvhz"):
        n += 1; o.append(f"{n}. HVHZ / NOA references found: confirm NOA assembly and engineering scope.")
    if not n:
        o.append("None generated automatically — review drawings for conflicts.")
    return "\n".join(o)


def draft_project(r):
    area = r["facts"].get("roof_area", [])
    hint = f"# Areas found on drawings: {', '.join(f['value']+' ('+f['file']+' p.'+str(f['page'])+')' for f in area[:6])}" if area else "# No areas stated - measure from roof plan images."
    return f'''"""DRAFT project file generated by plan_intake.py for {r['slug']}.
Complete every TODO from the drawings (see intake.md + pages/*.png), then run:
    python3 build_project.py <this file> <out_dir> <logo.png>
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

SLUG = "{r['slug']}"
{hint}
# Spec sections found: {_vals(r, 'spec_section', 20)}
# Systems mentioned: {_vals(r, 'new_system', 8)} | deck: {_vals(r, 'deck', 4)} | existing: {_vals(r, 'existing_system', 4)}
JOB = {{
    "name": "{r['slug']}", "crews": 1, "crane_days": 0,   # TODO crews / crane days
    "warranty_years": 20,                                # TODO from spec ({_vals(r, 'warranty', 4)})
    "hvhz": {bool(r['facts'].get('hvhz'))}, "bond": {bool(r['facts'].get('bond'))},
    "sections": [
        # TODO one dict per roof section, from the roof plan:
        # {{"name": "Roof A", "plan_sf": 0, "slope": 0.25, "tearoff": "bur_gravel", "tearoff_layers": 1,
        #   "insul_avg_in": 0, "tapered": True, "coverboard": True, "system": "TPO-60-FA",
        #   "pipe": 0, "curb": 0, "drain": 0, "scupper": 0, "edge_lf": 0, "coping_lf": 0, "wall_flash_lf": 0}},
    ],
}}
BID = {{}}   # TODO copy projects/SAMPLE/project.py BID and adapt (scope, exclusions, specs, alternates)
PM = {{}}    # TODO facts, milestones, compliance, submittals, risks from intake.md
'''


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir"); ap.add_argument("files", nargs="+")
    ap.add_argument("--slug", default="PROJECT"); ap.add_argument("--dpi", type=int, default=110)
    a = ap.parse_args()
    res = analyze(a.files, a.out_dir, a.slug, a.dpi)
    print(f"{len(res['sheets'])} pages -> {a.out_dir}/intake.md, intake.json, draft_project.py, pages/")
