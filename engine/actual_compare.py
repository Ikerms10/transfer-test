#!/usr/bin/env python3
"""actual_compare.py - v1.18 (Gaizka, Tuesday readiness): INTERNAL "Bid vs Company Actual" sheet.

    python3 actual_compare.py <project.py> <out_dir> --actual 500000 [--scopes metal=300000,roofing=200000] [--logo L]
    new_job.py ... --actual 500000 [--actual-scopes metal=300000,roofing=200000]

For a job Company already priced (won or lost): the engine's drawing-only price next to the company's real number, the gap in $ and %,
the same split by scope when the company's scope totals are given, and WHERE the gap most likely sits - ranked from the engine's
own numbers, never typed:
  1. measured / allowance quantities ranked by the dollars riding on each (trace_list.rows: price with vs without it),
  2. pitch sensitivity (+1/12) on sloped roofs,
Verdict bands follow AACE International Recommended Practice 18R-97 (Cost Estimate Classification): a Class 1
(bid / check) estimate is expected within -3%..-10% low and +3%..+15% high. |gap| <= 3% = "Match"; inside the Class 1
range = "Within bid-estimate range"; outside = "Investigate". The sheet never changes the bid.
"""
import argparse, datetime, html, re, runpy, sys
from pathlib import Path

import roofing_estimator as E

HERE = Path(__file__).resolve().parent
AACE = "AACE International RP 18R-97, Class 1 estimate: -3% to -10% low, +3% to +15% high"


def parse_scopes(s):
    """'metal=300000,roofing=200000' -> {'metal': 300000.0, 'roofing': 200000.0}. Scope names = roofing_estimator.scope_of."""
    out = {}
    for part in re.split(r"[;,]\s*(?=[A-Za-z])", s or ""):   # commas inside amounts stay ($300,000)
        if not part.strip():
            continue
        k, _, v = part.partition("=")
        k = k.strip().lower()
        k = {"membrane": "roofing", "sbs": "roofing", "smr": "metal", "ssmr": "metal"}.get(k, k)
        if k not in ("metal", "roofing"):
            raise ValueError(f"unknown scope '{k}' - use metal=... and/or roofing=...")
        out[k] = float(str(v).replace("$", "").replace(",", ""))
    return out


def verdict(gap_pct):
    if abs(gap_pct) <= 3.0:
        return "Match", "inside the tightest Class 1 band (+/-3%)"
    if -10.0 <= gap_pct <= 15.0:
        return "Within bid-estimate range", "inside the AACE Class 1 range (-10% to +15%)"
    return "Investigate", "outside the AACE Class 1 range - read the drivers below"


def scope_prices(JOB):
    """1.27 reverse audit: the bid's own split by scope (roofing_estimator.scope_split) - the same numbers the client bid
    prints as its price-by-roof subtotals, and they add up to the bid. Each scope carries its own job costs (Company prices
    metal and membrane as separate estimates); downspouts ride with metal as in the calibration job's recap."""
    est = E.estimate(JOB)
    return E.scope_split(est, JOB)


def seed_dollars(est):
    """Direct-cost dollars on lines priced with any rate that is not the company's yet (starter public price or awaiting Company
    data) - material AND labor lines (1.26: a labor line built on a placeholder production rate counts too)."""
    import calibration_map as C
    NP = C.non_pa(est)
    tot = E._r(sum(o["total"] for o in NP.values()))
    items = {}
    for o in NP.values():
        for k, v in o["keys"].items():
            items[k] = items.get(k, 0) + v
    return tot, sorted(items.items(), key=lambda x: -x[1])


def analyse(ns, actual, scopes=None, source=None, same_job=False):
    import trace_list as TL
    JOB = ns["JOB"]
    est = E.estimate(JOB)
    gap = est["price"] - actual
    pct = gap / actual * 100
    v, vwhy = verdict(pct)
    rows, base = TL.rows(ns)
    sc = []
    if scopes:
        ours = scope_prices(JOB)
        for k, a in scopes.items():
            o = ours.get(k, 0.0)
            sc.append({"scope": k, "ours": o, "actual": a, "gap": o - a, "pct": (o - a) / a * 100 if a else None})
    sd, sitems = seed_dollars(est)
    drivers = [r for r in rows if r["usd"]][:8]
    return {"est": est, "actual": actual, "gap": gap, "pct": pct, "verdict": v, "verdict_why": vwhy, "scopes": sc,
            "drivers": drivers, "seed_direct": sd, "seed_items": sitems, "rfis": len((ns.get("TAKEOFF") or {}).get("rfis", [])),
            "source": source, "same_job": bool(same_job)}


def html_doc(A, d):
    from pm_summary_template import house_css, band, footer
    e = lambda s: html.escape(str(s))
    m = lambda x: f"${x:,.0f}"
    sg = lambda x: ("+" if x > 0 else "&minus;" if x < 0 else "") + f"${abs(x):,.0f}"
    pc = lambda x: "-" if x is None else ("+" if x > 0 else "&minus;" if x < 0 else "") + f"{abs(x):.1f}%"
    est = A["est"]
    kp = [("Engine price (drawings only)", m(est["price"])), ("Company actual", m(A["actual"])),
          ("Gap", sg(A["gap"])), ("Gap %", pc(A["pct"])), ("Verdict", e(A["verdict"]))]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    parts = [f'<div class="kpis">{kpis}</div>',
             f'<div class="note">{e(A["verdict"])}: {e(A["verdict_why"])}. Bands: {e(AACE)}. The engine priced only what '
             'the drawings and specs document, on Company rates; the gap is what the drawings do not show or what Company '
             'priced differently. This sheet never changes the bid.</div>']
    # v1.24: what this test proves, stated up front (honesty: a rate table calibrated on this job is not a blind price test)
    if A.get("source") or A.get("same_job"):
        t = []
        if A.get("source"):
            t.append(f'<b>Company actual:</b> {e(A["source"])}.')
        t.append('<b>Quantities:</b> read by the engine from the drawings alone (Company&rsquo;s takeoff was not used).')
        if A.get("same_job"):
            t.append('<b>Rates:</b> Company&rsquo;s own unit costs, calibrated from this job&rsquo;s recap - so this compares '
                     '<b>the takeoff</b>, not the rates. A blind price test needs a job the rates were not built from.')
        else:
            t.append(f'<b>Rates:</b> engine rate table {e(est.get("rates_version"))}.')
        parts.insert(1, '<div class="note" style="border-left:3px solid #E0A526;padding-left:8px">' + " ".join(t) + '</div>')
    if A["scopes"]:
        tr = "".join(f'<tr><td class="b">{e(s["scope"].title())}</td><td class="r">{m(s["ours"])}</td>'
                     f'<td class="r">{m(s["actual"])}</td><td class="r">{sg(s["gap"])}</td><td class="r">{pc(s["pct"])}</td></tr>'
                     for s in A["scopes"])
        parts.append('<div class="card"><div class="ch"><span class="sq"></span>By scope</div><table class="t">'
                     '<tr><th>Scope</th><th class="r">Engine</th><th class="r">Company actual</th><th class="r">Gap</th>'
                     f'<th class="r">Gap %</th></tr>{tr}</table><div class="note">Each scope priced on its own (own job '
                     'costs, same markup); the scopes add up to the bid and match the bid&rsquo;s price-by-roof subtotals.</div></div>')
    if A["drivers"]:
        n = lambda x: f"{x:,.1f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) and not isinstance(x, bool) else ("-" if x is None else str(x))
        tr = "".join(f'<tr><td class="r">{i}</td><td>{e(r["roof"])}</td><td class="b">{e(r["label"])}</td>'
                     f'<td class="r">{e(n(r["value"]))} {e(r["unit"])}</td><td>{e(r["conf"])} / {e(r["basis"])}</td>'
                     f'<td>{e(r["where"])}</td><td class="r">{m(r["usd"])}</td></tr>' for i, r in enumerate(A["drivers"], 1))
        parts.append('<div class="card"><div class="ch"><span class="sq"></span>Where the gap most likely sits</div>'
                     '<table class="t"><tr><th class="r">#</th><th>Roof</th><th>Item</th><th class="r">Engine qty</th>'
                     f'<th>Confidence / basis</th><th>Sheet</th><th class="r">$ riding</th></tr>{tr}</table>'
                     '<div class="note">Quantities the engine measured, counted or allowed (not printed on the drawings), '
                     'ranked by dollars riding on each: engine price with vs without it. Pitch rows = change for +1/12. '
                     'Compare these first with Company&rsquo;s takeoff.</div>'
                     + (lambda tot: f'<div class="note"><b>Gap coverage:</b> these items carry {m(tot)} together against a '
                        f'{m(abs(A["gap"]))} gap. '
                        + ('A quantity check alone can close it.' if tot >= abs(A["gap"]) else
                           'The rest sits outside the measured quantities: scope Company priced that the documents do not show, '
                           'rates (see starter rates below), or Company&rsquo;s job-specific costs and markup - compare their '
                           'estimate line by line.') + '</div>')(sum(r["usd"] or 0 for r in A["drivers"] if r["key"] != "slope"))
                     + '</div>')
    if A["seed_direct"]:
        from material_list import SPEC
        lab = lambda k: (SPEC.get(k.split(".", 1)[-1]) or SPEC.get(k) or k) + (" - install production rate" if k.startswith("prod.") else "")
        import calibration_map as C
        tr = "".join(f'<tr><td>{e(lab(k))}</td><td>{e(k)}</td><td>{e(C.SHORT[C.status(k)[0]])}</td><td class="r">{m(v)}</td></tr>'
                     for k, v in A["seed_items"][:8])
        parts.append('<div class="card"><div class="ch"><span class="sq"></span>Priced on rates that are not Company&rsquo;s yet</div>'
                     f'<table class="t"><tr><th>Item</th><th>Rate</th><th>Status</th><th class="r">Direct cost</th></tr>{tr}</table>'
                     f'<div class="note">{m(A["seed_direct"])} of direct cost (material and labor lines) uses a starter public '
                     'price or a placeholder awaiting Company data. Replace with Company numbers or supplier quotes before '
                     'relying on the comparison.</div></div>')
    parts.append(f'<div class="note">Open RFIs on this takeoff: {A["rfis"]}. Engine rates: {e(est.get("rates_version"))}.</div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}</style></head><body>'
            f'<div class="page">{band(d, "Bid vs Actual")}<div class="body">{"".join(parts)}</div>'
            f'{footer("Bid vs Actual", 1)}</div></body></html>')


def build(project_py, out_dir, actual, scopes=None, logo=None, source=None, same_job=False):
    import build_project  # noqa: F401  (system-Chrome shim)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    logo = logo or str(HERE.parent / "brand" / "logo.png")
    ns = runpy.run_path(str(project_py))
    slug = ns.get("SLUG") or ns["JOB"].get("name", "Job")
    jname = (ns.get("TAKEOFF") or {}).get("name") or ns["JOB"].get("name", slug)
    A = analyse(ns, float(actual), scopes, source, same_job)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    d = {"title": f"{html.escape(jname)} - engine vs Company bid result", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or slug, "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = out / f"INTERNAL-Bid-vs-Actual-{slug}.html"
    h.write_text(html_doc(A, d), encoding="utf-8")
    pdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    return {"pdf": pdf, "html": h, "A": A, "overflow": issues, "clearance": clear}


def main(argv=None):
    ap = argparse.ArgumentParser(description="INTERNAL Bid vs Company Actual sheet")
    ap.add_argument("project_py"); ap.add_argument("out_dir")
    ap.add_argument("--actual", required=True); ap.add_argument("--scopes"); ap.add_argument("--logo")
    a = ap.parse_args(argv)
    r = build(a.project_py, a.out_dir, float(str(a.actual).replace("$", "").replace(",", "")), parse_scopes(a.scopes), a.logo)
    A = r["A"]
    print(f"engine ${A['est']['price']:,.0f} vs actual ${A['actual']:,.0f}: {A['gap']:+,.0f} ({A['pct']:+.1f}%) -> {A['verdict']}")
    for s in A["scopes"]:
        print(f"  {s['scope']:8} ${s['ours']:,.0f} vs ${s['actual']:,.0f} ({s['pct']:+.1f}%)")
    print("sheet:", r["pdf"], "| overflow:", r["overflow"] or "none")
    return 1 if r["overflow"] else 0


if __name__ == "__main__":
    sys.exit(main())
