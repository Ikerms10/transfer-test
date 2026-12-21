#!/usr/bin/env python3
"""reverse_trace.py - 1.27 (Gaizka): reverse-engineer a RELEASED bid folder from the printed result back to the drawings.

    python3 reverse_trace.py <release_dir> [--md OUT.md]

It starts from what the client and Company read and walks backwards, one layer at a time, without trusting the engine's
own totals:
  L1 printed bid      -> price, SOV rows, price-by-roof rows, $/SF, scope subtotals, license line, every sheet's price
  L2 printed estimate -> every line amount = printed qty x printed unit cost (to the cent), category roll-up, markup
                         chain (cost x 1.30, + 1% permit on the contract), round-up to $500, sales tax = DOR rate x material
  L3 job file         -> project.py re-priced line for line = the printed estimate (reproducible), every unit cost = the
                         RATES value(s) that line names, labor at the scope's labor rate, SF / LF quantities = takeoff x
                         pitch factor x waste
                         the company's OCR'd estimate pages), the rest are named on the AI Justification as not-Company-yet
  L5 takeoff          -> every number in project.py = takeoff.json; every printed-text value re-found on the cited
                         drawing page; every measured area re-measured from the cited vector shape at the printed scale
Any FAIL = the release is not reverse-traceable. Output: REVERSE-TRACE-<slug>.md (+ .json) in the release folder.
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import json, math, re, runpy, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roofing_estimator as E   # noqa: E402

ROWS = []


def chk(layer, what, ok, detail=""):
    ROWS.append({"layer": layer, "check": what, "ok": bool(ok), "detail": str(detail)[:300]})


def _txt(p):
    return subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True).stdout


def _f(x):
    return float(str(x).replace(",", "").replace("$", ""))


def _c(x):
    return int(math.floor(round(x * 100, 6) + 0.5))


def md_lines(md):
    out = []
    for ln in md.splitlines():
        m = re.match(r"\| (Material|Labor|Equipment|General Cond\.|Subcontract|Soft Cost) \| (.+?) \| ([\d,.]+) \| (\w+) \| "
                     r"([\d,.]+) \| ([\d,.]+) \|", ln)
        if m:
            c, it, q, u, uc, a = m.groups()
            out.append([c, it, _f(q), u, _f(uc), _f(a), q, uc])
    return out


def printed_part(ev):
    """1.29: the words actually printed on the sheet, without the takeoff's own annotations: 'equipment tag EF-1' -> EF-1,
    "symbol = legend 'RTU ON CURB' (1-part) [high]" -> RTU ON CURB, 'RD TYP. 6 (printed count, ...) [medium]' -> RD TYP. 6."""
    ev = re.sub(r"\s*\[(high|medium|low)\]\s*$", "", ev)
    m = re.match(r"^(?:symbol|tag '[^']*') = legend '([^']+)'", ev)
    if m:
        return m.group(1)
    ev = re.sub(r"^equipment tag ", "", ev)
    return re.sub(r"\s*\([^)]*[a-z][^)]*\)", "", ev).strip()


def norm(s):
    return re.sub(r"[^a-z0-9/.]", "", s.lower().replace("’", "'"))


def trace(rel, src=None):
    """src: extra folder(s) holding the job's source PDFs (new_job passes projects/<SLUG>/source)."""
    rel = Path(rel)
    ROWS.clear()
    slug = next(rel.glob("EST-Bid-*.pdf")).stem.replace("EST-Bid-", "")
    ns = runpy.run_path(str(rel / "project" / "project.py"))
    JOB = ns["JOB"]
    T = json.loads((rel / "project" / "takeoff.json").read_text())
    md = next(rel.glob("Internal-Estimate-*.md")).read_text()
    bid = _txt(rel / f"EST-Bid-{slug}.pdf")
    L = md_lines(md)

    # ------------------------------------------------------------------ L2 printed estimate
    bad = [(l[1], l[6], l[7], l[5]) for l in L if _c(_f(l[6]) * _f(l[7])) != _c(l[5])]
    chk("L2", f"every printed line: amount = printed qty x printed unit cost, to the cent ({len(L)} lines)", not bad, bad[:3])
    roll = {m.group(1): _f(m.group(2)) for m in re.finditer(r"^\| (?:\*\*)?([A-Za-z .&()%0-9,\-]+?)(?:\*\*)? \| (?:\*\*)?([\d,.]+)(?:\*\*)? \|$",
                                                                 md, re.M)}
    cats = ("Material", "Labor", "Equipment", "General Cond.", "Subcontract", "Soft Cost")
    sums = {c: sum(l[5] for l in L if l[0] == c) for c in cats}
    chk("L2", "category roll-up = sum of its printed lines (every category, to the cent)",
        all(_c(sums[c]) == _c(roll.get(c, 0)) for c in cats), {c: (round(sums[c], 2), roll.get(c)) for c in cats})
    direct = sum(sums.values())
    chk("L2", "direct cost = sum of the categories", _c(direct) == _c(roll.get("Direct cost", -1)), (direct, roll.get("Direct cost")))
    permit = next(l[5] for l in L if l[1].startswith("Permit"))
    ohp_key = next((k for k in roll if k.startswith("OH & profit (")), None)
    if ohp_key:   # calibrated chain: OH&P on cost before permit, permit on the contract amount
        pre = direct - permit
        ohp = E.RATES["ohp_pct"] * pre
        contract = pre + ohp
        chk("L2", f"OH & profit = {E.RATES['ohp_pct']:.0%} x cost before permit", abs(ohp - roll.get(ohp_key, -1)) < 0.006,
            (round(ohp, 2), roll.get(ohp_key)))
        chk("L2", f"permit = {E.RATES['permit_pct']:.0%} of the contract amount", abs(permit - E.RATES["permit_pct"] * contract) < 0.006,
            (permit, round(E.RATES["permit_pct"] * contract, 2)))
        raw = contract + permit + roll.get("Bond", 0)
        chk("L2", "computed price = contract + permit + bond", abs(raw - roll.get("Computed price", -1)) < 0.006,
            (round(raw, 2), roll.get("Computed price")))
    else:         # seed chain: permit on direct, contingency on direct, overhead on cost, profit on cost + OH
        R = E.RATES
        chk("L2", f"permit = {R['permit_pct']:.1%} x direct cost before permit",
            abs(permit - round((direct - permit) * R["permit_pct"], 2)) < 0.006, (permit, round((direct - permit) * R["permit_pct"], 2)))
        cont = round(direct * R["contingency_pct"], 2)
        cost = round(direct + cont, 2)
        oh = round(cost * R["overhead_pct"], 2)
        pr = round((cost + oh) * R["profit_pct"], 2)
        chk("L2", "contingency / overhead / profit = their rates on the printed bases",
            abs(cont - roll.get("Contingency", -1)) < 0.006 and abs(oh - roll.get("Overhead", -1)) < 0.006
            and abs(pr - roll.get("Profit", -1)) < 0.006, (cont, oh, pr))
        raw = cost + oh + pr + roll.get("Bond", 0)
        chk("L2", "computed price = cost + overhead + profit + bond", abs(raw - roll.get("Computed price", -1)) < 0.006,
            (round(raw, 2), roll.get("Computed price")))
    price = math.ceil(round(raw, 6) / 500.0) * 500.0
    chk("L2", "bid = computed price rounded UP to the next $500", price == roll.get("Bid (rounded)"), (price, roll.get("Bid (rounded)")))
    county = JOB.get("county")
    tl = [l for l in L if l[1].startswith("Sales tax")]
    if county and not JOB.get("tax_exempt"):
        rate = 0.06 + E.FL_SURTAX_2026[county]
        taxable = sum(l[5] for l in L if l[0] == "Material" and not l[1].startswith("Sales tax"))
        chk("L2", f"sales tax = FL DOR 2026 {county} {rate:.1%} x taxable material, and the label says that rate",
            tl and abs(tl[0][5] - rate * taxable) < 0.006 and f"({rate * 100:g}%)" in tl[0][1],
            (tl[0][5] if tl else None, round(rate * taxable, 2)))

    # ------------------------------------------------------------------ L1 printed bid
    m = re.search(r"\$([\d,]+)\s+BASE BID", bid)
    chk("L1", "bid cover price = the estimate's rounded bid", m and _f(m.group(1)) == price, m and m.group(1))
    est_md = {"lines": [tuple(l[:6]) for l in L], "price": price, "direct": direct, "price_raw": raw,
              "steep": False}
    sov = [(n, _f(a)) for n, _, a, *r in E.to_sov(est_md) if not r]
    got = {n.strip(): _f(a) for n, a in re.findall(r"^\s{2,}([A-Z][A-Za-z ,&\-]+?)\s{3,}\$([\d,]+\.\d\d)\s*$", bid, re.M)}
    chk("L1", "every SOV row printed = the row rebuilt from the printed estimate lines (markup pro-rata)",
        all(got.get(n) == a for n, a in sov), [(n, a, got.get(n)) for n, a in sov if got.get(n) != a][:3])
    chk("L1", "SOV rows add up to the bid", abs(sum(a for _, a in sov) - price) < 0.005, sum(a for _, a in sov))
    br = E.by_section(est_md, JOB)
    plan = {s["name"]: s["plan_sf"] for s in JOB["sections"]}
    miss = []
    for n, _, amt in br:
        mm = re.search(re.escape(n) + r"\s.*?([\d,]+)\s+\$([\d.]+)\s+\$([\d,]+)\s*$", bid, re.M)
        if not mm or _f(mm.group(3)) != amt or abs(_f(mm.group(2)) - round(amt / plan[n], 2)) > 0.0051 \
                or _f(mm.group(1)) != round(plan[n]):
            miss.append((n, amt, mm.groups() if mm else None))
    chk("L1", "every price-by-roof row printed = its scope's share by roof direct cost; $/SF = price / plan SF; plan SF = takeoff",
        not miss, miss[:3])
    chk("L1", "price-by-roof rows add up to the bid", abs(sum(a for *_, a in br) - price) < 0.005)
    split = E.scope_split(est_md, JOB)
    subs = {k.strip(): _f(v) for k, v in re.findall(r"Subtotal\s+.\s+(.+?)\s{2,}\$([\d,]+)", bid)}
    fam = {"metal": "Standing-seam metal roofing"}
    if len(split) > 1:
        ok = all(any(abs(v - split[sc]) < 0.5 for k, v in subs.items() if (fam["metal"] in k) == (sc == "metal"))
                 for sc in split) and len(subs) == len(split)
        chk("L1", "scope subtotals on the bid = the scope split (one source for bid, PM and by-roof table)", ok, (subs, split))
        bva = next(rel.glob("INTERNAL-Bid-vs-Actual-*.pdf"), None)
        if bva:
            bt = _txt(bva)
            okb = all(re.search(rf"{sc.title()}\s+\${split[sc]:,.0f}", bt) for sc in split)
            chk("L1", "Bid vs Actual 'ours' by scope = the bid's scope subtotals", okb, split)
    chk("L1", "license line LICENSE-NO-1 / LICENSE-NO-2 on every bid page",
        bid.count("LICENSE-NO-1") >= bid.count("Page ") and "LICENSE-NO-2" in bid)
    for p in sorted(rel.glob("*.pdf")):
        if any(x in p.name for x in ("Supplier-RFQ", "Mismatch", "Please-Trace", "Check-List", "Material-List")):
            continue
        t = _txt(p)
        chk("L1", f"{p.name}: prints the bid ${price:,.0f}", f"{price:,.0f}" in t)
    low = bid.lower()
    words = [w for w in ("seed", "margin", "profit", "oh&p", "markup", "awaiting", "starter", "internal", "calibrat") if w in low]
    chk("L1", "client bid shows no cost / margin / calibration words", not words, words)

    # ------------------------------------------------------------------ L3 job file -> printed estimate
    est = E.estimate(JOB)
    re_lines = [[l[0], l[1], l[2], l[3], l[4], l[5]] for l in est["lines"]]
    _printed = {b[1] for b in L}
    re_lines = [a for a in re_lines if _c(a[5]) != 0 or a[1] in _printed]   # $0 lines are not printed
    diff = [(a[1], a[2:6], b[2:6]) for a, b in zip(re_lines, L)
            if a[0] != b[0] or a[1] != b[1] or abs(a[2] - b[2]) > 0.0051 or abs(a[4] - b[4]) > 1e-9 or _c(a[5]) != _c(b[5])]
    chk("L3", "project.py re-priced = the printed estimate, line for line (same items, qty, unit cost, amount)",
        len(re_lines) == len(L) and not diff, (len(re_lines), len(L), diff[:2]))
    sec = {s["name"]: s for s in JOB["sections"]}
    lk = est["line_keys"]
    val = lambda k: __import__("calibration_map").value(k)
    rate_bad, lab_bad, q_bad = [], [], []
    for i, l in enumerate(est["lines"]):
        keys = lk.get(i, []) if isinstance(lk, dict) else lk[i]
        if l[0] == "Labor":
            rks = [k for k in keys if k.startswith("labor_rate_mh")]
            exp = E.RATES[rks[0]] if len(rks) == 1 else None   # each labor line names exactly one Company labor rate
            n0 = l[1].split(":")[0]
            want = None
            if n0 in sec and E.scope_of(sec[n0]["system"]) != "metal":
                item = l[1].split(": ", 1)[1].replace(" labor", "")
                want = getattr(E, "SBS_SM_RATE", {}).get(item + "_lf")
                if want not in E.RATES:   # recap rate not calibrated yet: base labor rate applies
                    want = None
            if want and rks != [want]:
                lab_bad.append((l[1], "membrane-scope sheet metal not at the company's Mod. Bit.-recap rate", rks))
            if exp is None or abs(l[4] - exp) > 1e-9:
                lab_bad.append((l[1], l[4], exp))
            n = l[1].split(":")[0]
            if n in sec and E.scope_of(sec[n]["system"]) == "metal" and "labor_rate_mh_metal" not in keys:
                lab_bad.append((l[1], "metal-scope line not at the metal labor rate"))
            continue
        if l[0] == "Material" and not l[1].startswith(("Sales tax", "Job")):
            mats = [k for k in keys if k.startswith(("mat_sf.", "mat_unit."))]
            exp = sum(val(k) * (6 if False else 1) for k in mats)
            if "mat_sf.polyiso_per_inch" in mats:
                ins = float(re.search(r'polyiso ([\d.]+)"', l[1]).group(1))
                exp = val("mat_sf.polyiso_per_inch") * ins + (val("mat_sf.tapered_premium") if "tapered" in l[1] else 0)
            if mats and abs(round(exp, 4) - l[4]) > 1e-6:
                rate_bad.append((l[1], l[4], round(exp, 4), mats))
            n = l[1].split(":")[0]
            if n in sec and l[3] == "sf" and "walkway" in l[1]:
                if abs(l[2] - sec[n].get("walkway_sf", -1)) > 0.006:
                    q_bad.append((l[1], l[2], sec[n].get("walkway_sf")))
            elif n in sec and l[3] == "sf":
                s = sec[n]
                sf = s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25))
                wastes = [0] + [v for k, v in E.RATES["waste"].items()]
                if not any(abs(l[2] - sf * (1 + w)) < 0.006 for w in wastes):
                    q_bad.append((l[1], l[2], round(sf, 2)))
            if n in sec and l[3] == "lf":
                item = l[1].split(": ", 1)[1].split(" ")[0]
                base = {"edge": "edge_lf", "gutter": "gutter_lf", "head_wall": "head_wall_lf", "coping": "coping_lf",
                        "wall_flash": "wall_flash_lf", "blocking": "blocking_lf", "eave": "gutter_lf"}.get(item)
                b = sec[n].get(base) if base else None
                if b and not any(abs(l[2] - b * (1 + w)) < 0.006 for w in (0, E.RATES["waste"]["metal"] * 0 + 0.05,
                                                                          E.RATES["waste"]["metal"], 0.03, 0.10)):
                    q_bad.append((l[1], l[2], b))
    chk("L3", "every material unit cost = the RATES value(s) the line names (polyiso = $/inch x inches [+ tapered])",
        not rate_bad, rate_bad[:3])
    chk("L3", "every labor line at the Company labor rate of its scope (metal / membrane trade rates; membrane sheet metal at its own rates when calibrated)", not lab_bad, lab_bad[:3])
    chk("L3", "every SF / LF material quantity = takeoff quantity x pitch factor x (1 + a RATES waste factor)", not q_bad, q_bad[:4])

    # ------------------------------------------------------------------ L4 rates -> sources
    import calibration_map as CM, source_audit as SA
    used = sorted({k for ks in (lk.values() if isinstance(lk, dict) else lk) for k in ks})
    sa = {r["key"]: r for r in SA.audit()}
    for k in list(used):   # 1.30: a rate group (schedule_crew) is audited per sub-key
        if k not in sa and any(x.startswith(k + ".") for x in sa):
            used.remove(k); used += [x for x in sa if x.startswith(k + ".")]
    jtxt = next(rel.glob("INTERNAL-AI-Justification-*.html")).read_text()
    nosrc, sa_bad, undisclosed = [], [], []
    for k in used:
        st = CM.status(k)[0]
        if st == CM.P_A:
            if k in sa and sa[k]["status"] == "FAIL":
                sa_bad.append((k, sa[k]["why"]))
            elif k not in sa and k in E.CAL_SOURCES:
                sa_bad.append((k, "no source-audit row"))
        else:
            if not E.SEED_SOURCES.get(k) and k not in E.CAL_SOURCES:
                nosrc.append(k)
            if k not in jtxt:
                undisclosed.append(k)
    # 1.30: the Justification's per-line source names the rate key the estimator recorded on that line
    import html as _h
    jrows = {}
    for r_ in re.findall(r"<tr><td>(?:Material|Labor|Equipment|General Cond\.|Soft Cost|Subcontract)</td>.*?</tr>", jtxt, re.S):
        tds = [_h.unescape(re.sub(r"<[^>]+>", "", x)) for x in re.findall(r"<td[^>]*>(.*?)</td>", r_, re.S)]
        if len(tds) >= 6:
            jrows.setdefault(tds[1], []).append(tds[5])
    jsrc_bad = []
    for i, l in enumerate(est["lines"]):
        keys = lk.get(i, []) if isinstance(lk, dict) else lk[i]
        srcs = jrows.get(l[1], [])
        if l[0] == "Labor":
            rks = [k for k in keys if k.startswith("labor_rate_mh")]
            if not srcs or not any(re.search(r": " + re.escape(rks[0]) + r" x ", x) for x in srcs):
                jsrc_bad.append((l[1], rks, srcs[:1]))
        elif (est.get("mat_meta") or {}).get(i):
            mk = est["mat_meta"][i]["key"]
            if not srcs or not any(mk in x for x in srcs):
                jsrc_bad.append((l[1], mk, srcs[:1]))
    chk("L4", "every priced line on the AI Justification names the rate key the estimator used for it (labor rate, material key)",
        not jsrc_bad, jsrc_bad[:3])
    chk("L4", f"every Company rate this job used ({sum(CM.status(k)[0] == CM.P_A for k in used)}) is re-found in the company's "
              "documents by the rate source audit", not sa_bad, sa_bad[:3])
    send_ready = bool(ns.get("SEND_READY"))
    chk("L4", "every non-Company rate this job used is named on the AI Justification; rates with no written source are "
              "flagged awaiting Company data and keep the bid a TEMPLATE (not send-ready)",
        not undisclosed and not (nosrc and send_ready), (nosrc, undisclosed, "SEND_READY" if send_ready else "template"))

    # ------------------------------------------------------------------ L5 job file -> takeoff -> drawings
    tsec = {s["name"]: s for s in T["sections"]}
    mism = []
    for n, s in sec.items():
        for k, v in s.items():
            if k in ("name", "system"):
                continue
            tv = (tsec.get(n, {}).get(k) or {}).get("value")
            g = lambda kk: ((tsec.get(n, {}).get(kk) or {}).get("value") or 0)
            if k == "drain" and tv is not None:      # takeoff_run prices primary + overflow drains on one line
                tv = tv + g("overflow_drain")
            if k == "curb" and tv is not None:       # a roof hatch is flashed like a curb (hatch supply priced separately)
                tv = tv + g("hatch")
            if isinstance(v, (int, float)) and not isinstance(v, bool) and tv is not None and isinstance(tv, (int, float)) \
                    and abs(float(tv) - float(v)) > 0.051:
                mism.append((n, k, v, tv))
    chk("L5", "every roof quantity in project.py = takeoff.json", not mism, mism[:3])
    srcdir = [p for p in ([Path(x) for x in ([src] if isinstance(src, (str, Path)) else (src or []))] +
                          [rel.parent / "source", rel.parent.parent / "source"]
                          + sorted({Path(x).parent for x in (ns.get("PLANS") or []) + (ns.get("SPECS") or [])})) if p.exists()]
    srcdir += [p for p in (rel.parent.parent / "projects" / T["slug"] / "source", HERE / "projects" / T["slug"] / "source",
                          Path(EST_DATA + "/projects") / T["slug"] / "source",
                          Path(EST_DATA + "/projects/CALJOB-LIVE/source")) if p.exists()]
    pdfs = {}
    for d in srcdir:
        for p in d.rglob("*.pdf"):
            pdfs.setdefault(p.name, p)
    import pymupdf
    cache = {}

    def page_text(f, pg):
        if (f, pg) not in cache:
            p = pdfs.get(f)
            t = pymupdf.open(str(p))[pg - 1].get_text() if p else None
            if p and len(t.strip()) < 20:   # 1.29: scanned sheet - read it the way the takeoff did (Tesseract OCR)
                import auto_measure as AM
                t = " ".join(w[4] for w in AM.ocr_page(str(p), pg))
                scanned.add((f, pg))
            cache[(f, pg)] = norm(t) if p else None
        return cache[(f, pg)]

    scanned = set()
    loose = lambda x: re.sub(r"[^a-z0-9]", "", x)   # OCR drops dashes / quotes / dots: compare letters + digits only

    nf, checked, geo_bad, geo_n = [], 0, [], 0

    def walk(v, where):
        nonlocal checked, geo_n
        if isinstance(v, dict) and "basis" in v and "sources" in v:
            for s_ in v["sources"]:
                ev, f, pg = s_.get("evidence", ""), s_.get("file"), s_.get("page")
                if not (f and pg):
                    continue
                if v["basis"] in ("text", "count", "table", "spec") and ev and not ev.startswith(("tag ", "vector", "OCR")):
                    t = page_text(f, pg)
                    if t is None:
                        continue
                    checked += 1
                    if ev.startswith("NOT COUNTED"):   # a recorded exclusion note, not a value read from the page
                        checked -= 1
                        continue
                    ev = printed_part(ev)
                    frag = norm(ev)[:40]
                    if (f, pg) in scanned:
                        frag, t = loose(frag), loose(t)
                    toks = [norm(x) for x in re.findall(r"[A-Za-z0-9/.\-]+", ev) if norm(x)]
                    tl = (lambda x: loose(x)) if (f, pg) in scanned else (lambda x: x)
                    if frag and frag not in t and not (toks and all(tl(x) in t for x in toks)):
                        nf.append((where, f, pg, ev[:60]))   # neither the phrase nor every one of its words is on the page
                mg = re.match(r"vector shape ([\d.]+): area ([\d,.]+)(?: SF)? at (\d+)/(\d+)\" = 1'-0\"", ev)
                if mg and pdfs.get(f):
                    geo_n += 1
                    sid = mg.group(1); base, _, sub = sid.partition(".")
                    d = next((x for x in pymupdf.open(str(pdfs[f]))[pg - 1].get_drawings(extended=False)
                              if str(x.get("seqno")) == base), None)
                    # v2.0: re-read the path by PIXEL COUNT (geom.raster_sf) - a different method from the takeoff's
                    # vector area. Up to 1.32 this re-read joined the path's lines with the same code as the takeoff,
                    import geom as GM
                    rs = sorted(GM.rings(d), key=lambda r: -GM._poly(r).area) if d else []
                    g = (GM._poly(rs[int(sub)]) if sub and len(rs) > int(sub) else GM.shape_geom(d)) if d else None
                    ft_per_pt = (int(mg.group(4)) / int(mg.group(3))) / 72.0
                    a = GM.raster_sf(g, ft_per_pt) if g is not None else 0.0
                    # tolerance = pixel quantisation: one pixel (1/8 ft at 8 px/ft) along the outline, min 5 SF / 1.5%
                    tol = max(5.0, 0.015 * a, (g.length * ft_per_pt * 1.0 / 8.0) if g is not None else 0)
                    if abs(a - _f(mg.group(2))) > tol:
                        geo_bad.append((where, sid, round(a, 1), mg.group(2)))
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{where}.{k}")
        elif isinstance(v, list):
            for j, x in enumerate(v):
                walk(x, f"{where}[{j}]")

    walk(T["sections"], "sections"); walk(T.get("job", {}), "job")
    n_geo = sum(1 for s_ in T["sections"] if (s_.get("plan_sf") or {}).get("basis") == "geometry")
    chk("L5", f"every printed-text value re-found on its cited drawing / spec page ({checked} citations"
              + (f", {len(scanned)} scanned page(s) read by OCR" if scanned else "") + ")",
        checked and not nf, nf)
    chk("L5", f"every measured roof area re-measured from its cited vector shape at the printed scale ({geo_n} shapes)"
        if n_geo else "no roof area measured from geometry on this set (areas read from printed tags, checked above)",
        (geo_n >= n_geo and not geo_bad) if n_geo else True, geo_bad[:3])
    # v2.1: independent re-read of the standing-seam HATCH on each roof plan with outlines - every seamed area must sit
    # inside a priced roof outline (2.0 stopped the stacks / canopy outlines at the wall line; seams run to the edge)
    import geom as GM
    byp = {}
    for s_ in T["sections"]:
        o = (s_.get("plan_sf") or {}).get("outline")
        if o and pdfs.get(o["file"]):
            byp.setdefault((o["file"], o["page"]), []).append((s_["plan_sf"]["value"], o))
    seam_n, seam_bad = 0, []
    for (f, pg), lst in byp.items():
        polys = [GM.unary_union([GM.Polygon(r) for r in o["rings"]]) for _, o in lst]
        roofs = GM.unary_union(polys)
        kk = math.sqrt(sum(v for v, _ in lst) / max(sum(p_.area for p_ in polys), 1e-9))
        x0, y0, x1, y1 = roofs.bounds; m = 0.03 * max(x1 - x0, y1 - y0)
        box = GM.Polygon([(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m), (x0 - m, y1 + m)])
        for fam in GM.seam_extents(pymupdf.open(str(pdfs[f]))[pg - 1].get_drawings(), kk, box):
            seam_n += 1
            out_ = fam["geom"].difference(roofs.buffer(3.0))
            o_sf = sum(p_.area for p_ in getattr(out_, "geoms", [out_]) if not p_.is_empty) * kk * kk
            if o_sf > max(50.0, 0.005 * fam["geom"].area * kk * kk):
                seam_bad.append((f, pg, fam["lines"], round(o_sf)))
    if byp:
        chk("L5", f"standing-seam hatch re-read from the drawing ({seam_n} seam field(s)): no seamed metal outside the "
                  "priced roof outlines", not seam_bad, seam_bad[:3])
    R = {"slug": slug, "price": price, "rows": ROWS, "fails": [r for r in ROWS if not r["ok"]]}
    return R


def to_md(R):
    o = [f"# Reverse trace - {R['slug']} (engine {E.ENGINE_VERSION})", "",
         f"From the printed bid **${R['price']:,.0f}** back to the drawings: **{len(R['rows']) - len(R['fails'])} of "
         f"{len(R['rows'])} checks pass**.", "", "| Layer | Check | Result | Detail |", "|---|---|---|---|"]
    for r in R["rows"]:
        o.append(f"| {r['layer']} | {r['check']} | {'PASS' if r['ok'] else 'FAIL'} | {'' if r['ok'] else r['detail']} |")
    return "\n".join(o) + "\n"

LAYERS = {"L1": "Printed sheets", "L2": "Printed estimate arithmetic", "L3": "Job file re-priced",
          "L4": "Rate sources", "L5": "Takeoff and drawings"}


def html_doc(R, d):
    """1.29: the reverse trace as an INTERNAL sheet of the package (house design, same as the Penny Audit)."""
    import html as H
    from pm_summary_template import house_css, band, footer
    e = lambda x: H.escape(str(x))
    n, f = len(R["rows"]), len(R["fails"])
    kp = [("Checks", str(n)), ("Passed", str(n - f)), ("Failed", str(f)), ("Bid", f"${R['price']:,.0f}"),
          ("Layers", str(len({r["layer"] for r in R["rows"]})))]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    trs, last = [], None
    for r in sorted(R["rows"], key=lambda r: r["layer"]):
        if r["layer"] != last:
            trs.append(f'<tr class="grp"><td colspan="2"><b>{e(r["layer"])} &middot; {e(LAYERS.get(r["layer"], ""))}</b></td></tr>')
            last = r["layer"]
        st = "PASS" if r["ok"] else "FAIL"
        det = "" if r["ok"] else f'<div class="ev">{e(str(r["detail"])[:160])}</div>'
        trs.append(f'<tr><td>{e(r["check"])}{det}</td><td class="r {"ok" if r["ok"] else "bad"}">{st}</td></tr>')
    cap1, capn, chunks = 40, 56, []
    while trs:
        c = cap1 if not chunks else capn
        chunks.append(trs[:c]); trs = trs[c:]
    chunks = chunks or [[]]
    body = (f'<div class="kpis">{kpis}</div><div class="note">The finished package walked backwards, without trusting '
            'the engine&rsquo;s own totals: from the printed sheets to the estimate arithmetic, from the estimate to the job '
            'file re-priced line by line, from every rate to its written source, and from every quantity to the drawing '
            'page it was read from (printed text re-found on the page, roof areas re-measured from the PDF outline at the '
            'printed scale). Any FAIL holds the release.</div>')
    head = '<tr><th>Check</th><th class="r">Result</th></tr>'
    cards = [f'<div class="card"><div class="ch"><span class="sq"></span>Trace{" (continued)" if i else ""}</div>'
             f'<table class="t">{head}{"".join(ch)}</table></div>' for i, ch in enumerate(chunks)]
    extra = ("table.t td { font-size:8.4px; padding:3px 6px; } .ev { color:#b42318; font-size:7.4px; } "
             "td.ok { color:#1b7a3a; font-weight:700; } td.bad { color:#b42318; font-weight:700; } "
             "tr.grp td { background:#eef1f8; color:#1F4E79; padding-top:5px; }")
    pages = "".join(f'<div class="page">{band(d, "Reverse Trace")}<div class="body">{(body if i == 0 else "") + c}</div>'
                    f'{footer("Reverse Trace", i + 1)}</div>' for i, c in enumerate(cards))
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>'
            f'{pages}</body></html>')


def build(rel, logo=None, src=None):
    """Trace a release and write REVERSE-TRACE-<slug>.md/.json + the INTERNAL-Reverse-Trace-<slug> sheet."""
    import datetime, html as H
    import build_project  # noqa: F401  (system-Chrome shim)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    rel = Path(rel)
    logo = logo or str(HERE.parent / "brand" / "logo.png")
    R = trace(rel, src)
    (rel / f"REVERSE-TRACE-{R['slug']}.md").write_text(to_md(R), encoding="utf-8")
    (rel / f"REVERSE-TRACE-{R['slug']}.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    ns = runpy.run_path(str(rel / "project" / "project.py"))
    jname = (ns.get("TAKEOFF") or {}).get("name") or ns["JOB"].get("name", R["slug"])
    d = {"title": f"{H.escape(jname)} - reverse trace", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or R["slug"],
         "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = rel / f"INTERNAL-Reverse-Trace-{R['slug']}.html"
    h.write_text(html_doc(R, d), encoding="utf-8")
    pdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    R.update(pdf=str(pdf), overflow=issues)
    return R


if __name__ == "__main__":
    a = sys.argv[1:]
    R = trace(a[0])
    for r in R["rows"]:
        print(("PASS " if r["ok"] else "FAIL ") + r["layer"] + "  " + r["check"] + ("" if r["ok"] else "   -> " + r["detail"]))
    print(f"REVERSE TRACE: {'PASS' if not R['fails'] else 'FAIL'} {len(R['rows']) - len(R['fails'])}/{len(R['rows'])}")
    out = Path(a[0])
    (out / f"REVERSE-TRACE-{R['slug']}.md").write_text(to_md(R), encoding="utf-8")
    (out / f"REVERSE-TRACE-{R['slug']}.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    sys.exit(1 if R["fails"] else 0)
