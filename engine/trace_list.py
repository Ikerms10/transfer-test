#!/usr/bin/env python3
"""trace_list.py - v1.17 upgrade 3 (Gaizka): INTERNAL one-page "Please Trace" list for the company's estimator.

    python3 trace_list.py <project.py> <out_dir> [logo]

Every quantity the engine MEASURED but could not read printed on the drawings (conf medium / low: geometry, counts by
legend tag, allowances) and every pitch that is not printed is listed with its sheet / page / evidence and the dollars
riding on it, ranked high to low, so the estimator traces the few numbers that move the price (in Edge or by hand)
instead of re-doing the whole takeoff.

"$ riding" is engine-computed, never typed: price_raw(job) - price_raw(job with that one quantity removed), on the
job's own RATES. For a pitch it is the change for +1/12. A blank "Traced" column is left for the estimator; a traced
value goes back into the takeoff map (pointer) or as an RFI answer - never typed over the engine number.
"""
import copy, html, runpy, sys
from pathlib import Path

import roofing_estimator as E

HERE = Path(__file__).resolve().parent
QTY = ["plan_sf", "head_wall_lf", "gutter_lf", "edge_lf", "rake_plan_lf", "coping_lf", "wall_flash_lf", "blocking_lf",
       "walkway_sf", "curb", "pipe", "drain", "overflow_drain", "equip_supports", "ladder_post", "hatch",
       "coping_corner", "coping_end"]
LABEL = {"plan_sf": "Roof area (plan SF)", "head_wall_lf": "Head-wall trim (roof-plane breaks)", "gutter_lf": "Gutter",
         "edge_lf": "Edge metal", "rake_plan_lf": "Rakes (plan LF, priced on slope)", "coping_lf": "Coping",
         "wall_flash_lf": "Wall / base flashing", "blocking_lf": "Wood blocking", "walkway_sf": "Walkway pads",
         "curb": "Curbs", "pipe": "Pipe penetrations", "drain": "Roof drains", "overflow_drain": "Overflow drains",
         "equip_supports": "Equipment supports", "ladder_post": "Ladder safety post", "hatch": "Roof hatch", "coping_corner": "Coping corners", "coping_end": "Coping cap ends",
         "slope": "Pitch", "downspout_lf": "Downspouts"}
UNIT = {"sf": "SF", "lf": "LF", "ea": "EA"}
STEEP = ("SSMR", "SHINGLE", "TILE", "METAL")


def _p(job):
    return E.estimate(job)["price_raw"]


def _without(JOB, sec_name, key, qty=None):
    """JOB with one takeoff quantity removed. Counts the takeoff folds into another line (overflow -> drain,
    hatch -> curb flashing) come off that line too, by the takeoff's own number."""
    J = copy.deepcopy(JOB)
    if sec_name is None:
        J.pop(key, None)
        return J
    if key == "plan_sf":
        J["sections"] = [x for x in J["sections"] if x["name"] != sec_name]
        return J
    s = next(s for s in J["sections"] if s["name"] == sec_name)
    line = "drain" if key == "overflow_drain" else key
    if qty is not None and isinstance(s.get(line), (int, float)) and s[line] != qty:
        s[line] = max(0, s[line] - qty)
    else:
        s.pop(line, None)
    if key == "hatch":
        s["curb"] = max(0, (s.get("curb") or 0) - (qty or 1))
    return J


def rows(ns):
    """Ranked trace rows: roof, key, label, value, unit, conf, basis, where, why, usd."""
    JOB, T = ns["JOB"], ns.get("TAKEOFF") or {}
    base = _p(JOB)
    js = {s["name"]: s for s in JOB["sections"]}
    out = []
    for sec in T.get("sections", []):
        name = sec["name"]
        js_ = js.get(name)
        if js_ is None:
            continue
        for k in QTY:
            v = sec.get(k)
            if not isinstance(v, dict) or v.get("value") in (None, 0, False) or v.get("conf") == "high":
                continue
            line = "drain" if k == "overflow_drain" else k
            if line in js_ or k == "plan_sf":
                usd = base - _p(_without(JOB, name, k, v["value"]))
            else:
                usd = None   # carried in the takeoff but not priced on its own (e.g. equipment supports) -> RFI
            out.append(_row(name, k, v, usd))
        sv = sec.get("slope") or {}
        sysk = (js_.get("system") or "").upper()
        steep = sysk.startswith(STEEP)
        if steep and (sv.get("value") is None or sv.get("conf") != "high" or sec.get("slope_section", {}).get("value")
                      not in (None, sv.get("value"))):
            J2 = copy.deepcopy(JOB); s2 = next(s for s in J2["sections"] if s["name"] == name)
            cur = s2.get("slope") or E.RATES.get("default_metal_slope", 0) or 0
            s2["slope"] = (cur or 0) + 1.0
            usd = _p(J2) - base
            why = ("pitch not printed for this roof - priced at the engine default" if sv.get("value") is None else
                   f"printed {sv['value']:g}/12, wall sections draw {sec['slope_section']['value']:g}/12"
                   if sec.get("slope_section", {}).get("value") not in (None, sv.get("value")) else "pitch measured, not printed")
            out.append({"roof": name, "key": "slope", "label": "Pitch (per +1/12)", "value": sv.get("value"),
                        "unit": "/12", "conf": sv.get("conf") or "none", "basis": sv.get("basis") or "-",
                        "where": _where(sv) or _where(sec.get("slope_section") or {}) or "roof plan / sections",
                        "why": why, "usd": usd})
    jd = (T.get("job") or {}).get("downspouts") or {}
    if JOB.get("downspout_lf") and jd.get("conf") != "high":
        usd = base - _p(_without(JOB, None, "downspout_lf"))
        out.append(_row("Job", "downspout_lf", dict(jd, value=JOB["downspout_lf"], unit="lf"), usd))
    out.sort(key=lambda r: -(r["usd"] or 0))
    return out, base


def _where(v):
    s = (v.get("sources") or [{}])[0]
    return f"{s.get('sheet', '?')} p.{s.get('page', '?')}" if s else ""


def _row(roof, k, v, usd):
    ev = next((s.get("evidence") for s in v.get("sources", []) if s.get("evidence")), "")
    why = (v.get("note") or ev or "").strip()
    if v.get("basis") == "allowance" and "allowance" not in why.lower():
        why = "ALLOWANCE: " + why
    if len(why) > 150:   # cut on a word, never mid-word
        why = why[:150].rsplit(" ", 1)[0].rstrip(" ,;:-") + " ..."
    return {"roof": roof, "key": k, "label": LABEL.get(k, k), "value": v["value"], "unit": UNIT.get(v.get("unit"), v.get("unit") or ""),
            "conf": v.get("conf") or "-", "basis": v.get("basis") or "-", "where": _where(v), "why": why, "usd": usd}


def html_doc(R, base, d, max_rows=20):
    from pm_summary_template import house_css, band, footer
    e = lambda s: html.escape(str(s))
    m = lambda x: "not priced" if x is None else f"${x:,.0f}"
    n = lambda x: f"{x:,.1f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) and not isinstance(x, bool) else ("-" if x is None else str(x))
    show = R[:max_rows]
    riding = sum(r["usd"] or 0 for r in R if r["key"] not in ("plan_sf", "slope"))
    tr = "".join(f'<tr><td class="r">{i}</td><td>{e(r["roof"])}</td><td><b>{e(r["label"])}</b></td>'
                 f'<td class="r">{e(n(r["value"]))} {e(r["unit"])}</td><td>{e(r["where"])}</td>'
                 f'<td class="why">{e(r["conf"])} &middot; {e(r["why"])}</td><td class="r">{m(r["usd"])}</td>'
                 f'<td class="tr"></td></tr>' for i, r in enumerate(show, 1))
    more = (f'<div class="note">{len(R) - len(show)} smaller item(s) not shown - all are in takeoff.json with their sources.</div>'
            if len(R) > len(show) else "")
    kp = [("Items to trace", str(len(R))), ("Engine price (before rounding)", f"${base:,.0f}"),
          ("$ on measured trim / counts / allowances", f"${riding:,.0f}")]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    body = (f'<div class="kpis">{kpis}</div><div class="note">These quantities were measured from the drawings, counted '
            'from legend tags or carried as allowances - they are not printed as numbers. Trace them in Edge or by hand, '
            'top to bottom: the list is ranked by the dollars riding on each one (engine price with vs without it, same '
            'Company rates). Write the traced value in the last column; it goes back into the takeoff as a pointer or an '
            'RFI answer.</div>'
            f'<div class="card"><div class="ch"><span class="sq"></span>Please trace</div><table class="t">'
            '<tr><th class="r">#</th><th>Roof</th><th>Item</th><th class="r">Engine qty</th><th>Sheet</th>'
            f'<th>Why it needs a trace</th><th class="r">$ riding</th><th>Traced</th></tr>{tr}</table>{more}</div>')
    extra = ("table.t td { font-size:8.2px; padding:4px 6px; vertical-align:top; } td.why { font-size:7.6px !important; "
             "color:#44506a; max-width:210px; } td.tr { width:62px; border-bottom:1px solid #9aa6c8; }")
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>'
            f'<div class="page">{band(d, "Please Trace")}<div class="body">{body}</div>'
            f'{footer("Please Trace", 1)}</div></body></html>')


def build(project_py, out_dir, logo):
    import datetime
    import build_project  # noqa: F401  (system-Chrome shim in cloud containers)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    ns = runpy.run_path(str(project_py))
    slug = ns.get("SLUG") or ns["JOB"].get("name", "Job")
    R, base = rows(ns)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    d = {"title": f"{html.escape((ns.get('TAKEOFF') or {}).get('name') or ns['JOB'].get('name', slug))} - measured quantities to trace", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or slug, "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = out / f"INTERNAL-Please-Trace-{slug}.html"
    h.write_text(html_doc(R, base, d), encoding="utf-8")
    pdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    return {"pdf": pdf, "html": h, "rows": R, "base": base, "overflow": issues, "clearance": clear}


if __name__ == "__main__":
    a = sys.argv[1:]
    r = build(a[0], a[1], a[2] if len(a) > 2 else str(HERE.parent / "brand" / "logo.png"))
    for x in r["rows"]:
        usd = "not priced" if x["usd"] is None else f"${x['usd']:,.0f}"
        print(f"{x['roof'][:22]:22} {x['label'][:34]:34} {str(x['value']):>8} {x['unit']:4} {x['where']:12} {usd:>11}")
    print("Please Trace:", r["pdf"], "| overflow:", r["overflow"] or "none")
    sys.exit(1 if r["overflow"] else 0)
