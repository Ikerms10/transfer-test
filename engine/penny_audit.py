#!/usr/bin/env python3
"""penny_audit.py - 1.26 (Gaizka): an independent, to-the-penny audit of a released bid folder.

    python3 penny_audit.py <release_dir> [logo]        (new_job.py runs it on every release, before the package)

It does NOT trust the engine's own totals. It re-adds every line, re-runs the markup chain by hand, re-reads every
PDF and the Material List workbook, and checks that the same price, the same SOV, the same price-by-roof and the same
material total are printed on every sheet. Any FAIL holds the release (new_job status NOT RELEASED).

Output: INTERNAL-Penny-Audit-<slug>.pdf (+ .json with every check, its expected and found value).
After the package and zip exist, post_check() adds: package page count = sheets, zip files byte-identical to sheets.
"""
import datetime, hashlib, html, json, math, re, runpy, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOL = 0.005          # half a cent
FORBIDDEN_CLIENT = ("SEED", "seed", "margin", "Margin", "profit", "Profit", "OH&P", "calibrat", "AWAITING", "starter",
                    "INTERNAL", "markup", "Markup")


def _txt(pdf):
    return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout


def _pages(pdf):
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    m = re.search(r"Pages:\s+(\d+)", out)
    return int(m.group(1)) if m else 0


def _c(x):
    """Exact cents (integer) of a dollar float, half-up - the auditor's own arithmetic, no float drift."""
    return int(math.floor(round(x * 100, 6) + 0.5))


def _money(x, dec=2):
    return f"${x:,.{dec}f}"


class Audit:
    def __init__(self):
        self.rows = []

    def check(self, group, name, ok, expected="", found=""):
        self.rows.append({"group": group, "check": name, "status": "PASS" if ok else "FAIL",
                          "expected": str(expected), "found": str(found)})
        return ok

    @property
    def fails(self):
        return [r for r in self.rows if r["status"] == "FAIL"]


def find_slug(rel):
    b = sorted(Path(rel).glob("EST-Bid-*.pdf"))
    if not b:
        raise FileNotFoundError(f"no EST-Bid-*.pdf in {rel}")
    return b[0].stem.split("EST-Bid-")[-1]


def audit(rel):
    rel = Path(rel)
    slug = find_slug(rel)
    ppy = rel / "project" / "project.py"
    ns = runpy.run_path(str(ppy))
    import roofing_estimator as E
    J = ns["JOB"]
    e = E.estimate(J)
    A = Audit()
    P = e["price"]
    Pc = _c(P)

    # ---- A. estimate arithmetic, recomputed in integer cents -------------------------------------------------------
    g = "A Estimate arithmetic"
    bad = []
    for cat, item, q, unit, uc, amt in e["lines"]:
        want = _c(q * uc)
        if abs(want - _c(amt)) > 0:
            bad.append(f"{item}: {q} x {uc} = {want / 100:.2f}, line says {amt:.2f}")
    A.check(g, f"every line: printed qty x unit cost = amount ({len(e['lines'])} lines)", not bad, "0 differences",
            "; ".join(bad[:3]) or "0 differences")
    direct_c = sum(_c(l[5]) for l in e["lines"])
    A.check(g, "direct cost = sum of all lines", direct_c == _c(e["direct"]), _money(direct_c / 100), _money(e["direct"]))
    cats = {}
    for l in e["lines"]:
        cats[l[0]] = cats.get(l[0], 0) + _c(l[5])
    A.check(g, "each cost category = sum of its lines",
            all(cats.get(k, 0) == _c(v) for k, v in e["by_category"].items()) and sum(cats.values()) == direct_c,
            f"{len(cats)} categories = {_money(sum(cats.values()) / 100)}", f"{len(e['by_category'])} categories")
    if e.get("markup_model") == "ohp_on_cost":
        pl = [l for l in e["lines"] if l[0] == "Soft Cost" and l[1].startswith("Permit (")]
        base_c = direct_c - sum(_c(l[5]) for l in pl)
        ohp_c = _c(base_c / 100 * E.RATES["ohp_pct"])
        contract_c = base_c + ohp_c
        permit_c = _c(contract_c / 100 * E.RATES["permit_pct"])
        bond_c = _c((contract_c + permit_c) / 100 * E.RATES["bond_pct"]) if J.get("bond") else 0
        raw_c = contract_c + permit_c + bond_c
        A.check(g, f"OH&P {E.RATES['ohp_pct']:.0%} on cost before permit", ohp_c == _c(e["overhead"]),
                _money(ohp_c / 100), _money(e["overhead"]))
        A.check(g, f"permit line = {E.RATES['permit_pct']:.0%} of contract amount", len(pl) == 1 and permit_c == _c(pl[0][5]),
                _money(permit_c / 100), _money(pl[0][5]) if pl else "no permit line")
        A.check(g, "computed price = contract + permit + bond", raw_c == _c(e["price_raw"]), _money(raw_c / 100),
                _money(e["price_raw"]))
    else:
        raw_c = _c(e["cost"] + e["overhead"] + e["profit"] + e["bond"])
        A.check(g, "computed price = cost + overhead + profit + bond", raw_c == _c(e["price_raw"]), _money(raw_c / 100),
                _money(e["price_raw"]))
    rnd = J.get("round_to", 500)
    want_p = math.ceil(raw_c / 100 / rnd) * rnd
    A.check(g, f"bid = computed price rounded UP to the next ${rnd:,}", P == want_p and 0 <= P - raw_c / 100 < rnd,
            _money(want_p, 0), _money(P, 0))

    # ---- B. allocations: SOV and price by roof -----------------------------------------------------------------------
    g = "B Allocations"
    sov = E.to_sov(e)
    body = [r for r in sov if len(r) < 4]
    sov_c = sum(_c(float(r[2].replace("$", "").replace(",", ""))) for r in body)
    A.check(g, f"schedule of values ({len(body)} rows) adds to the bid", sov_c == Pc, _money(P), _money(sov_c / 100))
    bs = E.by_section(e, J)
    bs_c = sum(_c(x[2]) for x in bs)
    A.check(g, f"price by roof ({len(bs)} roofs) adds to the bid", bs_c == Pc, _money(P), _money(bs_c / 100))
    secs = {s.get("name", "Roof"): s for s in J["sections"]}

    # ---- C. every sheet prints the same numbers -----------------------------------------------------------------------
    g = "C Sheets agree"
    sheet = lambda pre: next(iter(sorted(rel.glob(f"{pre}{slug}.pdf"))), None)
    T = {}
    for pre in ("EST-Bid-", "EST-PM-Summary-", "EST-Material-List-", "INTERNAL-AI-Justification-",
                "INTERNAL-Finance-Dashboard-", "INTERNAL-Bid-vs-Actual-", "INTERNAL-Edge-vs-Takeoff-",
                "EST-Supplier-RFQ-", "INTERNAL-Please-Trace-", "INTERNAL-Project-Check-List-",
                "EST-Mismatch-Report-", "INTERNAL-Reverse-Trace-"):
        p = sheet(pre)
        if p:
            T[pre] = _txt(p)
    B = T.get("EST-Bid-", "")
    Ps = _money(P, 0)
    A.check(g, f"client bid prints the base bid {Ps}", Ps in B, Ps, "found" if Ps in B else "missing")
    miss = [r[0] for r in body if not re.search(re.escape(r[0]) + r"\s+" + re.escape(r[2]), B)]
    A.check(g, "client bid prints every SOV row with its exact amount", not miss, f"{len(body)} rows", miss or "all rows")
    miss = []
    for name, sq, amt in bs:
        s = secs.get(name) or {}
        psf = f"${amt / s['plan_sf']:,.2f}" if s.get("plan_sf") else None
        ok = any(x.strip().startswith(name) and f"${amt:,.0f}" in x and (not psf or psf in x) for x in B.splitlines())
        if not ok:
            miss.append(f"{name} {amt:,.0f} {psf}")
    A.check(g, "client bid price-by-roof rows: amount and $/SF (= amount / plan SF) as printed", not miss,
            f"{len(bs)} rows", miss or "all rows")
    A.check(g, "license numbers LICENSE-NO-1 and LICENSE-NO-2 on the client bid", "LICENSE-NO-1" in B and "LICENSE-NO-2" in B)
    hits = [w for w in FORBIDDEN_CLIENT if w in B]
    A.check(g, "no internal words on the client bid (seed, starter, awaiting, margin, profit, markup, internal)",
            not hits, "none", hits or "none")
    for pre, label in (("EST-PM-Summary-", "PM Summary"), ("INTERNAL-AI-Justification-", "AI Justification"),
                       ("INTERNAL-Finance-Dashboard-", "Finance Dashboard"), ("INTERNAL-Bid-vs-Actual-", "Bid vs Actual"),
                       ("INTERNAL-Edge-vs-Takeoff-", "Edge vs Takeoff"), ("INTERNAL-Reverse-Trace-", "Reverse Trace")):
        if pre in T:
            A.check(g, f"{label} prints the same bid {Ps}", Ps in T[pre], Ps, "found" if Ps in T[pre] else "missing")
    if "INTERNAL-AI-Justification-" in T:   # v2.2: the scope x category breakdown re-added independently, in cents
        cm = E.cost_matrix(e, J)
        cells = sum(_c(r[c]) for r in cm["rows"] for c in cm["cols"])
        A.check(g, "AI Justification G2 breakdown: every scope x category cell re-adds to the bid", cells == Pc,
                _money(P), _money(cells / 100))
        cats_ok = all(_c(sum(r[c] for r in cm["rows"])) == _c(e["by_category"][c]) for c in e["by_category"])
        A.check(g, "AI Justification G2 breakdown: category columns = estimate categories", cats_ok)
        tj_ = T["INTERNAL-AI-Justification-"]
        miss = [r["scope"] for r in cm["rows"] if _money(r["total"]) not in tj_]
        A.check(g, "AI Justification G2 prints each scope total", not miss, f"{len(cm['rows'])} scopes", miss or "all")
    rtj = next(iter(sorted(rel.glob(f"REVERSE-TRACE-{slug}.json"))), None)   # 1.29: the release gate's own record
    if rtj:
        rtr = json.loads(rtj.read_text())
        A.check(g, "reverse trace: every check passes (sheets -> estimate -> rates -> drawings)", not rtr["fails"],
                f"{len(rtr['rows'])} checks", f"{len(rtr['rows']) - len(rtr['fails'])} pass")
    PMt = T.get("EST-PM-Summary-", "")
    if PMt:
        miss = [n for n, sq, amt in bs if f"${amt:,.0f}" not in PMt]
        A.check(g, "PM Summary price-by-roof amounts = client bid", not miss, f"{len(bs)} roofs", miss or "all")
        A.check(g, "PM Summary total cost = engine direct cost", _money(e["direct"]) in PMt, _money(e["direct"]))
    mat = e["by_category"].get("Material", 0.0)
    for pre, label in (("EST-Material-List-", "Material List"), ("INTERNAL-Finance-Dashboard-", "Finance Dashboard"),
                       ("EST-PM-Summary-", "PM Summary")):
        if pre in T:
            A.check(g, f"{label} material total = estimate material {_money(mat)}", _money(mat) in T[pre], _money(mat))
    x = next(iter(sorted(rel.glob(f"EST-Material-List-{slug}.xlsx"))), None)
    if x:
        import openpyxl
        wb = openpyxl.load_workbook(str(x))
        ws = wb["Material List"]
        rows = [r for r in ws.iter_rows(values_only=True)]
        hdr = next(i for i, r in enumerate(rows) if r and r[0] == "Section")
        data = [r for r in rows[hdr + 1:] if r and r[0] and isinstance(r[8], (int, float))]
        xc = sum(_c(r[8]) for r in data)
        A.check(g, f"Material List workbook: {len(data)} rows add to the material total", xc == _c(mat), _money(mat),
                _money(xc / 100))
        bad = [r[1] for r in data if isinstance(r[5], (int, float)) and isinstance(r[7], (int, float))
               and abs(_c(r[5] * r[7]) - _c(r[8])) > 1]
        A.check(g, "Material List workbook: every row est. qty x unit cost = extended (within 1 cent)", not bad,
                "0 differences", bad[:3] or "0 differences")
        summ = [r for r in wb["Summary"].iter_rows(values_only=True)][1:]
        sc = sum(_c(r[1]) for r in summ if r[0] != "Material total")
        tot = next((r[1] for r in summ if r[0] == "Material total"), None)
        A.check(g, "Material List workbook summary groups add to its total = estimate material",
                sc == _c(mat) and tot is not None and _c(tot) == _c(mat), _money(mat), _money(sc / 100))
    cx = next(iter(sorted(rel.glob(f"INTERNAL-Takeoff-Export-{slug}.csv"))), None)
    tj = rel / "project" / "takeoff.json"
    if cx and tj.exists():   # 1.31: the export file = the takeoff, value for value
        import csv, takeoff_export as TX
        got = [(r["roof"], r["field"], float(r["value"])) for r in csv.DictReader(open(cx, encoding="utf-8"))]
        want = [(r["roof"], r["field"], float(r["value"])) for r in TX.rows(json.loads(tj.read_text()))]
        A.check(g, f"takeoff export file = the takeoff ({len(want)} quantities, value for value)", got == want,
                len(want), len(got) if got != want else len(got))
    md = next(iter(sorted(rel.glob(f"Internal-Estimate-{slug}.md"))), None)
    if md:
        t = md.read_text()
        A.check(g, "internal estimate (.md) prints the same bid", f"{P:,.2f}" in t or f"{P:,.0f}" in t, f"{P:,.2f}")
    RQ = T.get("EST-Supplier-RFQ-", "")
    if RQ:
        A.check(g, "supplier RFQ carries no prices", not re.search(r"\$\s?\d", RQ), "no $ amounts",
                re.findall(r"\$\s?[\d,.]+", RQ)[:3] or "none")

    # ---- D. rate status disclosed, never hidden ------------------------------------------------------------------------
    g = "D Rate status"
    import calibration_map as CM
    NP = CM.non_pa(e)
    for st, o in NP.items():
        for k in o["keys"]:
            A.check(g, f"{CM.SHORT[st]} rate {k} disclosed on the AI Justification",
                    k in T.get("INTERNAL-AI-Justification-", ""), k)
    np_tot = sum(o["total"] for o in NP.values())
    if "INTERNAL-Bid-vs-Actual-" in T and np_tot:
        A.check(g, "Bid vs Actual states the full direct cost on non-Company rates (material + labor lines)",
                _money(np_tot, 0) in T["INTERNAL-Bid-vs-Actual-"], _money(np_tot, 0))
    return {"slug": slug, "price": P, "price_raw": e["price_raw"], "direct": e["direct"], "rows": A.rows,
            "fails": A.fails, "nonpa": {CM.SHORT[k]: v for k, v in NP.items()}, "rates_version": e.get("rates_version")}


def post_check(rel, R):
    """After the package and zip are written: page count and byte identity. Appends to R['rows'] / R['fails']."""
    rel = Path(rel)
    slug = R["slug"]
    import package as PK
    S = PK.sheets(rel)
    pk = rel / f"INTERNAL-Bid-Package-{slug}.pdf"
    add = []
    if pk.exists():
        want = 1 + sum(_pages(f) for f, _, _ in S)
        got = _pages(pk)
        add.append(("E Package and zip", f"bid package = cover + every sheet ({len(S)} sheets)", got == want, want, got))
    z = rel / f"EST-Bid-{slug}.zip"
    if z.exists():
        diff = []
        with zipfile.ZipFile(z) as Z:
            for n in Z.namelist():
                base = n.split("/")[-1]
                base = re.sub(r"^\d\d .+? - ", "", base)
                src = rel / base
                if not src.exists() or hashlib.sha256(Z.read(n)).hexdigest() != hashlib.sha256(src.read_bytes()).hexdigest():
                    diff.append(n)
            cnt = len(Z.namelist())
        add.append(("E Package and zip", f"zip: all {cnt} files byte-identical to the released sheets", not diff, "0 differ",
                    diff[:3] or "0 differ"))
    for gname, name, ok, exp, found in add:
        r = {"group": gname, "check": name, "status": "PASS" if ok else "FAIL", "expected": str(exp), "found": str(found)}
        R["rows"].append(r)
        if not ok:
            R["fails"].append(r)
    (rel / f"INTERNAL-Penny-Audit-{slug}.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    return R


def html_doc(R, d, cap1=46, capn=60):
    from pm_summary_template import house_css, band, footer
    e = lambda s: html.escape(str(s))
    n, f = len(R["rows"]), len(R["fails"])
    kp = [("Checks", str(n)), ("Passed", str(n - f)), ("Failed", str(f)), ("Bid", _money(R["price"], 0)),
          ("Direct cost", _money(R["direct"]))]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    trs, last = [], None
    for r in R["rows"]:
        if r["group"] != last:
            trs.append(f'<tr class="grp"><td colspan="3"><b>{e(r["group"][2:])}</b></td></tr>')
            last = r["group"]
        st = r["status"]
        trs.append(f'<tr><td>{e(r["check"])}</td><td class="ev">{e(r["expected"])[:90]}</td>'
                   f'<td class="r {"ok" if st == "PASS" else "bad"}">{st}</td></tr>')
    # held its own release). Page 1 carries the KPI strip and the note, so it holds fewer rows.
    chunks = []   # v2.2: caps chosen by build() from the measured clearance (notes and long rows vary by job)
    while trs:
        c = cap1 if not chunks else capn
        chunks.append(trs[:c]); trs = trs[c:]
    chunks = chunks or [[]]
    np = R.get("nonpa") or {}
    npn = "; ".join(f"{k}: {_money(v['total'])} direct on {len(v['lines'])} line(s)" for k, v in np.items() if v["lines"])
    body = (f'<div class="kpis">{kpis}</div><div class="note">An independent re-check of this release. The auditor does not '
            'reuse the engine&rsquo;s totals: it re-adds every line in whole cents, re-runs the markup chain by hand, '
            're-reads every PDF and the Material List workbook, and checks that the same price, schedule of values, '
            'price by roof and material total are printed everywhere. Any FAIL holds the release. The package page count '
            'and the zip byte check run after this sheet is assembled and are recorded in the .json file.</div>'
            '')
    head = '<tr><th>Check</th><th>Expected</th><th class="r">Result</th></tr>'
    np_note = (f'<div class="note"><b>Not on Company data yet:</b> {e(npn)}. Listed line by line on the AI Justification.</div>'
               if npn else "")
    cards = [f'<div class="card"><div class="ch"><span class="sq"></span>Checks{" (continued)" if i else ""}</div>'
             f'<table class="t">{head}{"".join(ch)}</table>{np_note if i == len(chunks) - 1 else ""}</div>'
             for i, ch in enumerate(chunks)]
    extra = ("table.t td { font-size:8px; padding:2px 6px; } td.ev { color:#44506a; font-size:7.6px; } "
             "td.ok { color:#1b7a3a; font-weight:700; } td.bad { color:#b42318; font-weight:700; } "
             "tr.grp td { background:#eef1f8; color:#1F4E79; padding-top:5px; }")
    pages = "".join(f'<div class="page">{band(d, "Penny Audit")}<div class="body">{(body if i == 0 else "") + c}</div>'
                    f'{footer("Penny Audit", i + 1)}</div>' for i, c in enumerate(cards))
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>'
            f'{pages}</body></html>')


def build(rel, logo=None):
    import build_project  # noqa: F401  (system-Chrome shim)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    rel = Path(rel)
    logo = logo or str(HERE.parent / "brand" / "logo.png")
    R = audit(rel)
    ns = runpy.run_path(str(rel / "project" / "project.py"))
    jname = (ns.get("TAKEOFF") or {}).get("name") or ns["JOB"].get("name", R["slug"])
    d = {"title": f"{html.escape(jname)} - penny audit", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or R["slug"],
         "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = rel / f"INTERNAL-Penny-Audit-{R['slug']}.html"
    h.write_text(html_doc(R, d), encoding="utf-8")
    for c1, cn in ((46, 60), (42, 56), (38, 52), (34, 48), (30, 44)):   # v2.2: measure, then fit (never overflow)
        h.write_text(html_doc(R, d, c1, cn), encoding="utf-8")
        if not qa_pm(h)[1]:
            break
    pdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    (rel / f"INTERNAL-Penny-Audit-{R['slug']}.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    R.update(pdf=str(pdf), overflow=issues, pages=_pages(pdf))
    return R


if __name__ == "__main__":
    a = sys.argv[1:]
    R = build(a[0], a[1] if len(a) > 1 else None)
    R = post_check(a[0], R)
    for r in R["rows"]:
        print(f'{r["status"]}  {r["group"][:1]}  {r["check"]}' + ("" if r["status"] == "PASS" else f'  [exp {r["expected"]} | found {r["found"]}]'))
    print(f'PENNY AUDIT: {"PASS" if not R["fails"] else "FAIL"} {len(R["rows"]) - len(R["fails"])}/{len(R["rows"])}')
    sys.exit(1 if R["fails"] or R.get("overflow") else 0)
