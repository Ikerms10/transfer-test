#!/usr/bin/env python3
"""
=========================================================================================
Companion to proposal_template.py. Every project gets TWO branded PDFs:
    1. EST-Bid-[Project].pdf         -> client-facing (build_proposal)
    2. EST-PM-Summary-[Project].pdf  -> INTERNAL (build_pm_summary, this file)

Same house design: colors, fonts, footer and logo come from the proposal template's BRAND / C
dicts, so a BRAND change restyles both documents together. Change ONLY the data dict per job.

The PM summary is INTERNAL. It may show cost budget, crew-days and margin. It must never be sent
to a client, and it carries an "INTERNAL - NOT FOR CLIENT" mark on every page.

    from pm_summary_template import build_pm_summary, pm_from_estimate, qa_pm
    pm = {**pm_from_estimate(est), ...project facts...}
    build_pm_summary(pm, "EST-PM-Summary-X.pdf", logo_path)

PAGE 1  Header band (logo, project, proposal no., INTERNAL mark) · KPI strip · Project Facts ·
        Budget vs. Price (from estimator) · Takeoff by roof section.
PAGE 2  Milestones & schedule · Compliance & requirements · Bid package / submittals checklist ·
        Procurement & logistics · Risks, RFIs & open items · Contacts.
"""
import html, re
from pathlib import Path
from playwright.sync_api import sync_playwright
from proposal_template import BRAND, C, FOOT, _logo_uri

STATUS = {  # status chip -> (label, bg, fg)
    "ok": ("Done", "#e8f4ec", "#2e7d4f"),
    "open": ("Open", "#fdf1e3", "#b26a12"),
    "risk": ("Risk", "#fdf1f0", "#a23b32"),
    "na": ("N/A", "#f1f3f5", "#8a98a5"),
}


def _chip(s):
    lab, bg, fg = STATUS.get(s, (s, "#f1f3f5", "#54616e"))
    return f'<span class="chip" style="background:{bg};color:{fg}">{lab}</span>'


def _money(x):
    return f"${x:,.2f}"


def pm_from_estimate(est, crews=None):
    """Derive the numeric blocks of the PM sheet from roofing_estimator.estimate() output."""
    budget = [(k, _money(v), "") for k, v in est["by_category"].items()]
    if est.get("markup_model") == "ohp_on_cost":   
        budget += [("Total cost incl. permit (budget)", _money(est["cost"]), "sub"),
                   (f"OH &amp; Profit ({est['ohp_pct']:.0%} on cost, Company)", _money(est["overhead"]), "")]
    else:
        budget += [("Direct cost", _money(est["direct"]), "sub"),
                   ("Contingency", _money(est["contingency"]), ""),
                   ("Total cost (budget)", _money(est["cost"]), "sub"),
                   ("Overhead", _money(est["overhead"]), ""),
                   ("Profit", _money(est["profit"]), "")]
    if est["bond"]:
        budget.append(("Bond", _money(est["bond"]), ""))
    budget.append(("Bid price (rounded)", _money(est["price"]), "total"))
    kpis = [(f"${est['price']:,.0f}", "Base bid"),
            (f"{est['roof_sf']:,.0f} SF", f"On slope · {est['roof_sq']:,.1f} sq"),
            (f"{est['work_days']}", "Working days"),
            (f"{est['labor_mh']:,.0f}", "Labor man-hours"),
            (f"${est['per_sf']:.2f}", "Per SF on slope"),
            (f"{est['margin_on_price']:.1f}%", "OH + profit")]
    procurement = []
    eq = sorted((l for l in est["lines"] if l[0] == "Equipment" and l[5]), key=lambda l: -l[5])
    if len(eq) > 2:   
        top, rest = eq[:1], eq[1:]
        from collections import Counter   # 1.24: "Forklift x2" (one per scope), not "Forklift, Forklift"
        cnt = Counter(l[1].split(": ")[-1].split(" (")[0] for l in rest)
        eq = top + [("Equipment", f"Other equipment ({len(rest)}): " + ", ".join(
            k + (f" &times;{c}" if c > 1 else "") for k, c in cnt.items()), 1, "ls", 0, round(sum(l[5] for l in rest), 2))]
    for cat, item, qty, unit, uc, amt in eq:
        procurement.append((item, f"{qty:,.0f} {unit}", _money(amt)))
    return {"kpis": kpis, "budget": budget, "procurement": procurement,
            "seed_rates": est["seed_rates"], "seed_keys": sorted(est.get("seed_keys") or []),
            "rates_version": est.get("rates_version", ""), "nonpa": __import__("calibration_map").disclosure(est),
            "budget_note": ((f"{est['labor_mh'] / __import__('roofing_estimator').RATES['hours_per_day']:,.1f} labor man-days; schedule " + " + ".join(
                                f"{'metal' if k == 'metal' else 'membrane'} {v['days']} d ({v['labor_md']:,.1f} MD / "
                                f"{v['crew']} men, Company crew)" for k, v in est["schedule"].items()) +
                             f"; ${est['per_sq']:,.0f}/sq.") if est.get("schedule") else
                            (f"{est['crew_days']:.1f} crew-days of labor; "
                             f"${est['per_sq']:,.0f}/sq."))}


def _rows(rows, cols):
    out = ""
    for r in rows:
        out += "<tr>" + "".join(f'<td class="{c}">{v}</td>' for c, v in zip(cols, r)) + "</tr>"
    return out


def _bench(d):
    """v2.0: with 6+ roofs the per-roof benchmark lines no longer fit page 1 - keep the first 3, point to the dashboard."""
    b = list(d.get("benchmark") or [])
    if len(d.get("takeoff") or []) > 5 and len(b) > 3:
        return b[:3] + [f"{len(b) - 3} more roof benchmarks on the INTERNAL Finance Dashboard ($/SF vs public band)"]
    return b


def _card(title, body, cls=""):
    return f'<div class="card {cls}"><div class="ch"><span class="sq"></span>{title}</div>{body}</div>'


def build_html(d):
    seed = ""
    if d.get("seed_rates"):
        sk = d.get("seed_keys") or []
        if sk and str(d.get("rates_version", "")).startswith("pa-"):   # v1.17c: say exactly what is still seed
            seed = ('<div class="seed"><b>Rate status:</b> priced on Company rates (' + d["rates_version"] +
                    f') except {len(sk)} rate(s) not on Company data yet - ' + html.escape(d.get("nonpa") or ", ".join(sk)) +
                    '. Confirm them with Company or a supplier quote before relying on those lines.</div>')
        else:
            seed = ('<div class="seed"><b>Calibration warning:</b> budget computed from SEED rates, not Company cost data. '
                    'Not a reliable budget until RATES are calibrated.</div>')
    cf = d.get("confidence")
    if cf:   # 1.31: dollars riding on quantities not printed on the drawings (Please Trace math, engine-computed)
        r0 = cf["top"][0] if cf["top"] else None
        top = (f" Biggest: {html.escape(r0[0])} {html.escape(r0[1].split(' (')[0].lower())} ${r0[4]:,.0f}." if r0 else "")
        line = (f' <b>Price confidence:</b> {cf["pct_firm"]:.1f}% rests on printed or high-confidence quantities; '
                f'${cf["usd_soft"]:,.0f} ({cf["pct_soft"]:.1f}%) on {cf["n"]} unprinted lengths / allowances (Please Trace).{top}')
        seed = seed[:-6] + line + "</div>" if seed.endswith("</div>") else seed + f'<div class="seed">{line.strip()}</div>'
    pb = d.get("price_band")
    if pb and pb.get("line"):   # 2.5 price_band.py (internal)
        line = " <b>" + html.escape(pb["line"].split(":")[0] if pb["status"] != "BAND" else "Price band") + ":</b> " + \
               html.escape(pb["line"].split(": ", 1)[1] if pb["status"] != "BAND" else pb["line"])
        seed = seed[:-6] + line + "</div>" if seed.endswith("</div>") else seed + f'<div class="seed">{line.strip()}</div>'
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{l}</div></div>' for v, l in d["kpis"])
    facts = "".join(f'<tr><td class="fl">{a}</td><td class="fv">{b}</td></tr>' for a, b in d["facts"])
    budget = ""
    for lab, amt, kind in d["budget"]:
        cls = {"sub": ' class="sub"', "total": ' class="tot"'}.get(kind, "")
        budget += f'<tr{cls}><td>{lab}</td><td class="r">{amt}</td></tr>'
    has_ref = any(len(r) > 5 for r in d["takeoff"])   # v1.3: optional 6th column = sheet/detail reference
    take = ('<table class="t"><tr><th>Section</th><th>System</th><th class="r">Plan SF</th><th class="r">Sq</th><th>Details</th>'
            + ('<th>Sheet ref.</th>' if has_ref else '') + '</tr>'
            + _rows(d["takeoff"], ["b", "", "r", "r", "sm", "sm"]) + '</table>'
            + '<div class="note">All quantities estimated &mdash; field-verify before ordering.</div>'
            + (f'<div class="note"><b>Benchmark:</b> {" &bull; ".join(_bench(d))}</div>' if d.get("benchmark") else ''))

    p1 = (f'{_card("Project Facts", f"<table class=\"f\">{facts}</table>")}'
          f'<div class="two">'
          f'{_card("Budget vs. Price (internal)", f"<table class=\"bud\">{budget}</table><div class=\"note\">{d.get("budget_note","")}</div>")}'
          f'{_card("Takeoff by Roof Section", take)}'
          f'</div>')

    ms = ('<table class="t"><tr><th>Milestone</th><th>Target</th><th>Owner</th></tr>'
          + _rows(d["milestones"], ["b", "", ""]) + '</table>')
    comp = ('<table class="t"><tr><th>Requirement</th><th>Detail</th><th class="c">Status</th></tr>'
            + "".join(f'<tr><td class="b">{a}</td><td class="sm">{b}</td><td class="c">{_chip(s)}</td></tr>'
                      for a, b, s in d["compliance"]) + '</table>')
    subm = ('<table class="t"><tr><th>Bid package item</th><th class="c">Status</th></tr>'
            + "".join(f'<tr><td>{a}</td><td class="c">{_chip(s)}</td></tr>' for a, s in d["submittals"]) + '</table>')
    proc = ('<table class="t"><tr><th>Item</th><th>Qty</th><th class="r">Budget</th></tr>'
            + _rows(d.get("procurement", []), ["", "", "r"]) + '</table>')
    if d.get("procurement_notes"):
        proc += '<ul class="ul">' + "".join(f"<li>{x}</li>" for x in d["procurement_notes"]) + '</ul>'
    risks = ('<table class="t"><tr><th style="width:42%">Risk / RFI / open item</th><th>Action</th><th class="c">Status</th></tr>'
             + "".join(f'<tr><td class="b">{a}</td><td class="sm">{b}</td><td class="c">{_chip(s)}</td></tr>'
                       for a, b, s in d["risks"]) + '</table>')
    cont = ('<table class="t"><tr><th>Role</th><th>Name</th><th>Contact</th></tr>'
            + _rows(d["contacts"], ["b", "", "sm"]) + '</table>')

    p2a = f'<div class="two">{_card("Milestones &amp; Schedule", ms)}{_card("Bid Package &amp; Submittals", subm)}</div>'
    p2b = _card("Compliance &amp; Requirements", comp)
    ro = d.get("roof_overview")
    if ro:   # v1.20: same roof plan key + price by roof as bid page 3 (one data source)
        rows = "".join(f'<tr><td class="b">{a}</td><td class="sm">{b}</td><td class="r">{c}</td><td class="r">{dd}</td>'
                       f'<td class="r b">{e}</td></tr>' for a, b, c, dd, e in ro["areas"])
        rows += "".join(f'<tr class="sub"><td colspan="4">{a}</td><td class="r b">{b}</td></tr>' for a, b in ro.get("subtotals", []))
        tbl = ('<table class="t"><tr><th>Roof</th><th>System</th><th class="r">Plan SF</th><th class="r">$ / SF</th>'
               f'<th class="r">Price</th></tr>{rows}</table>')
        p2b += _card("Price by Roof (same numbers as bid page 3)", tbl + f'<div class="note">{ro.get("note", "")}</div>')
    if len(d.get("rfi_log") or []) > len(d.get("risks", [])):
        risks += f'<div class="note">Top items shown; all {len(d["rfi_log"])} RFIs in full on page 4 (RFI Log).</div>'
    p3 = (f'{_card("Risks, RFIs &amp; Open Items", risks)}'
          f'<div class="two">{_card("Procurement &amp; Logistics", proc)}{_card("Contacts", cont)}</div>')

    def head(n):
        return band(d, "Project Management Summary", d.get("status", "Bidding"))

    def foot(n):
        return footer("PM Summary", n)

    pages = [
        head(1) + f'<div class="body"><div class="kpis">{kpis}</div>{seed}{p1}</div>' + foot(1),
        head(2) + f'<div class="body">{p2a}{p2b}</div>' + foot(2),
        head(3) + f'<div class="body">{p3}</div>' + foot(3),
    ]
    log = d.get("rfi_log") or []
    if len(log) > len(d.get("risks", [])):   # v2.2: every RFI, full text, on its own PM page (p.3 shows the top ones)
        # 2.5: paginate by estimated row height (was a fixed 40 rows on one page - long RFIs overflowed the footer)
        import math as _m
        hdr = ('<table class="t rl"><tr><th class="c" style="width:4%">#</th><th>Question the documents leave open '
               '(full text)</th><th class="c" style="width:9%">Status</th></tr>')
        chunks, cur, used, BUDGET = [], [], 0.0, float(d.get("_rfi_budget", 800.0))   # build_pm_summary fits it by measuring
        for i, r in enumerate(log, 1):
            h = 8.0 + 10.0 * max(1, _m.ceil(len(re.sub(r"<[^>]+>|&[a-z]+;", "x", r)) / 118))
            if cur and used + h > BUDGET:
                chunks.append(cur); cur, used = [], 0.0
            cur.append((i, r)); used += h
        if cur:
            chunks.append(cur)
        for k, ch in enumerate(chunks):
            lt = hdr + "".join(f'<tr><td class="c">{i}</td><td class="sm">{r}</td><td class="c">{_chip("open")}</td></tr>'
                               for i, r in ch) + '</table>'
            title = f"RFI Log - all {len(log)} open questions" + (f" (part {k + 1} of {len(chunks)})" if len(chunks) > 1 else "")
            n = len(pages) + 1
            pages.append(head(n) + f'<div class="body">{_card(title, lt)}</div>' + foot(n))
    if d.get("pages") == 2:   # compact jobs: merge page 3 into page 2
        pages = [pages[0], head(2) + f'<div class="body">{p2a}{p2b}{p3}</div>' + foot(2)] + pages[3:]
    html_pages = "".join(f'<div class="page">{p}</div>' for p in pages)

    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{house_css()}</style></head><body>{html_pages}</body></html>"""


def house_css():
    """v1.6 shared design system: the house CSS for every INTERNAL Company document (PM summary, material list,
    later RFQ/dashboard). Colors come from the proposal template's C/BRAND, so one BRAND change restyles all."""
    return f"""@page {{ size: Letter; margin:0; }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html,body {{ font-family:'Inter','Helvetica Neue',Arial,sans-serif; color:{C['ink']}; font-feature-settings:"tnum" 1, "cv11" 1;
  -webkit-print-color-adjust:exact; print-color-adjust:exact; -webkit-font-smoothing:antialiased; }}
table.rl td {{ padding-top:3px; padding-bottom:3px; }} table.rl td.sm {{ font-size:7.4px; line-height:1.35; }}
.page {{ width:8.5in; height:11in; position:relative; overflow:hidden; background:#fff; page-break-after:always; }}
.page:last-child {{ page-break-after:auto; }}
.band {{ height:1.32in; position:relative; padding:0 0.5in; display:flex; align-items:center; gap:20px;
  background:
    repeating-linear-gradient(135deg, rgba(255,255,255,.035) 0 1px, transparent 1px 20px),
    radial-gradient(120% 160% at 100% 0%, {C['band2']} 0%, {C['band1']} 55%, #070d33 100%); }}
.band:after {{ content:""; position:absolute; left:0.5in; right:0.5in; bottom:0; height:3px; background:{C['gold']}; }}
.lc {{ width:1.02in; height:0.84in; background:#fff; border-radius:3px; box-shadow:0 10px 24px rgba(3,8,40,.4);
  display:flex; align-items:center; justify-content:center; padding:7px; }}
.lc img {{ max-width:100%; max-height:100%; object-fit:contain; }}
.bt {{ flex:1; color:#fff; min-width:0; }}
.b0 {{ font-size:8px; letter-spacing:0.6px; text-transform:uppercase; color:{C['gold']}; font-weight:700; }}
.b1 {{ font-family:'Inter Display','Inter',sans-serif; font-size:18px; font-weight:600; margin-top:5px; line-height:1.15; letter-spacing:-.2px; }}
.b2 {{ font-size:8.8px; color:#b9c2ea; margin-top:6px; letter-spacing:.2px; }}
.br {{ text-align:right; }}
.int {{ display:inline-block; font-size:7.2px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase;
  color:{C['gold']}; border:1px solid {C['gold']}; padding:5px 10px; border-radius:2px; }}
.st {{ color:#c4cbef; font-size:8.8px; margin-top:9px; }}
.st b {{ color:#fff; font-weight:600; }}
.body {{ padding:0.22in 0.5in 0; }}
.kpis {{ display:flex; gap:0; border:1px solid {C['line']}; border-top:3px solid {C['navy']}; }}
.kpi {{ flex:1; background:#fff; padding:10px 8px 9px; text-align:center; }}
.kpi + .kpi {{ border-left:1px solid {C['line']}; }}
.kv {{ font-family:'Inter Display','Inter',sans-serif; font-size:15px; font-weight:600; color:{C['navy']}; white-space:nowrap; letter-spacing:-.2px; }}
.kl {{ font-size:6.9px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase; color:{C['muted']}; margin-top:4px; }}
.seed {{ margin-top:10px; background:#fbf7f6; border:1px solid #efe2df; border-left:3px solid {C['red_h']}; color:#6b3a34;
  font-size:9px; padding:7px 12px; border-radius:2px; }}
.seed b {{ color:{C['red_h']}; }}
.two {{ display:flex; gap:16px; }}
.two > .card {{ flex:1; min-width:0; }}
.card {{ margin-top:13px; }}
.ch {{ display:flex; align-items:center; gap:9px; font-size:8.8px; font-weight:700; color:{C['navy']};
  text-transform:uppercase; letter-spacing:0.6px; border-bottom:1px solid {C['line']}; padding-bottom:6px; }}
.ch .sq {{ width:12px; height:2px; background:{C['sky']}; border-radius:0; }}
table {{ width:100%; border-collapse:collapse; }}
table.f {{ margin-top:6px; }}
table.f tr {{ display:inline-flex; width:50%; }}
table.f td {{ border-bottom:1px solid {C['line']}; padding:4.5px 8px; font-size:9.2px; vertical-align:top; }}
table.f td.fl {{ width:38%; flex:none; font-size:8.8px; font-weight:600; color:{C['navy']}; }}
table.f td.fv {{ flex:1; color:{C['body']}; }}
table.bud {{ margin-top:6px; }}
table.bud td {{ font-size:9.2px; padding:4.5px 10px; border-bottom:1px solid {C['line']}; color:{C['body']}; }}
table.bud td.r {{ text-align:right; font-weight:600; color:{C['navy']}; white-space:nowrap; }}
table.bud tr.sub td {{ background:{C['card']}; font-weight:700; color:{C['navy']}; }}
table.bud tr.tot {{ background:{C['navy']}; }}
table.bud tr.tot td {{ background:transparent; color:#fff; font-weight:700; border-bottom:none; }}
table.t {{ margin-top:6px; }}
table.t th {{ background:#fff; color:{C['muted']}; font-size:6.9px; font-weight:700; letter-spacing:0.6px; text-transform:uppercase;
  text-align:left; padding:6px 8px; border-bottom:1.5px solid {C['navy']}; }}
table.t td {{ font-size:9px; padding:4.5px 8px; border-bottom:1px solid {C['line']}; color:{C['body']}; vertical-align:top; }}
table.t td.b {{ font-weight:600; color:{C['navy']}; }}
table.t td.sm {{ font-size:8.6px; line-height:1.4; }}
.r {{ text-align:right; white-space:nowrap; }}
.c {{ text-align:center; white-space:nowrap; width:1%; }}
.chip {{ display:inline-block; font-size:7px; font-weight:700; letter-spacing:.9px; text-transform:uppercase;
  padding:3px 7px; border-radius:2px; }}
.note {{ font-size:8.2px; font-style:italic; color:{C['muted']}; margin-top:5px; line-height:1.45; }}
ul.ul {{ margin:6px 0 0 14px; }}
ul.ul li {{ font-size:8.7px; color:{C['body']}; line-height:1.45; padding:1px 0; }}
.foot {{ position:absolute; left:0.5in; right:0.5in; bottom:0; border-top:1px solid {C['line']}; padding:11px 0;
  display:flex; justify-content:space-between; align-items:center; font-size:7.4px; letter-spacing:.3px; color:{C['muted']}; }}
"""


def band(d, label, status=None, chip="Internal &mdash; not for client"):
    """Shared header band (logo tile, document label, project line, INTERNAL chip)."""
    st = f'<div class="st">Status: <b>{status}</b></div>' if status else ""
    return (f'<div class="band"><div class="lc"><img src="{d["_logo"]}"></div>'
            f'<div class="bt"><div class="b0">{label}</div>'
            f'<div class="b1">{d["title"]}</div>'
            f'<div class="b2">{d["client_name"]} &nbsp;&bull;&nbsp; Proposal No. {d["proposal_no"]} &nbsp;&bull;&nbsp; {d["issue_date"]}</div></div>'
            f'<div class="br"><span class="int">{chip}</span>{st}</div></div>')


def footer(label, n, internal=True):
    mid = " &nbsp;&bull;&nbsp; Internal" if internal else ""
    return f'<div class="foot"><div>{FOOT}</div><div>{label}{mid} &nbsp;&bull;&nbsp; Page {n}</div></div>'


def build_pm_summary(d, out_path, logo_path):
    d = dict(d)
    d["_logo"] = _logo_uri(logo_path)
    out_path = str(out_path)
    tmp = Path(out_path).with_suffix(".html")
    base_n = 2 if d.get("pages") == 2 else 3
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        for _ in range(10):   # 2.5: RFI-log pages are fitted by MEASURING the rendered page (never a guessed row height)
            tmp.write_text(build_html(d), encoding="utf-8")
            pg.goto(tmp.resolve().as_uri())
            clr = pg.evaluate("""() => [...document.querySelectorAll('.page')].map((pg,i)=>{
                const foot = pg.querySelector('.foot').getBoundingClientRect().top;
                let bottom = 0;
                pg.querySelectorAll('.body > *').forEach(e=>{ bottom = Math.max(bottom, e.getBoundingClientRect().bottom); });
                return Math.round(foot - bottom); })""")
            if all(c >= 40 for c in clr[base_n:]):
                break
            d["_rfi_budget"] = float(d.get("_rfi_budget", 800.0)) * 0.9
        pg.pdf(path=out_path, width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    return out_path


def qa_pm(html_path, min_clear_px=40):
    """Return (per-page clearance list, issues) — content must clear the footer by min_clear_px."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(Path(html_path).resolve().as_uri())
        res = pg.evaluate("""() => [...document.querySelectorAll('.page')].map((pg,i)=>{
            const foot = pg.querySelector('.foot').getBoundingClientRect().top;
            let bottom = 0;
            pg.querySelectorAll('.body > *').forEach(e=>{ bottom = Math.max(bottom, e.getBoundingClientRect().bottom); });
            return [i+1, Math.round(foot - bottom)]; })""")
        b.close()
    return res, [(n, c) for n, c in res if c < min_clear_px]
