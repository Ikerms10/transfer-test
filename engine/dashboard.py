#!/usr/bin/env python3
"""
====================================================================================================
INTERNAL ONLY - never attachable to a client bid (build_project content QA blocks it).

    from dashboard import dashboard_data, build_dashboard, tracker_rows, build_tracker_xlsx
    D = dashboard_data(est, job, ml, meta, status)          # every number from the estimate / material list
    build_dashboard(D, out_pdf, logo)                       # branded PDF + HTML (shared house design)
    T = tracker_rows(est, ml, tracker_json)                 # job handoff: budget by cost code + actuals
    build_tracker_xlsx(T, meta, out_xlsx)

Cost tracker definitions (verified independently in qa_suite F-tests):
    Earned        = Budget x % complete
    Cost variance = Earned - Actual                (+ = under budget so far)
    Projected     = Actual + Budget x (1 - % complete)
    Variance @ completion = Budget - Projected     (+ = under budget at the end)
    Retainage     = Billed to date x retainage %;  Net billed = Billed - Retainage
    Uncommitted   = Budget - Committed
Budget = estimate COST (direct + contingency) by cost code; overhead and profit are not cost codes.
"""
import html
import json
from pathlib import Path

import roofing_estimator as E
from material_list import GROUP

# Chart colors: brand blue / gold stepped into the validated band (dataviz validate_palette.js: all checks PASS on
# white). Budget = blue, actual = gold. Single-series charts use the blue only (no legend).
BLUE, GOLD, BAND, GRID, INK, MUTED = "#1F4E79", "#C69A00", "#EEF0F8", "#E3E6EF", "#0B1340", "#8890A6"   # v1.17c design system
INTERNAL = "INTERNAL &mdash; NOT FOR CLIENT"


def _m(x):
    return f"-${-x:,.0f}" if round(x) < 0 else f"${x:,.0f}"


# ============================================================================ data (one source: est + ml)
def dashboard_data(est, job, ml, meta, status=None, references=None, tracker=None):
    if references is None:
        from references import REFERENCES as references
    br = [(k, v) for k, v in est["by_category"].items()]
    if est.get("markup_model") == "ohp_on_cost":   
        br.append((f"OH & Profit {est['ohp_pct']:.0%}", est["overhead"]))
    else:
        br += [("Contingency", est["contingency"]), ("Overhead", est["overhead"]), ("Profit", est["profit"])]
    if est["bond"]:
        br.append(("Bond", est["bond"]))
    rnd = round(est["price"] - est["price_raw"], 2)
    if rnd:
        br.append(("Rounding to bid", rnd))
    secs = []
    sysof = {s.get("name", "Roof"): s for s in job["sections"]}
    for n, sq, amt in E.by_section(est, job):
        s = sysof[n]
        sf = s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25))
        fam = E.BAND_OF.get(s["system"], "low-slope")
        band = E.SANITY_BANDS.get(fam) if fam else None
        refs = [r["per_sf"] for r in references if E.BAND_OF.get(r["system"], "low-slope") == fam]
        secs.append({"name": n, "system": s["system"], "sf": sf, "sq": sq, "price": amt, "per_sf": amt / sf,
                     "band": band, "family": fam, "ref_avg": sum(refs) / len(refs) if refs else None, "refs": len(refs)})
    D = {"meta": meta, "price": est["price"], "cost": est["cost"], "direct": est["direct"],
         "breakdown": br, "material": est["by_category"].get("Material", 0.0), "ml_total": ml["total"],
         "margin_pct": est["margin_on_price"], "markup_pct": round((est["price"] - est["cost"]) / est["cost"] * 100, 2),
         "oh_profit": est["overhead"] + est["profit"] + est["bond"],
         "per_sf": est["per_sf"], "per_sq": est["per_sq"], "roof_sf": est["roof_sf"], "roof_sq": est["roof_sq"],
         "sections": secs, "seed": est["seed_rates"], "seed_keys": sorted(est.get("seed_keys") or []),
         "nonpa": __import__("calibration_map").disclosure(est),
         "rates_version": est.get("rates_version", ""), "status": status or {}, "references": len(references),
         "tracker": tracker}
    return D


# ============================================================================ SVG charts (thin bars, one axis, labels)
def hbars(rows, color=BLUE, width=330, fmt=_m, band=None, refline=None, unit_fmt=None):
    """Horizontal bars from one baseline. rows: [(label, value)]; band: (lo, hi) shaded range; refline: [(label, x)]."""
    rows = [(l, v) for l, v in rows]
    vmax = max([v for _, v in rows] + ([band[1]] if band else []) + [x for _, x in (refline or [])] + [1e-9]) * 1.08
    lab_w, bar_h, gap = 112, 14, 9
    plot_w = width - lab_w - 62
    h = len(rows) * (bar_h + gap) + 8
    x = lambda v: lab_w + plot_w * max(v, 0) / vmax
    out = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img" xmlns="http://www.w3.org/2000/svg" '
           f'style="font-family:Inter,Helvetica,Arial,sans-serif">']
    if band:
        out.append(f'<rect x="{x(band[0]):.1f}" y="0" width="{x(band[1]) - x(band[0]):.1f}" height="{h - 4}" fill="{BAND}">'
                   f'<title>Sanity band {fmt(band[0])} - {fmt(band[1])}</title></rect>')
    out.append(f'<line x1="{lab_w}" y1="0" x2="{lab_w}" y2="{h - 4}" stroke="{GRID}" stroke-width="1"/>')
    for i, (l, v) in enumerate(rows):
        y = 4 + i * (bar_h + gap)
        w = max(x(v) - lab_w, 1)
        r = min(4, w / 2)
        out.append(f'<text x="{lab_w - 6}" y="{y + bar_h - 3}" font-size="8.5" fill="{INK}" text-anchor="end">'
                   f'{html.escape(l[:22])}</text>')
        out.append(f'<path d="M{lab_w},{y} h{w - r} a{r},{r} 0 0 1 {r},{r} v{bar_h - 2 * r} a{r},{r} 0 0 1 -{r},{r} h-{w - r} z" '
                   f'fill="{color}"><title>{html.escape(l)}: {fmt(v)}</title></path>')
        out.append(f'<text x="{lab_w + w + 4}" y="{y + bar_h - 3}" font-size="8.5" fill="{INK}">{fmt(v)}</text>')
    for lab, xv in refline or []:
        out.append(f'<line x1="{x(xv):.1f}" y1="0" x2="{x(xv):.1f}" y2="{h - 4}" stroke="{INK}" stroke-width="1"/>'
                   f'<text x="{x(xv) + 2:.1f}" y="{h - 1}" font-size="7" fill="{MUTED}">{html.escape(lab)}</text>')
    out.append("</svg>")
    return "".join(out)


def bva_chart(rows, width=760):
    """Budget vs actual per cost code: paired bars (budget blue, actual gold), legend + table below."""
    vmax = max([max(r["budget"], r["actual"]) for r in rows] + [1e-9]) * 1.1
    lab_w, bh, gap = 150, 10, 10
    plot_w = width - lab_w - 70
    h = len(rows) * (2 * bh + 2 + gap) + 22
    x = lambda v: plot_w * max(v, 0) / vmax
    o = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img" xmlns="http://www.w3.org/2000/svg" '
         f'style="font-family:Inter,Helvetica,Arial,sans-serif">',
         f'<rect x="{lab_w}" y="2" width="12" height="10" rx="2" fill="{BLUE}"/><text x="{lab_w + 16}" y="10.5" font-size="10.5" fill="{INK}">Budget</text>'
         f'<rect x="{lab_w + 80}" y="2" width="12" height="10" rx="2" fill="{GOLD}"/><text x="{lab_w + 96}" y="10.5" font-size="10.5" fill="{INK}">Actual to date</text>',
         f'<line x1="{lab_w}" y1="16" x2="{lab_w}" y2="{h}" stroke="{GRID}" stroke-width="1"/>']
    for i, r in enumerate(rows):
        y = 18 + i * (2 * bh + 2 + gap)
        o.append(f'<text x="{lab_w - 6}" y="{y + bh + 3}" font-size="10.5" fill="{INK}" text-anchor="end">{html.escape(r["code"][:26])}</text>')
        for j, (k, c) in enumerate((("budget", BLUE), ("actual", GOLD))):
            w = max(x(r[k]), 1); rr = min(3, w / 2); yy = y + j * (bh + 2)
            o.append(f'<path d="M{lab_w},{yy} h{w - rr} a{rr},{rr} 0 0 1 {rr},{rr} v{bh - 2 * rr} a{rr},{rr} 0 0 1 -{rr},{rr} h-{w - rr} z" '
                     f'fill="{c}"><title>{html.escape(r["code"])} {k}: {_m(r[k])}</title></path>')
        o.append(f'<text x="{lab_w + x(max(r["budget"], r["actual"])) + 4}" y="{y + bh + 3}" font-size="9.5" fill="{INK}">'
                 f'{_m(r["budget"])} / {_m(r["actual"])}</text>')
    o.append("</svg>")
    return "".join(o)


# ============================================================================ job cost tracker (handoff)
def cost_codes(est, ml):
    """Budget by cost code = estimate cost. Material split by material-list group; other categories one code each."""
    codes = []
    for g, v in ml["groups"].items():
        codes.append((f"01-MAT-{g.upper()}", f"Material - {GROUP.get(g, g)}", v))
    order = [("02-LABOR", "Labor", "Labor"), ("03-EQUIP", "Equipment", "Equipment"), ("04-GC", "General conditions", "General Cond."),
             ("05-SUB", "Subcontracts", "Subcontract"), ("06-SOFT", "Soft costs (permit, warranty)", "Soft Cost")]
    for c, d, k in order:
        if est["by_category"].get(k):
            codes.append((c, d, est["by_category"][k]))
    if est["contingency"] or est.get("markup_model") != "ohp_on_cost":
        codes.append(("07-CONT", "Contingency", est["contingency"]))
    return codes


def tracker_rows(est, ml, tj):
    """tj = tracker.json: {"status", "retainage_pct", "lines": {code: {committed, actual, pct, billed}}}"""
    rp = tj.get("retainage_pct", 0.0)
    rows = []
    for code, desc, bud in cost_codes(est, ml):
        L = tj.get("lines", {}).get(code, {})
        com, act, pct, bil = (float(L.get(k, 0.0)) for k in ("committed", "actual", "pct", "billed"))
        earned = round(bud * pct, 2)
        proj = round(act + bud * (1 - pct), 2)
        ret = round(bil * rp, 2)
        rows.append({"code": code, "desc": desc, "budget": round(bud, 2), "committed": com, "actual": act, "pct": pct,
                     "earned": earned, "cost_var": round(earned - act, 2), "projected": proj,
                     "var_at_completion": round(bud - proj, 2), "billed": bil, "retainage": ret,
                     "net_billed": round(bil - ret, 2), "uncommitted": round(bud - com, 2)})
    tot = {k: round(sum(r[k] for r in rows), 2) for k in rows[0] if k not in ("code", "desc", "pct")}
    tot["pct"] = round(tot["earned"] / tot["budget"], 4) if tot["budget"] else 0.0
    return {"rows": rows, "total": tot, "status": tj.get("status", ""), "retainage_pct": rp,
            "contract": est["price"]}


def build_tracker_xlsx(T, meta, out_path):
    """Spreadsheet the PM keeps: values in, formulas for every derived column (live in Excel)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.chart import BarChart, Reference
    from proposal_template import C
    wb = Workbook(); ws = wb.active; ws.title = "Cost Tracker"
    ws["A1"] = "Example Roofing Co. - Job Cost Tracker (INTERNAL - NOT FOR CLIENT)"
    ws["A1"].font = Font(bold=True, size=13, color=C["navy"].lstrip("#"))
    ws["A2"] = f"{meta['title']} - {meta['client_name']} - Proposal No. {meta['proposal_no']} - contract {_m(T['contract'])}"
    ws["A3"] = (f"Status: {T['status']}" if T["status"] else "Status: live job") + \
        f" - retainage {T['retainage_pct']:.0%} - budget = estimate cost (direct + contingency) by cost code"
    ws["A3"].font = Font(bold=True, color="B42318" if "TEST" in T["status"] else "1B2540")
    hdr = ["Cost code", "Description", "Budget", "Committed", "Actual to date", "% complete", "Earned", "Cost variance",
           "Projected at completion", "Variance at completion", "Billed to date", "Retainage", "Net billed", "Uncommitted"]
    ws.append([]); ws.append(hdr)
    hr = ws.max_row
    for c in ws[hr]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor=C["navy"].lstrip("#"))
        c.alignment = Alignment(wrap_text=True, vertical="center")
    rp = T["retainage_pct"]
    for r in T["rows"]:
        i = ws.max_row + 1
        ws.append([r["code"], r["desc"], r["budget"], r["committed"], r["actual"], r["pct"],
                   f"=C{i}*F{i}", f"=G{i}-E{i}", f"=E{i}+C{i}*(1-F{i})", f"=C{i}-I{i}", r["billed"],
                   f"=K{i}*{rp}", f"=K{i}-L{i}", f"=C{i}-D{i}"])
    first, last = hr + 1, ws.max_row
    t = last + 1
    ws.append(["TOTAL", ""] + [f"=SUM({col}{first}:{col}{last})" for col in "CDE"] + [f"=IF(C{t}=0,0,G{t}/C{t})"]
              + [f"=SUM({col}{first}:{col}{last})" for col in "GHIJKLMN"])
    for c in ws[t]:
        c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=first, max_row=t):
        for c in row[2:]:
            c.number_format = '"$"#,##0.00'
        row[5].number_format = "0.0%"
    for col, w in zip("ABCDEFGHIJKLMN", (16, 34, 13, 13, 13, 10, 13, 13, 15, 15, 13, 12, 13, 13)):
        ws.column_dimensions[col].width = w
    ch = BarChart(); ch.type = "bar"; ch.title = "Budget vs actual"; ch.style = 10
    ch.add_data(Reference(ws, min_col=3, min_row=hr, max_row=last), titles_from_data=True)
    ch.add_data(Reference(ws, min_col=5, min_row=hr, max_row=last), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=first, max_row=last))
    ch.series[0].graphicalProperties.solidFill = BLUE.lstrip("#")
    ch.series[1].graphicalProperties.solidFill = GOLD.lstrip("#")
    ch.height, ch.width = 9, 18
    ws.add_chart(ch, f"B{t + 3}")
    wb.save(out_path)
    return out_path


# ============================================================================ dashboard HTML / PDF
def build_html(D, logo_uri):
    from pm_summary_template import house_css, band, footer
    d = dict(D["meta"]); d["_logo"] = logo_uri
    st = D["status"]
    kp = [(_m(D["price"]), "Bid price"), (_m(D["cost"]), "Total cost"), (f"{D['margin_pct']:.1f}%", "OH + profit / price"),
          (f"{D['markup_pct']:.1f}%", "Markup on cost"), (f"${D['per_sf']:.2f}", "Per SF on slope"), (f"${D['per_sq']:,.0f}", "Per square")]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{l}</div></div>' for v, l in kp)
    sk = D.get("seed_keys") or []
    seed = ("" if not D["seed"] else
            ('<div class="seed"><b>Rate status:</b> Company rates (' + D["rates_version"] + f') except {len(sk)} rate(s) '
             'not on Company data yet - ' + html.escape(D.get("nonpa") or ", ".join(sk)) + '.</div>')
            if sk and str(D.get("rates_version", "")).startswith("pa-") else
            '<div class="seed"><b>Calibration warning:</b> every number is computed from SEED rates, not Company cost data.</div>')
    brk = hbars(D["breakdown"], width=330)
    brk_tab = "".join(f'<tr><td>{html.escape(k)}</td><td class="r">${v:,.2f}</td></tr>' for k, v in D["breakdown"])
    brk_tab += f'<tr class="tot"><td>Bid price (= estimate)</td><td class="r">${D["price"]:,.2f}</td></tr>'
    sec = hbars([(s["name"], s["price"]) for s in D["sections"]], width=330)
    psf = []
    if len(D["sections"]) > 5:   # v2.0: 6+ roofs - one compact chart, bands in one line (keeps page 1 on one page)
        psf.append(hbars([(s["name"], s["per_sf"]) for s in D["sections"]], width=330, fmt=lambda v: f"${v:.2f}"))
        bl = [f'{html.escape(s["name"].split()[0])} {"$%.2f&ndash;%.2f" % tuple(s["band"]) if s["band"] else "no band"}'
              for s in D["sections"]]
        psf.append(f'<div class="sm2">Public bands /SF: {" &middot; ".join(bl)}'
                   + ("" if any(s["ref_avg"] for s in D["sections"]) else " &middot; no Company reference jobs") + "</div>")
    for s in ([] if len(D["sections"]) > 5 else D["sections"]):
        b = s["band"]
        psf.append(f'<div class="sm2"><b>{html.escape(s["name"])}</b> &middot; {html.escape(s["system"])} &middot; '
                   + (f'band ${b[0]:.2f}&ndash;{b[1]:.2f}/SF' if b else "no sourced band yet")
                   + (f' &middot; Company ref avg ${s["ref_avg"]:.2f}/SF ({s["refs"]} job)' if s["ref_avg"] else " &middot; no Company reference jobs")
                   + "</div>" + hbars([("$/SF", s["per_sf"])], width=330, fmt=lambda v: f"${v:.2f}", band=b,
                                       refline=[("Company ref", s["ref_avg"])] if s["ref_avg"] else None))
    stat_rows = "".join(f'<tr><td class="fl">{html.escape(k)}</td><td class="fv">{v}</td></tr>' for k, v in st.items())
    p1 = (f'<div class="kpis">{kpis}</div>{seed}'
          f'<div class="two"><div class="card"><div class="ch"><span class="sq"></span>Cost breakdown to bid price</div>{brk}'
          f'<table class="bud">{brk_tab}</table></div>'
          f'<div class="card"><div class="ch"><span class="sq"></span>Price per roof section</div>{sec}'
          f'<div class="ch" style="margin-top:12px"><span class="sq"></span>$/SF on slope vs public band and Company references</div>{"".join(psf)}'
          f'<div class="note">$/square: ${D["per_sq"]:,.0f} on {D["roof_sq"]:,.1f} sq. Material total ${D["ml_total"]:,.2f} = Material List. '
          f'{"No Company reference jobs loaded yet." if not D["references"] else ""}</div></div></div>'
          f'<div class="card"><div class="ch"><span class="sq"></span>Bid status</div><table class="f">{stat_rows}</table></div>')
    pages = [p1]
    T = D.get("tracker")
    if T:
        rows = "".join(f'<tr><td class="b">{r["code"]}</td><td class="r">${r["budget"]:,.0f}</td><td class="r">${r["committed"]:,.0f}</td>'
                       f'<td class="r">${r["actual"]:,.0f}</td><td class="r">{r["pct"]:.0%}</td><td class="r">{_m(r["cost_var"])}</td>'
                       f'<td class="r">{_m(r["var_at_completion"])}</td><td class="r">${r["billed"]:,.0f}</td><td class="r">${r["retainage"]:,.0f}</td></tr>'
                       for r in T["rows"])
        t = T["total"]
        rows += (f'<tr class="tot"><td>TOTAL</td><td class="r">${t["budget"]:,.0f}</td><td class="r">${t["committed"]:,.0f}</td>'
                 f'<td class="r">${t["actual"]:,.0f}</td><td class="r">{t["pct"]:.0%}</td><td class="r">{_m(t["cost_var"])}</td>'
                 f'<td class="r">{_m(t["var_at_completion"])}</td><td class="r">${t["billed"]:,.0f}</td><td class="r">${t["retainage"]:,.0f}</td></tr>')
        test = (f'<div class="seed"><b>TEST DATA:</b> {html.escape(T["status"])}</div>'
                if "TEST" in T["status"] else "")
        tk = [(_m(t["budget"]), "Budget (cost)"), (_m(t["actual"]), "Actual to date"), (f"{t['pct']:.0%}", "Complete (earned)"),
              (_m(t["cost_var"]), "Cost variance"), (_m(t["var_at_completion"]), "Variance @ completion"), (_m(t["billed"]), "Billed to date")]
        tkp = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{l}</div></div>' for v, l in tk)
        pages.append(f'<div class="kpis">{tkp}</div>{test}<div class="card"><div class="ch"><span class="sq"></span>Budget vs actual by cost code</div>'
                     f'<div style="max-width:640px">{bva_chart(T["rows"])}</div></div><div class="card"><div class="ch"><span class="sq"></span>Job cost tracker</div>'
                     f'<table class="t tr"><tr><th>Code</th><th class="r">Budget</th><th class="r">Committed</th><th class="r">Actual</th>'
                     f'<th class="r">% compl.</th><th class="r">Cost var.</th><th class="r">Var. @ compl.</th><th class="r">Billed</th>'
                     f'<th class="r">Retainage</th></tr>{rows}</table>'
                     f'<div class="note">Earned = budget &times; % complete; cost variance = earned &minus; actual; projected = actual + '
                     f'budget &times; (1 &minus; %); retainage = billed &times; {T["retainage_pct"]:.0%}. Budget = estimate cost; '
                     f'contract ${T["contract"]:,.2f}.</div></div>')
    out = [f'<div class="page">{band(d, "Finance Dashboard", chip=INTERNAL)}<div class="body">{p}</div>'
           f'{footer("Finance Dashboard", i)}</div>' for i, p in enumerate(pages, 1)]
    extra = (".sm2 { font-size:8.2px; color:#33415c; margin-top:6px; } .tr td, .tr th { font-size:8px !important; padding:3.5px 5px !important; }"
             " table.f tr { display:table-row; width:auto; }")
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>INTERNAL Finance Dashboard</title>'
            f'<style>{house_css()}{extra}</style></head><body>{"".join(out)}</body></html>')


def build_dashboard(D, out_pdf, logo_path):
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    out_pdf = Path(out_pdf)
    h = out_pdf.with_suffix(".html")
    h.write_text(build_html(D, _logo_uri(logo_path)), encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(out_pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    return out_pdf, h


def load_tracker(proj):
    p = Path(proj).resolve().parent / "tracker.json"
    return json.loads(p.read_text()) if p.exists() else None


def dashboard_qa(D, est, ml, pdf=None, T=None):
    """Build-time checks (qa_suite F-tests re-verify independently): every dashboard number = estimate / material list,
    INTERNAL on every page, tracker budget = estimate cost."""
    f = []
    if abs(sum(v for _, v in D["breakdown"]) - est["price"]) > 0.01:
        f.append(f"dashboard breakdown {sum(v for _, v in D['breakdown']):.2f} != price {est['price']:.2f}")
    if abs(D["ml_total"] - est["by_category"]["Material"]) > 0.005 or abs(D["material"] - ml["total"]) > 0.005:
        f.append("dashboard material != estimate material != material list")
    if abs(sum(s["price"] for s in D["sections"]) - est["price"]) > 1.0:
        f.append("dashboard section prices do not sum to the bid price")
    if T:
        if abs(T["total"]["budget"] - est["cost"]) > 0.01:
            f.append(f"tracker budget {T['total']['budget']} != estimate cost {est['cost']}")
    if pdf:
        import pymupdf
        with pymupdf.open(str(pdf)) as doc:
            for i, pg in enumerate(doc, 1):
                if "INTERNAL" not in pg.get_text().upper():
                    f.append(f"finance dashboard page {i} not marked INTERNAL")
            if T and len(doc) < 2:
                f.append("tracker exists but dashboard has no budget-vs-actual page")
    return f
