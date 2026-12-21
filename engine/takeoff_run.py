#!/usr/bin/env python3
"""takeoff_run.py — FIXED, SOURCED TAKEOFF RUN (v1.8 · Master Prompt 3 · Phase 1).

One command: plan + spec PDFs in  ->  takeoff.json + project.py (+ TAKEOFF-REPORT.md) out.

    python3 takeoff_run.py --name TEST-SYNTH-RUN --base projects/TEST-SYNTH/project.py \
        --compare projects/TEST-SYNTH/project.py  ../../projects/TEST-SYNTH-Warehouse/plans/*.pdf
        --hold "..." --compare <takeoff_draft.py>  Plans/*.pdf "Plans/OLD DRAWINGS"/*.pdf Specs/<spec>.pdf

Rules (CLAUDE.md "Takeoff run"):
  * Sheets are read in ONE fixed order: roof plan -> roof details -> structural deck -> MEP roof items ->
    Div 07 specs -> Div 01 specs. Every other page is indexed but not read for quantities.
  * Same sheet number in two files -> the newest file date wins; the older page is listed as superseded.
  * EVERY number in a section carries >= 1 source: file, sheet number, PDF page, bbox [x0,y0,x1,y1] in PDF points
    and the evidence (the text found, or the vector shape id). Values are always READ OR MEASURED FROM THE PDF by
    this tool - a map (Claude's visual review) only says WHERE to look; it can never type a number.
  * Anything required but not found becomes an RFI (value None). Nothing is guessed.
  * Estimator inputs that are not drawing quantities (crews, crane days, insulation thickness when not dimensioned)
    come from --base project.py and are labelled "ESTIMATOR INPUT" with that file as the source.
  * --hold "reason" writes HOLD into project.py: build_project.py validates the JOB, prints the reason and
    builds nothing (CAL: no pricing until Company numbers, vendor numbers and project costs arrive).
"""
import argparse, json, math, re, runpy, sys
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import plan_intake as PI  # noqa: E402  (FACTS, classify, scale_ft_per_in, sheet_title)
import auto_measure as AM  # noqa: E402  (v1.9: legend counts, edge lengths, OCR)
import geom as GM  # noqa: E402  (v2.0: sub-path-correct areas, regions, raster cross-check)

import roofing_estimator as _RE
VERSION = f"engine {_RE.ENGINE_VERSION} (takeoff_run)"
ORDER = ["roof_plan", "roof_details", "structural", "mep", "spec_div07", "spec_div01"]
ORDER_LABEL = {"roof_plan": "1 Roof plan", "roof_details": "2 Roof details", "structural": "3 Structural deck",
               "mep": "4 MEP roof items", "spec_div07": "5 Div 07 specs", "spec_div01": "6 Div 01 specs"}
# required per section (spec of Master Prompt 3). Missing -> RFI.
REQUIRED = ["plan_sf", "slope", "system", "deck", "insulation", "edge_lf", "coping_lf", "gutter_lf",
            "wall_flash_lf", "drain", "scupper", "curb", "pipe"]
NUMERIC = {"plan_sf", "slope", "edge_lf", "coping_lf", "gutter_lf", "wall_flash_lf", "drain", "scupper", "curb",
           "pipe", "tearoff_layers", "insul_avg_in", "downspouts", "overflow_drain", "hatch", "walkway_sf", "rake_lf", "ridge_lf",
           "ladder_post", "blocking_lf", "head_wall_lf", "rake_plan_lf", "coping_corner", "coping_end"}
JOB_KEYS = ["plan_sf", "slope", "system", "tearoff", "tearoff_layers", "insul_avg_in", "tapered", "coverboard",
            "drain", "curb", "pipe", "scupper", "edge_lf", "coping_lf", "wall_flash_lf", "ridge_lf",
            "gutter_lf", "walkway_sf", "lwic", "underlayment",          # v1.10: last four (Master Prompt 5)
            "ladder_post", "blocking_lf",                                # v1.15c: spec accessories / perimeter
            "head_wall_lf", "rake_plan_lf",                              # v1.17: roof-plane breaks, rakes on slope
            "coping_corner", "coping_end"]                               # v1.17b: coping accessories
JOB_LEVEL_KEYS = ["county", "tax_exempt", "downspout_lf"]           # v1.10: job-level values the estimator prices
SPEC_FOOT = re.compile(r"\b(\d{2}) ?(\d{2}) ?(\d{2})(?:\.\d+)?\s*[-\u2013]\s*(\d{1,3})\b")
SHEET_FULL = re.compile(r"(?:[A-Z]{1,2}-?\d{2,3}(?:\.\d{1,2})?[A-Z]?)")
SPEC_FACTS = {"warranty", "manufacturer", "r_value", "wind_speed", "exposure", "risk_category", "bond", "retainage",
              "liquidated", "schedule", "federal", "fbc", "fl_approval", "fm_ul"}
COUNT_FIELDS = {"drain", "overflow_drain", "scupper", "curb", "pipe", "hatch", "downspouts", "skylight", "equip_supports",
                "ladder_post", "coping_corner", "coping_end"}
LENGTH_FIELDS = {"edge_lf", "coping_lf", "gutter_lf", "wall_flash_lf", "rake_lf", "ridge_lf", "head_wall_lf", "rake_plan_lf"}
STEEP_MIN = 2.0   # v1.17: in/12 at or above which a roof is a sloped (steep / metal) roof for plane breaks + rakes
CONF_RANK = {"high": 3, "medium": 2, "low": 1}
ITEM_FIELD = {"drain": "drain", "overflow_drain": "overflow_drain", "scupper": "scupper", "curb": "curb", "pipe": "pipe",
              "hatch": "hatch", "downspout": "downspouts", "skylight": "skylight"}
LEN_FIELD = {"coping": "coping_lf", "gutter": "gutter_lf", "edge": "edge_lf", "wall_flash": "wall_flash_lf"}
OCR = {}   # (file, page) -> OCR lines [(bbox, text, min_conf, words)] for scanned / raster pages
NUM_WORD = {"ONE": 1, "TWO": 2, "THREE": 3, "1": 1, "2": 2, "3": 3}


class TakeoffError(Exception):
    pass


# ------------------------------------------------------------------ small helpers
def rnd(b):
    return [round(float(v), 1) for v in b]


def union(rects):
    return [min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects)]


def num(s):
    return float(str(s).replace(",", "").strip())


def elev_ft(s):
    """12' - 0"  /  21' - 11 1/2"  ->  feet (float)."""
    m = re.search(r"(\d+)'\s*-?\s*(\d+)(?:\s+(\d+)/(\d+))?\s*\"", s)
    if not m:
        raise TakeoffError(f"not an elevation: {s!r}")
    inch = int(m.group(2)) + (int(m.group(3)) / int(m.group(4)) if m.group(3) else 0)
    return int(m.group(1)) + inch / 12.0


def file_date(path):
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", Path(path).name)
    return m.group(0) if m else "00000000"


def V(value, unit, basis, sources, note="", conf=None):
    return {"value": value, "unit": unit, "basis": basis, "sources": sources, "note": note, "conf": conf}


def min_conf(cs):
    cs = [c for c in cs if c]
    return min(cs, key=lambda c: CONF_RANK[c]) if cs else None


def fill_conf(v):
    """Confidence of a value: explicit (counts/lengths), else from OCR word confidence, else from the basis."""
    if v.get("conf") or v["value"] is None:
        return v
    oc = [s_["ocr_conf"] for s_ in v["sources"] if s_.get("ocr_conf") is not None]
    if oc:
        c = AM.conf_of_ocr(min(oc))
        if v["basis"] in ("text", "table", "count") and any(s_.get("raster") for s_ in v["sources"]):
            c = min_conf([c, "medium"])   # printed on a scan: geometry could not be cross-checked
        v["conf"] = c
    else:
        v["conf"] = {"geometry": "high", "table": "high", "text": "high", "count": "high", "sum": "high",
                     "derived": "medium", "estimator_input": None}.get(v["basis"])
    return v


# ------------------------------------------------------------------ 1. index + fixed read order
def title_block(page, textpage=None):
    """(sheet number, bbox, title text) from the title block (bottom-right). Largest matching span wins."""
    W, H = page.rect.width, page.rect.height
    best, words = None, []
    for b in page.get_text("dict", textpage=textpage)["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                x0, y0, x1, y1 = s["bbox"]
                if x0 < 0.72 * W or y0 < 0.72 * H:
                    continue
                t = s["text"].strip()
                words.append(t)
                if SHEET_FULL.fullmatch(t) and (best is None or s["size"] > best[0]):
                    best = (s["size"], t, [x0, y0, x1, y1])
    return (best[1], rnd(best[2])) if best else (None, None), " ".join(words).upper()


def classify_page(text, sheet, tb_text, small=False):
    T = text.upper()
    if not sheet and small:   # letter/legal page = spec book / document page: division from the page footer
        m = SPEC_FOOT.search(text)
        return {"07": "spec_div07", "01": "spec_div01"}.get(m.group(1) if m else "", "spec_other")
    if sheet:
        pre = re.match(r"[A-Z]+", sheet).group(0)
        if pre.startswith("S"):
            return "structural"
        if pre in ("M", "P", "PL", "FP", "E", "MP"):
            return "mep" if "ROOF" in T else "other"
        if pre in ("A", "R", "AR", "RF"):
            if re.search(r"\bROOF(?:ING)?\s*PLAN\b", tb_text):
                return "roof_plan"
            if re.search(r"\bROOF(?:ING)?\s*DETAILS?\b", tb_text):
                return "roof_details"
            return "other"
        return "other"            # civil, landscape, technology, general, fire-protection sheets: indexed, not read
    cls, _ = PI.classify(text)    # no title-block number (e.g. a scanned roof survey): only a roof plan is accepted
    return "roof_plan" if cls == "roof_plan" else "other"


def index(paths):
    pages = []
    for f in paths:
        doc = pymupdf.open(str(f))
        for i, pg in enumerate(doc):
            tp = pg.get_textpage()   # v1.14: one text extraction per page, shared by text + title block (~4x faster)
            text = pg.get_text(textpage=tp)
            small = pg.rect.width < 1000 and pg.rect.height < 1300
            scanned = len(text.split()) < 15 and bool(pg.get_images())
            if scanned:   # v1.9: raster page -> Tesseract OCR (words keep their position on the page)
                lines = ocr_lines_full(AM.ocr_page(f, i + 1))
                OCR[(str(f), i + 1)] = lines
                text = "\n".join(l[1] for l in lines)
                W_, H_ = pg.rect.width, pg.rect.height
                br = [l for l in lines if l[0][0] > 0.72 * W_ and l[0][1] > 0.72 * H_]
                tb = " ".join(l[1] for l in br).upper()
                cand = [(l[0][3] - l[0][1], l[1].strip(), l[0]) for l in br if SHEET_FULL.fullmatch(l[1].strip())]
                sheet, sbox = (max(cand)[1], rnd(max(cand)[2])) if cand else (None, None)
            else:
                (sheet, sbox), tb = ((None, None), "") if small else title_block(pg, tp)
            cls = classify_page(text, sheet, tb, small=small)
            key = sheet
            if cls.startswith("spec"):
                m = SPEC_FOOT.search(text)
                key = f"{m.group(1)} {m.group(2)} {m.group(3)}-{m.group(4)}" if m else f"spec p{i+1}"
            pages.append({"file": str(f), "page": i + 1, "sheet": key, "sheet_bbox": sbox, "cls": cls,
                          "date": file_date(f), "W": pg.rect.width, "H": pg.rect.height, "superseded_by": None,
                          "ocr": scanned})
        doc.close()
    # newest file date wins for duplicated drawing sheet numbers
    by = {}
    for p in pages:
        if p["sheet"] and not p["cls"].startswith("spec"):
            by.setdefault(p["sheet"], []).append(p)
    for sh, ps in by.items():
        if len(ps) > 1:
            # v1.16: a sheet in an OLD / SUPERSEDED / VOID folder always loses, then the newest file date wins
            ps.sort(key=lambda p: (not re.search(r"(^|/)(old|superseded|void|previous|archive)[^/]*/", p["file"], re.I),
                                   p["date"], p["file"]), reverse=True)
            for old in ps[1:]:
                old["superseded_by"] = f"{Path(ps[0]['file']).name} p.{ps[0]['page']}"
    live = [p for p in pages if not p["superseded_by"]]
    order = sorted([p for p in live if p["cls"] in ORDER],
                   key=lambda p: (ORDER.index(p["cls"]), p["sheet"] or "", p["file"], p["page"]))
    return pages, order


def ocr_lines_full(words):
    """OCR lines with their words: [(bbox, text, min_conf, words)]"""
    rows = {}
    for w in words:
        rows.setdefault(w[6], []).append(w)
    out = []
    for ws in rows.values():
        ws = sorted(ws, key=lambda w: w[0])
        out.append(([min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)],
                    " ".join(w[4] for w in ws), min(w[5] for w in ws), ws))
    return sorted(out, key=lambda x: (round(x[0][1] / 8), x[0][0]))


def _ocr_hits(lines, needle):
    """(bbox of the matched words, conf = lowest word confidence in the match) for each occurrence in OCR lines."""
    nd = re.sub(r"\s+", " ", needle.upper()).strip()
    out = []
    for bb, t, c, ws in lines:
        T = re.sub(r"\s+", " ", t.upper())
        start = 0
        while True:
            j = T.find(nd, start)
            if j < 0:
                break
            # words covering characters j .. j+len(nd)
            pos, sel = 0, []
            for w in ws:
                a, b = pos, pos + len(w[4])
                if b > j and a < j + len(nd):
                    sel.append(w)
                pos = b + 1
            sel = sel or ws
            out.append(([min(w[0] for w in sel), min(w[1] for w in sel), max(w[2] for w in sel), max(w[3] for w in sel)],
                        min(w[5] for w in sel)))
            start = j + len(nd)
    return out


_STROKES = {}


def _strokes(D, rec):
    """v2.1: solid drawn lines of a vector sheet (plane-break proof); None on scanned sheets or a sheet with none."""
    key = (rec["file"], rec["page"])
    if key not in _STROKES:
        st = None
        if D.ocr(rec) is None:
            try:
                st = AM.solid_strokes(D.pg(rec)) or None
            except Exception:
                st = None
        _STROKES[key] = st
    return _STROKES[key]


# ------------------------------------------------------------------ 2. page access, text + geometry locators
class Doc:
    def __init__(self, pages):
        self.pages = pages
        self._docs, self._shapes = {}, {}

    def rec(self, sheet):
        hits = [p for p in self.pages if p["sheet"] == sheet and not p["superseded_by"]]
        if not hits:
            raise TakeoffError(f"sheet {sheet} not found in the set")
        return hits[0]

    def pg(self, rec):
        d = self._docs.get(rec["file"]) or self._docs.setdefault(rec["file"], pymupdf.open(rec["file"]))
        return d[rec["page"] - 1]

    def src(self, rec, bbox, evidence, ocr_conf=None):
        s_ = {"file": Path(rec["file"]).name, "sheet": rec["sheet"], "page": rec["page"], "bbox": rnd(bbox),
              "evidence": evidence}
        if ocr_conf is None and self.ocr(rec) is not None:
            ocr_conf = getattr(self, "last_conf", None)
            if ocr_conf is None:   # v1.9: min OCR word confidence inside the cited box (never a made-up 0)
                b = bbox
                cs = [w[5] for ln in self.ocr(rec) for w in ln[3]
                      if w[0] < b[2] and w[2] > b[0] and w[1] < b[3] and w[3] > b[1] and str(w[4]).strip()]
                ocr_conf = min(cs) if cs else 0.0
        if ocr_conf is not None:
            s_.update(ocr_conf=round(ocr_conf, 1), raster=True)
        return s_

    def ocr(self, rec):
        return OCR.get((rec["file"], rec["page"]))

    def find(self, sheet, needle, nth=0):
        rec = self.rec(sheet)
        if self.ocr(rec) is not None:
            hits = _ocr_hits(self.ocr(rec), needle)
            if len(hits) <= nth:
                raise TakeoffError(f"{needle!r} not found by OCR on {sheet}")
            self.last_conf = hits[nth][1]
            return rec, hits[nth][0], len(hits)
        self.last_conf = None
        rects = self.pg(rec).search_for(needle)
        if len(rects) <= nth:
            raise TakeoffError(f"{needle!r} not found on {sheet} (need occurrence {nth + 1}, found {len(rects)})")
        # search_for returns one rect per line of a multi-line hit: group lines that touch
        groups, cur = [], [rects[0]]
        for r in rects[1:]:
            if abs(r.y0 - cur[-1].y1) < 4 and abs(r.x0 - cur[0].x0) < 400:
                cur.append(r)
            else:
                groups.append(cur); cur = [r]
        groups.append(cur)
        g = groups[nth] if len(groups) > nth else [rects[nth]]
        return rec, union([tuple(r) for r in g]), len(groups)

    def count(self, sheet, needle):
        rec = self.rec(sheet)
        if self.ocr(rec) is not None:
            return rec, [tuple(b) for b, c in _ocr_hits(self.ocr(rec), needle)]
        rects = self.pg(rec).search_for(needle)
        return rec, [tuple(r) for r in rects]

    def scale(self, rec, scale_txt=None):
        t = "\n".join(l[1] for l in self.ocr(rec)) if self.ocr(rec) is not None else self.pg(rec).get_text()
        cands = re.findall(r"SCALE\s*:?\s*(\d+/\d+\"\s*=\s*1'\s*-\s*0\"|1\"\s*=\s*\d+'\s*-?\s*0?\"?)", t)
        if scale_txt:
            if scale_txt not in cands:
                raise TakeoffError(f"scale {scale_txt!r} not printed on {rec['sheet']}")
            cands = [scale_txt]
        if not cands:
            raise TakeoffError(f"no drawing scale printed on {rec['sheet']}")
        f = PI.scale_ft_per_in(cands[0])
        if self.ocr(rec) is not None:
            h = _ocr_hits(self.ocr(rec), cands[0])
            return f, cands[0], (tuple(h[0][0]) if h else None)
        rects = self.pg(rec).search_for(cands[0])
        return f, cands[0], (tuple(rects[0]) if rects else None)

    def shapes(self, rec):
        k = (rec["file"], rec["page"])
        if k in self._shapes:
            return self._shapes[k]
        out = {}
        self._geoms = getattr(self, "_geoms", {})
        for d in AM._drawings(self.pg(rec)):   # v1.14: shared with auto_measure (read once)
            # v2.0: split the path into its sub-paths (geom.rings). Up to 1.32 every line of the path was joined into
            polys = GM.rings(d)
            polys = sorted(polys, key=lambda P: -poly_area(P)) if len(polys) > 1 else polys
            for j, P in enumerate(polys):
                out[f"{d['seqno']}" + (f".{j}" if j else "")] = P
            self._geoms[(k, str(d["seqno"]))] = d
        self._shapes[k] = out
        return out

    def geom(self, rec, sid):
        """v2.0: shapely geometry of a drawn path (even-odd) or of one sub-path ('N.j')."""
        self.shapes(rec)
        base, _, sub = str(sid).partition(".")
        d = self._geoms.get(((rec["file"], rec["page"]), base))
        if d is None:
            raise TakeoffError(f"vector shape {sid} not on {rec['sheet']}")
        if sub:
            return GM._poly(self.shape(rec, sid))
        return GM.shape_geom(d)

    def shape(self, rec, sid):
        S = self.shapes(rec)
        sid = str(sid)
        if sid not in S:
            raise TakeoffError(f"vector shape {sid} not on {rec['sheet']}")
        return S[sid]


def poly_area(P):
    return abs(sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))) / 2


def poly_perim(P):
    return sum(math.dist(P[i], P[(i + 1) % len(P)]) for i in range(len(P)))


def outline_rec(rec, G, k):
    """v2.0: the measured outline, kept in takeoff.json so the bid's roof plan draws exactly what was priced, and an
    independent pixel-count area (geom.raster_sf) next to it for the self-check."""
    return {"file": Path(rec["file"]).name, "page": rec["page"], "sheet": rec.get("sheet"), "rings": GM.to_rings(G),
            "raster_sf": round(GM.raster_sf(G, k), 1)}


def hull(P):
    P = sorted(set(P))
    if len(P) < 3:
        return P
    def cr(o, a, b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lo, up = [], []
    for p in P:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(P):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def min_rect_dims(P):
    """(length, depth) of the minimum-area bounding rectangle, in the polygon's units."""
    H = hull(P); best = None
    for i in range(len(H)):
        a, b = H[i], H[(i + 1) % len(H)]
        ang = math.atan2(b[1] - a[1], b[0] - a[0]); c, s = math.cos(-ang), math.sin(-ang)
        xs = [p[0] * c - p[1] * s for p in H]; ys = [p[0] * s + p[1] * c for p in H]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if best is None or w * h < best[0]:
            best = (w * h, max(w, h), min(w, h))
    return best[1], best[2]


def bbox_of(P):
    xs = [p[0] for p in P]; ys = [p[1] for p in P]
    return [min(xs), min(ys), max(xs), max(ys)]


def shared_edge_pt(A, B, tol=3.0):
    """Length (pt) of boundary shared by two axis-aligned rectangles (touching within tol)."""
    a, b = bbox_of(A), bbox_of(B)
    if abs(a[2] - b[0]) <= tol or abs(b[2] - a[0]) <= tol:
        return max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    if abs(a[3] - b[1]) <= tol or abs(b[3] - a[1]) <= tol:
        return max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    return 0.0


# ------------------------------------------------------------------ 3. locator resolution (map mode)
def resolve(D, loc, unit=None):
    """Return a value record. A locator never carries a number - only where to look."""
    if "rfi" in loc:
        return V(None, unit, "rfi", [], loc["rfi"])
    if "label" in loc:   # descriptive text value (system / deck / insulation): label must be evidenced on the sheet
        ev = loc["evidence"]; evs = ev if isinstance(ev, list) else [ev]
        srcs = []
        for e in evs:
            rec, bb, _ = D.find(e["sheet"], e["find"], e.get("nth", 0))
            srcs.append(D.src(rec, bb, e["find"]))
        return V(loc["label"], None, "text", srcs, loc.get("note", ""))
    if "numbers" in loc:   # printed numbers (tables, tags): sum of the values found
        L = loc["numbers"]; srcs = []; tot = 0.0
        for needle in L["find"]:
            rec, bb, _ = D.find(L["sheet"], needle)
            tot += num(re.sub(r"[^\d.,]", "", needle)); srcs.append(D.src(rec, bb, needle))
        tot = int(tot) if float(tot).is_integer() else round(tot, 2)
        return V(tot, unit or L.get("unit"), "table" if len(L["find"]) > 1 else "text", srcs,
                 loc.get("note", ""))
    if "count" in loc:     # occurrences of a tag on a sheet, minus excluded occurrences (legend / notes)
        L = loc["count"]; rec, rects = D.count(L["sheet"], L["find"])
        excl = []
        for m in loc.get("minus", []):
            m = m.get("count", m)
            r2, rr = D.count(m["sheet"], m["find"])
            excl += [(r2, x, m["find"]) for x in rr]
        n = len(rects) - len(excl)
        srcs = [D.src(rec, r, f"tag {L['find']!r} #{i + 1}") for i, r in enumerate(rects)]
        srcs += [D.src(r2, x, f"EXCLUDED (not a tag): {f!r}") for r2, x, f in excl]
        return V(n, "ea", "count", srcs, loc.get("note", f"{len(rects)} tags - {len(excl)} legend/note hits"))
    if "region" in loc:    # v2.0: a roof drawn as several shaded fills (+ the strip hidden under a higher roof)
        G, srcs, note, rec, k = region_geom(D, loc["region"])
        out = V(round(G.area * k * k), unit or "sf", "geometry", srcs, "; ".join(x for x in (loc.get("note", ""), note) if x))
        out["outline"] = outline_rec(rec, G, k)
        return out
    if "shape" in loc:     # vector geometry x printed drawing scale
        L = loc["shape"]; rec = D.rec(L["sheet"])
        fpi, stxt, sbb = D.scale(rec, L.get("scale"))
        k = fpi / 72.0; meas = L.get("measure", "area"); tot = 0.0; srcs = []
        geoms = []
        for sid in L["ids"]:
            P = D.shape(rec, sid)
            if meas == "area":   # v2.0: even-odd geometry of the whole path (holes cut, pieces kept)
                g = D.geom(rec, sid); geoms.append(g)
                v = g.area * k * k
            elif meas == "perimeter":
                v = poly_perim(P) * k
            elif meas in ("length", "depth"):
                ln, dp = min_rect_dims(P); v = (ln if meas == "length" else dp) * k
            else:
                raise TakeoffError(f"unknown measure {meas}")
            tot += v
            srcs.append(D.src(rec, tuple(geoms[-1].bounds) if meas == "area" else bbox_of(P),
                              f"vector shape {sid}: {meas} {v:,.1f} at {stxt}"))
        if sbb:
            srcs.append(D.src(rec, sbb, f"drawing scale {stxt}"))
        u = "sf" if meas == "area" else "lf"
        if meas == "area":   # v2.0: overlapping panels are counted once (union), and the outline is kept for the bid
            G = GM.unary_union(geoms)
            note = loc.get("note", "")
            if tot - G.area * k * k > 1.0:
                note = (note + "; " if note else "") + f"panels overlap by {tot - G.area * k * k:,.1f} SF - counted once"
            out = V(round(G.area * k * k), unit or u, "geometry", srcs, note)
            out["outline"] = outline_rec(rec, G, k)
            return out
        return V(round(tot) if meas == "area" else round(tot, 1), unit or u, "geometry", srcs, loc.get("note", ""))
    if "slope_text" in loc:  # printed slope note, e.g. 1/4" PER FT.
        L = loc["slope_text"]; rec, bb, _ = D.find(L["sheet"], L["find"], L.get("nth", 0))
        m = re.search(r"(\d+)\"?\s*/\s*(\d+)", L["find"])
        if not m:
            raise TakeoffError(f"no fraction in {L['find']!r}")
        n_, d_ = int(m.group(1)), int(m.group(2))
        # v1.15: '6" / 12"' or '3/12' = rise per 12 (value 6 / 3); '1/4" PER FT' = inches per foot (value 0.25)
        val = float(n_) if d_ == 12 else round(n_ / d_, 3)
        return V(val, "in/12", "text", [D.src(rec, bb, L["find"])], loc.get("note", ""))
    if "auto_count" in loc:   # v1.9: legend symbol / tag count on the plan (optionally inside a region)
        L = loc["auto_count"]; rec = D.rec(L["sheet"]); pg = D.pg(rec)
        region = region_of(D, rec, L.get("region"))
        hits, how = AM.count_item(pg, L["item"], region=region)
        if not how:
            return V(None, "ea", "rfi", [], f"no legend entry for {L['item']} on {L['sheet']}")
        cnt = [h for h in hits if h["conf"] in ("high", "medium")]
        low = [h for h in hits if h["conf"] == "low"]
        srcs = [D.src(rec, h["bbox"], f"{h['evidence']} [{h['conf']}]") for h in cnt]
        srcs += [D.src(rec, h["bbox"], f"NOT COUNTED [{h['conf']}]: {h['evidence']}") for h in low]
        if not cnt:
            return V(None, "ea", "rfi", srcs, f"no {L['item']} symbol/tag found on {L['sheet']}" +
                     (f" ({len(low)} low-confidence mentions)" if low else ""))
        return V(sum(h["n"] for h in cnt), "ea", "count", srcs,
                 loc.get("note", f"{len(cnt)} legend matches" + (f"; {len(low)} mentions inside notes not counted" if low else "")),
                 conf=min_conf(h["conf"] for h in cnt))
    if "equip_count" in loc:  # v1.9: unique rooftop equipment tags on a (mechanical) roof plan
        L = loc["equip_count"]; rec = D.rec(L["sheet"])
        curbs, sups = AM.equipment(D.pg(rec), region=region_of(D, rec, L.get("region")))
        got = curbs if L.get("kind", "curb") == "curb" else sups
        if not got:
            return V(None, "ea", "rfi", [], f"no {L.get('kind', 'curb')} equipment tags on {L['sheet']}")
        srcs = [D.src(rec, b, f"equipment tag {t}") for t, b in sorted(got.items())]
        return V(len(got), "ea", "count", srcs, loc.get("note", "unique equipment tags on the roof plan; "
                 "curb vs support per the equipment schedule - FIELD-VERIFY"), conf="medium")
    if "rise_run" in loc:  # slope = (high elev - low elev) / run x 12, all three sourced
        L = loc["rise_run"]
        rh, bh, _ = D.find(L["high"]["sheet"], L["high"]["find"], L["high"].get("nth", 0))
        rl, bl, _ = D.find(L["low"]["sheet"], L["low"]["find"], L["low"].get("nth", 0))
        run = resolve(D, L["run"])
        rise = elev_ft(L["high"]["find"]) - elev_ft(L["low"]["find"])
        val = round(rise / run["value"] * 12, 2)
        srcs = [D.src(rh, bh, "high: " + L["high"]["find"]), D.src(rl, bl, "low: " + L["low"]["find"])] + run["sources"]
        return V(val, "in/12", "derived", srcs,
                 f"rise {rise:.2f} ft / run {run['value']:.1f} ft x 12" + (" - " + loc["note"] if loc.get("note") else ""))
    if "sum" in loc:
        parts = [resolve(D, p, unit) for p in loc["sum"]]
        if any(p["value"] is None for p in parts):
            return V(None, unit, "rfi", [s for p in parts for s in p["sources"]], "part of the sum is an RFI")
        return V(round(sum(p["value"] for p in parts), 1), unit or parts[0]["unit"], "sum",
                 [s for p in parts for s in p["sources"]], loc.get("note", ""))
    raise TakeoffError(f"unknown locator {loc}")


def region_geom(D, R, visible_only=False):
    """v2.0 map locator {"region": {"sheet", "fills": [shape ids], "close_pt": 2, "scale",
                                     "extend_under": [{"cover": [shape ids], "grid": "B.1"}, ...]}}
    close  = hairline gaps between the fills are bridged and holes filled (geom.close) - the roof is one area
    extend_under = where a higher roof overhangs this one, plan view hides the low roof up to the wall: the strip from
             the shared edge out to the printed grid line (wall) is added - measured, FIELD-VERIFY, never typed.
    Returns (geometry in PDF points, sources, note, rec, ft per pt)."""
    rec = D.rec(R["sheet"])
    fpi, stxt, sbb = D.scale(rec, R.get("scale"))
    k = fpi / 72.0
    parts, srcs = [], []
    for sid in R["fills"]:
        g = D.geom(rec, sid); parts.append(g)
        srcs.append(D.src(rec, g.bounds, f"vector shape {sid}: area {g.area * k * k:,.1f} at {stxt} (shaded fill)"))
    G = GM.close(GM.unary_union(parts), R.get("close_pt", 2.0))
    vis = G.area * k * k
    notes = [f"{len(parts)} shaded fills joined into one roof: {vis:,.1f} SF visible in plan"]
    for x in ([] if visible_only else R.get("extend_under", [])):
        cover = GM.unary_union([D.geom(rec, i) for i in x["cover"]])
        strip, info = GM.extend_under(G, cover, D.pg(rec), x["grid"], k=k)
        if strip is None:
            notes.append(f"no hidden strip under {'+'.join(x['cover'])} to grid {x['grid']}: {info['why']}")
            continue
        a = strip.area * k * k
        srcs.append(D.src(rec, strip.bounds, f"hidden under higher roof (shapes {'+'.join(x['cover'])}): "
                                             f"{info['edge_pt'] * k:,.1f} LF shared edge x {info['offset_pt'] * k:,.2f} ft "
                                             f"to grid {x['grid']} = {a:,.1f} SF (FIELD-VERIFY wall line)"))
        srcs.append(D.src(rec, info["grid_bbox"], f"grid bubble {x['grid']}"))
        notes.append(f"+{a:,.1f} SF under the overhang to grid {x['grid']}")
        G = GM.unary_union([G, strip])
    if sbb:
        srcs.append(D.src(rec, sbb, f"drawing scale {stxt}"))
    return G, srcs, "; ".join(notes), rec, k


def region_of(D, rec, reg):
    """A map region: {"bbox": [...]} or {"shapes": [ids]} (union bbox of drawn shapes) -> bbox in PDF points."""
    if not reg:
        return None
    if "bbox" in reg:
        return reg["bbox"]
    bbs = [tuple(D.geom(rec, i).bounds) for i in reg["shapes"]]   # v2.0: whole path (every sub-path), not one ring
    return union(bbs)


EDGE_OUTLINES = {}   # v2.0: section -> polygon its edges were typed on (saved as takeoff.json "edge_outlines")


def lengths_block(D, LB, sections, rfis):
    """v1.9 map 'lengths': measure + type every outline edge of the listed sections on one plan sheet."""
    rec = D.rec(LB["sheet"]); pg = D.pg(rec)
    fpi, stxt, sbb = D.scale(rec, LB.get("scale"))
    k = fpi / 72.0
    # v2.0: a shaded-fill roof (region) is typed on its VISIBLE outline; where a higher roof overhangs it, the shared
    # line is base flashing on the low roof and stays the higher roof's own eave / gutter (AM.edges over=)
    polys = {n: (region_geom(D, ids["region"], visible_only=True)[0] if isinstance(ids, dict)
                 else AM.section_polygon([D.shape(rec, i) for i in ids])) for n, ids in LB["sections"].items()}
    over = set()
    for n, ids in LB["sections"].items():
        if isinstance(ids, dict):
            for x in ids["region"].get("extend_under", []):
                for m, mids in LB["sections"].items():
                    if not isinstance(mids, dict) and set(x["cover"]) & set(mids):
                        over.add((n, m))
    # v2.0: an internally drained low-slope roof (drains counted, not a steep system) cannot shed water over an open
    # edge: every untyped outline edge is a parapet -> coping + base flashing (AM.edges parapet=); blocking = 2 nailers.
    # Replaces the 1.15c perimeter ALLOWANCE (6 x sqrt(area/2)) now that the outline is measured.
    by = {s_["name"]: s_ for s_ in sections}
    def _parapet(sec):
        sys_ = str((sec.get("system_key") or sec.get("system") or {}).get("value") or "").upper()
        return bool((sec.get("drain") or {}).get("value")) and not sys_.startswith(("SSMR", "SHINGLE", "TILE", "METAL"))
    parapet = {n for n in polys if n in by and _parapet(by[n])}
    E = AM.edges(pg, polys, k, notes_rule=tuple(LB["notes_rule"]) if LB.get("notes_rule") else None, over=over,
                 parapet=parapet)
    EDGE_OUTLINES.clear()
    for n, P in polys.items():   # v2.0: the polygon each roof's edges were typed on (verify_bid re-measures from it)
        EDGE_OUTLINES[n] = {"sheet": rec["sheet"], "rings": GM.to_rings(P),
                            "over": sorted(m for a, m in over if a == n), "parapet": n in parapet}
    apply_edges(D, rec, E, sections, rfis, stxt, sbb, LB.get("keep", []))
    for name in {e["section"] for e in E if e["type"] == "coping" and "parapet" in e["why"]}:   # v2.0
        sec = by[name]; cp = sec.get("coping_lf") or {}
        if cp.get("value") and cp.get("basis") == "geometry" and "blocking_lf" not in sec:
            sec["blocking_lf"] = V(round(2 * cp["value"], 1), "lf", "geometry", cp["sources"],
                                   f"2 nailers x {cp['value']:,.1f} LF parapet (coping line) - FIELD-VERIFY size", conf="medium")
    slope_breaks(D, rec, LB, E, sections, rfis, k, stxt, sbb)   # v1.17
    return E


def _slope_of(sec):
    v = (sec.get("slope") or {}).get("value")
    return v if isinstance(v, (int, float)) else None


def slope_breaks(D, rec, LB, E, sections, rfis, k, stxt, sbb):
    """v1.17 (the calibration job Edge report: head wall 452.33 LF + high eave 500.16 LF + gable/rake on the slope):
    on a SLOPED roof (>= STEEP_MIN in/12)
      - every boundary shared by two drawn panels of the same section is a roof-plane break (ridge, roof step, head
        wall, high eave): head_wall_lf, measured, medium, priced as Company head-wall flashing + closure, FIELD-VERIFY;
      - every outline 'edge' piece running up the slope (within 20 deg of perpendicular to the section's gutter/eave)
        is a rake: rake_plan_lf = its plan length; the estimator adds the sloped excess (x pitch factor - 1)."""
    by = {s_["name"]: s_ for s_ in sections}
    for name, ids in LB["sections"].items():
        sec = by.get(name)
        if sec is None:
            continue
        sl = _slope_of(sec)
        sys_ = str((sec.get("system_key") or sec.get("system") or {}).get("value") or "").upper()
        steep = (sl is not None and sl >= STEEP_MIN) or sys_.startswith(("SSMR", "SHINGLE", "TILE", "METAL"))
        if not steep:
            continue
        if len(ids) > 1 and "head_wall_lf" not in sec:
            br = AM.plane_breaks([D.shape(rec, i) for i in ids], k, strokes=_strokes(D, rec))
            if br:
                srcs = [D.src(rec, b["bbox"], f"{b['lf']:,.1f} LF boundary between drawn panels {ids[b['a']]} and "
                                              f"{ids[b['b']]} (roof-plane break)") for b in br]
                if sbb:
                    srcs.append(D.src(rec, sbb, f"drawing scale {stxt}"))
                tot = round(sum(b["lf"] for b in br), 1)
                sec["head_wall_lf"] = V(tot, "lf", "geometry", srcs,
                                        f"{len(br)} roof-plane break(s) between drawn panels on {rec['sheet']} - priced "
                                        "as head-wall flashing + closure (Company); FIELD-VERIFY ridge vs step", conf="medium")
                # head-wall flashing where the lower roof meets the wall AND high-eave trim on the upper roof's edge.
                # the company's Edge report (the calibration job SMR) carries both lines at each step (Head Wall Flashing + High Eave ->
                # edge_lf); 2.0/2.1 priced the head wall only. A thin break line (ridge / valley) stays head wall only.
                steps = [b for b in br if (b.get("line_w") or 0) >= 1.2]
                if steps:
                    he = round(sum(b["lf"] for b in steps), 1)
                    ev = sec.get("edge_lf")
                    old_v = (ev or {}).get("value") or 0.0
                    hsrc = [D.src(rec, b["bbox"], f"{b['lf']:,.1f} LF high eave of the upper roof at the roof step "
                                                  f"(wall line {b['line_w']:g} pt drawn between panels {ids[b['a']]} / "
                                                  f"{ids[b['b']]})") for b in steps]
                    if ev:
                        ev["value"] = round(old_v + he, 1)
                        ev["sources"] = list(ev.get("sources") or []) + hsrc
                        ev["note"] = (ev.get("note") or "") + f" + {he:,.1f} LF high-eave trim at the roof step (v2.1b)"
                    else:
                        sec["edge_lf"] = V(he, "lf", "geometry", hsrc + ([D.src(rec, sbb, f"drawing scale {stxt}")] if sbb else []),
                                           "high-eave trim at the roof step (Company Edge: head wall + high eave at each step)",
                                           conf="medium")
                rfis.append(f"{name}: {tot:,.1f} LF of roof-plane breaks ({len(br)} line(s) drawn between panels on "
                            f"{rec['sheet']}) priced as head-wall flashing"
                            + (f"; {sum(b['lf'] for b in steps):,.1f} LF drawn as a wall line = roof step, also priced as "
                               "high-eave trim on the upper roof - field-verify" if steps else
                               " - confirm each is a ridge or a roof step (a step also needs high-eave trim)"))
        gut = [e for e in E if e["section"] == name and e["type"] == "gutter" and e["counted"] and "ang" in e]
        if not gut or sl is None or sl < STEEP_MIN:
            continue
        ga = [e["ang"] for e in gut]
        rk = [e for e in E if e["section"] == name and e["type"] == "edge" and e["counted"] and "ang" in e
              and all(min(abs(e["ang"] - a), 180 - abs(e["ang"] - a)) >= 70 for a in ga)]
        if rk and "rake_plan_lf" not in sec:
            srcs = [D.src(rec, e["bbox"], f"{e['lf']:,.1f} LF rake (edge running up the slope, plan length)") for e in rk]
            if sbb:
                srcs.append(D.src(rec, sbb, f"drawing scale {stxt}"))
            sec["rake_plan_lf"] = V(round(sum(e["lf"] for e in rk), 1), "lf", "geometry", srcs,
                                    f"{len(rk)} edge piece(s) perpendicular to the eave - sloped length = plan x pitch "
                                    f"factor ({sl:g}/12); already inside edge_lf at plan length", conf="medium")


def section_pitch_check(D, order, sections, rfis):
    """v1.17: pitch measured on the wall / building SECTION sheets (AM.section_pitch) for every sloped roof.
    Label keyword = a word (>= 5 letters, first 5 used) of the section name that appears in a 'T.O.S./B.O.S. <name>'
    label (ADMIN, STACK(S), CANOPY...). Printed pitch on the plans stays the priced value (v1.15b rule); the measured
    pitch is kept as slope_section (corroboration) and a disagreement > 1/2 in/12 becomes an RFI. A roof with no
    printed pitch gets the measured one (medium, FIELD-VERIFY) and an RFI to confirm."""
    recs = [r for r in order if not r.get("superseded_by") and r.get("W", 0) > 1100   # drawing sheets only
            and re.search(r"\b(WALL|BUILDING)\s+SECTIONS?\b", D.pg(r).get_text().upper())]
    if not recs:
        return
    reads = []
    for r in recs:
        for x in AM.section_pitch(D.pg(r)):
            reads.append((r, x))
    if not reads:
        return
    generic = {"ROOF", "ROOFS", "ENTRY", "LOWER", "UPPER", "NORTH", "SOUTH", "WEST", "EAST", "AREA", "MAIN"}
    for sec in sections:
        sys_ = str((sec.get("system") or {}).get("value") or "")
        sl = _slope_of(sec)
        if not (sys_.upper().startswith(("SSMR", "SHINGLE", "TILE", "METAL")) or (sl is not None and sl >= STEEP_MIN)):
            continue
        kws = [w[:5] for w in re.findall(r"[A-Za-z]+", sec["name"].upper()) if len(w) >= 5 and w not in generic]
        hits = [(r, x) for r, x in reads if any(re.search(r"\b" + kw, x["label"]) for kw in kws)]
        if not hits:
            continue
        w = {}
        for r, x in hits:
            w[x["pitch"]] = w.get(x["pitch"], 0) + x["weight"]
        p = max(w, key=w.get)
        agree = [(r, x) for r, x in hits if x["pitch"] == p]
        srcs = [D.src(r, x["bbox"], f"{x['label']}: drawn roof line {p:g}/12 ({x['share']:.0%} of {x['weight']} pt of "
                                    "sloped linework at this label)") for r, x in agree]
        other = sorted({x["pitch"] for _, x in hits} - {p})
        note = f"measured on {len(agree)} section label(s)" + (f"; other readings {other}" if other else "")
        if sl is None:
            sec["slope"] = V(p, "in/12", "geometry", srcs, "pitch measured from the drawn roof line on the sections - "
                             "FIELD-VERIFY; " + note, conf="medium")
            rfis.append(f"{sec['name']}: pitch not printed - priced at {p:g}/12 measured from the sections "
                        f"({', '.join(sorted({r['sheet'] for r, _ in agree}))}); confirm")
        else:
            agrees = abs(p - sl) <= 0.5
            sec["slope_section"] = V(p, "in/12", "geometry", srcs, ("corroborates" if agrees else "DISAGREES with") +
                                     f" the printed {sl:g}/12; " + note, conf="medium")
            if not agrees and p > sl:   # v1.17b (Gaizka, the owner 2026-12-09 "as close as we can justify"): price the
                # HIGHER documented pitch - more panel and longer trim is the side a sub can defend; the printed value
                # stays on record as slope_printed
                sec["slope_printed"] = sec["slope"]
                sec["slope"] = V(p, "in/12", "geometry", srcs, f"sections draw {p:g}/12, plans print {sl:g}/12 - priced "
                                 f"at the higher documented pitch; " + note, conf="medium")
                rfis.append(f"{sec['name']}: printed pitch {sl:g}/12 but the sections draw {p:g}/12 "
                            f"({', '.join(sorted({r['sheet'] for r, _ in agree}))}) - priced at the higher {p:g}/12; confirm")
            elif not agrees:
                rfis.append(f"{sec['name']}: printed pitch {sl:g}/12 but the sections draw {p:g}/12 "
                            f"({', '.join(sorted({r['sheet'] for r, _ in agree}))}) - priced at the higher printed {sl:g}/12; confirm")


def assume_missing_pitch(sections, rfis):
    """v1.17b (Gaizka; the owner 2026-12-09: missing details are assumed professionally, stated, and RFI'd).
    A sloped-system roof (SSMR / shingle / tile / metal) whose pitch is neither printed nor drawn on a section is
    priced at the LOWEST documented pitch of the other roofs of the same system family on the job (the designer's own
    minimum for that system on this building), conf low, basis 'assumed', + RFI. No same-family pitch -> stays an RFI."""
    fam = lambda sec: str((sec.get("system") or {}).get("value") or "").upper().split("-")[0].split()[0] \
        if (sec.get("system") or {}).get("value") else ""
    for sec in sections:
        f = fam(sec)
        if not f.startswith(("SSMR", "SHINGLE", "TILE", "METAL")) or _slope_of(sec) is not None:
            continue
        donors = [o for o in sections if o is not sec and fam(o) == f and (_slope_of(o) or 0) >= STEEP_MIN
                  and (o["slope"].get("basis") != "assumed")]
        if not donors:
            continue
        d = min(donors, key=_slope_of)
        p = _slope_of(d)
        sec["slope"] = V(p, "in/12", "assumed", list(d["slope"].get("sources", []))[:2],
                         f"ASSUMED: pitch not printed or drawn for this roof - lowest documented {f} pitch on the job "
                         f"({d['name']} {p:g}/12); FIELD-VERIFY", conf="low")
        rfis.append(f"{sec['name']}: pitch not shown - priced at an assumed {p:g}/12 (lowest {f} pitch on the job, "
                    f"{d['name']}); confirm")


def assume_tapered_thickness(sections, rfis):
    """1.27 (Gaizka; the owner 2026-12-09: missing details are assumed professionally, stated, and RFI'd).
    A tapered-polyiso roof whose average thickness is not shown was priced with NO insulation at all (a silent $0 under
    a scope the bid says is included). Now: priced at the polyiso thickness PRINTED for the largest other roof on the
    same building (the designer's own envelope insulation for this job), basis 'assumed', conf low, + RFI.
    3in ENRGY 3 (47.84 SQ) + 1/2in DensDeck = the 6in printed on A190 for the admin/stacks roofs.
    No printed polyiso thickness anywhere on the job -> stays NOT priced + RFI."""
    for sec in sections:
        if not sec.pop("_tapered_open", False):
            continue
        if "insul_avg_in" in sec:
            continue
        donors = [o for o in sections if o is not sec and (o.get("insul_avg_in") or {}).get("value")
                  and (o["insul_avg_in"].get("basis") != "assumed")]
        if not donors:
            rfis.append(f"{sec['name']}: tapered polyiso average thickness not shown on the drawings or spec - "
                        "tapered insulation NOT priced; provide the tapered layout / average thickness (RFI)")
            continue
        d = max(donors, key=lambda o: (o.get("plan_sf") or {}).get("value") or 0)
        t = d["insul_avg_in"]["value"]
        sec["insul_avg_in"] = V(t, "in", "assumed", list(d["insul_avg_in"].get("sources", []))[:2],
                                f"ASSUMED: tapered average thickness not shown - priced at the {t:g}in polyiso printed "
                                f"for {d['name']} on this job; FIELD-VERIFY with the tapered layout", conf="low")
        rfis.append(f"{sec['name']}: tapered polyiso average not shown - priced at an assumed {t:g}in average "
                    f"(polyiso printed for {d['name']}); provide the tapered layout")


def apply_edges(D, rec, E, sections, rfis, stxt, sbb, keep=()):
    by = {s_["name"]: s_ for s_ in sections}
    for name in {e["section"] for e in E}:
        sec = by.get(name)
        if sec is None:
            continue
        for typ, fld in LEN_FIELD.items():
            ps = [e for e in E if e["section"] == name and e["type"] == typ and e["counted"]]
            if not ps or fld in keep:
                continue
            srcs = [D.src(rec, e["bbox"], f"{e['lf']:,.1f} LF {typ} [{e['conf']}] - {e['why']}") for e in ps]
            if sbb:
                srcs.append(D.src(rec, sbb, f"drawing scale {stxt}"))
            conf = min_conf(e["conf"] for e in ps)
            sec[fld] = V(round(sum(e["lf"] for e in ps), 1), "lf", "geometry", srcs,
                         f"{len(ps)} measured edge piece(s)" + (" - FIELD-VERIFY trim type" if conf == "medium" else ""),
                         conf=conf)
        for e in E:
            if e["section"] == name and e["conf"] == "low":
                rfis.append(f"{name}: {e['lf']:,.1f} LF edge on {rec['sheet']} @{[round(c) for c in e['bbox']]} - "
                            f"{e['why']} (gutter or not? field-verify)")


# ------------------------------------------------------------------ 4. automatic extraction (no map)
SYSTEM_RULES = [  # (regex on notes, estimator system key)
    (r"60\s*MIL\s*TPO[^.]{0,40}FULLY\s*ADHERED", "TPO-60-FA"), (r"60\s*MIL\s*TPO[^.]{0,40}MECHANICALLY", "TPO-60-MF"),
    (r"80\s*MIL\s*TPO[^.]{0,40}FULLY\s*ADHERED", "TPO-80-FA"), (r"60\s*MIL\s*PVC[^.]{0,40}FULLY\s*ADHERED", "PVC-60-FA"),
    (r"60\s*MIL\s*PVC", "PVC-60-MF"), (r"60\s*MIL\s*EPDM", "EPDM-60-FA"), (r"\bSBS\b", "SBS-2PLY"),
    (r"STANDING\s*SEAM", "SSMR-24GA"), (r"SILICONE", "SILICONE"), (r"ACRYLIC", "ACRYLIC"),
]


def blocks(D, rec):
    if D.ocr(rec) is not None:
        return [(l[0], l[1]) for l in D.ocr(rec)]
    return [(b[:4], b[4].replace("\xa0", " ")) for b in D.pg(rec).get_text("blocks") if b[4].strip()]


def find_src(D, rec, needle, near=None):
    if D.ocr(rec) is not None:
        hits = _ocr_hits(D.ocr(rec), needle)
        if not hits:
            return None
        bb, c = hits[0]
        if near:
            cx, cy = (near[0] + near[2]) / 2, (near[1] + near[3]) / 2
            bb, c = min(hits, key=lambda h: abs((h[0][0] + h[0][2]) / 2 - cx) + abs((h[0][1] + h[0][3]) / 2 - cy))
        return D.src(rec, bb, needle, ocr_conf=c)
    rects = D.pg(rec).search_for(needle)
    if not rects:
        return None
    r = rects[0]
    if near:
        cx, cy = (near[0] + near[2]) / 2, (near[1] + near[3]) / 2
        r = min(rects, key=lambda q: abs((q.x0 + q.x1) / 2 - cx) + abs((q.y0 + q.y1) / 2 - cy))
    return D.src(rec, tuple(r), needle)


def inside(bb, box):
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


TAG_RX = r"ROOF\s+AREA\s+([A-Z0-9]+)\s*[\u2014\u2013-]+\s*([\d,]{3,})\s*(?:S\.?F|SF)"


def auto_sections(D, order, base_job):
    secs, rfis = [], []
    plans = [p for p in order if p["cls"] == "roof_plan"]
    # 1.29 (surprise-job drill): two buildings whose plans both say ROOF AREA A became two sections named "Roof A" and
    # the Material List double-counted them. A tag name printed on more than one roof plan gets its sheet number in front.
    seen = {}
    for rec in plans:
        for _, t in blocks(D, rec):
            for m in re.finditer(TAG_RX, t):
                seen.setdefault(m.group(1), set()).add(rec["sheet"])
    for rec in plans:
        B = blocks(D, rec)
        tags = []
        for bb, t in B:
            for m in re.finditer(TAG_RX, t):
                s = find_src(D, rec, m.group(0).split("\n")[0], bb)
                sf = num(m.group(2))
                nm = f"Roof {m.group(1)}" if len(seen.get(m.group(1), ())) < 2 else f"{rec['sheet']} Roof {m.group(1)}"
                tags.append({"name": nm, "sf": int(sf) if sf.is_integer() else sf, "src": s, "bb": s["bbox"]})
        if not tags:
            continue
        try:
            fpi, stxt, sbb = D.scale(rec)
        except TakeoffError:
            fpi = None
            if D.ocr(rec) is None:   # 1.30 bad-input drill: say so - lengths and drawn areas need the printed scale
                rfis.append(f"No drawing scale printed on {rec['sheet']} - edge / coping / gutter / wall-flashing lengths "
                            "not measured and roof areas not checked against the drawn outline; provide the scale")
        k = (fpi or 0) / 72.0
        S = D.shapes(rec)
        W, H = rec["W"], rec["H"]
        big = (lambda P: poly_area(P) * k * k > 500) if fpi else (lambda P: poly_area(P) > 0.002 * W * H)   # 1.30
        cand = {sid: P for sid, P in S.items()
                if not (bbox_of(P)[0] > 0.72 * W and bbox_of(P)[1] > 0.72 * H) and big(P)}
        notes = " ".join(t for _, t in B)
        note_bb = {t: bb for bb, t in B}
        def src_re(rx):
            for bb, t in B:
                m = re.search(rx, t, re.S)
                if m:
                    return m, (find_src(D, rec, m.group(0).split("\n")[0][:60], bb) or D.src(rec, bb, m.group(0)[:60]))
            return None, None
        for tg in tags:
            sec = {"name": tg["name"], "_rec": rec}
            hold = [(sid, P) for sid, P in cand.items() if inside(tg["bb"], bbox_of(P))]
            hold.sort(key=lambda x: poly_area(x[1]))
            if hold and fpi:
                sid, P = hold[0]
                g = round(poly_area(P) * k * k)
                gs = [D.src(rec, bbox_of(P), f"vector shape {sid}: area {g:,} SF at {stxt}"),
                      D.src(rec, sbb, f"drawing scale {stxt}")]
                sec["_shape"] = (sid, P)
                if abs(g - tg["sf"]) / g > 0.02:
                    sec["plan_sf"] = V(g, "sf", "geometry", gs + [tg["src"]],
                                       f"drawn geometry {g:,} SF governs; printed tag {tg['sf']:,.0f} SF conflicts")
                    rfis.append(f"{tg['name']}: drawn area {g:,} SF vs printed tag {tg['sf']:,.0f} SF "
                                f"({(tg['sf'] - g) / g:+.0%}) - architect to confirm (priced on drawn geometry)")
                else:
                    sec["plan_sf"] = V(g, "sf", "geometry", gs + [tg["src"]], "drawn geometry matches printed tag")
            elif hold:   # 1.30: no printed scale - the outline still says which roof holds each symbol; area = printed tag
                sec["_shape"] = hold[0]
                sec["plan_sf"] = V(tg["sf"], "sf", "text", [tg["src"]],
                                   "printed tag - no drawing scale printed, drawn outline not measured - FIELD-VERIFY")
            else:
                raster = D.ocr(rec) is not None
                sec["plan_sf"] = V(tg["sf"], "sf", "text", [tg["src"]],
                                   "printed tag read by OCR - drawn geometry not measurable on a scan - FIELD-VERIFY"
                                   if raster else "printed tag (no drawn shape found)")
                if raster:
                    rfis.append(f"{tg['name']}: scanned plan - area {tg['sf']:,.0f} SF is the printed tag (OCR); "
                                f"drawn outline could not be measured - field-verify or provide the CAD/vector PDF")
            secs.append(sec)
        # job-wide notes on this sheet -> each section
        m, s = src_re(r"(\d+)/(\d+)\"?\s*PER\s*(?:FOOT|FT)")
        for sec in secs:
            if m:
                sec["slope"] = V(round(int(m.group(1)) / int(m.group(2)), 3), "in/12", "text", [s])
            for rx, key in SYSTEM_RULES:
                mm, ss = src_re(rx)
                if mm:
                    sec["system"] = V(key, None, "text", [ss]); break
            mm, ss = src_re(r"\b(STEEL|METAL|CONCRETE|WOOD|GYPSUM)\s+DECK")
            if mm:
                sec["deck"] = V(mm.group(1).lower() + " deck", None, "text", [ss])
            mm, ss = src_re(r"TAPERED\s+POLYISO[^.]{0,20}?R-?\s?(\d+)")
            if mm:
                sec["insulation"] = V(f"tapered polyiso R-{mm.group(1)} min", None, "text", [ss])
                sec["tapered"] = V(True, None, "text", [ss])
            mm, ss = src_re(r"COVER\s*BOARD")
            if mm:
                sec["coverboard"] = V(True, None, "text", [ss])
            mm, ss = src_re(r"\b(ONE|TWO|THREE|[123])\s+LAYERS?\s+BUILT[\s-]*UP\s+ROOF\s+WITH\s+GRAVEL")
            if mm:
                sec["tearoff"] = V("bur_gravel", None, "text", [ss])
                sec["tearoff_layers"] = V(NUM_WORD[mm.group(1)], "layers", "text", [ss])
        # counts: "<TAG> ... TYP. N" and "RTU-n ON CURB" / "ROOF HATCH", assigned to the section shape holding them
        def owner(bb):
            for sec in secs:
                if "_shape" in sec and inside(bb, bbox_of(sec["_shape"][1])):
                    return sec
            return None
        leg = AM.legend(D.pg(rec)) if D.ocr(rec) is None else []
        leg_items = {e["item"] for e in leg if e["item"] in ITEM_FIELD and (e.get("symbol") or e.get("abbr"))}
        for item in sorted(leg_items):          # v1.9: count the legend's symbols / tags (high confidence)
            hits, _ = AM.count_item(D.pg(rec), item, leg)
            for h in hits:
                sec = owner(h["bbox"])
                if sec is None:   # 1.30: never drop a drawn symbol silently
                    rfis.append(f"{item} on {rec['sheet']} @{[round(c) for c in h['bbox']]} is outside every measured roof "
                                f"outline - not counted; confirm which roof it belongs to")
                    continue
                if h["conf"] == "low":
                    rfis.append(f"{sec['name']}: {item} mention not counted - {h['evidence']}")
                    continue
                _add_count(sec, ITEM_FIELD[item], h["n"], D.src(rec, h["bbox"], ""), h["evidence"], h["conf"])
        for bb, t in ([] if leg_items else B):
            for m in re.finditer(r"\b(RD|OD|SC|PP)\b[^\n]{0,30}?TYP\.?\s*(\d+)", t):
                s = find_src(D, rec, m.group(0), bb) or D.src(rec, bb, m.group(0))
                sec = owner(s["bbox"])
                if not sec:
                    rfis.append(f"Printed count '{m.group(0)}' on {rec['sheet']} @{[round(c) for c in s['bbox']]} could not be "
                                f"assigned to a roof (no measurable outline" + (" - scanned plan" if D.ocr(rec) is not None else "") + ")")
                if sec:
                    key = {"RD": "drain", "OD": "drain", "SC": "scupper", "PP": "pipe"}[m.group(1)]
                    _add_count(sec, key, int(m.group(2)), s, f"{m.group(1)} TYP. {m.group(2)} (printed count, symbols not drawn)")
            for m in re.finditer(r"RTU-\d+\s+ON\s+CURB|ROOF\s+HATCH", t):
                s = find_src(D, rec, m.group(0), bb) or D.src(rec, bb, m.group(0))
                sec = owner(s["bbox"])
                if not sec:
                    rfis.append(f"Printed tag '{m.group(0)}' on {rec['sheet']} @{[round(c) for c in s['bbox']]} could not be "
                                f"assigned to a roof (no measurable outline" + (" - scanned plan" if D.ocr(rec) is not None else "") + ")")
                if sec:
                    _add_count(sec, "curb", 1, s, m.group(0) + (" (hatch flashed as a curb)" if "HATCH" in m.group(0) else "")
                               + " (printed tag)")
        # coping / wall flashing at parapets: outer outline from the drawn shapes; each shared edge is not a
        # parapet - its length is deducted twice from the LARGER roof (once per side)  -> sum = outer outline
        mm, ss = src_re(r"COPING\s+AT\s+ALL\s+PARAPETS")
        shaped = [sec for sec in secs if "_shape" in sec]
        if fpi and shaped and any(e.get("line_style") for e in leg):   # v1.9: measured linework by legend style
            polys = {sec["name"]: AM.section_polygon([sec["_shape"][1]]) for sec in shaped}
            apply_edges(D, rec, AM.edges(D.pg(rec), polys, k, leg), secs, rfis, stxt, sbb)
        elif mm and fpi and shaped:
            for sec in shaped:
                P = sec["_shape"][1]; per = poly_perim(P) * k; ded = 0.0; dsrc = []
                for o in shaped:
                    if o is sec:
                        continue
                    e = shared_edge_pt(P, o["_shape"][1]) * k
                    if e and poly_area(P) >= poly_area(o["_shape"][1]):
                        ded += 2 * e
                        dsrc.append(D.src(rec, bbox_of(o["_shape"][1]), f"shared edge with {o['name']}: {e:.1f} LF x 2"))
                val = round(per - ded)
                srcs = [D.src(rec, bbox_of(P), f"vector shape {sec['_shape'][0]}: perimeter {per:.1f} LF at {stxt}")] + dsrc + [ss]
                note = "outer outline at parapets (shared edges deducted from the larger roof)"
                sec["coping_lf"] = V(val, "lf", "geometry", srcs, note + " - general note, FIELD-VERIFY", conf="medium")
                sec["wall_flash_lf"] = V(val, "lf", "geometry", srcs, note + "; base flashing at the same parapets - FIELD-VERIFY",
                                         conf="medium")
    return secs, rfis


def _add_count(sec, key, n, src, ev, conf="medium"):
    cur = sec.get(key)
    src = dict(src, evidence=f"{ev} [{conf}]")
    if cur:
        cur["value"] += n; cur["sources"].append(src); cur["conf"] = min_conf([cur["conf"], conf])
    else:
        sec[key] = V(n, "ea", "count", [src], "" if conf == "high" else "printed count / tag - FIELD-VERIFY", conf=conf)


# ------------------------------------------------------------------ 5. facts (job level, every value positioned)
def facts(D, order, per_label=6):
    out = {}
    for rec in order:
        spec = rec["cls"].startswith("spec")
        for bb, t in blocks(D, rec):
            T = t.upper()
            for label, rx, g in PI.FACTS:
                if spec and label not in SPEC_FACTS:
                    continue
                if label in ("roof_area", "scale", "spec_section", "schedule") and spec:
                    continue
                L = out.setdefault(label, [])
                if len(L) >= per_label:
                    continue
                for m in re.finditer(rx, T):
                    val = re.sub(r"\s+", " ", m.group(g)).strip()
                    if any(x["value"] == val for x in L) or len(L) >= per_label:
                        continue
                    L.append({"value": val, **D.src(rec, bb, re.sub(r"\s+", " ", m.group(0))[:80])})
    return {k: v for k, v in out.items() if v}


# ------------------------------------------------------------------ 6. assemble, validate, compare, write
# ------------------------------------------------------------------ v1.15c spec-driven accessories
WALKWAY_RATIO = 510.55 / 9700.28   


def spec_accessories(D, order, sections, rfis):
    """Roof accessories the Div 07 specs require but the roof plan does not draw (Company prices them from the spec, e.g.
      hatch       'ROOF HATCHES' in a Div 07 'Section Includes' / product heading      -> 1 (medium, field-verify)
      ladder_post 'Ladder-Assist / Ladder-Up / safety post' in Div 07                    -> 1 per hatch (medium)
      pipe        'VTR' / 'VENT THRU ROOF' tags on an MEP sheet titled ROOF PLAN       -> count (medium)
                  priced as an ALLOWANCE (RFI: layout not drawn)
    Only fills a field the drawings left empty; every value cites the spec / sheet text it came from."""
    def val(sec, f):
        v = sec.get(f)
        return v.get("value") if isinstance(v, dict) else None
    if not sections:
        return
    low = [s for s in sections if val(s, "plan_sf") and not str(val(s, "system_key") or val(s, "system") or "")
           .upper().startswith(("SSMR", "SHINGLE", "TILE"))]
    tgt = max(low or sections, key=lambda s: val(s, "plan_sf") or 0)
    def first(rx, cls):
        for rec in [p for p in order if p["cls"] == cls]:
            for bb, t in blocks(D, rec):
                m = re.search(rx, t, re.I)
                if m:
                    return rec, bb, re.sub(r"\s+", " ", t[max(0, m.start() - 20):m.end() + 30]).strip()[:80]
        return None
    if not any(val(s, "hatch") for s in sections):
        h = first(r"\b(?:\d\.\d+\s+)?ROOF[- ]HATCH(?:ES)?\b", "spec_div07")
        if h:
            tgt["hatch"] = V(1, "ea", "spec", [D.src(*h)], "roof hatch required by Div 07 spec, not drawn on the roof "
                             "plan - 1 assumed, FIELD-VERIFY", conf="medium")
            rfis.append(f"Roof hatch: spec {h[0]['sheet']} requires roof hatches; none drawn - priced 1 (confirm count/size)")
    if any(val(s, "hatch") for s in sections) and not any(val(s, "ladder_post") for s in sections):
        lp = first(r"ladder[- ]?(?:assist|up|safety)[- ]?post|safety post", "spec_div07")
        if lp:
            n = sum(val(s, "hatch") or 0 for s in sections)
            tgt["ladder_post"] = V(n, "ea", "spec", [D.src(*lp)], "ladder post required by Div 07 spec - one per roof "
                                   "hatch, FIELD-VERIFY", conf="medium")
    if not any(val(s, "pipe") for s in sections):
        srcs = []
        for rec in [p for p in order if p["cls"] == "mep"]:
            B = blocks(D, rec)
            if not any("ROOF PLAN" in t.upper() for _, t in B):
                continue
            for bb, t in B:
                for m in re.finditer(r"\bVTR\b|VENT TH(?:RU|ROUGH) ROOF", t, re.I):
                    srcs.append(D.src(rec, bb, m.group(0)))
        if srcs:
            tgt["pipe"] = V(len(srcs), "ea", "count", srcs, "vent-through-roof tags on the MEP roof plan - pipe "
                            "flashings, FIELD-VERIFY", conf="medium")
    if low and not any(val(s, "walkway_sf") for s in sections):
        w = first(r"walkway pads?|walk(?:ing)? pads?|traffic pads?|walk ?treads?|roof walkways?", "spec_div07")
        if w:
            sf = round(sum(val(s, "plan_sf") for s in low) * WALKWAY_RATIO)
            tgt["walkway_sf"] = V(sf, "sf", "allowance", [D.src(*w)], f"ALLOWANCE: walk pads named in the spec, layout "
                                  f"not drawn - {WALKWAY_RATIO:.1%} of membrane roof SF (the calibration job ratio)",
                                  conf="medium")
            rfis.append(f"Walk pads: spec names them, layout not drawn - priced as an allowance of {sf:,} SF (confirm layout)")


def coverage_check(D, sections, rfis, min_sf=20.0):
    """v2.0 (Company demo 2026-12-15: the low roof was priced from a plumbing table and never outlined, and a 512 SF
    canopy strip was in no roof at all - every QA loop passed because each one only re-checked the takeoff against
    itself). Independent check against the DRAWING: every shaded / filled region the roof plan draws inside the roof
    footprint must sit inside some measured roof outline, and every outline's area is re-measured by pixel count.
      uncovered fill > max(50 SF, 0.5% of the roof area) -> FAIL (a roof or part of one is missing from the bid)
      pixel area vs priced area off by > 1.5%            -> FAIL (the area math is wrong)
      a roof priced from a schedule / table while the same plan has measured outlines -> FAIL (not drawn = not checked)"""
    by_page, res = {}, {"status": "PASS", "pages": [], "uncovered": [], "raster": [], "not_outlined": [], "seams": []}
    for sec in sections:
        o = (sec.get("plan_sf") or {}).get("outline")
        if o:
            by_page.setdefault((o["file"], o["page"]), []).append((sec, o))
    if not by_page:
        res["status"] = "N/A"   # scanned / tag-only plans: nothing vector to check against
        return res
    for sec in sections:
        v = sec.get("plan_sf") or {}
        if v.get("value") and not v.get("outline"):
            res["not_outlined"].append({"section": sec["name"], "basis": v.get("basis"),
                                        "source": (v.get("sources") or [{}])[0].get("evidence", "")})
    for (fname, pgno), lst in by_page.items():
        rec = next(r for r in D.pages if Path(r["file"]).name == fname and r["page"] == pgno)
        polys = [GM.unary_union([GM.Polygon(r) for r in o["rings"]]) for _, o in lst]
        roofs = GM.unary_union(polys)
        tot_sf = sum(sec["plan_sf"]["value"] for sec, _ in lst)
        k = math.sqrt(max(sum(sec["plan_sf"]["value"] for sec, _ in lst), 1) / max(sum(p.area for p in polys), 1e-9))
        x0, y0, x1, y1 = roofs.bounds; m = 0.03 * max(x1 - x0, y1 - y0)
        box = GM.Polygon([(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m), (x0 - m, y1 + m)])
        fills = []
        for d in AM._drawings(D.pg(rec)):
            f = d.get("fill")
            if not f or min(f) > 0.97:          # no fill / white fill
                continue
            try:
                g = GM.shape_geom(d)
            except Exception:
                continue
            if g.is_empty or g.area * k * k < min_sf or not box.contains(g.representative_point()):
                continue
            fills.append((d["seqno"], g))
        un = GM.unary_union([g for _, g in fills]).difference(roofs.buffer(3.0)) if fills else GM.Polygon()
        pieces = [p for p in getattr(un, "geoms", [un]) if not p.is_empty and p.area * k * k >= min_sf]
        for p in pieces:
            ids = [str(sid) for sid, g in fills if g.intersection(p).area > 0.5 * p.area or p.intersection(g).area > 1]
            res["uncovered"].append({"page": f"{rec['sheet']} p.{pgno}", "sf": round(p.area * k * k, 1),
                                     "bbox": rnd(p.bounds), "shapes": ids[:6]})
        unc = sum(x["sf"] for x in res["uncovered"])
        res["pages"].append({"sheet": rec["sheet"], "roofs": len(lst), "roof_sf": tot_sf, "fills_checked": len(fills),
                             "uncovered_sf": round(unc, 1)})
        for sec, o in lst:
            pv, rv = sec["plan_sf"]["value"], o.get("raster_sf") or 0
            d_ = (rv - pv) / pv * 100 if pv else 0
            G = GM.unary_union([GM.Polygon(r) for r in o["rings"]])
            tol = max(1.5, (G.length * k * 0.5 / 8.0) / pv * 100 if pv else 0)   # 1.5% or half a pixel along the outline
            res["raster"].append({"section": sec["name"], "priced_sf": pv, "pixel_sf": rv, "diff_pct": round(d_, 2),
                                  "tol_pct": round(tol, 2), "ok": abs(d_) <= tol})
        if unc > max(50.0, 0.005 * tot_sf):
            res["status"] = "FAIL"
            rfis.append(f"UNASSIGNED ROOF AREA on {rec['sheet']}: {unc:,.0f} SF of shaded roof is inside no priced roof "
                        f"(shapes {', '.join(x for u in res['uncovered'] for x in u['shapes'])}) - add it to a roof in the map")
        # v2.1 seam-hatch check (2nd pass after the demo: 2.0 outlines of the stacks and canopies stopped at the wall
        # line while the standing seams run on to the roof edge - 755 SF of metal unpriced and every gate passed).
        # The seam hatch is read on its own (geom.seam_extents) and must lie inside priced roofs.
        try:
            fams = GM.seam_extents(AM._drawings(D.pg(rec)), k, box)
        except Exception:
            fams = []
        for f in fams:
            G = f["geom"]
            out_ = G.difference(roofs.buffer(3.0))
            ps = [p for p in getattr(out_, "geoms", [out_]) if not p.is_empty and p.area * k * k >= min_sf]
            o_sf = round(sum(p.area for p in ps) * k * k, 1)
            inside = sorted(((round(G.intersection(P).area * k * k), sec["name"]) for (sec, _), P in zip(lst, polys)
                             if G.intersection(P).area * k * k >= min_sf), reverse=True)
            row_ = {"sheet": rec["sheet"], "seam_sf": round(G.area * k * k, 1), "seams": f["lines"],
                    "spacing_in": f["spacing_in"], "outside_sf": o_sf, "roofs": [n for _, n in inside],
                    "bbox": rnd(G.bounds), "ok": o_sf <= max(50.0, 0.005 * G.area * k * k)}
            res.setdefault("seams", []).append(row_)
            if not row_["ok"]:
                res["status"] = "FAIL"
                rfis.append(f"SEAMED METAL OUTSIDE THE PRICED ROOFS on {rec['sheet']}: the standing-seam hatch "
                            f"({f['lines']} seams at {f['spacing_in']:g} in) runs {o_sf:,.0f} SF past the roof outlines "
                            f"({', '.join(n for _, n in inside[:2]) or 'no roof'}) - extend the outline to the seam ends "
                            "(overhang strips are roof)")
        # v2.5 two-method area check: method A = the measured outline (priced); method B = the part of that outline the
        # sheet itself shades or hatches (non-white fills + standing-seam hatch extents, read without the map). Shading
        # OUTSIDE every outline is the 'uncovered' check above, so the two together check both directions.
        # More than 1% apart -> an internal RFI row (field-verify); no shading at all -> N/A (nothing to compare).
        shade = GM.unary_union([g for _, g in fills] + [f["geom"] for f in fams]) if (fills or fams) else None
        for (sec, _), P in zip(lst, polys):
            pv = sec["plan_sf"]["value"]
            b_sf = round(shade.intersection(P).area * k * k, 1) if shade is not None else 0.0
            row2 = {"section": sec["name"], "sheet": rec["sheet"], "outline_sf": pv, "shaded_sf": b_sf}
            if not pv or b_sf < 0.25 * pv:
                row2.update(status="N/A", note="roof is not shaded/hatched on the plan - outline is the only measure")
            else:
                d2 = (b_sf - pv) / pv * 100
                row2.update(diff_pct=round(d2, 2), status="OK" if abs(d2) <= 1.0 else "RFI")
                if row2["status"] == "RFI":
                    row2["rfi"] = (f"{sec['name']}: {pv - b_sf:,.0f} SF of the measured {pv:,.0f} SF outline is not shaded / "
                                   f"hatched on {rec['sheet']} ({d2:+.1f}%; e.g. a strip under an overhang) - field-verify the roof limits")
            res.setdefault("two_method", []).append(row2)
    if any(not r["ok"] for r in res["raster"]):
        res["status"] = "FAIL"
    if res["not_outlined"]:
        res["status"] = "FAIL"
        for x in res["not_outlined"]:
            rfis.append(f"{x['section']}: area taken from {x['basis']} ({x['source'][:60]}) but not outlined on the roof "
                        "plan - outline it in the map (region of shaded fills) so it is measured and shown on the bid")
    return res


def perimeter_allowance(sections, rfis):
    """v1.15c: a low-slope roof with internal drains whose outline could not be measured (no edge / coping / gutter /
      perimeter P = 6 x sqrt(area / 2)  (2:1 rectangle - a conservative, stated assumption)
      coping_lf = P, wall_flash_lf = P (base flashing at every parapet), blocking_lf = 2 x P (two nailers under coping)
    Sources = the area source of that section (the number the allowance is computed from)."""
    def val(sec, f):
        v = sec.get(f)
        return v.get("value") if isinstance(v, dict) else None
    for sec in sections:
        sf, sys_ = val(sec, "plan_sf"), str(val(sec, "system_key") or val(sec, "system") or "").upper()
        if not sf or sys_.startswith(("SSMR", "SHINGLE", "TILE")) or not (val(sec, "drain") or 0):
            continue
        if any(val(sec, f) for f in ("edge_lf", "coping_lf", "gutter_lf", "wall_flash_lf")):
            continue
        P = round(6 * math.sqrt(sf / 2), 1)
        src = list(sec["plan_sf"].get("sources", []))[:1]
        note = (f"ALLOWANCE: outline not measurable on the plan; internally drained roof = parapets assumed; "
                f"perimeter 6 x sqrt({sf:,.0f}/2) = {P:,.0f} LF")
        sec["coping_lf"] = V(P, "lf", "allowance", src, note, conf="medium")
        sec["wall_flash_lf"] = V(P, "lf", "allowance", src, note, conf="medium")
        sec["blocking_lf"] = V(round(2 * P, 1), "lf", "allowance", src, note + "; blocking = 2 nailers x perimeter",
                               conf="medium")
        rfis.append(f"{sec['name']}: perimeter not measurable on the plan - coping, base flashing and blocking priced as "
                    f"an ALLOWANCE on ~{P:,.0f} LF of parapet (confirm parapet lengths, heights and blocking)")


CORNERS_PER_LF = 1 / 40.0   # STARTER JUDGMENT: 1 corner per 40 LF of coping - replace with the company's own job ratio
ENDS_PER_LF = 1 / 25.0      # STARTER JUDGMENT: 1 cap end per 25 LF of coping


def coping_accessories(sections, rfis):
    """Coping corners and cap ends are priced per EA by the company but are never drawn as counts. When a roof has
    the starter ratio, rounded UP) and raise an RFI. Counted values (map / Edge) always win."""
    def val(sec, f):
        v = sec.get(f)
        return v.get("value") if isinstance(v, dict) else None
    for sec in sections:
        lf = val(sec, "coping_lf")
        if not lf or val(sec, "coping_corner") is not None or val(sec, "coping_end") is not None:
            continue
        src = list((sec.get("coping_lf") or {}).get("sources", []))[:1]
        c, e = math.ceil(round(lf * CORNERS_PER_LF, 6)), math.ceil(round(lf * ENDS_PER_LF, 6))
        note = (f"ALLOWANCE: corners / ends not drawn - the starter ratio (1 corner per 40 LF + 1 end per 25 LF) "
                f"on {lf:,.1f} LF coping")
        sec["coping_corner"] = V(c, "ea", "allowance", src, note, conf="medium")
        sec["coping_end"] = V(e, "ea", "allowance", src, note, conf="medium")
        rfis.append(f"{sec['name']}: coping corners / ends not drawn - priced as an ALLOWANCE of {c} corners + {e} ends "
                    f"on {lf:,.0f} LF (confirm parapet layout)")


BID_FACT_KEYS = ("client_name", "client_addr", "site_address", "payment_terms", "warranty_years", "bid_date",
                 "estimator", "gc_contact")


def load_bid_facts(map_path):
    """v1.24: {key: {"value", "source"}} from bid_facts.json next to takeoff_map.json. A fact without a source is refused."""
    if not map_path:
        return {}
    f = Path(map_path).parent / "bid_facts.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text())
    out = {}
    for k, v in raw.items():
        if k.startswith("_"):
            continue
        if k not in BID_FACT_KEYS:
            raise TakeoffError(f"bid_facts.json: unknown key '{k}' (allowed: {', '.join(BID_FACT_KEYS)})")
        if not isinstance(v, dict) or v.get("value") in (None, "") or not str(v.get("source") or "").strip():
            raise TakeoffError(f"bid_facts.json: '{k}' needs a value and a source document")
        out[k] = {"value": v["value"], "source": str(v["source"]).strip()}
    return out


def run(paths, name, slug=None, map_path=None, base=None, hold=None, compare_path=None, out_dir=None, auto=False,
        practice=False):
    pages, order = index(paths)
    D = Doc(pages)
    base_ns = runpy.run_path(str(base)) if base else {}
    base_job = base_ns.get("JOB") or {}
    rfis = []
    if map_path:
        M = json.loads(Path(map_path).read_text())
        sections = []
        for sm in M["sections"]:
            sec = {"name": sm["name"]}
            for fld, loc in sm["fields"].items():
                try:
                    sec[fld] = resolve(D, loc)
                except TakeoffError as e:
                    sec[fld] = V(None, None, "rfi", [], f"locator failed: {e}")
            sections.append(sec)
        rfis += M.get("rfis", [])
        section_pitch_check(D, pages, sections, rfis)   # v1.17 (all current sheets: sections are not in the read order): before lengths (rakes / breaks need the pitch)
        assume_missing_pitch(sections, rfis)   # v1.17b: sloped roof with no pitch at all -> lowest same-system pitch (assumed)
        if M.get("lengths"):
            lengths_block(D, M["lengths"], sections, rfis)
        job_vals = {k: resolve(D, loc) for k, loc in M.get("job", {}).items()}
    else:
        sections, r2 = auto_sections(D, order, base_job)
        rfis += r2
        job_vals = {}
    if not sections:   # v1.16: say what to do instead of failing later in the estimator
        raise TakeoffError("no roof sections found: the roof plan prints no 'ROOF AREA X - n SF' tags and no "
                           "takeoff map was given - run map_assist.py / new_job.py and write takeoff_map.json")
    for sec in sections:
        sec.pop("_rec", None); sec.pop("_shape", None)
        for f, v in sec.items():
            if isinstance(v, dict) and "value" in v:
                fill_conf(v)
    for v in job_vals.values():
        fill_conf(v)
    # estimator inputs (not drawing quantities) from the base project, labelled as such
    est_inputs = {}
    bsec = {s.get("name"): s for s in base_job.get("sections", [])}
    for sec in sections:
        b = bsec.get(sec["name"], {})
        if "insul_avg_in" not in sec and b.get("insul_avg_in") and "insulation" in sec:
            sec["insul_avg_in"] = V(b["insul_avg_in"], "in", "estimator_input",
                                    [{"file": Path(base).name, "sheet": "ESTIMATOR INPUT", "page": None, "bbox": None,
                                      "evidence": "insul_avg_in in base project.py (thickness not dimensioned on drawings)"}])
    for k in ("crews", "crane_days", "hvhz", "bond", "county", "tax_exempt", "warranty_years"):
        if k in base_job:
            est_inputs[k] = V(base_job[k], None, "estimator_input",
                              [{"file": Path(base).name, "sheet": "ESTIMATOR INPUT", "page": None, "bbox": None,
                                "evidence": f"{k} in base project.py"}])
    if not (job_vals.get("county") or {}).get("value") and not (job_vals.get("tax_exempt") or {}).get("value") \
            and "county" not in est_inputs and "tax_exempt" not in est_inputs:   # v1.17c
        rfis.append("Project county not found on the documents - sales tax priced at the Orange County default "
                    "(6.5%); confirm the county (tax rate) and whether the owner buys materials tax-exempt")
    SCHED = spec_pick(D, order, pages, sections, rfis)   # 2.5: specs pick the system when the drawings name none
    assemblies(sections, job_vals, rfis)   # v1.10 (after estimator inputs, so a base thickness counts)
    spec_accessories(D, order, sections, rfis)   # v1.15c: accessories the specs require but the plan does not draw
    perimeter_allowance(sections, rfis)            # v1.15c: open outline on an internally drained roof -> parapet allowance
    coping_accessories(sections, rfis)             
    # v1.13 (MP7): crickets required by the roof plan notes are never drawn to size -> RFI, NOT priced (the bid says so)
    if not any("cricket" in sec for sec in sections):
        for rec in [p for p in order if p["cls"] == "roof_plan"]:
            if any(re.search(r"\bCRICKETS?\b", t.upper()) for _, t in blocks(D, rec)):
                rfis.append(f"Crickets required by the roof plan notes ({rec['sheet']}) - sizes and locations not drawn; "
                            "crickets NOT priced (RFI)")
                break
    # missing required items -> RFIs (one line per section)
    for sec in sections:
        miss = [f for f in REQUIRED if f not in sec or sec[f]["value"] is None]
        miss += [f for f, v in sec.items() if isinstance(v, dict) and v.get("value") is None and f not in miss]
        if miss:
            parts = [f + (f" ({sec[f]['note']})" if f in sec and sec[f].get("note") else " (not shown)") for f in miss]
            rfis.append(f"{sec['name']} - confirm quantity or 'none': " + "; ".join(parts))
    found = {p["cls"] for p in order}
    for c in ORDER:
        if c not in found:
            rfis.append(f"No {ORDER_LABEL[c][2:].lower()} sheets found in the set - provide or confirm not applicable")
    T = {"version": VERSION, "name": name, "slug": slug or base_ns.get("SLUG") or name,
         "files": [Path(p).name for p in paths], "read_order": [
             {"seq": i + 1, "step": ORDER_LABEL[p["cls"]], "file": Path(p["file"]).name, "page": p["page"],
              "sheet": p["sheet"]} for i, p in enumerate(order)],
         "superseded": [{"file": Path(p["file"]).name, "page": p["page"], "sheet": p["sheet"], "by": p["superseded_by"]}
                        for p in pages if p["superseded_by"]],
         "sections": sections, "job": job_vals, "estimator_inputs": est_inputs, "facts": facts(D, order),
         "rfis": rfis, "hold": hold}
    # v1.24: bid_facts.json beside the takeoff map = client / site / terms facts from a named document (never the
    # drawings, never typed without a source). Each one fills its [TBD] on the bid; anything not given stays [TBD].
    T["bid_facts"] = load_bid_facts(map_path)
    if "warranty_years" in T["bid_facts"] and "warranty_years" not in est_inputs:   # priced term = the documented term
        bf = T["bid_facts"]["warranty_years"]
        est_inputs["warranty_years"] = V(int(bf["value"]), "yr", "estimator_input",
                                         [{"file": "bid_facts.json", "sheet": "BID FACT", "page": None, "bbox": None,
                                           "evidence": bf["source"]}])
    T["coverage"] = coverage_check(D, sections, rfis) if map_path else {"status": "N/A"}   # v2.0
    T["edge_outlines"] = dict(EDGE_OUTLINES) if map_path and M.get("lengths") else {}
    T["source_check"] = source_check(T, pages)
    T["comparison"] = compare(T, compare_path) if compare_path else None
    out = Path(out_dir or HERE / "projects" / name)
    out.mkdir(parents=True, exist_ok=True)
    try:   # 2.4: Div 07 spec schedule + spec-vs-drawing checks (internal; never changes a quantity or the price)
        import spec_reader as SR
        systems = {s_["name"]: str((s_.get("system_key") or s_.get("system") or {}).get("value") or "") for s_ in sections}
        T["spec_check"] = SR.run(D, order, systems, out, slug or name, sched=SCHED)
    except Exception as e:
        T["spec_check"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    try:   # 2.5: roof detail sheets (internal schedule + detail-vs-takeoff checks; never changes a quantity)
        import detail_reader as DR
        T["detail_check"] = DR.run(D, order, out, slug or name, T, SCHED)
    except Exception as e:
        T["detail_check"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    try:   # 2.5: ASCE 7 wind-zone geometry check + FL product approval check (internal; never priced)
        import wind_zones as WZ
        T["wind_check"] = WZ.run(sections, job_vals, SCHED, out, slug or name)
    except Exception as e:
        T["wind_check"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    try:   # 2.4: addenda / pre-bid responses / re-issued sheets (internal log; never changes the takeoff)
        import revisions as RV
        T["revisions"] = RV.run(pages, [str(p) for p in paths], out, slug or name)
    except Exception as e:
        T["revisions"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    (out / "takeoff.json").write_text(json.dumps(T, indent=1), encoding="utf-8")
    write_project(T, out, base, hold, paths, auto, practice)
    (out / "TAKEOFF-REPORT.md").write_text(report_md(T), encoding="utf-8")
    return T, out


def iter_values(T):
    for sec in T["sections"]:
        for f, v in sec.items():
            if isinstance(v, dict) and "value" in v:
                yield sec["name"], f, v
    for f, v in T.get("job", {}).items():
        yield "job", f, v


def source_check(T, pages):
    """Every non-None number must carry >=1 positioned source on a real page of the set."""
    dims = {(Path(p["file"]).name, p["page"]): (p["W"], p["H"]) for p in pages}
    bad, noconf, n = [], [], 0
    for sec, f, v in iter_values(T):
        if v["value"] is None or isinstance(v["value"], str) and v["basis"] != "text":
            continue
        n += 1
        ok = bool(v["sources"])
        for s in v["sources"]:
            if v["basis"] == "estimator_input":
                ok = ok and bool(s.get("file"))
                continue
            wh = dims.get((s["file"], s["page"]))
            b = s.get("bbox")
            ok = ok and bool(s.get("sheet")) and wh is not None and b is not None and \
                0 <= b[0] <= b[2] <= wh[0] + 1 and 0 <= b[1] <= b[3] <= wh[1] + 1
        if not ok:
            bad.append(f"{sec}.{f}")
        if (f in COUNT_FIELDS or f in LENGTH_FIELDS) and v.get("conf") not in ("high", "medium"):
            noconf.append(f"{sec}.{f}")   # v1.9: every count / length carries high or medium confidence (low = RFI)
    return {"values": n, "unsourced": bad, "no_confidence": noconf, "pass": not bad and not noconf and n > 0}


def load_existing(path):
    if str(path).endswith(".json"):   # v1.9: known values of a synthetic test sheet (make_test_sheets.py)
        K = json.loads(Path(path).read_text())
        names = set(K["plan_sf"]) | set(K.get("counts", {})) | set(K.get("lengths", {}))
        return [{"name": n, "plan_sf": K["plan_sf"].get(n), **K.get("counts", {}).get(n, {}),
                 **K.get("lengths", {}).get(n, {})} for n in sorted(names)]
    ns = runpy.run_path(str(path))
    if "JOB" in ns and ns["JOB"]:
        return ns["JOB"]["sections"]
    if "TAKEOFF" in ns:
        return ns["TAKEOFF"]["sections"]
    raise TakeoffError(f"no JOB or TAKEOFF in {path}")


def compare(T, path, tol=0.02):
    ex = {s["name"]: s for s in load_existing(path)}
    known = str(path).endswith(".json")   # known fixture values: counts must be equal, lengths within 1% / 1 LF
    rows, ok, ok_cl = [], True, True
    for sec in T["sections"]:
        e = ex.get(sec["name"])
        if not e:
            rows.append({"section": sec["name"], "field": "plan_sf", "new": sec["plan_sf"]["value"], "old": None,
                         "diff": None, "pass": False}); ok = False; continue
        for f in sorted(set(e) | set(sec)):
            nv = sec.get(f, {}).get("value") if isinstance(sec.get(f), dict) else None
            ov = e.get(f)
            if f == "name" or (nv is None and ov is None):
                continue
            if known and ov is None and isinstance(sec.get(f), dict) and sec[f].get("basis") == "allowance":
                continue   # v1.17b: an ALLOWANCE (e.g. coping corners / ends) is not a drawn quantity of the fixture
            if f == "plan_sf":
                d = (nv - ov) / ov if (nv is not None and ov) else None
                p = d is not None and abs(d) <= tol; ok = ok and p
                rows.append({"section": sec["name"], "field": f, "new": nv, "old": ov, "diff": d, "pass": p})
            elif isinstance(ov, (int, float)) and not isinstance(ov, bool) or isinstance(nv, (int, float)) and not isinstance(nv, bool):
                p = None
                if known and f in COUNT_FIELDS:
                    p = nv == ov
                elif known and f in LENGTH_FIELDS:
                    p = nv is not None and ov is not None and (abs(nv - ov) <= 1.0 or abs(nv - ov) / ov <= 0.01)
                if p is False:
                    ok_cl = False
                rows.append({"section": sec["name"], "field": f, "new": nv, "old": ov,
                             "diff": ((nv - ov) / ov if isinstance(nv, (int, float)) and isinstance(ov, (int, float)) and ov else None),
                             "pass": p})
    missing = [n for n in ex if n not in {s["name"] for s in T["sections"]}]
    if missing:
        ok = ok_cl = False
    return {"against": Path(path).name, "tolerance": tol, "rows": rows, "missing_sections": missing,
            "areas_pass": ok, "counts_lengths_pass": ok_cl if known else None}


# ------------------------------------------------------------------ v1.10 assemblies (Master Prompt 5)
def _ft(txt):
    """16' - 5" / 21' - 11 1/2" -> feet"""
    m = re.search(r"(\d+)'\s*-\s*(\d+)(?:\s+(\d+)/(\d+))?\s*\"", txt)
    if not m:
        return None
    return int(m.group(1)) + (int(m.group(2)) + (int(m.group(3)) / int(m.group(4)) if m.group(3) else 0)) / 12


def spec_pick(D, order, pages, sections, rfis):
    """2.5: read the Div 07 schedule once; a roof whose drawings name no system takes the one spec section that fits
    its slope class (spec_reader.pick_systems), cited to the section heading line (with its bbox on the spec page)."""
    try:
        import spec_reader as SR
        sched = SR.read(D, order)
    except Exception:
        return None
    def steep_of(sec):
        v = (sec.get("slope") or {}).get("value")
        return None if not isinstance(v, (int, float)) else v >= 3.0
    for sec, key, c, msg in SR.pick_systems(sched, sections, steep_of):
        rfis.append(msg)
        if not key:
            continue
        rec = next((p for p in pages if Path(p["file"]).name == c["file"] and p["page"] == c["page"]), None)
        if rec is None:
            continue
        pg = D.pg(rec)
        hit = pg.search_for(c["text"][:60]) or pg.search_for(c["value"][:40])
        bb = rnd(tuple(hit[0])) if hit else rnd((0, 0, pg.rect.width, pg.rect.height))
        sec["system"] = V(key, None, "text", [{"file": c["file"], "sheet": rec["sheet"], "page": c["page"], "bbox": bb,
                                               "evidence": c["text"][:120]}],
                          "drawings name no system - taken from the only matching Div 07 section; confirm", conf="medium")
    return sched


def assemblies(sections, job_vals, rfis):
    """Turn the sourced system / insulation text of each roof into the estimator's assembly keys, citing the same
    sources. Nothing is typed: a key is set only when the printed text says so; otherwise an RFI."""
    import roofing_estimator as E
    keys = sorted(E.SYSTEMS, key=len, reverse=True)
    for sec in sections:
        sv, iv = sec.get("system"), sec.get("insulation") or {}
        st, it = (sv or {}).get("value"), iv.get("value") or ""
        if not isinstance(st, str):
            continue
        base = next((k for k in keys if st.upper().startswith(k)), None)
        if not base:
            rfis.append(f"{sec['name']}: system '{st}' has no estimator assembly - add one or confirm the system")
            continue
        key, srcs, why = base, list(sv["sources"]), [f"system text '{st}'"]
        if base == "SSMR-24GA" and re.search(r"SA underlayment|self.adhered", it, re.I):
            key = "SSMR-24GA-SA"; srcs += iv["sources"]; why.append(f"insulation text '{it}'")
        if key != st:
            sec["system_key"] = V(key, None, "derived", srcs, "estimator assembly from " + " + ".join(why),
                                  conf="medium" if "confirm" in st.lower() else "high")
        if not it:
            continue
        m = re.match(r"(\d+(?:\.\d+)?)\s*in polyiso", it, re.I)
        if m and "insul_avg_in" not in sec and "tapered" not in it.lower():
            sec["insul_avg_in"] = V(float(m.group(1)), "in", "text", list(iv["sources"]), f"from '{it}'", conf="high")
        if re.search(r"\bLWIC\b|lightweight insulating", it, re.I) and "lwic" not in sec:
            sec["lwic"] = V(True, None, "text", list(iv["sources"]),
                            "LWIC + EPS base (spec 03 52 00); thickness/R per shop drawings - priced per SF as a subcontract",
                            conf="high")
        if "tapered" in it.lower():
            sec.setdefault("tapered", V(True, None, "text", list(iv["sources"]), f"from '{it}'", conf="high"))
            sec["_tapered_open"] = "insul_avg_in" not in sec   # 1.27: settled after the loop (assume_tapered_thickness)
        es = (sec.get("equip_supports") or {}).get("value")
        if es:
            rfis.append(f"{sec['name']}: {es} equipment supports counted - no support/pitch-pocket assembly in the "
                        "estimator yet, NOT priced (confirm support type)")
        if re.search(r"cover ?board", it, re.I):
            sec.setdefault("coverboard", V(True, None, "text", list(iv["sources"]), f"from '{it}'", conf="high"))
    assume_tapered_thickness(sections, rfis)   # 1.27
    # downspout length = count x highest printed eave T.O.S. (A302) when the plan does not tie downspouts to roofs
    ds = job_vals.get("downspouts")
    if ds and ds.get("value") and "downspout_lf" not in job_vals:
        eaves = [(_ft(x["evidence"]), x) for sec in sections   # v1.15: slope_tos = T.O.S. rise/run kept beside a printed pitch
                 for x in (sec.get("slope") or {}).get("sources", []) + (sec.get("slope_tos") or {}).get("sources", [])
                 if x.get("evidence", "").startswith("low:") and _ft(x["evidence"])]
        if eaves:
            h, src = max(eaves, key=lambda e: e[0])
            stock = E.RATES.get("downspout_stock_ft")   
            hh = math.ceil(h / stock - 1e-9) * stock if stock else h
            lf = round(ds["value"] * hh, 1)
            job_vals["downspout_lf"] = V(lf, "lf", "derived", list(ds["sources"]) + [src],
                                         f"{ds['value']} downspouts x highest eave T.O.S. {src['evidence'][5:]} "
                                         f"({h:.2f} ft" + (f", rounded up to {hh:g} ft = {stock:g} ft stock lengths, Company"
                                                          if stock else "") + ") - FIELD-VERIFY", conf="medium")
            rfis.append(f"Downspout length {lf:,.1f} LF = {ds['value']} downspouts x highest eave T.O.S. "
                        f"{src['evidence'][5:]} ({src['sheet']}); canopy downspouts are shorter - confirm heights, "
                        "boots and storm tie-ins")
        else:
            rfis.append("Downspout heights not found - downspouts counted but not priced (RFI)")


def job_from_takeoff(T, base_job=None):
    base_job = base_job or {}
    job = {k: v for k, v in base_job.items() if k != "sections"}
    job.setdefault("name", T.get("slug") or T.get("name"))   # v1.10: internal estimate title
    for k, v in T.get("estimator_inputs", {}).items():
        job[k] = v["value"]
    secs = []
    for sec in T["sections"]:
        s = {"name": sec["name"]}
        for k in JOB_KEYS:
            if k in sec and sec[k]["value"] is not None:
                s[k] = sec[k]["value"]
        od = sec.get("overflow_drain", {}).get("value")
        if od:   # estimator prices primary + overflow drains on one line (as TEST-SYNTH: 6 RD + 6 OD = 12)
            s["drain"] = s.get("drain", 0) + od
        hz = sec.get("hatch", {}).get("value")
        if hz:   # a roof hatch is flashed like a curb (as TEST-SYNTH: 2 RTU curbs + hatch = 3)
            s["curb"] = s.get("curb", 0) + hz
            s["hatch"] = hz   
        sk = sec.get("system_key", {}).get("value")
        if sk:   # v1.10: estimator assembly derived from the printed system / insulation text
            s["system"] = sk
        secs.append(s)
    job["sections"] = secs
    for k in JOB_LEVEL_KEYS:   # v1.10
        v = T.get("job", {}).get(k)
        if v and v.get("value") is not None and k not in job:
            job[k] = v["value"]
    return job


def validate_job(job):
    """Structural check build_project runs before pricing (and under HOLD)."""
    errs = []
    if not job.get("sections"):
        errs.append("JOB has no sections")
    nm = [s.get("name") for s in job.get("sections", [])]
    dup = sorted({n for n in nm if nm.count(n) > 1})
    if dup:   # 1.29: lines are matched to roofs by name - two roofs with one name would be priced / listed twice
        errs.append(f"two roofs share a name ({', '.join(map(str, dup))}) - give each roof its own name in takeoff_map.json")
    for s in job.get("sections", []):
        if not isinstance(s.get("plan_sf"), (int, float)) or s["plan_sf"] <= 0:
            errs.append(f"{s.get('name')}: plan_sf missing")
        for k in ("drain", "curb", "pipe", "scupper", "coping_lf", "wall_flash_lf", "edge_lf"):
            if k in s and (not isinstance(s[k], (int, float)) or s[k] < 0):
                errs.append(f"{s.get('name')}: {k} not a quantity")
    return errs


PROJECT_TMPL = '''"""{name} - GENERATED by takeoff_run.py ({ver}). Do not hand-edit quantities: re-run takeoff_run.py.
Every section number is in takeoff.json with its source (file, sheet, page, bbox). Report: TAKEOFF-REPORT.md
"""
import json, runpy, sys
from pathlib import Path
_HERE = Path(__file__).resolve().parent
_ENGINE = {engine}
sys.path.insert(0, str(_ENGINE))
from takeoff_run import job_from_takeoff, pm_takeoff_rows  # noqa: E402
TAKEOFF = json.loads((_HERE / "takeoff.json").read_text())
{body}'''


def write_project(T, out, base, hold, paths=(), auto=False, practice=False):
    rel = None
    if base:
        try:
            rel = Path(base).resolve().relative_to(HERE / "projects")
        except ValueError:
            rel = None
    if hold:
        body = (f'SLUG = TAKEOFF["slug"]\nHOLD = {hold!r}\nJOB = job_from_takeoff(TAKEOFF)\n'
                'BID, PM = {}, {}   # nothing is priced or built while HOLD is set\n')
    elif auto and not rel:   # v1.13 (MP7): blueprints only - bid + PM wording generated from the takeoff (autobid)
        body = ('from autobid import auto_bid_pm, make_payments_fn  # noqa: E402\n'
                'SLUG = TAKEOFF["slug"]\nJOB = job_from_takeoff(TAKEOFF)\npayments_fn = make_payments_fn(TAKEOFF)\n'
                f'PRACTICE = {bool(practice)}\n'
                'BID, PM = auto_bid_pm(TAKEOFF, JOB, SLUG, practice=PRACTICE)\nSEND_READY = False   # TEMPLATE until Company fills every [TBD]\n'
                'TEMPLATE = True     # SEED-priced end-to-end run: never sendable (content QA)\n')
    else:
        if not rel:
            raise TakeoffError("--base project.py (inside engine/projects) is required unless --hold or --auto is given")
        body = (f'_B = runpy.run_path(str(_ENGINE / "projects" / {str(rel)!r}))\n'
                'SLUG = TAKEOFF["slug"]\nJOB = job_from_takeoff(TAKEOFF, _B.get("JOB"))\n'
                'payments_fn = _B["payments_fn"]\nBID = dict(_B["BID"])\nPM = dict(_B["PM"])\n'
                'PM["takeoff"] = pm_takeoff_rows(TAKEOFF)\n'
                'PM["facts"] = list(PM.get("facts", [])) + [("Takeoff run", f"takeoff_run.py &bull; '
                '{TAKEOFF[\'source_check\'][\'values\']} values, every one sourced to sheet/page/position")]\n'
                'for _k in ("RFQ", "CHOSEN_QUOTE", "SEND_READY", "VENDOR_QUOTES", "RATES_OVERRIDE"):\n'
                '    if _k in _B:\n        globals()[_k] = _B[_k]\n')
    try:
        Path(out).resolve().relative_to(HERE / "projects")
        engine = "_HERE.parents[1]"            # portable inside the engine folder
    except ValueError:
        # v1.17c portable: $EST_ENGINE, then the engine that wrote this file, then the shared project engine
        engine = ("next((p for p in (Path(__import__('os').environ.get('EST_ENGINE', '/nonexistent')), "
                  f"Path({str(HERE)!r}), Path('/mnt/project-files/est-engine/engine')) "
                  f"if (p / 'takeoff_run.py').exists()), Path({str(HERE)!r}))")
    if paths:   # v1.11: the drawings this job was read from - verify_bid re-reads them blind (never takeoff.json)
        def _rp(p):   # v1.13: relative to project.py when the drawing is inside the engine or the project folder
            import os
            P_ = Path(p).resolve()
            O_ = Path(out).resolve()
            within = lambda a, r: str(a).startswith(str(r) + os.sep)
            inside = within(P_, O_) or (within(P_, HERE.resolve()) and within(O_, HERE.resolve()))
            # v1.17c: drawings and project in the same job folder (new_job: <job>/source + <job>/BID-date/project)
            inside = inside or len(Path(os.path.commonpath([str(P_), str(O_)])).parts) >= 5
            return os.path.relpath(P_, Path(out).resolve()) if inside else str(P_)
        body += f"PLANS = {[_rp(p) for p in paths if not re.search(r'SPEC', Path(p).name, re.I)]!r}\n"
        body += f"SPECS = {[_rp(p) for p in paths if re.search(r'SPEC', Path(p).name, re.I)]!r}\n"
    (out / "project.py").write_text(PROJECT_TMPL.format(name=T["name"], ver=VERSION, body=body, engine=engine),
                                    encoding="utf-8")


def pm_takeoff_rows(T):
    from roofing_estimator import pitch_factor
    rows = []
    for sec in T["sections"]:
        g = lambda k: sec.get(k, {}).get("value") if isinstance(sec.get(k), dict) else None
        sf = g("plan_sf"); sq = sf * pitch_factor(g("slope") or 0.25) / 100 if sf else 0
        bits = []
        if g("drain"): bits.append(f"{g('drain')} drains")
        if g("curb"): bits.append(f"{g('curb')} curbs")
        if g("pipe"): bits.append(f"{g('pipe')} pipes")
        if g("coping_lf"): bits.append(f"{g('coping_lf'):,} LF coping")
        if g("wall_flash_lf"): bits.append(f"{g('wall_flash_lf'):,} LF wall flashing")
        rows.append((sec["name"], g("system") or "[SYSTEM TBD]", f"{sf:,.0f}" if sf else "RFI", f"{sq:.1f}",
                     " &bull; ".join(bits) or "items per RFI"))
    return rows


def _src_txt(v):
    s = [x for x in v["sources"] if x.get("bbox")]
    if not s:
        return v["sources"][0]["evidence"] if v["sources"] else "-"
    x = s[0]
    more = f" (+{len(v['sources']) - 1})" if len(v["sources"]) > 1 else ""
    return f"{x['sheet']} p.{x['page']} @{[round(c) for c in x['bbox']]} - {x['evidence'][:48]}{more}"


def report_md(T):
    L = [f"# Takeoff run - {T['name']}", "", f"`{T['version']}` - every number below is read or measured from the PDFs; "
         "the full source list (file, sheet, page, bbox, evidence) is in `takeoff.json`. All quantities estimated - field-verify.", ""]
    if T.get("hold"):
        L += [f"> **HOLD - not priced:** {T['hold']}", ""]
    sc = T["source_check"]
    L += ["**Confidence:** high = drawn symbol / legend tag / measured line; medium = printed count, general note or "
          "adjacency - counted, FIELD-VERIFY; low = not counted, listed as an RFI.", ""]
    L += [f"**Source check:** {sc['values']} values, {len(sc['unsourced'])} unsourced, "
          f"{len(sc.get('no_confidence', []))} counts/lengths without confidence -> "
          f"**{'PASS' if sc['pass'] else 'FAIL'}**", ""]
    if T.get("comparison"):
        c = T["comparison"]
        L += [f"**Area match vs `{c['against']}` (+/-{c['tolerance']:.0%}):** **{'PASS' if c['areas_pass'] else 'FAIL'}**", ""]
    L += ["## 1 - Fixed read order (page-by-page list in takeoff.json)", "", "| Step | Pages | Sheets read, in order |",
          "|---|---:|---|"]
    for st in ORDER_LABEL.values():
        rs = [r for r in T["read_order"] if r["step"] == st]
        if st[2:].startswith("Div"):
            shs = list(dict.fromkeys(r["sheet"].split("-")[0] for r in rs))
        else:
            shs = [r["sheet"] for r in rs]
        L.append(f"| {st} | {len(rs)} | {', '.join(shs) if shs else '**none found - RFI**'} |")
    if T["superseded"]:
        L += ["", f"Superseded (older revision, not read): " + ", ".join(f"{s['sheet']} ({s['file']} p.{s['page']})"
                                                                     for s in T["superseded"][:20])]
    L += ["", "## 2 - Sections", ""]
    for sec in T["sections"]:
        L += [f"### {sec['name']}", "", "| Item | Value | Basis | Confidence | Source |", "|---|---|---|---|---|"]
        for f, v in sec.items():
            if not isinstance(v, dict):
                continue
            val = "**RFI**" if v["value"] is None else (f"{v['value']:,}" if isinstance(v["value"], (int, float))
                                                       and not isinstance(v["value"], bool) else str(v["value"]))
            L.append(f"| {f} | {val} {v.get('unit') or ''} | {v['basis']} | {v.get('conf') or '-'} | "
                     f"{_src_txt(v) if v['sources'] else v.get('note', '')} |")
        L.append("")
    if T.get("job"):
        L += ["### Job level", "", "| Item | Value | Basis | Source |", "|---|---|---|---|"]
        for f, v in T["job"].items():
            L.append(f"| {f} | {v['value']} {v.get('unit') or ''} | {v['basis']} | {_src_txt(v) if v['sources'] else v.get('note', '')} |")
        L.append("")
    if T.get("estimator_inputs"):
        L += ["## 3 - Estimator inputs (not drawing quantities)", ""] + \
             [f"- {k}: {v['value']} - {v['sources'][0]['evidence']}" for k, v in T["estimator_inputs"].items()] + [""]
    L += ["## 4 - RFIs (anything not found)", ""] + [f"{i + 1}. {r}" for i, r in enumerate(T["rfis"])] + [""]
    if T.get("comparison"):
        c = T["comparison"]
        L += [f"## 5 - Comparison with the existing takeoff ({c['against']})", "",
              "| Section | Item | takeoff_run | Existing | Diff | Check |", "|---|---|---:|---:|---:|---|"]
        for r in c["rows"]:
            d = "-" if r["diff"] is None else f"{r['diff']:+.1%}"
            ck = {True: "PASS", False: "FAIL", None: "info"}[r["pass"]]
            if r["new"] is None and r["old"] is not None and r["pass"] is None:
                ck = "RFI (not sourced on sheets)"
            fm = lambda x: "-" if x is None else (f"{x:,}" if isinstance(x, (int, float)) else str(x))
            L.append(f"| {r['section']} | {r['field']} | {fm(r['new'])} | {fm(r['old'])} | {d} | {ck} |")
        if c["missing_sections"]:
            L.append(f"\nMissing sections: {', '.join(c['missing_sections'])}")
    L += ["", "## 6 - Facts found (job level, first hits, positioned)", ""]
    for k, vs in T["facts"].items():
        L.append(f"- **{k}**: " + "; ".join(f"{x['value']} ({x['sheet']} p.{x['page']})" for x in vs[:4]))
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pdfs", nargs="+")
    ap.add_argument("--name", required=True, help="engine/projects/<name>/ is written")
    ap.add_argument("--slug"); ap.add_argument("--map"); ap.add_argument("--base"); ap.add_argument("--hold")
    ap.add_argument("--compare"); ap.add_argument("--out")
    ap.add_argument("--auto", action="store_true", help="no base project: bid/PM wording generated by autobid (TEMPLATE)")
    ap.add_argument("--practice", action="store_true", help="mark every document PRACTICE (with --auto)")
    a = ap.parse_args(argv)
    T, out = run(a.pdfs, a.name, a.slug, a.map, a.base, a.hold, a.compare, a.out, a.auto, a.practice)
    sc = T["source_check"]
    print(f"read order: {len(T['read_order'])} pages · superseded: {len(T['superseded'])} · sections: {len(T['sections'])}")
    for sec in T["sections"]:
        print(f"  {sec['name']}: {sec['plan_sf']['value']} SF")
    print(f"RFIs: {len(T['rfis'])} · source check: {sc['values']} values, unsourced {sc['unsourced']} -> "
          f"{'PASS' if sc['pass'] else 'FAIL'}")
    if T["comparison"]:
        print(f"area match vs {T['comparison']['against']}: {'PASS' if T['comparison']['areas_pass'] else 'FAIL'}")
    print(f"written: {out}/takeoff.json, project.py, TAKEOFF-REPORT.md")
    ok = sc["pass"] and (T["comparison"] is None or (T["comparison"]["areas_pass"] and
                                                     T["comparison"].get("counts_lengths_pass") is not False))
    if T["comparison"] and T["comparison"].get("counts_lengths_pass") is not None:
        print(f"counts + lengths vs known values: {'PASS' if T['comparison']['counts_lengths_pass'] else 'FAIL'}")
    print("TAKEOFF: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
