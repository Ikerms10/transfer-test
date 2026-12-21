#!/usr/bin/env python3
"""edge_report.py - v1.17 (Gaizka): reader for the company's Edge "Drawing Report" (the estimator's own takeoff).


What it does
  1. read(pdf): finds every "Drawing Report" page that carries the quantity table (Legend | Pitch | Description | SF |
     LF | EA), reads it from the PDF text layer or, on a scan, with Tesseract (300 dpi; the pitch cell is re-read on a
     400 dpi crop with a digits-and-slash whitelist). Every row keeps page, bbox (PDF points) and the OCR confidence.
  2. confirm(rows): every number is looked up again in the OTHER pages of the same Edge PDF (Consolidated / Recap /
     Material reports): an LF or EA value printed there again, or the area rows of a scope summing to the "Total SQ"
     / "Loose Lay ... SQ" figure, marks the row CONFIRMED. Unconfirmed rows stay usable but are flagged.
     largest section of their scope, assemblies copied from our takeoff's matching section) - priced by the same
     estimator so Company sees "priced on your Edge takeoff" next to "priced on our drawing takeoff".
  4. compare(...): our takeoff vs Edge, item by item (engine keys), with the difference -> INTERNAL
     "Edge vs Drawing Takeoff" PDF (house design) + edge_report.json.

  Standing Seam Area [- n/12] -> metal area (SF is the SLOPED area: plan = SF / pitch factor)
  Siplast / SBS / Mod. Bit. / TPO ... area rows -> membrane area (low slope)
  Gable/Rake, High Eave -> edge_lf  |  Head Wall Flashing -> head_wall_lf  |  Side Wall Flashing -> wall_flash_lf
  Eave -> NOT added: the engine prices eave trim at every guttered metal eave (eave_trim_at_gutter); compared with gutter
  Gutter -> gutter_lf  |  20' Downspout (EA) -> downspout_lf = EA x 20 ft  |  Roof Drain / Overflow -> drain / overflow
  Parapro (liquid-flashed penetrations) / Pipe -> pipe  |  Curb Flashing (LF, EA sides) -> curb = EA / 4
  Base Wall Flashing, High Wall Flashing -> wall_flash_lf  |  Coping Cap -> coping_lf  |  Walkway Pad (LF) -> walkway_sf
Anything else -> listed as "not mapped" (never dropped silently).
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import argparse, io, json, math, re, sys
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

SRC_EDGE = "Company Edge estimate, the calibration job, 11/23/2026 (Drawing / Consolidated reports)"
NUM = re.compile(r"^\d{1,3}(?:[,.]\d{3})*(?:[.,]\d{2})$|^\d+(?:[.,]\d{2})$")
PITCH = re.compile(r"^(\d{1,2})/12$")
WALK_W_FT = 2.5   
DS_RX = re.compile(r"(\d+)'\s*(?:0\"?\s*)?DOWNSPOUT", re.I)

MAP = [  # (regex on description, engine key, kind) - first match wins
    (r"STANDING\s*SEAM|S\.?S\.?M\.?R|METAL\s*ROOF|\bSMR\b", "area_metal", "sf"),
    (r"SIPLAST|\bSBS\b|MOD\.?\s*BIT|MODIFIED|\bTPO\b|\bPVC\b|\bEPDM\b|\bBUR\b|\b\d\s*PLY\b", "area_membrane", "sf"),
    (r"GABLE|RAKE|HIGH\s*EAVE", "edge_lf", "lf"),
    (r"HEAD\s*WALL", "head_wall_lf", "lf"),
    (r"SIDE\s*WALL|BASE\s*WALL|HIGH\s*WALL|WALL\s*FLASH", "wall_flash_lf", "lf"),
    (r"^EAVE\b", "eave_lf", "lf"),
    (r"GUTTER", "gutter_lf", "lf"),
    (r"DOWNSPOUT", "downspout_lf", "ea"),
    (r"OVERFLOW", "overflow_drain", "ea"),
    (r"ROOF\s*DRAIN|\bDRAIN\b", "drain", "ea"),
    (r"PARAPRO|PIPE|PENETRATION|\bVENT\b", "pipe", "ea"),
    (r"CURB", "curb", "ea"),
    (r"MITER|MITRE|CORNER", "coping_corner", "ea"),
    (r"PRE-?FAB\s*ENDS?|CAP\s*ENDS?|\bENDS?\b", "coping_end", "ea"),
    (r"COPING", "coping_lf", "lf"),
    (r"WALKWAY|WALK\s*PAD", "walkway_sf", "lf"),
    (r"HATCH", "hatch", "ea"),
]
LABEL = {"area_metal": "Metal roof area (sloped SF)", "area_membrane": "Membrane roof area (SF)",
         "edge_lf": "Edge / rake / high eave (LF)", "head_wall_lf": "Head-wall trim (LF)",
         "wall_flash_lf": "Wall flashing (LF)", "eave_lf": "Eave trim (LF) - engine: = gutter LF",
         "gutter_lf": "Gutter (LF)", "downspout_lf": "Downspouts (LF)", "drain": "Roof drains (EA)",
         "overflow_drain": "Overflow drains (EA)", "pipe": "Pipe / Parapro penetrations (EA)", "curb": "Curbs (EA)",
         "coping_lf": "Coping (LF)", "walkway_sf": "Walkway pads (SF)", "hatch": "Roof hatch (EA)",
         "coping_corner": "Coping corners / miters (EA)", "coping_end": "Coping cap ends (EA)"}


def _num(t):
    t = t.strip().rstrip(".,;:")
    if re.search(r",\d{2}$", t) and not re.search(r",\d{3}$", t):   # OCR decimal comma: 14,09 -> 14.09
        t = t[:-3].replace(",", "").replace(".", "") + "." + t[-2:]
    return float(t.replace(",", ""))


# ------------------------------------------------------------------ 1. read
def _ocr_words(page, dpi=300):
    import pytesseract
    from PIL import Image
    im = Image.open(io.BytesIO(page.get_pixmap(dpi=dpi).tobytes("png")))
    d = pytesseract.image_to_data(im, config="--psm 6", output_type=pytesseract.Output.DICT)
    k = 72.0 / dpi
    out = []
    for i, t in enumerate(d["text"]):
        if t.strip():
            x, y, w, h = d["left"][i] * k, d["top"][i] * k, d["width"][i] * k, d["height"][i] * k
            out.append((x, y, x + w, y + h, t.strip(), float(d["conf"][i]),
                        (d["block_num"][i], d["par_num"][i], d["line_num"][i])))
    return out


def _pitch_crop(page, bbox, dpi=400):
    """Re-read one pitch cell (digits and '/' only) - the scan's small type defeats the full-page pass."""
    import pytesseract
    from PIL import Image
    pix = page.get_pixmap(dpi=dpi, clip=pymupdf.Rect(bbox))
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
    t = pytesseract.image_to_string(im, config="--psm 7 -c tessedit_char_whitelist=0123456789/").strip()
    return t if PITCH.match(t) else None


def _words(page):
    """(x0, y0, x1, y1, text, conf, line_key) from the text layer, else OCR. conf 100 for real text."""
    ws = page.get_text("words")
    if sum(len(w[4]) for w in ws) > 40:
        return [(w[0], w[1], w[2], w[3], w[4], 100.0, (w[5], 0, w[6])) for w in ws], False
    return _ocr_words(page), True


def _lines(ws):
    """Group words into visual lines by vertical overlap (OCR line keys break on wide gaps)."""
    rows = []
    for w in sorted(ws, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        cy = (w[1] + w[3]) / 2
        for r in rows:
            if abs(r["cy"] - cy) <= 4.0:
                r["w"].append(w); r["cy"] = (r["cy"] * (len(r["w"]) - 1) + cy) / len(r["w"]); break
        else:
            rows.append({"cy": cy, "w": [w]})
    for r in rows:
        r["w"].sort(key=lambda w: w[0])
        r["text"] = " ".join(w[4] for w in r["w"])
    return sorted(rows, key=lambda r: r["cy"])


_READ = {}
PHASE2_ZIP = "calibration-package.zip"
CALJOB_MEMBER = "calibration-package/CALJOB Edge Report.pdf"


def caljob_fixture():
    """the calibration job's Edge report (QA fixture): the extracted package, else pulled from the Phase 2 zip."""
    import zipfile, tempfile
    p = Path("/tmp/est_phase2") / CALJOB_MEMBER
    if p.exists():
        return p
    for z in (HERE.parent.parent / PHASE2_ZIP, Path(EST_DATA) / PHASE2_ZIP):
        if z.exists():
            d = Path(tempfile.gettempdir()) / "edge_fixture"
            with zipfile.ZipFile(z) as Z:
                Z.extract(CALJOB_MEMBER, d)
            return d / CALJOB_MEMBER
    return None


def read(pdf):
    """All Drawing Report quantity tables in an Edge PDF -> {"file", "pages": [...], "other_text": {page: text}}.
    Cached per file content (OCR of a 19-page scan takes ~1-2 min)."""
    import hashlib, copy
    key = hashlib.sha1(Path(pdf).read_bytes()).hexdigest()
    if key not in _READ:
        _READ[key] = _read(pdf)
    return copy.deepcopy(_READ[key])


def _read(pdf):
    doc = pymupdf.open(str(pdf))
    R = {"file": Path(pdf).name, "pages": [], "other_text": {}}
    for pno, page in enumerate(doc, 1):
        ws, scanned = _words(page)
        L = _lines(ws)
        txt = "\n".join(r["text"] for r in L)
        hdr = next((r for r in L if {"Description", "SF", "LF", "EA"} <= {w[4] for w in r["w"]}), None)
        if not (hdr and re.search(r"Drawing\s+Report", txt, re.I)):
            R["other_text"][pno] = txt
            continue
        col = {w[4]: w for w in hdr["w"] if w[4] in ("Legend", "Pitch", "Description", "SF", "LF", "EA")}
        m = re.search(r"Page:\s*(.+)", txt)
        scope = m.group(1).strip() if m else ""
        title = next((r["text"] for r in L if r["cy"] < hdr["cy"] and re.search(r"Bid|Project|Library|Job", r["text"])
                      and not r["text"].startswith(("Section", "Page"))), "")
        rows = []
        for r in L:
            if r["cy"] <= hdr["cy"] + 4:
                continue
            if re.search(r"P and A Roofing|Sheetmetal|^\d{1,2}/\d{1,2}/\d{4}", r["text"]):
                break
            desc_w = [w for w in r["w"] if col["Description"][0] - 8 <= w[0] < col["SF"][0] - 60]
            nums = [w for w in r["w"] if w[0] >= col["SF"][0] - 60 and NUM.match(w[4].rstrip(".,"))]
            if not desc_w or not nums:
                continue
            vals, confs = {}, []
            for w in nums:   # right-aligned numbers: nearest header by right edge
                c = min(("SF", "LF", "EA"), key=lambda c: abs(w[2] - col[c][2]))
                vals[c] = _num(w[4]); confs.append(w[5])
            pw = [w for w in r["w"] if "Pitch" in col and col["Pitch"][0] - 10 <= w[0] < col["Description"][0] - 8]
            pitch = next((w[4] for w in pw if PITCH.match(w[4])), None)
            pitch_how = "text" if pitch else None
            if not pitch and scanned and "Pitch" in col:
                bb = (col["Pitch"][0] - 12, r["cy"] - 9, col["Description"][0] - 12, r["cy"] + 9)
                pitch = _pitch_crop(page, bb)
                pitch_how = "crop OCR" if pitch else None
            desc = " ".join(w[4] for w in desc_w)
            m2 = re.search(r"-\s*(\d{1,2})/12\b", desc)
            if not pitch and m2:
                pitch, pitch_how = f"{m2.group(1)}/12", "description"
            x0 = min(w[0] for w in r["w"] if w[0] >= col["Description"][0] - 8); x1 = max(w[2] for w in r["w"])
            rows.append({"desc": desc, "pitch": pitch, "pitch_how": pitch_how, "sf": vals.get("SF"), "lf": vals.get("LF"),
                         "ea": vals.get("EA"), "ocr_conf": min(confs) if scanned else None,
                         "page": pno, "bbox": [round(x0, 1), round(r["cy"] - 7, 1), round(x1, 1), round(r["cy"] + 7, 1)]})
        R["pages"].append({"page": pno, "scope": scope, "title": title, "scanned": scanned, "rows": rows})
    confirm(R)
    return R


def make_synthetic(path):
    """A small DIGITAL (text-layer) Edge-style report for QA: 2 Drawing Report pages + 1 consolidated page.
    Values are invented test numbers (never prices); the walkway LF is deliberately NOT reprinted (-> CHECK)."""
    doc = pymupdf.open()
    cols = {"Legend": 40, "Pitch": 92, "Description": 140, "SF": 380, "LF": 460, "EA": 530}
    fs = 9
    right = {c: x + pymupdf.get_text_length(c, fontsize=fs) for c, x in cols.items()}
    def page(scope, rows):
        pg = doc.new_page(width=612, height=792)
        pg.insert_text((40, 60), "Drawing Report", fontsize=14)
        pg.insert_text((40, 80), "QA Synthetic School - Base Bid", fontsize=10)
        pg.insert_text((40, 96), f"Page: {scope}", fontsize=10)
        for c, x in cols.items():
            pg.insert_text((x, 130), c, fontsize=fs)
        y = 150
        for desc, pitch, sf, lf, ea in rows:
            if pitch:
                pg.insert_text((cols["Pitch"], y), pitch, fontsize=fs)
            pg.insert_text((cols["Description"], y), desc, fontsize=fs)
            for c, v in (("SF", sf), ("LF", lf), ("EA", ea)):
                if v is not None:
                    t = f"{v:,.2f}"
                    pg.insert_text((right[c] - pymupdf.get_text_length(t, fontsize=fs), y), t, fontsize=fs)
            y += 14
        pg.insert_text((40, 740), "P and A Roofing and Sheetmetal", fontsize=8)
    page("SMR", [("Standing Seam Area", "6/12", 10000.00, 400.00, 4), ("Gable/Rake", None, None, 120.50, 4),
                 ("Head Wall Flashing", None, None, 80.25, 2), ("Gutter", None, None, 200.00, 2),
                 ("20' Downspout", None, None, None, 5), ("Mystery Widget", None, None, None, 3)])
    page("Mod. Bit.", [("Siplast 3 ply - LWIC", None, 5000.00, 300.00, 6), ("Roof Drain Flashing", None, None, None, 2),
                       ("Overflow Roof Drain Flashing", None, None, None, 2), ("Curb Flashing", None, None, 64.00, 8),
                       ("Walkway Pad", None, None, 40.00, 2)])
    pg = doc.new_page(width=612, height=792)
    for i, t in enumerate(["Consolidated Report", "Standing Seam Total SQ: 100.00", "Mod Bit 50.00 SQ",
                           "Gable 120.50 LF", "Head wall 80.25 LF", "Gutter 200.00 LF", "Downspout 5.00 EA",
                           "Drain 2.00 EA", "Curb flashing 64.00 LF", "Widget 3.00 EA"]):
        pg.insert_text((40, 60 + 16 * i), t, fontsize=10)
    doc.save(str(path))
    return Path(path)


# ------------------------------------------------------------------ 2. confirm (reverse-read inside the same report)
def _fmt(v):
    return f"{v:,.2f}"


def confirm(R):
    other = "\n".join(R["other_text"].values())
    flat = re.sub(r"\s+", " ", other)
    plain = flat.replace(",", "")
    for pg in R["pages"]:
        areas = [r for r in pg["rows"] if r["sf"]]
        tot_sq = round(sum(r["sf"] for r in areas) / 100, 2)
        sq_ok = bool(areas) and (f"{tot_sq:,.2f} SQ" in flat or f"{tot_sq:.2f} SQ" in plain or
                                 re.search(rf"Total SQ:?\s*{tot_sq:,.2f}", flat) is not None)
        for r in pg["rows"]:
            why = []
            if r["sf"]:
                if sq_ok:
                    why.append(f"area rows sum {tot_sq:,.2f} SQ = consolidated/recap SQ")
            elif r["lf"] is not None:
                if _fmt(r["lf"]) in flat or f"{r['lf']:.2f}" in plain:
                    why.append(f"{_fmt(r['lf'])} LF printed again in the consolidated report")
            elif r["ea"] is not None:
                v = r["ea"]
                if re.search(rf"(?<![\d.]){v:.2f} (?:EA|LF)", flat):
                    why.append(f"{v:.2f} EA printed again in the consolidated report")
            r["confirmed"] = bool(why)
            r["confirm_why"] = "; ".join(why) if why else "not found again in the other Edge pages - check the row"
        pg["total_sq"] = tot_sq if areas else None
        pg["sq_confirmed"] = sq_ok
    return R


# ------------------------------------------------------------------ 3. Edge quantities -> engine job
def classify(desc):
    for rx, key, kind in MAP:
        if re.search(rx, desc, re.I):
            return key, kind
    return None, None


def items(R):
    """Flat list of mapped quantities: {key, qty, unit, desc, page, scope, pitch, confirmed}."""
    out = []
    for pg in R["pages"]:
        for r in pg["rows"]:
            key, kind = classify(r["desc"])
            if key is None:
                out.append({"key": None, "qty": None, "desc": r["desc"], "row": r, "scope": pg["scope"]})
                continue
            if key.startswith("area_"):
                q, u = r["sf"], "sf"
            elif key == "downspout_lf":
                m = DS_RX.search(r["desc"]); L = float(m.group(1)) if m else None
                q, u = (r["ea"] * L if (L and r["ea"]) else None), "lf"
            elif key == "curb":
                q, u = ((r["ea"] / 4) if r["lf"] and r["ea"] else r["ea"]), "ea"
            elif key == "walkway_sf":
                q, u = ((r["lf"] or 0) * WALK_W_FT) or r["sf"], "sf"
            elif kind == "lf":
                q, u = r["lf"], "lf"
            else:
                q, u = r["ea"], "ea"
            out.append({"key": key, "qty": q, "unit": u, "desc": r["desc"], "row": r, "scope": pg["scope"],
                        "pitch": r["pitch"]})
    return out


def _pf(p):
    import roofing_estimator as E
    return E.pitch_factor(float(p.split("/")[0])) if p else 1.0


def edge_job(R, our_job=None):
    """Engine job priced on the company's Edge quantities. Assembly details (system key, insulation, cover board, LWIC,
    underlayment) come from OUR takeoff's section of the same family when one exists; else the plain system."""
    import roofing_estimator as E
    our = (our_job or {}).get("sections", [])
    fam = lambda s: "metal" if E.scope_of(s["system"]) == "metal" else "membrane"
    tmpl = {}
    for s in sorted(our, key=lambda s: -s["plan_sf"]):
        tmpl.setdefault(fam(s), s)
    secs, notes, unpriced = [], [], []
    It = items(R)
    for it in It:
        if it["key"] not in ("area_metal", "area_membrane") or not it["qty"]:
            continue
        f = "metal" if it["key"] == "area_metal" else "membrane"
        t = tmpl.get(f, {})
        pitch = it["pitch"]
        slope = float(pitch.split("/")[0]) if pitch else (t.get("slope") if f == "metal" else 0.25)
        if f == "metal" and not pitch:
            notes.append(f"{it['desc']}: no pitch on the Edge row - our takeoff pitch {slope}/12 used")
        s = {"name": f"Edge: {it['desc']}" + (f" {pitch}" if pitch and pitch not in it["desc"] else ""),
             "plan_sf": round(it["qty"] / E.pitch_factor(slope or 0.25), 1), "slope": slope or 0.25,
             "system": t.get("system") or ("SSMR-24GA" if f == "metal" else "SBS-2PLY")}
        for k in ("insul_avg_in", "coverboard", "underlayment", "tapered"):
            if t.get(k) is not None:
                s[k] = t[k]
        if f == "membrane":
            if re.search(r"LWIC|LIGHT\s*WEIGHT", it["desc"], re.I):
                s["lwic"] = True; s.pop("insul_avg_in", None); s.pop("coverboard", None); s.pop("tapered", None)
            elif re.search(r"\bISO\b|POLYISO", it["desc"], re.I):
                s.pop("lwic", None)
                ins = next((x for x in our if fam(x) == "membrane" and not x.get("lwic")), None)
                for k in ("insul_avg_in", "coverboard", "tapered"):
                    if ins and ins.get(k) is not None:
                        s[k] = ins[k]
        s["_family"] = f
        secs.append(s)
    first = {}
    for s in sorted(secs, key=lambda s: -s["plan_sf"]):
        first.setdefault(s["_family"], s)
    job = {k: v for k, v in (our_job or {}).items() if k not in ("sections", "downspout_lf")}
    job["name"] = (our_job or {}).get("name", "EDGE") + " (Edge quantities)"
    for it in It:
        k = it["key"]
        if k is None:
            unpriced.append(f"not mapped: {it['desc']}"); continue
        if k.startswith("area_") or it["qty"] is None:
            continue
        if k == "eave_lf":
            notes.append(f"Eave {it['qty']:,.2f} LF: engine prices eave trim at every guttered metal eave (= gutter LF)")
            continue
        if k == "downspout_lf":
            job["downspout_lf"] = round(job.get("downspout_lf", 0) + it["qty"], 2); continue
        metal_item = k in ("head_wall_lf",) or (it["scope"].upper().startswith(("SMR", "METAL", "S/M")))
        tgt = first.get("metal" if metal_item and "metal" in first else "membrane") or next(iter(first.values()), None)
        if tgt is None:
            unpriced.append(f"{it['desc']}: no roof area row to carry it"); continue
        tgt[k] = round(tgt.get(k, 0) + it["qty"], 2)
    # items Company carries outside the Drawing Report (consolidated lines) but our takeoff has: carried over, labelled
    for k, lab in (("blocking_lf", "Wood blocking LF"), ("ladder_post", "Ladder safety post")):
        for o in our:
            if o.get(k):
                tgt = first.get("metal" if E.scope_of(o["system"]) == "metal" else "membrane")
                if tgt is not None and not tgt.get(k):
                    tgt[k] = o[k]
                    notes.append(f"{lab} {o[k]:g} from our takeoff ({o['name']}) - not on the Edge Drawing Report")
    for s in secs:
        if s.get("overflow_drain"):   # estimator prices primary + overflow drains on one line (takeoff_run convention)
            s["drain"] = s.get("drain", 0) + s.pop("overflow_drain")
        if s.get("hatch"):
            s["curb"] = s.get("curb", 0) + s["hatch"]   # flashed like a curb (takeoff convention)
        s.pop("_family", None)
    job["sections"] = secs
    return job, notes, unpriced


# ------------------------------------------------------------------ 4. compare with our drawing takeoff
CMP_KEYS = ["area_metal", "area_membrane", "edge_lf", "head_wall_lf", "wall_flash_lf", "gutter_lf", "downspout_lf",
            "drain", "overflow_drain", "pipe", "curb", "coping_lf", "coping_corner", "coping_end", "walkway_sf", "hatch"]


def ours(JOB):
    import roofing_estimator as E
    S = JOB["sections"]
    met = [s for s in S if E.scope_of(s["system"]) == "metal"]
    mem = [s for s in S if E.scope_of(s["system"]) != "metal"]
    g = lambda ss, k: sum(s.get(k, 0) or 0 for s in ss)
    curb = g(S, "curb") - g(S, "hatch")
    return {"area_metal": sum(s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25)) for s in met),
            "area_membrane": sum(s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25)) for s in mem),
            "edge_lf": g(S, "edge_lf") + sum((s.get("rake_plan_lf") or 0) * (E.pitch_factor(s.get("slope", 0)) - 1) for s in met),
            "head_wall_lf": g(S, "head_wall_lf"), "wall_flash_lf": g(S, "wall_flash_lf"), "gutter_lf": g(S, "gutter_lf"),
            "downspout_lf": JOB.get("downspout_lf", 0), "drain": g(S, "drain") - g(S, "overflow_drain"),
            "overflow_drain": g(S, "overflow_drain"), "pipe": g(S, "pipe"), "curb": curb, "coping_lf": g(S, "coping_lf"),
            "walkway_sf": g(S, "walkway_sf"), "hatch": g(S, "hatch"), "coping_corner": g(S, "coping_corner"),
            "coping_end": g(S, "coping_end")}


def edge_totals(R):
    tot = {}
    for it in items(R):
        if it["key"] in CMP_KEYS and it["qty"] is not None:
            tot[it["key"]] = tot.get(it["key"], 0) + it["qty"]
    return tot


def compare(R, JOB, T=None):
    """Rows: key, label, ours, edge, diff, pct. Our drains are counted primary + overflow on one line by the estimator
    (takeoff keeps overflow_drain separately in takeoff.json - used when given)."""
    import roofing_estimator as E
    o = ours(JOB)
    if T:   # takeoff.json carries overflow drains separately
        od = sum((s.get("overflow_drain") or {}).get("value") or 0 for s in T["sections"])
        o["overflow_drain"] = od; o["drain"] = sum((s.get("drain") or {}).get("value") or 0 for s in T["sections"])
    e = edge_totals(R)
    rows = []
    for k in CMP_KEYS:
        a, b = o.get(k, 0) or 0, e.get(k, 0) or 0
        if not a and not b:
            continue
        rows.append({"key": k, "label": LABEL[k], "ours": round(a, 2), "edge": round(b, 2), "diff": round(a - b, 2),
                     "pct": (a / b - 1) * 100 if b else None})
    # our head-wall trim line carries every roof-plane break (Company splits it into head wall + high eave, and high eave
    # sits in edge_lf): the combined metal trim is the fair comparison
    a = (o.get("edge_lf") or 0) + (o.get("head_wall_lf") or 0); b = (e.get("edge_lf") or 0) + (e.get("head_wall_lf") or 0)
    if a and b:
        rows.append({"key": "trim_combined", "label": "Edge + rake + high eave + head wall, combined (LF)",
                     "ours": round(a, 2), "edge": round(b, 2), "diff": round(a - b, 2), "pct": (a / b - 1) * 100})
    return rows


def price_both(JOB, R):
    import roofing_estimator as E
    ej, notes, unpriced = edge_job(R, JOB)
    eo, ee = E.estimate(JOB), E.estimate(ej)
    u = sum(l[5] for l in ee["lines"] if "underlayment" in l[1].split(": ", 1)[-1].lower())
    if u:   
        notes.append(f"Includes the SA underlayment the drawings call for under the metal panels: ${u:,.0f} direct, "
                     f"about ${u * ee['price_raw'] / ee['direct']:,.0f} with markup - the company's SMR recap carries no underlayment line")
    return {"ours": eo, "edge": ee, "edge_job": ej, "notes": notes, "unpriced": unpriced}


# ------------------------------------------------------------------ 5. INTERNAL report (house design)
def report_html(R, rows, P, d):
    import html as H
    from pm_summary_template import house_css, band, footer
    e = lambda x: H.escape(str(x))
    m = lambda x: f"${x:,.0f}"
    n = lambda x: (f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) else "")
    po, pe = P["ours"]["price"], P["edge"]["price"]
    nrow = sum(len(p["rows"]) for p in R["pages"]); nok = sum(x["confirmed"] for p in R["pages"] for x in p["rows"])
    big = [r for r in rows if r["pct"] is None or abs(r["pct"]) > 10]
    kp = [("Priced on our drawing takeoff", m(po)), ("Priced on the company's Edge takeoff", m(pe)),
          ("Ours vs Edge", f"{(po / pe - 1) * 100:+.1f}%"), ("Edge rows read / re-found", f"{nrow} / {nok}"),
          ("Items off by &gt;10%", str(len(big)))]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    pc = lambda r: "-" if r["pct"] is None else f"{r['pct']:+.1f}%"
    hot = lambda r: r["pct"] is None or abs(r["pct"]) > 10
    tr = "".join(f'<tr{" class=sub" if hot(r) else ""}><td>{e(r["label"])}</td><td class="r">{n(r["ours"])}</td>'
                 f'<td class="r">{n(r["edge"])}</td><td class="r">{n(r["diff"])}</td><td class="r">{pc(r)}</td></tr>'
                 for r in rows)
    t1 = ('<table class="t"><tr><th>Item (job total)</th><th class="r">Our takeoff</th><th class="r">Company Edge</th>'
          f'<th class="r">Diff</th><th class="r">%</th></tr>{tr}</table>')
    notes = "".join(f"<li>{e(x)}</li>" for x in P["notes"] + P["unpriced"]) or "<li>none</li>"
    p1 = (f'<div class="kpis">{kpis}</div><div class="note">Company\'s Edge Drawing Report is read back from '
          f'<b>{e(R["file"])}</b> (pages {", ".join(str(p["page"]) for p in R["pages"])}) and every row is looked up again in '
          f'the same report\'s consolidated / recap pages. Both prices use the same Company rates, so the difference is '
          f'quantities only. Shaded rows differ by more than 10% - trace those first.</div>'
          f'<div class="card"><div class="ch"><span class="sq"></span>1 &middot; Our drawing takeoff vs Company\'s Edge takeoff</div>{t1}</div>'
          f'<div class="card"><div class="ch"><span class="sq"></span>2 &middot; Notes on the Edge-priced job</div><ul class="ul">{notes}</ul></div>')
    oc = lambda x: "" if x["ocr_conf"] is None else f"{x['ocr_conf']:.0f}"
    rr = []
    for pg in R["pages"]:
        rr.append(f'<tr class="sub"><td colspan="8">Page {pg["page"]} - {e(pg["scope"])} - {e(pg["title"])}'
                  + (f' - area rows {pg["total_sq"]:,.2f} SQ' + (" (= recap SQ)" if pg["sq_confirmed"] else " (recap SQ not found)")
                     if pg["total_sq"] else "") + '</td></tr>')
        for x in pg["rows"]:
            k, _ = classify(x["desc"])
            rr.append(f'<tr><td>{e(x["desc"])}</td><td>{e(x["pitch"] or "")}</td><td class="r">{n(x["sf"])}</td>'
                      f'<td class="r">{n(x["lf"])}</td><td class="r">{n(x["ea"])}</td><td>{e(k or "not mapped")}</td>'
                      f'<td>{"yes" if x["confirmed"] else "<b>CHECK</b>"}</td>'
                      f'<td class="r">{oc(x)}</td></tr>')
    t2 = ('<table class="t"><tr><th>Edge description</th><th>Pitch</th><th class="r">SF</th><th class="r">LF</th>'
          f'<th class="r">EA</th><th>Engine item</th><th>Re-found</th><th class="r">OCR</th></tr>{"".join(rr)}</table>')
    p2 = (f'<div class="card"><div class="ch"><span class="sq"></span>3 &middot; Every Edge row read</div>{t2}'
          '<div class="note">OCR = lowest Tesseract word confidence on the row (scanned report); blank = text layer. '
          '"CHECK" = the value was not printed again elsewhere in the Edge report - read it on the original.</div></div>')
    pages = [f'<div class="page">{band(d, "Edge vs Drawing Takeoff")}<div class="body">{b}</div>'
             f'{footer("Edge vs Drawing Takeoff", i)}</div>' for i, b in enumerate((p1, p2), 1)]
    extra = ("table.t tr.sub td { background:#eef2fb; font-weight:800; color:#14206a; font-size:8.6px; } "
             "table.t td { font-size:8.8px; padding:4px 7px; }")
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head>'
            f'<body>{"".join(pages)}</body></html>')


def build(edge_pdf, project_py, out_dir, logo):
    import runpy, datetime
    import build_project  # noqa: F401  (system-Chrome shim in cloud containers)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    R = read(edge_pdf)
    ns = runpy.run_path(str(project_py))
    JOB = ns["JOB"]; T = ns.get("TAKEOFF")
    rows = compare(R, JOB, T)
    P = price_both(JOB, R)
    slug = ns.get("SLUG") or JOB.get("name", "JOB")
    d = {"title": f"{__import__('html').escape((T or {}).get('name') or JOB.get('name', slug))} - Company Edge takeoff read back", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or slug, "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    hp = out / f"INTERNAL-Edge-vs-Takeoff-{slug}.html"
    hp.write_text(report_html(R, rows, P, d), encoding="utf-8")
    pdf = out / f"INTERNAL-Edge-vs-Takeoff-{slug}.pdf"
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(hp.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(hp)
    js = {"read": {k: v for k, v in R.items() if k != "other_text"}, "compare": rows,
          "price": {"ours": P["ours"]["price"], "edge": P["edge"]["price"]}, "edge_job": P["edge_job"],
          "notes": P["notes"], "unpriced": P["unpriced"]}
    (out / "edge_report.json").write_text(json.dumps(js, indent=1, default=str), encoding="utf-8")
    return {"R": R, "rows": rows, "P": P, "pdf": pdf, "html": hp, "json": out / "edge_report.json",
            "clearance": clear, "overflow": issues}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read the company's Edge Drawing Report and compare it with our takeoff")
    ap.add_argument("edge_pdf"); ap.add_argument("--project"); ap.add_argument("--out", required=True)
    ap.add_argument("--logo", default=str(HERE.parent / "brand" / "logo.png"))
    a = ap.parse_args(argv)
    if not a.project:
        R = read(a.edge_pdf)
        print(json.dumps({k: v for k, v in R.items() if k != "other_text"}, indent=1)); return 0
    r = build(a.edge_pdf, a.project, a.out, a.logo)
    print(f"Edge rows read: {sum(len(p['rows']) for p in r['R']['pages'])} "
          f"(re-found {sum(x['confirmed'] for p in r['R']['pages'] for x in p['rows'])})")
    print(f"Priced on our takeoff ${r['P']['ours']['price']:,.0f} | on Edge ${r['P']['edge']['price']:,.0f}")
    print("Report:", r["pdf"], "| overflow:", r["overflow"] or "none")
    return 0 if not r["overflow"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
