#!/usr/bin/env python3
"""
================================================================================
A second estimator who never saw the first one's work.

    python3 verify_bid.py <bid.pdf> <pm_summary.pdf> --plans <plan PDFs> [--specs <spec PDFs>] [--out report.pdf]

1. CLAIMS  - read ONLY the finished Bid PDF and PM Summary PDF: every area, length, count, roof system, spec section,
             warranty term, wind design value, insulation R-value, drawing scale, sheet reference and exclusion.
2. BLIND   - read the drawings/specs from scratch. It never opens takeoff.json, project.py or the estimate: areas are
             re-measured from the vector outlines x the printed scale, symbols re-counted from the plan legend (or the
             printed "TYP. N" notes), lengths re-measured from the outline / legend line styles, the system, warranty,
             wind and R-value re-read from the general notes, each cited spec section searched in the spec book.
             (It reuses the measuring primitives in auto_measure.py - a ruler, not the first estimator's answers.)
3. COMPARE - claim by claim: MATCH / MISMATCH (areas 2%, lengths 3%, counts + systems exact) / NOT FOUND, and the
             other way round: anything on the drawings with no quantity in the bid = MISSING FROM BID.
             Exclusions are listed as NOTED (scope decisions, not quantities).
Any MISMATCH, NOT FOUND or MISSING FROM BID fails build_project QA, exactly like an open placeholder.
"""
import argparse, html, re, sys
from pathlib import Path

import pymupdf

import auto_measure as AM
import geom as GM

TOL = {"area": 0.02, "length": 0.03}
FAIL = ("MISMATCH", "NOT FOUND", "MISSING FROM BID")
RFI_MARK = "Quantity RFI \u2014 "   # v1.14 autofix: a disputed quantity named on the bid as an RFI (never silently passed)
COUNT_ITEMS = ["drain", "overflow_drain", "curb", "hatch", "pipe", "scupper", "skylight", "downspout"]
LEN_ITEMS = ["coping", "wall_flash", "edge", "gutter", "head_wall"]   # v1.17 head_wall
LABEL = {"drain": "roof drains", "overflow_drain": "overflow drains", "curb": "curbs", "hatch": "roof hatches",
         "pipe": "pipe penetrations", "scupper": "scuppers", "skylight": "skylights", "downspout": "downspouts",
         "coping": "coping", "wall_flash": "wall / base flashing", "edge": "edge metal", "gutter": "gutter", "head_wall": "head-wall trim",
         "cricket": "crickets", "plan_sf": "roof area", "total_sf": "total roof area", "system": "roof system",
         "warranty_yr": "NDL warranty term", "wind_mph": "wind speed", "exposure": "exposure", "risk_cat": "risk category",
         "r_value": "insulation R-value", "scale": "drawing scale", "sheet": "sheet reference",
         "spec_section": "spec section", "exclusion": "exclusion", "roof area": "roof area"}
KIND_ORDER = ["missing", "area", "system", "count", "length", "fact", "spec", "sheet", "exclusion"]


# ============================================================================ helpers
def _num(s):
    return float(s.replace(",", ""))


def pdf_text(path):
    return "\n".join(p.get_text() for p in pymupdf.open(str(path)))


def flat(t):
    """PDF text -> one line: words wrapped at a hyphen re-joined, newlines -> spaces."""
    t = re.sub(r"-\n(?=[A-Z0-9])", "-", t)
    return re.sub(r"\s+", " ", t)


def system_key(t):
    """Printed system description -> engine system key (TPO-60-FA ...). None if no membrane named."""
    u = t.upper()
    if re.search(r"STANDING[- ]SEAM|SSMR", u):
        g = re.search(r"(\d\d) ?-?GA", u)
        return f"SSMR-{g.group(1) if g else '24'}GA"
    mem = next((k for k, rx in (("TPO", r"\bTPO\b"), ("PVC", r"\bPVC\b"), ("EPDM", r"\bEPDM\b"),
                                ("SBS", r"\bSBS\b|MODIFIED BIT"), ("BUR", r"BUILT-UP ROOF(?!.*REMOVE)|\bBUR-4"),
                                ("SILICONE", r"SILICONE"), ("ACRYLIC", r"ACRYLIC"), ("SHINGLE", r"SHINGLE"),
                                ("TILE", r"CONCRETE TILE")) if re.search(rx, u)), None)
    if mem in ("TPO", "PVC", "EPDM"):
        mil = re.search(r"(\d\d)[- ]?MIL", u)
        att = "FA" if re.search(r"FULLY ADHERED|\bFA\b|ADHERED", u) else ("MF" if re.search(r"MECHANICALLY|\bMF\b", u) else "?")
        return f"{mem}-{mil.group(1) if mil else '?'}-{att}"
    return {"SBS": "SBS-2PLY", "BUR": "BUR-4PLY", "SHINGLE": "SHINGLE-ARCH", "TILE": "TILE-CONCRETE"}.get(mem, mem)


SHEET_RX = re.compile(r"(?<![-\w])([A-Z]{1,2}-?\d{3}[A-Z]?)\b")   # v1.13: not inside a slug like SYNTH-R101
SPEC_RX = re.compile(r"\b(0[1-9]) (\d\d) (\d\d)\b")


# ============================================================================ 1. claims (bid + PM PDFs only)
def _details(det):
    """'12 drains (6 RD + 6 OD) • 2 RTU curbs + hatch • 706 LF coping' -> counts, lengths"""
    c, L = {}, {}
    d = re.sub(r"\([^)]*\)", "", det)
    d = re.sub(r"(\w)-\s+(\w)", r"\1-\2", d)   # v2.1b: a word hyphen-wrapped across a PDF line ("head- wall")
    for n, w in re.findall(r"(\d+) (?:RTU |roof |overflow )?(drains?|curbs?|pipes?|scuppers?|hatch(?:es)?|skylights?|downspouts?)", d, re.I):
        k = {"drain": "drain", "curb": "curb", "pipe": "pipe", "scupper": "scupper", "hatch": "hatch",
             "skylight": "skylight", "downspout": "downspout"}[re.sub(r"s$", "", re.sub(r"hatches$", "hatch", w.lower()))]   # v1.13: "pipes" -> pipe (was "pip")
        c[k] = c.get(k, 0) + int(n)
    if re.search(r"\+ ?hatch", d, re.I) and "hatch" not in c:
        c["hatch"] = 1
    for n, w in re.findall(r"([\d,]+(?:\.\d)?) LF (coping|wall flashing|edge(?: metal)?|gutters?|head-wall trim)", d, re.I):
        k = {"coping": "coping", "wall flashing": "wall_flash", "gutter": "gutter", "gutters": "gutter",
             "head-wall trim": "head_wall"}.get(w.lower(), "edge")
        L[k] = L.get(k, 0) + _num(n)
    return c, L


def pm_table(pm_words):
    """PM 'Takeoff by Roof Section' table read by column position: [(name, system, plan SF text, details, ref)]."""
    rows = []
    for ws in pm_words:
        hdr = [w for w in ws if w[4] == "SECTION"]
        for h in hdr:
            line = [w for w in ws if abs(w[1] - h[1]) < 2]
            names = {w[4]: w[0] for w in line}
            if not {"SYSTEM", "PLAN", "SQ", "DETAILS"} <= set(names):
                continue
            end = min([w[1] for w in ws if w[4] == "All" and w[1] > h[3]] or [1e9])
            cols = sorted([("name", h[0]), ("system", names["SYSTEM"]), ("sf", names["PLAN"]), ("sq", names["SQ"]),
                           ("det", names["DETAILS"])] + ([("ref", names["REF"])] if "REF" in names else []), key=lambda c: c[1])
            col_of = lambda x: [c for c, x0 in cols if x >= x0 - 3][-1] if x >= cols[0][1] - 3 else None
            body = [w for w in ws if h[3] < w[1] < end and col_of(w[0])]
            starts = sorted({round(w[1], 1) for w in body if col_of(w[0]) == "sf" and re.fullmatch(r"[\d,]+", w[4])})
            for i, y in enumerate(starts):
                y1 = starts[i + 1] - 1 if i + 1 < len(starts) else end
                cell = {c: [] for c, _ in cols}
                for w in sorted(body, key=lambda w: (w[1], w[0])):
                    if y - 3 <= w[1] < y1:
                        c_ = col_of(w[0])
                        if c_ == "det" and SHEET_RX.fullmatch(w[4]):   # unlabeled sheet-ref column right of details
                            c_ = "ref"
                        cell.setdefault(c_, []).append(w[4])
                j = lambda c: re.sub(r"- (?=[A-Z0-9])", "-", " ".join(cell.get(c, [])))
                rows.append((j("name"), j("system"), j("sf"), j("det"), j("ref")))
    return rows


def claims(bid_text, pm_text, pm_words=()):
    """Every checkable statement in the finished documents. Returns list of dicts:
    {kind, item, section, value, doc, says, ref}"""
    out = []
    B, P = flat(bid_text), flat(pm_text)
    add = lambda **k: out.append(k)
    # --- PM takeoff table (per section, read by column position)
    for name, sys_, sf, det, ref_txt in pm_table(pm_words):
        ref = SHEET_RX.findall(ref_txt + " " + det)
        ref += re.findall(r"\b0\d \d\d \d\d\b", ref_txt + " " + det)
        det = re.sub(SHEET_RX.pattern + r",?", " ", re.sub(r"\b0\d \d\d \d\d(?:-\d+)?\b,?", " ", det))   # v1.13: spec refs too
        det = re.sub(r"\s+", " ", det)
        add(kind="area", item="plan_sf", section=name, value=_num(sf), doc="PM summary", says=f"{sf} SF", ref=ref)
        add(kind="system", item="system", section=name, value=sys_.split(" (")[0], doc="PM summary", says=sys_, ref=ref)
        c, L = _details(det)
        for k, v in c.items():
            add(kind="count", item=k, section=name, value=v, doc="PM summary", says=f"{v} {LABEL[k]}", ref=ref)
        for k, v in L.items():
            add(kind="length", item=k, section=name, value=v, doc="PM summary", says=f"{v:,.0f} LF {LABEL[k]}", ref=ref)
    # --- bid: total area, system, scope counts / lengths
    m = re.search(r"~?([\d,]{5,}) SF (?:measured|total|of roof)", B)
    if m:
        add(kind="area", item="total_sf", section="Job", value=_num(m.group(1)), doc="bid", says=m.group(0), ref=[])
    m = re.search(r"System (.+?) (?:Insulation|Cover Board|Sheet Metal)", B)
    if m:
        add(kind="system", item="system", section="Job", value=system_key(m.group(1)), doc="bid", says=m.group(1), ref=[])
    scope = B   # the scope bullets (text order in the PDF puts all section headings first)
    # v1.13 (MP7): a bid may state counts/lengths once per roof section (generated bids do) - claims are job totals,
    # so the scope figures for one item are summed into one claim (a single statement stays as it is).
    agg = {}
    for n, w in re.findall(r"(\d+) (roof drains|overflow drains|RTU curbs|curbs|roof hatch(?:es)?|pipe (?:flashings|penetrations)|scuppers|skylights|drains|pipes)\b", scope):
        k = {"roof drains": "drain", "overflow drains": "overflow_drain", "RTU curbs": "curb", "curbs": "curb",
             "scuppers": "scupper", "skylights": "skylight", "drains": "drain"}.get(w, "hatch" if "hatch" in w else "pipe")
        agg.setdefault(("count", k), []).append((int(n), f"{n} {w}"))
    for n, w in re.findall(r"(?<![\d.,])~?([\d,]+(?:\.\d+)?) LF [^•▸✕;,]*?(coping|gutter|edge metal|wall flashing|head-wall trim)", scope):
        k = {"coping": "coping", "gutter": "gutter", "edge metal": "edge", "wall flashing": "wall_flash",
             "head-wall trim": "head_wall"}[w]
        agg.setdefault(("length", k), []).append((_num(n), f"~{n} LF {w}"))
    for n in re.findall(r"Downspouts:? (\d+) ea", scope):
        agg.setdefault(("count", "downspout"), []).append((int(n), f"{n} downspouts"))
    for (kind, k), L in agg.items():
        add(kind=kind, item=k, section="Job", value=sum(v for v, _ in L), doc="bid", says=" + ".join(s for _, s in L), ref=[])
    # --- warranty, wind, insulation, scale (bid + PM)
    for doc, T in (("bid", B), ("PM summary", P)):
        # 1.24: a term quoted inside an RFI / conflict line ("25-yr NDL (A190) vs 20-yr specs") is a question, not a claim
        claim_txt = "\n".join(ln for ln in T.splitlines() if not re.search(r"\bRFI\b|\bvs\.?\b", ln))
        for n in sorted(set(re.findall(r"(\d+)-(?:year|yr) (?:manufacturer )?NDL", claim_txt))):
            add(kind="fact", item="warranty_yr", section="Job", value=int(n), doc=doc, says=f"{n}-year NDL", ref=[])
        for n in sorted(set(re.findall(r"(?:Vult |, )(\d{3}) mph", T))):
            add(kind="fact", item="wind_mph", section="Job", value=int(n), doc=doc, says=f"{n} mph", ref=[])
        for n in sorted(set(re.findall(r"Exp(?:osure|\.) ([BCD])\b", T))):
            add(kind="fact", item="exposure", section="Job", value=n, doc=doc, says=f"Exposure {n}", ref=[])
        for n in sorted(set(re.findall(r"Risk Cat(?:egory|\.) (IV|III|II|I)\b", T))):
            add(kind="fact", item="risk_cat", section="Job", value=n, doc=doc, says=f"Risk Category {n}", ref=[])
        for n in sorted(set(re.findall(r"R-(\d{2}) min", T))):
            add(kind="fact", item="r_value", section="Job", value=int(n), doc=doc, says=f"R-{n} min.", ref=[])
        for n in sorted(set(re.findall(r'(1/\d+)" ?= ?1\'-0"', T))):
            add(kind="fact", item="scale", section="Job", value=n, doc=doc, says=f'{n}" = 1\'-0"', ref=[])
        # sheet references and spec sections
        for s in sorted(set(SHEET_RX.findall(T)) - {"LICENSE-NO-1", "LICENSE-NO-2"}):
            add(kind="sheet", item="sheet", section="Job", value=s, doc=doc, says=f"sheet {s}", ref=[s])
        for a, b_, c in sorted(set(SPEC_RX.findall(T))):
            add(kind="spec", item="spec_section", section="Job", value=f"{a} {b_} {c}", doc=doc, says=f"Section {a} {b_} {c}", ref=[])
    # --- exclusions (bid "NOT INCLUDED" list: items printed before an ✕)
    for ex in re.findall(r"([^✕•▸]+?) ✕", B):
        ex = ex.strip()
        ex = re.sub(r"^.*NOT INCLUDED IN THIS SCOPE ", "", ex)
        if 2 < len(ex) < 90:
            add(kind="exclusion", item="exclusion", section="Job", value=ex, doc="bid", says=ex, ref=[])
    return out


# ============================================================================ 2. blind second reading
def _scale(text):
    m = re.search(r'(\d+)/(\d+)" ?= ?1\'-0"', text)
    return (f"{m.group(1)}/{m.group(2)}", int(m.group(2)) / int(m.group(1))) if m else (None, None)   # feet per inch


def _shapes(page, excl):
    """Closed outlines >= 1.5 in each way, outside legend / title block, as (bbox, shapely polygon) in PDF points."""
    from shapely.geometry import Polygon, box
    out = []
    W, H = page.rect.width, page.rect.height
    for d in AM._drawings(page):   # v1.14: read once per page
        r = d["rect"]
        if r.width < 108 or r.height < 108 or r.width > 0.95 * W:
            continue
        c = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        if any(g.contains(c) for g in excl):
            continue
        if len(d["items"]) == 1 and d["items"][0][0] == "re":
            P = box(r.x0, r.y0, r.x1, r.y1)
        else:   # v2.0: even-odd geometry of the path's sub-paths (geom.shape_geom), closed paths only
            rs = GM.rings(d)
            if not rs or any(abs(r[0][0] - r[-1][0]) > 2 or abs(r[0][1] - r[-1][1]) > 2 for r in rs[:1]):
                continue
            P = GM.shape_geom(d)
            if P.is_empty:
                continue
        if not any(abs(P.area - q.area) < 1 and P.centroid.distance(q.centroid) < 1 for _, q in out):
            out.append(([round(v, 1) for v in r], P))
    return out


def _title(page, words=None):
    """Sheet title = the large-font words of the title block (lower-right), at least ~0.6x the sheet-number height."""
    W, H = page.rect.width, page.rect.height
    ws = [w for w in (words if words is not None else page.get_text("words")) if w[0] > 0.72 * W and w[1] > 0.72 * H]
    ids = [w[3] - w[1] for w in ws if SHEET_RX.fullmatch(w[4])]
    hmin = 0.6 * max(ids) if ids else 0
    return " ".join(w[4] for w in ws if w[3] - w[1] >= hmin).upper()


def is_roof_plan(title):
    """ROOF PLAN / MECHANICAL ROOF (PLAN) / PLUMBING ROOF PLAN; not framing, details, sections or elevations."""
    return bool(re.search(r"\bROOF\b", title)) and not re.search(r"FRAMING|DETAIL|SECTION|ELEVATION|DIAPHRAGM", title)


def _panels(page, excl, k, min_sf=150):
    """v1.13: every drawn path read as a polygon (CAD exports draw roof panels as open or white-filled paths, often
    thinner than 1.5 in). Same ruler as the takeoff (shoelace on the drawn points), chosen independently."""
    from shapely.geometry import Polygon
    out = []
    W, H = page.rect.width, page.rect.height
    for d in AM._drawings(page):   # v1.14: read once per page
        polys = GM.rings(d)   # v2.0: sub-paths split (the 1.32 ruler joined them and agreed with the takeoff's error)
        for P in polys:
            a = abs(sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))) / 2
            if a * k * k < min_sf:
                continue
            xs = [q[0] for q in P]; ys = [q[1] for q in P]
            if (min(xs) > 0.72 * W and min(ys) > 0.72 * H) or max(xs) - min(xs) > 0.95 * W:
                continue
            c = pymupdf.Point((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
            if any(g.contains(c) for g in excl):
                continue
            out.append({"sf": round(a * k * k), "pts": P, "geom": Polygon(P).buffer(0), "seq": str(d["seqno"]),
                        "bbox": [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]})
    return out


SYS_PHRASE = re.compile(r"(?:STANDING[- ]SEAM[^.:]{0,80}|[^.:]{0,60}\b(?:TPO|PVC|EPDM|SBS|MODIFIED BIT\w*)\b[^.:]{0,60})")


def blind_read(plans, specs=()):
    """Read the drawings with no knowledge of the first takeoff. Returns what the drawings say.
    v1.13 (MP7, real plan sets): geometry and symbol counts come only from sheets titled ROOF PLAN (first copy of a
    sheet in PLANS order wins = newest first); notes / facts are read from every sheet. Sets with no ROOF PLAN title
    (synthetic sheets) fall back to every page with a printed scale (v1.11 behaviour)."""
    from shapely.ops import unary_union
    R = {"sheets": {}, "text": "", "areas": [], "panels": [], "tags": [], "counts": {}, "lengths": {}, "facts": {},
         "notes": [], "specs_text": "", "sheet_text": {}, "systems": {}, "roof_pages": [], "pages": {}}
    pages = []
    for f in plans:
        doc = pymupdf.open(str(f))
        for pno, page in enumerate(doc, 1):
            tp = page.get_textpage()   # v1.14: one text extraction per page (text, words and title share it)
            ft = flat(page.get_text(textpage=tp))
            words = page.get_text("words", textpage=tp)
            W, H = page.rect.width, page.rect.height
            if len(ft.strip()) < 40 and max(W, H) > 1000:   # engine 1.23: scanned sheet -> read it by OCR, like the takeoff
                try:
                    import auto_measure as _AM
                    ow = _AM.ocr_page(f, pno)
                    words = [w for w in ow if w[5] >= 40]
                    ft = flat("\n".join(t for _, t, _ in _AM.ocr_lines(words)))
                    R.setdefault("ocr_pages", []).append(f"{Path(f).name} p{pno}")
                except Exception:
                    pass
            tb = [w for w in words if w[0] > 0.72 * W and w[1] > 0.72 * H and SHEET_RX.fullmatch(w[4])]
            sheet = max(tb, key=lambda w: (w[3] - w[1]))[4] if tb else f"{Path(f).name} p{pno}"
            first = sheet not in R["sheets"]
            if first:
                R["sheets"][sheet] = (Path(f).name, pno)
                R["sheet_text"][sheet] = ft
            R["text"] += "\n" + ft
            pages.append((f, pno, page, ft, sheet, first, is_roof_plan(_title(page, words))))
            for item, rx, cast in (("warranty_yr", r"(\d+)[- ]YEAR (?:NDL|NO[- ]DOLLAR|NON-PRORATED)", int), ("wind_mph", r"(\d{3}) MPH", int),
                                   ("exposure", r"EXPOSURE ([BCD])\b", str), ("risk_cat", r"RISK CATEGORY:? (IV|III|II|I)\b", str),
                                   ("r_value", r"R-(\d{2}) MIN", int)):
                m = re.search(rx, ft.upper())
                if m:
                    R["facts"].setdefault(item, (cast(m.group(1)), sheet))
            m = re.search(r"NEW (.{0,80}?(?:TPO|PVC|EPDM|SBS|MODIFIED BIT\w*|STANDING SEAM)[^.]{0,60})", ft.upper())
            if m:
                R["facts"].setdefault("system", (system_key(m.group(1)), sheet))
    roof_titled = any(p[6] for p in pages)
    for f, pno, page, ft, sheet, first, is_roof in pages:
        if roof_titled and not (is_roof and first):
            continue
        U = ft.upper()
        if roof_titled:   # every roofing system named in the roof plan notes (underlayment lines are not a system)
            for m in SYS_PHRASE.finditer(U):
                if "UNDERLAYMENT" in m.group(0) and "STANDING" not in m.group(0):
                    continue
                k_ = system_key(m.group(0))
                if k_:
                    R["systems"].setdefault(k_, sheet)
        sc, fpi = _scale(ft)
        if sc:
            R["facts"].setdefault("scale", (sc, sheet))
        if AM.is_scanned(page):   # engine 1.23: a scan has no geometry, but its printed area tags still count
            for m in re.finditer(r"ROOF AREA ([A-Z0-9]+) [—-] ([\d,]+) SF", ft):
                R["tags"].append((m.group(1), _num(m.group(2)), sheet))
        if AM.is_scanned(page) or not (fpi or is_roof or "ROOF PLAN" in U):
            continue
        # 1.31: a roof plan with no printed scale still has countable symbols; only areas and lengths need the scale
        k = fpi / 72.0 if fpi else None
        leg = [e for e in AM.legend(page)]
        excl = AM.legend_regions(leg) + [AM.title_strip(page)]
        shp = _shapes(page, excl) if fpi else []
        if fpi:
            R["roof_pages"].append(sheet)
        for bb, P in shp:
            R["areas"].append({"sheet": sheet, "sf": round(P.area * k * k), "bbox": bb, "poly": P, "k": k})
        if roof_titled and fpi:
            for q in _panels(page, excl, k):
                q.update(sheet=sheet, k=k); R["panels"].append(q)
            R["pages"][sheet] = (page, k, leg)
        for m in re.finditer(r"ROOF AREA ([A-Z0-9]+) [—-] ([\d,]+) SF", ft):
            R["tags"].append((m.group(1), _num(m.group(2)), sheet))
        # ---- counts: legend symbols/tags first, else printed TYP. N notes and equipment tags
        has_leg = any(e["item"] not in ("_region",) for e in leg)
        for it in COUNT_ITEMS:
            n, how = 0, None
            if has_leg and any(e["item"] == it for e in leg):
                hits, _ = AM.count_item(page, it, leg, exclude=excl)
                n = sum(h["n"] for h in hits if h["conf"] in ("high", "medium")); how = "legend"
            if n:
                c = R["counts"].setdefault(it, [0, []]); c[0] += n; c[1].append(f"{sheet} ({how})")
        if not has_leg:
            for it, rx in (("drain", r"\bRD\b[^.]*?TYP\.? ?(\d+)"), ("overflow_drain", r"\bOD\b[^.]*?TYP\.? ?(\d+)"),
                           ("scupper", r"SCUPPER[^.]*?TYP\.? ?(\d+)"), ("pipe", r"PIPE[^.]*?TYP\.? ?(\d+)")):
                m = re.search(rx, U)
                if m:
                    c = R["counts"].setdefault(it, [0, []]); c[0] += int(m.group(1)); c[1].append(f"{sheet} (TYP. note)")
            cu = set(re.findall(r"\b((?:RTU|EF|AHU)-\d+) ON CURB", U))
            if cu:
                c = R["counts"].setdefault("curb", [0, []]); c[0] += len(cu); c[1].append(f"{sheet} ({', '.join(sorted(cu))})")
            hz = len(re.findall(r"ROOF HATCH", U))
            if hz:
                c = R["counts"].setdefault("hatch", [0, []]); c[0] += hz; c[1].append(f"{sheet} (ROOF HATCH)")
        if roof_titled:   # v1.13 real sets: rooftop equipment tags (mechanical roof plan) and stand-alone HATCH tags
            if re.search(r"MECHANICAL", _title(page)):
                cb, _sup = AM.equipment(page)
                if cb:
                    c = R["counts"].setdefault("curb", [0, []]); c[0] += len(cb)
                    c[1].append(f"{sheet} (equipment tags {', '.join(sorted(cb))})")
            if "hatch" not in R["counts"] and re.search(r"ROOF HATCH", U):
                regs = AM.legend_regions(leg); bw = AM._blocks_wordcount(page)
                ht = [w for w in AM._words(page) if w[4].upper().strip(".") == "HATCH" and bw.get(w[5], 0) <= 4
                      and not any(g.contains(pymupdf.Rect(w[:4]).tl) for g in regs)]
                if ht:
                    R["counts"]["hatch"] = [len(ht), [f"{sheet} (HATCH tag)"]]
        if re.search(r"\bCRICKET", U):
            R["counts"].setdefault("cricket", [0, []])[1].append(sheet)
        # ---- lengths: legend line styles (measured, typed) else general-note parapet rule on the outline
        if shp:
            polys = {f"outline {i + 1}": P for i, (_, P) in enumerate(shp)}
            styled = any(e.get("line_style") for e in leg)
            if styled:
                for p in AM.edges(page, polys, k, leg):
                    if p["counted"] and p["type"] in LEN_ITEMS:
                        L = R["lengths"].setdefault(p["type"], [0.0, sheet]); L[0] += p["lf"]
                    elif p["type"] == "gutter?":
                        R["notes"].append(f"{sheet}: {p['lf']} LF edge with 1 downspout tag (gutter?)")
            elif re.search(r"COPING AT ALL PARAPETS", U):
                per = round(unary_union([P for _, P in shp]).exterior.length * k, 1) if len(shp) else 0
                for it in ("coping", "wall_flash"):   # parapet: coping on top + membrane base flashing at its foot
                    L = R["lengths"].setdefault(it, [0.0, sheet]); L[0] += per
    for f in specs:
        R["specs_text"] += "\n" + flat(pdf_text(f))
    return R


def _take(R, members, taken):
    """Mark matched outlines used - plus any other drawn copy of the same region (CAD draws a fill and a border)."""
    for m in members:
        taken.add(id(m))
        g = m.get("geom") or m.get("poly")
        for o in R["areas"] + R["panels"]:
            og = o.get("geom") or o.get("poly")
            if id(o) not in taken and g is not None and og is not None and og.area and \
                    g.intersection(og).area > 0.9 * min(g.area, og.area) and abs(g.area - og.area) < 0.05 * max(g.area, og.area):
                taken.add(id(o))


def _area_match(c, R, taken, single_only=False):
    """v1.13: a section claim = one drawn outline, or 2-4 drawn panels on one roof plan that touch each other (a roof
    drawn in pieces) or are identical (repeated canopies), or a run of 2-6 consecutive printed values in a table
    on a sheet the bid cites. Returns (drawings text, result, sheet, note, member polygons)."""
    import itertools
    from shapely.ops import unary_union
    v = c["value"]
    singles = [(abs(a["sf"] - v) / max(a["sf"], 1), a) for a in R["areas"] + R["panels"] if id(a) not in taken]
    if singles:
        d, a = min(singles, key=lambda x: x[0])
        if d <= TOL["area"]:
            _take(R, [a], taken)
            return f"{a['sf']:,} SF measured", "MATCH", a["sheet"], f"{(v - a['sf']) / a['sf']:+.1%}", [a]
    if single_only:
        return "no single outline", "NOT FOUND", "", "", []
    for sheet in dict.fromkeys(p["sheet"] for p in R["panels"]):
        P = sorted([p for p in R["panels"] if p["sheet"] == sheet and id(p) not in taken and p["sf"] < v * 1.02],
                   key=lambda p: -p["sf"])[:40]
        for want, n in [(w, n) for w in ("same", "touch") for n in (2, 3, 4)]:
            for combo in itertools.combinations(P, n):
                tot = sum(p["sf"] for p in combo)
                if abs(tot - v) / tot > TOL["area"]:
                    continue
                g = [p["geom"] for p in combo]
                overl = any(g[i].intersection(g[j]).area > 0.05 * min(g[i].area, g[j].area)
                            for i in range(n) for j in range(i + 1, n))
                if overl:
                    continue
                touching = unary_union([x.buffer(3) for x in g]).geom_type == "Polygon"
                same = max(p["sf"] for p in combo) - min(p["sf"] for p in combo) <= 0.01 * max(p["sf"] for p in combo)
                if (want == "same" and same) or (want == "touch" and touching):
                    _take(R, combo, taken)
                    return (" + ".join(f"{p['sf']:,}" for p in combo) + f" = {tot:,} SF measured", "MATCH", sheet,
                            f"{(v - tot) / tot:+.1%} - {n} drawn {'adjoining panels' if touching else 'identical areas'}",
                            list(combo))
    for sh in dict.fromkeys([r for r in c.get("ref") or [] if r in R["sheet_text"]] + R["roof_pages"]):
        nums = [_num(x) for x in re.findall(r"(?<![\d,.])(\d{1,3}(?:,\d{3})*\.\d\d)(?![\d])", R["sheet_text"][sh])]
        for i in range(len(nums)):
            for j in range(i + 2, min(i + 7, len(nums) + 1)):
                tot = sum(nums[i:j])
                if tot and abs(tot - v) / tot <= 0.005:
                    return (f"{' + '.join(f'{x:,.0f}' for x in nums[i:j])} = {tot:,.0f} SF printed", "MATCH", sh,
                            f"{j - i} consecutive values in a printed table (not a drawn outline)", [])
        # a schedule printed row by row: the first value after each row label (AREA A, AREA B ...) is the area column
        lab = re.findall(r"\b(?:AREA|ROOF) ([A-Z0-9]{1,3}) (\d{1,3}(?:,\d{3})*(?:\.\d\d)?)\b", R["sheet_text"][sh])
        vals = [_num(x) for _, x in lab]
        for i in range(len(vals)):
            for j in range(i + 2, min(i + 9, len(vals) + 1)):
                tot = sum(vals[i:j])
                if tot and abs(tot - v) / tot <= 0.005:
                    return (f"{' + '.join(f'{x:,.0f}' for x in vals[i:j])} = {tot:,.0f} SF printed", "MATCH", sh,
                            f"area column of a printed schedule ({', '.join('AREA ' + n for n, _ in lab[i:j])})", [])
    t = _tag_match(c, R)
    if t:
        return t
    if singles:
        d, a = min(singles, key=lambda x: x[0])
        return f"{a['sf']:,} SF measured (closest)", "MISMATCH", a["sheet"], f"{(v - a['sf']) / a['sf']:+.1%}", []
    return "no measurable outline", "NOT FOUND", "", "", []


def _outline_match(c, R, taken):
    """v2.0 (Company demo 2026-12-15): the 1.32 check searched the drawings for ANY outline, panel combination or printed
    table that added up to the bid's number - so a low roof priced from the plumbing storm-drain table 'matched' that
    same table, and a wrong shoelace area 'matched' itself. A roof the takeoff outlined is now checked on that outline:
      area  = pixel count of the outline (geom.raster_sf - a different method from the takeoff's vector area)
      scope = the drawing coverage check (every shaded roof fill on the plan is inside a priced roof)"""
    T = R.get("takeoff") or {}
    sec = next((s for s in T.get("sections", []) if s["name"] == c["section"]), None)
    o = ((sec or {}).get("plan_sf") or {}).get("outline")
    if not o or o.get("sheet") not in R["pages"]:
        return None
    page, k, _ = R["pages"][o["sheet"]]
    from shapely.geometry import Polygon
    G = GM.unary_union([Polygon(r).buffer(0) for r in o["rings"]])
    px = GM.raster_sf(G, k)
    cov = (T.get("coverage") or {}).get("status")
    d = (c["value"] - px) / px if px else 1
    members = []
    for x in sec["plan_sf"].get("sources", []):   # the drawn panels (roof-plane breaks are re-measured on them)
        mg = re.match(r"vector shape (\S+?):", str(x.get("evidence", "")))
        if mg:
            dd = next((q for q in AM._drawings(page) if str(q["seqno"]) == mg.group(1).split(".")[0]), None)
            if dd:
                P = GM.main_ring(dd)
                members.append({"pts": P, "sheet": o["sheet"], "geom": Polygon(P).buffer(0), "sf": round(Polygon(P).area * k * k)})
    eo = (T.get("edge_outlines") or {}).get(c["section"])
    if eo:
        R.setdefault("edge_polys", {})[c["section"]] = (eo["sheet"], GM.unary_union([Polygon(r).buffer(0) for r in eo["rings"]]),
                                                        eo.get("over", []), eo.get("parapet", False))
    _take(R, members or [{"geom": G}], taken)
    ok = abs(d) <= TOL["area"] and cov in ("PASS", None)
    return (f"{px:,.0f} SF pixel re-count of the measured outline (drawing coverage {cov or 'n/a'})",
            "MATCH" if ok else "MISMATCH", o["sheet"], f"{d:+.1%}", members or [{"geom": G, "sheet": o["sheet"]}])


def _tag_match(c, R):
    """engine 1.23: a printed 'ROOF AREA X - n SF' tag (vector text or OCR on a scan) confirms the claim when no outline
    can be measured. Reported as printed, not measured."""
    v = c["value"]
    for lab, sf, sh in R.get("tags", []):
        if sf and abs(sf - v) / sf <= 0.005:
            return (f"{sf:,.0f} SF printed (ROOF AREA {lab} tag)", "MATCH", sh,
                    "printed tag" + (" read by OCR - scanned sheet, outline not measurable" if R.get("ocr_pages") else ""), [])
    return None


def _blind_lengths(R, matched):
    """v1.13: on real plan sets with no legend line styles, measure + type the edges of the outlines the blind reader
    itself matched (auto_measure ruler: downspout tags -> gutter, shared edge -> wall flashing, rest -> edge)."""
    if R["lengths"] or not matched:
        return
    by_sheet = {}
    for name, members in matched.items():
        for p in members:
            if "pts" in p:
                by_sheet.setdefault(p["sheet"], {}).setdefault(name, []).append(p["pts"])
    EP = R.get("edge_polys") or {}
    for n, (sh, g, _, _) in EP.items():
        by_sheet.setdefault(sh, {}).setdefault(n, [])
    for sheet, secs in by_sheet.items():
        if sheet not in R["pages"]:
            continue
        page, k, leg = R["pages"][sheet]
        polys = {n: (EP[n][1] if n in EP else AM.section_polygon(pl)) for n, pl in secs.items()}
        over = {(n, m) for n in polys if n in EP for m in EP[n][2]}   # v2.0: higher roof overhangs a low roof
        par = {n for n in polys if n in EP and EP[n][3]}
        for e in AM.edges(page, polys, k, leg, over=over, parapet=par):
            if e["counted"] and e["type"] in LEN_ITEMS:
                L = R["lengths"].setdefault(e["type"], [0.0, sheet]); L[0] = round(L[0] + e["lf"], 1)
            elif e["type"] == "gutter?":
                R["notes"].append(f"{sheet}: {e['lf']} LF edge with 1 downspout tag (gutter?)")


STEEP_SYS = ("SSMR", "SHINGLE", "TILE", "METAL")


def _blind_breaks(R, matched, C):
    """v1.17: roof-plane breaks re-measured on the panels the blind reader matched itself, for the sections the bid
    calls a sloped (metal / shingle / tile) roof: every boundary shared by two of those panels (auto_measure ruler)."""
    steep = {c["section"] for c in C if c["kind"] == "system" and c["section"] != "Job"
             and str(c["value"] or "").upper().startswith(STEEP_SYS)}
    for name, members in matched.items():
        pts = [p for p in members if "pts" in p]
        if name not in steep or len(pts) < 2 or pts[0]["sheet"] not in R["pages"]:
            continue
        page, k = R["pages"][pts[0]["sheet"]][:2]
        try:   # v2.1: a break counts only where a solid line is drawn on it (fill seams = deck changes)
            st = AM.solid_strokes(page) or None
        except Exception:
            st = None
        br = AM.plane_breaks([p["pts"] for p in pts], k, strokes=st)
        if br:
            L = R["lengths"].setdefault("head_wall", [0.0, pts[0]["sheet"]])
            L[0] = round(L[0] + sum(b["lf"] for b in br), 1)
            st_ = [b for b in br if (b.get("line_w") or 0) >= 1.2]   # v2.1b: roof step = + high-eave trim
            if st_:
                L2 = R["lengths"].setdefault("edge", [0.0, pts[0]["sheet"]])
                L2[0] = round(L2[0] + sum(b["lf"] for b in st_), 1)


# ============================================================================ 3. compare
def compare(C, R, plans_given=True):
    rows = []
    def row(c, drawings, result, sheet="", note=""):
        rows.append({"kind": c["kind"], "item": c["item"], "section": c["section"], "doc": c["doc"], "bid": c["says"],
                     "drawings": drawings, "result": result, "sheet": sheet or ", ".join(c.get("ref") or []), "note": note,
                     "value": c.get("value")})
    used = set()
    tot_claim = {}
    # v1.13: section areas first (largest claim first, each outline / panel used once), then lengths on real sets are
    # measured on the outlines matched here
    amatch, matched = {}, {}
    if R.get("panels") is not None and R.get("pages"):
        acl = sorted([c for c in C if c["kind"] == "area" and c["item"] == "plan_sf"], key=lambda c: -c["value"])
        for c in acl:   # v2.0: a roof the takeoff OUTLINED is checked on that outline by pixel count + drawing coverage
            o = _outline_match(c, R, used)
            if o:
                amatch[id(c)] = o
                if o[1] == "MATCH":
                    matched[c["section"]] = o[4]
        for single in (True, False):   # exact single outlines claim their shape before any multi-panel search
            for c in acl:
                if id(c) in amatch and amatch[id(c)][1] == "MATCH":
                    continue
                amatch[id(c)] = _area_match(c, R, used, single)
                if amatch[id(c)][1] == "MATCH":
                    matched[c["section"]] = amatch[id(c)][4]
        _blind_lengths(R, matched)
        _blind_breaks(R, matched, C)
    for c in C:
        k, it = c["kind"], c["item"]
        if k == "area" and it == "plan_sf" and id(c) in amatch:
            dr, res, sh, note, _ = amatch[id(c)]
            row(c, dr, res, sh, note)
        elif k == "area" and it == "plan_sf":
            cand = sorted(R["areas"], key=lambda a: abs(a["sf"] - c["value"]))
            if not cand:
                t = _tag_match(c, R)
                row(c, *(t[:4] if t else ("no measurable outline", "NOT FOUND"))); continue
            a = cand[0]; d = (c["value"] - a["sf"]) / a["sf"]
            used.add(id(a))
            row(c, f"{a['sf']:,} SF measured", "MATCH" if abs(d) <= TOL["area"] else "MISMATCH", a["sheet"], f"{d:+.1%}")
        elif k == "area":
            tot = sum(a["sf"] for a in R["areas"])
            if not tot:
                row(c, "no measurable outline", "NOT FOUND"); continue
            d = (c["value"] - tot) / tot
            row(c, f"{tot:,} SF measured (all outlines)", "MATCH" if abs(d) <= TOL["area"] else "MISMATCH",
                ", ".join(sorted({a['sheet'] for a in R["areas"]})), f"{d:+.1%}")
        elif k == "system" and R.get("systems"):   # v1.13: every system named in the roof plan notes
            keys = [x.strip() for x in re.split(r" \+ ", c["value"] or "")] if c["section"] == "Job" else [c["value"] or ""]
            keys = [system_key(x) or x for x in keys] if c["section"] == "Job" else keys
            hit = [next((sk for sk in R["systems"] if kk and kk.startswith(sk)), None) for kk in keys]
            ok = all(hit)
            row(c, ", ".join(sorted(R["systems"])) + " named in the notes", "MATCH" if ok else "MISMATCH",
                ", ".join(sorted({R["systems"][h] for h in hit if h})))
        elif k == "system":
            s = R["facts"].get("system")
            if not s:
                row(c, "system not stated on the drawings", "NOT FOUND"); continue
            ok = c["value"] == s[0] or (c["value"] or "").startswith(s[0])
            row(c, s[0], "MATCH" if ok else "MISMATCH", s[1])
        elif k == "count":
            if c["section"] != "Job":
                tot_claim.setdefault(("count", it), 0); tot_claim[("count", it)] += c["value"]
                continue
            _cnt(c, R, row)
        elif k == "length":
            if c["section"] != "Job":
                tot_claim.setdefault(("length", it), 0.0); tot_claim[("length", it)] += c["value"]
                continue
            _len(c, R, row)
        elif k == "fact":
            f = R["facts"].get(it)
            if not f:
                row(c, "not stated on the drawings", "NOT FOUND"); continue
            row(c, f"{f[0]}", "MATCH" if str(f[0]) == str(c["value"]) else "MISMATCH", f[1])
        elif k == "sheet":
            f = R["sheets"].get(c["value"])
            row(c, f"sheet {c['value']} in the set" if f else "no such sheet in the set", "MATCH" if f else "NOT FOUND",
                c["value"])
        elif k == "spec":
            a, b_, cc = c["value"].split()
            hit = re.search(rf"\b{a} ?{b_} ?{cc}\b", R["specs_text"])
            row(c, "section found in the spec book" if hit else "section not in the spec book provided",
                "MATCH" if hit else "NOT FOUND")
        elif k == "exclusion":
            on = re.search(re.escape(c["value"].split()[0]), R["text"], re.I)
            row(c, "named on the drawings - excluded scope, confirm with GC" if on else "not on the drawings",
                "NOTED")
    # per-section totals for PM counts / lengths
    for (k, it), v in tot_claim.items():
        c = {"kind": k, "item": it, "section": "All sections", "doc": "PM summary",
             "says": (f"{v} {LABEL[it]}" if k == "count" else f"{v:,.0f} LF {LABEL[it]}"), "value": v, "ref": []}
        (_cnt if k == "count" else _len)(c, R, row)
    # the other way round: on the drawings, no quantity in the bid
    claimed = {(c["kind"], c["item"]) for c in C if c["kind"] in ("count", "length")}
    unit = flat("\n".join(c["says"] for c in C))
    for it, (n, where) in R["counts"].items():
        have = ("count", it) in claimed or (it == "overflow_drain" and ("count", "drain") in claimed and
                                            _incl(C, "drain", R, it)) or (it == "hatch" and _incl(C, "curb", R, it))
        if it == "cricket":
            have = bool(re.search(r"cricket", C_TEXT.get("all", ""), re.I))
        if not have:
            rows.append({"kind": "missing", "item": it, "section": "Job", "doc": "-", "bid": "no line in bid / PM",
                         "drawings": f"{n or 'shown'} {LABEL.get(it, it)}", "result": "MISSING FROM BID",
                         "sheet": ", ".join(where), "note": ""})
    for it, (lf, sheet) in R["lengths"].items():
        if ("length", it) not in claimed and lf > 0:
            rows.append({"kind": "missing", "item": it, "section": "Job", "doc": "-", "bid": "no line in bid / PM",
                         "drawings": f"{lf:,.0f} LF {LABEL[it]}", "result": "MISSING FROM BID", "sheet": sheet, "note": ""})
    for a in R["areas"]:
        if id(a) not in used and any(c["kind"] == "area" and c["item"] == "plan_sf" for c in C):
            # v1.13: on a real set (ROOF PLAN sheets found) an unmatched outline is not proof of a missing roof - CAD
            # sheets draw building lines, hatches and duplicates. Listed for the reviewer (NOTED), not failed.
            real = bool(R.get("pages"))
            if real and any(a["poly"].intersection(p["geom"]).area > 0.5 * a["poly"].area
                            for m in matched.values() for p in m if "geom" in p):
                continue
            rows.append({"kind": "missing", "item": "roof area", "section": "Job", "doc": "-", "bid": "no section in PM",
                         "drawings": f"{a['sf']:,} SF outline", "result": "NOTED" if real else "MISSING FROM BID",
                         "sheet": a["sheet"], "note": "drawn outline not tied to a bid section - reviewer to confirm" if real else ""})
    return rows


C_TEXT = {}


def _incl(C, base, R, extra):
    """PM 'drains' may include overflow drains / 'curbs' may include the roof hatch (the estimator flashes them alike)."""
    tot = sum(c["value"] for c in C if c["kind"] == "count" and c["item"] == base and c["section"] != "Job")
    return tot and tot == R["counts"].get(base, [0])[0] + R["counts"].get(extra, [0])[0]


def _cnt(c, R, row):
    it = c["item"]
    n, where = R["counts"].get(it, [0, []])
    if c["value"] == n and n:
        row(c, f"{n} {LABEL[it]}", "MATCH", ", ".join(where)); return
    alt = {"drain": "overflow_drain", "curb": "hatch"}.get(it)
    if alt and c["value"] == n + R["counts"].get(alt, [0])[0] and n:
        row(c, f"{n} {LABEL[it]} + {R['counts'][alt][0]} {LABEL[alt]}", "MATCH", ", ".join(where + R["counts"][alt][1]),
            f"includes {LABEL[alt]}"); return
    if not n:
        row(c, f"no {LABEL[it]} found on the drawings", "NOT FOUND"); return
    row(c, f"{n} {LABEL[it]}", "MISMATCH", ", ".join(where))


def _len(c, R, row):
    it = c["item"]
    lf, sheet = R["lengths"].get(it, [0.0, ""])
    if not lf:
        row(c, f"no {LABEL[it]} measured on the drawings", "NOT FOUND"); return
    d = (c["value"] - lf) / lf
    row(c, f"{lf:,.1f} LF measured", "MATCH" if abs(d) <= TOL["length"] else "MISMATCH", sheet, f"{d:+.1%}")


def rfi_key(r):
    """The label autofix.py prints after 'Quantity RFI - ' on the bid for this reverse-check row."""
    return f"{r['section']} {LABEL.get(r['item'], r['item'])}".strip()


def pm_words_of(pm_pdf):
    return [p.get_text("words") for p in pymupdf.open(str(pm_pdf))]


TK_ITEM = {"coping_lf": "coping", "wall_flash_lf": "wall_flash", "edge_lf": "edge", "gutter_lf": "gutter",
           "head_wall_lf": "head_wall",
           "pipe": "pipe", "hatch": "hatch", "drain": "drain", "overflow_drain": "overflow_drain", "curb": "curb",
           "scupper": "scupper", "skylight": "skylight"}


def off_plan(T):
    """v1.16: quantities the takeoff sourced OFF the roof plan - allowances (basis 'allowance'), spec requirements
    (basis 'spec') and counts read on other sheets (e.g. VTR tags on the MEP roof plan). The blind re-reading looks
    at roof plan sheets only, so these parts are separated out before comparing: {item: (qty, why)}."""
    if not T:
        return {}
    plan_sheets = {r["sheet"] for r in T.get("read_order", []) if str(r.get("step", "")).startswith("1")}
    out = {}
    for sec in T.get("sections", []):
        for f, it in TK_ITEM.items():
            v = sec.get(f)
            if not isinstance(v, dict) or not isinstance(v.get("value"), (int, float)) or not v["value"]:
                continue
            srcs = v.get("sources") or []
            why = ("allowance" if v.get("basis") == "allowance" else "spec" if v.get("basis") == "spec" else
                   "other sheet" if srcs and all(s_.get("sheet") not in plan_sheets for s_ in srcs) else None)
            if why:
                q, w = out.get(it, (0, set()))
                out[it] = (q + v["value"], w | {why})
    return {k: (q, ", ".join(sorted(w))) for k, (q, w) in out.items()}


def _settle_off_plan(rows, R, OFF):
    """A failed count/length whose claim = drawn part + off-plan part is not a mismatch: the drawn part is compared
    with the blind read, the off-plan part is listed (NOTED) with where it came from."""
    for r in rows:
        if r["result"] not in FAIL or r["kind"] not in ("count", "length") or r["item"] not in OFF:
            continue
        off, why = OFF[r["item"]]
        drawn = (r.get("value") or 0) - off
        if r["kind"] == "count":
            b = R["counts"].get(r["item"], [0, []])[0]
            ok = round(drawn) == b
        else:
            b = R["lengths"].get(r["item"], [0.0, ""])[0]
            ok = (abs(drawn) <= max(1.0, TOL["length"] * off)) if not b else abs(drawn - b) / b <= TOL["length"]
        if ok:
            r["note"] = (r["note"] + "; " if r["note"] else "") + \
                f"was {r['result']} - {off:,.0f} off the roof plan ({why}), drawn part {max(drawn, 0):,.0f} checks"
            r["result"] = "NOTED" if not b else "MATCH"


def verify(bid_pdf, pm_pdf, plans, specs=(), bid_text=None, pm_text=None, pm_words=None, takeoff=None, title=None):
    """Full reverse check. bid_text / pm_text / pm_words override what is read from the PDFs (mutation tests).
    takeoff (v1.16): the takeoff.json dict - its allowances / spec / other-sheet quantities are separated out."""
    bt = bid_text if bid_text is not None else pdf_text(bid_pdf)
    pt = pm_text if pm_text is not None else pdf_text(pm_pdf)
    pw = pm_words if pm_words is not None else pm_words_of(pm_pdf)
    C = claims(bt, pt, pw)
    if title:   # 1.27: a sheet-like token in the PROJECT NAME (e.g. "Hangar B205") is a name, not a sheet reference
        named = set(SHEET_RX.findall(title))
        C = [c for c in C if not (c["kind"] == "sheet" and c["value"] in named)]
    C_TEXT["all"] = flat(bt + "\n" + pt)
    R = blind_read(plans, specs)
    R["takeoff"] = takeoff or {}   # v2.0: outlines + coverage (the areas are re-counted, not searched for)
    rows = compare(C, R)
    _settle_off_plan(rows, R, off_plan(takeoff))
    for r in rows:   # v1.14: a disputed quantity the bid itself names as a Quantity RFI is reported as RFI, not hidden
        if r["result"] in FAIL and flat(RFI_MARK + rfi_key(r) + ":") in C_TEXT["all"]:
            r["note"] = (r["note"] + "; " if r["note"] else "") + f"was {r['result']} - named on the bid as a Quantity RFI"
            r["result"] = "RFI"
    fails = [r for r in rows if r["result"] in FAIL]
    return {"claims": C, "rows": rows, "fails": fails, "blind": R, "pass": not fails}


# ============================================================================ 4. Mismatch Report PDF (house design)
def build_report_html(res, d):
    from pm_summary_template import house_css, band, footer
    from proposal_template import C as COL
    col = {"MATCH": "#1B7F3B", "NOTED": COL["sky"], "MISMATCH": "#B42318", "NOT FOUND": "#B42318",
           "MISSING FROM BID": "#B42318", "RFI": "#C08C00"}
    rows = sorted(res["rows"], key=lambda r: (0 if r["result"] in FAIL else 1 if r["result"] == "RFI" else
                                              3 if r["result"] == "NOTED" else 2,
                                              KIND_ORDER.index(r["kind"])))   # v1.13: reviewer notes last
    e = lambda s: html.escape(str(s))
    trs = [f'<tr><td class="sm">{e(r["sheet"])}</td><td class="b">{e(r["section"])} &middot; {e(LABEL.get(r["item"], r["item"]))}'
           f'<div class="sm">{e(r["doc"])}</div></td><td>{e(r["bid"])}</td><td>{e(r["drawings"])}'
           + (f'<div class="sm">{e(r["note"])}</div>' if r["note"] else "") +
           f'</td><td><b style="color:{col[r["result"]]}">{e(r["result"])}</b></td></tr>' for r in rows]
    n = {k: sum(r["result"] == k for r in res["rows"]) for k in ("MATCH", "RFI", "NOTED") + FAIL}
    kp = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in n.items())
    head = '<tr><th>Sheet</th><th>Claim</th><th>Bid says</th><th>Drawings say</th><th>Result</th></tr>'
    nr = sum(r["result"] == "RFI" for r in res["rows"])
    verdict = ((f"PASS - every claim matches the drawings or is named on the bid as a Quantity RFI ({nr})" if nr else
                "PASS - every claim matches the drawings") if res["pass"] else
               f"FAIL - {len(res['fails'])} claim(s) do not tie out; fix before the bid goes out")
    intro = (f'<div class="note"><b>Reverse check: {verdict}.</b> Claims read only from the finished Bid and PM Summary PDFs; '
             f'the drawings were re-read blind (areas re-measured, symbols re-counted, notes re-read) without the takeoff. '
             f'Tolerance: areas 2%, lengths 3%, counts and systems exact.</div>')
    pages, i, cap = [], 0, 15          # first page carries the KPI tiles + verdict
    while i < len(trs):
        pages.append(trs[i:i + cap]); i += cap; cap = 24
    out = []
    for i, p in enumerate(pages or [[]], 1):
        top = f'<div class="kpis">{kp}</div>{intro}' if i == 1 else ""
        out.append(f'<div class="page">{band(d, "Drawing Check Report (reverse check)")}<div class="body">{top}'
                   f'<div class="card"><div class="ch"><span class="sq"></span>Claim by claim</div>'
                   f'<table class="t vb">{head}{"".join(p)}</table></div></div>{footer("Drawing Check Report", i)}</div>')
    extra = ".vb td, .vb th { font-size:8.2px !important; padding:3.5px 5px !important; } .vb td.sm, .vb .sm { font-size:7.4px !important; }"
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head>'
            f'<body>{"".join(out)}</body></html>')


def build_report_pdf(res, d, out_path, logo_path):
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    d = dict(d); d["_logo"] = _logo_uri(logo_path)
    tmp = Path(out_path).with_suffix(".html")
    tmp.write_text(build_report_html(res, d), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(tmp.resolve().as_uri())
        pg.pdf(path=str(out_path), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    return out_path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Reverse-check a finished bid against the drawings")
    ap.add_argument("bid"); ap.add_argument("pm")
    ap.add_argument("--plans", nargs="+", required=True); ap.add_argument("--specs", nargs="*", default=[])
    a = ap.parse_args(argv)
    res = verify(a.bid, a.pm, a.plans, a.specs)
    for r in res["rows"]:
        print(f"{r['result']:17} {r['section'][:22]:22} {r['item'][:14]:14} bid: {r['bid'][:40]:40} drawings: {r['drawings'][:45]}")
    print("REVERSE CHECK:", "PASS" if res["pass"] else f"FAIL ({len(res['fails'])})")
    return res["pass"]


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
