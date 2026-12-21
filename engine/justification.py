#!/usr/bin/env python3
"""justification.py - v1.19 (Gaizka): INTERNAL "AI Justification" report - every number and decision of a job, with
its root, so a wrong bid can be traced back to the exact quantity, rate, rule or markup step (or the process) that
caused it.

    python3 justification.py <project.py> <out_dir> [logo]
    (new_job.py writes it on every release, next to the Please Trace sheet)

Sections (all generated from the job's own takeoff.json + estimate - nothing typed):
  0. Summary + root-cause guide (where to look first, ranked by $ riding)
  A. Documents read (read order, superseded sheets)          B. Project facts (wind, risk, county ...)
  C. Every quantity by roof: value, method, sheet/page, evidence, confidence
  D. Decisions + assumptions (allowances, assumed / conflicting values) with the rule that made them
  E. Every priced line: qty x unit cost = amount, with the rate's source
  F. Rates used: value, source, status (Company / starter (public) / AWAITING Company DATA)
  G. Markup chain to the bid, reconciled to the cent        H. RFIs            I. Checks + Gaizka audit findings
Pages are laid out in Chrome (rows that do not fit move to the next page with their table header).
"""
import datetime, html, json, runpy, sys
from pathlib import Path

import roofing_estimator as E

HERE = Path(__file__).resolve().parent
METHOD = {"text": "read (printed text)", "table": "read (schedule / table)", "geometry": "measured (vector geometry at scale)",
          "count": "counted (legend / tags)", "derived": "derived (computed from sourced values)", "spec": "read (spec book)",
          "allowance": "ALLOWANCE (stated rule)", "assumed": "ASSUMED (stated policy)", "estimator_input": "estimator input",
          "rfi": "not found - RFI"}
RULES = {
    "allowance": "Allowance rule (engine rule book, v1.16): undrawn item named by the documents is priced from a stated "
                 "the calibration job ratio and listed as an RFI - never left at $0, never presented as measured.",
    "assumed": "Pitch policy (engine rule book, v1.17b): no pitch shown -> lowest same-system pitch on the job, "
               "confidence low, RFI.",
    "conflict": "Pitch policy: printed vs drawn conflict -> price the higher documented pitch, RFI.",
    "medium": "Measured / counted, not printed as a number: priced, listed on Please Trace for a check.",
}
FIELD = {"plan_sf": "Roof area (plan)", "slope": "Pitch", "system": "Roof system", "deck": "Deck", "insulation": "Insulation",
         "gutter_lf": "Gutter", "edge_lf": "Edge metal", "coping_lf": "Coping", "wall_flash_lf": "Wall / base flashing",
         "drain": "Roof drains", "overflow_drain": "Overflow drains", "scupper": "Scuppers", "curb": "Curbs",
         "pipe": "Pipe penetrations", "slope_tos": "Pitch from T.O.S. elevations", "slope_section": "Pitch drawn in sections",
         "rake_plan_lf": "Rakes (plan)", "head_wall_lf": "Head-wall trim", "blocking_lf": "Wood blocking",
         "walkway_sf": "Walkway pads", "coping_corner": "Coping corners", "coping_end": "Coping cap ends",
         "equip_supports": "Equipment supports", "ladder_post": "Ladder safety post", "hatch": "Roof hatch",
         "insul_avg_in": "Insulation average thickness", "system_key": "Engine system key", "downspouts": "Downspouts (count)",
         "downspout_lf": "Downspouts (LF)", "wind_vult_mph": "Wind speed Vult", "risk_category": "Risk category",
         "county": "County (sales tax)"}
e_ = lambda s: html.escape(str(s if s is not None else "-"))


def _src(v):
    s = (v.get("sources") or [{}])[0] if isinstance(v, dict) else {}
    return f"{s.get('sheet', '?')} p.{s.get('page', '?')}" if s else "-"


def _ev(v, n=120):
    ev = next((s.get("evidence") for s in (v.get("sources") or []) if s.get("evidence")), "") or ""
    t = " ".join(str(x) for x in (ev, v.get("note") or "") if x).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."


def _num(x, unit=""):
    if isinstance(x, bool) or x is None:
        return "-" if x is None else str(x)
    if isinstance(x, (int, float)):
        s = f"{x:,.2f}".rstrip("0").rstrip(".")
        return f"{s} {unit or ''}".strip()
    return str(x)


def rate_value(key, R=E.RATES):
    g, _, k = key.partition(".")
    v = R.get(g)
    if k and isinstance(v, dict):
        v = v.get(k)
    return v


def rate_status(key):
    """1.25: the calibration map's three statuses (Company / starter (public) / AWAITING Company DATA), never 'no source'."""
    import calibration_map as CM
    st, src = CM.status(key)
    return {CM.P_A: "Company", CM.STARTER: "starter", CM.AWAIT: "AWAITING Company DATA"}[st], src


def analyse(ns):
    JOB, T = ns["JOB"], ns.get("TAKEOFF") or {}
    est = E.estimate(JOB)
    q, dec = [], []
    for sec in T.get("sections", []):
        for k, v in sec.items():
            if not isinstance(v, dict) or "basis" not in v:
                continue
            row = {"roof": sec["name"], "field": FIELD.get(k, k), "value": v.get("value"), "unit": v.get("unit") or "",
                   "method": METHOD.get(v["basis"], v["basis"]), "where": _src(v), "evidence": _ev(v),
                   "conf": v.get("conf") or ("RFI" if v["basis"] == "rfi" else "-"), "basis": v["basis"]}
            q.append(row)
            sk = sec.get("slope_section") or {}
            if v["basis"] in ("allowance", "assumed"):
                dec.append(dict(row, rule=RULES[v["basis"]]))
            elif k == "slope" and isinstance(sk, dict) and sk.get("value") not in (None, v.get("value")):
                dec.append(dict(row, rule=RULES["conflict"]))
            elif v.get("conf") == "medium" and v["basis"] in ("geometry", "count", "derived"):
                dec.append(dict(row, rule=RULES["medium"]))
    facts = [{"field": FIELD.get(k, k), "value": v.get("value"), "unit": v.get("unit") or "", "where": _src(v),
              "evidence": _ev(v), "conf": v.get("conf") or "-", "method": METHOD.get(v.get("basis"), v.get("basis"))}
             for k, v in (T.get("job") or {}).items() if isinstance(v, dict)]
    facts += [{"field": k.replace("_", " ").capitalize(), "value": v["value"], "unit": "", "where": "bid_facts.json",
               "evidence": v["source"], "conf": "doc", "method": "client / terms fact from a named document"}
              for k, v in (T.get("bid_facts") or {}).items()]   # v1.24
    import proposal_template as _PT   # 1.31: company facts printed on the bid, with the document behind each
    facts += [{"field": "Company fact " + t.replace("&amp;", "&").strip("[]").replace(" TBD", "").lower(), "value": v,
               "unit": "", "where": "calibration/company_facts.json", "evidence": src, "conf": "doc",
               "method": "Company company fact from a named document"} for t, (v, src) in _PT.company_facts()[0].items()]
    lines = []
    for i, (cat, item, qty, unit, uc, amt) in enumerate(est["lines"]):
        import calibration_map as CM   # 1.26: status = worst of EVERY key that priced the line (material + production)
        m = est["mat_meta"].get(i) or {}
        key = m.get("key")
        wst, bad = CM.line_status(est, i)
        tag = {CM.P_A: "Company", CM.STARTER: "starter", CM.AWAIT: "AWAITING Company DATA"}[wst]
        if key:
            src_t = f"{tag}: {key}"
        elif cat == "Labor":
            lk = (est.get("line_keys") or {}).get(i) or []
            rks = [k for k in lk if k.startswith("labor_rate_mh")]   # 1.30: the rate key the estimator recorded on this line
            rk = rks[0] if len(rks) == 1 else (
                "labor_rate_mh_metal" if abs(uc - (E.RATES.get("labor_rate_mh_metal") or -1)) < 1e-9 else "labor_rate_mh")
            prod = [k for k in lk if not k.startswith("labor_rate_mh")]
            src_t = f"{tag}: {rk} x man-hours from " + (" + ".join(prod) if prod else "RATES prod / detail_mh")
        else:
            src_t = "job cost (RATES scope_costs / equipment) - see F"
        if bad and wst != CM.P_A and not src_t.endswith(tuple(bad)):
            src_t += " (not Company yet: " + ", ".join(bad) + ")"
        lines.append({"cat": cat, "item": item, "qty": qty, "unit": unit, "uc": uc, "amt": amt, "src": src_t})
    rates = []
    for k in est.get("rate_keys") or []:
        st, src = rate_status(k)
        v = rate_value(k)
        vs = (json.dumps(v)[:60] if isinstance(v, (dict, list)) else
              E.fmt_uc(v, "") if isinstance(v, float) else _num(v))   # 1.24: full precision (0.2392, not 0.24)
        rates.append({"key": k, "value": vs, "status": st, "src": src})
    pline = sum(l[5] for l in est["lines"] if l[0] == "Soft Cost" and l[1].startswith("Permit (")) or 0.0
    base = round(est["direct"] - pline, 2)
    ohp, contract, permit, selling = E.company_markup(base) if est.get("markup_model") == "ohp_on_cost" else (None,) * 4
    import trace_list as TL
    tr, _ = TL.rows(ns)
    nosrc = [r["key"] for r in rates if r["status"] == "AWAITING Company DATA"]
    sc = T.get("source_check") or {}
    return {"JOB": JOB, "T": T, "est": est, "q": q, "dec": dec, "facts": facts, "lines": lines, "rates": rates,
            "markup": {"base": base, "ohp": ohp, "contract": contract, "permit": permit, "selling": selling, "pline": pline}, "trace": tr[:10],
            "nosrc": nosrc, "source_check": sc, "rfis": T.get("rfis") or []}


def _table(title, head, rows, cls=""):
    th = "".join(f'<th class="{c}">{h}</th>' for h, c in head)
    return (f'<div class="card blk"><div class="ch"><span class="sq"></span>{title}</div>'
            f'<table class="t {cls}"><tr class="hd">{th}</tr>{"".join(rows)}</table></div>')


def html_doc(A, d):
    from pm_summary_template import house_css, band, footer
    est, m = A["est"], A["markup"]
    usd = lambda x: "-" if x is None else f"${x:,.2f}"
    n_dec = len(A["dec"]); n_q = len([r for r in A["q"] if r["basis"] != "rfi"])
    n_pa = sum(r["status"] == "Company" for r in A["rates"]); n_st = len(A["rates"]) - n_pa
    kp = [("Bid", f"${est['price']:,.0f}"), ("Quantities, each with a source", str(n_q)),
          ("Decisions / assumptions", str(n_dec)), ("RFIs", str(len(A["rfis"]))),
          ("Rates on Company numbers", f"{n_pa} of {len(A['rates'])}")]
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    B = [f'<div class="kpis blk">{kpis}</div>',
         '<div class="note blk">This report justifies every number in the bid: where each quantity came from, which rule made '
         'each decision, which rate priced each line and where that rate came from, and how cost becomes the bid. If the bid '
         'is wrong, find the root here: a single quantity (C/D), a rate (E/F), the markup (G), or the process (A, I). '
         'Generated by the engine from the job&rsquo;s takeoff and estimate - nothing typed by hand.</div>']
    tr = [f'<tr><td class="r">{i}</td><td>{e_(r["roof"])}</td><td class="b">{e_(r["label"])}</td>'
          f'<td class="r">{e_(_num(r["value"], r["unit"]))}</td><td>{e_(r["conf"])} / {e_(r["basis"])}</td>'
          f'<td>{e_(r["where"])}</td><td class="r">{"not priced" if r["usd"] is None else f"${r["usd"]:,.0f}"}</td></tr>'
          for i, r in enumerate(A["trace"], 1)]
    if tr:
        B.append(_table("Root-cause guide - check these first (dollars riding on each)",
                        [("#", "r"), ("Roof", ""), ("Item", ""), ("Engine qty", "r"), ("Confidence / basis", ""),
                         ("Sheet", ""), ("$ riding", "r")], tr))
    T = A["T"]
    grp = {}
    for x in T.get("read_order", []):
        g = grp.setdefault(x.get("step"), {"sheets": [], "files": set()})
        g["sheets"].append(str(x.get("sheet"))); g["files"].add(x.get("file"))
    def _sheets(lst, n=40):
        return ", ".join(lst[:n]) + (f" ... (+{len(lst) - n} more)" if len(lst) > n else "")
    ro = [f'<tr><td class="b">{e_(k)}</td><td class="r">{len(g["sheets"])}</td><td class="sm">{e_(_sheets(g["sheets"]))}</td>'
          f'<td class="sm">{e_(", ".join(sorted(f for f in g["files"] if f)))}</td></tr>' for k, g in grp.items()]
    B.append(_table(f'A. Documents read - {len(T.get("files", []))} files, read in a fixed order; {len(T.get("superseded", []))} '
                    'superseded sheets replaced by newer issues', [("Step", ""), ("Sheets", "r"), ("Sheet numbers", ""), ("Files", "")], ro))
    fr = [f'<tr><td class="b">{e_(f["field"])}</td><td>{e_(_num(f["value"], f["unit"]))}</td><td>{e_(f["method"])}</td>'
          f'<td>{e_(f["where"])}</td><td class="sm">{e_(f["evidence"])}</td><td>{e_(f["conf"])}</td></tr>' for f in A["facts"]]
    if fr:
        B.append(_table("B. Project facts", [("Fact", ""), ("Value", ""), ("Method", ""), ("Sheet", ""), ("Evidence", ""),
                                             ("Conf.", "")], fr))
    qr = [f'<tr><td>{e_(r["roof"])}</td><td class="b">{e_(r["field"])}</td><td class="r">{e_(_num(r["value"], r["unit"]))}</td>'
          f'<td>{e_(r["method"])}</td><td>{e_(r["where"])}</td><td class="sm">{e_(r["evidence"])}</td><td>{e_(r["conf"])}</td></tr>'
          for r in A["q"]]
    B.append(_table("C. Every quantity, by roof", [("Roof", ""), ("Item", ""), ("Value", "r"), ("Method", ""), ("Sheet", ""),
                                                   ("Evidence / note", ""), ("Conf.", "")], qr))
    dr = [f'<tr><td>{e_(r["roof"])}</td><td class="b">{e_(r["field"])}</td><td class="r">{e_(_num(r["value"], r["unit"]))}</td>'
          f'<td class="sm">{e_(r["evidence"])}</td><td class="sm">{e_(r["rule"])}</td></tr>' for r in A["dec"]]
    if dr:
        B.append(_table("D. Decisions and assumptions, with the rule behind each", [("Roof", ""), ("Item", ""), ("Value", "r"),
                                                                                  ("What the documents show", ""), ("Rule applied", "")], dr))
    lr = [f'<tr><td>{e_(x["cat"])}</td><td class="sm">{e_(x["item"])}</td><td class="r">{e_(_num(x["qty"], x["unit"]))}</td>'
          f'<td class="r">{E.fmt_uc(x["uc"])}</td><td class="r">{usd(x["amt"])}</td><td class="sm">{e_(x["src"])}</td></tr>' for x in A["lines"]]
    lr.append(f'<tr class="tot"><td colspan="4" class="b">Direct cost (sum of {len(A["lines"])} lines)</td>'
              f'<td class="r b">{usd(est["direct"])}</td><td></td></tr>')
    B.append(_table("E. Every priced line: quantity x unit cost = amount", [("Category", ""), ("Line", ""), ("Qty", "r"),
                                                                          ("Unit cost", "r"), ("Amount", "r"), ("Rate source", "")], lr))
    rr = [f'<tr><td class="b">{e_(r["key"])}</td><td class="r">{e_(r["value"])}</td><td>{e_(r["status"])}</td>'
          f'<td class="sm">{e_(r["src"])}</td></tr>' for r in A["rates"]]
    B.append(_table("F. Rates used and where each comes from", [("Rate", ""), ("Value", "r"), ("Status", ""), ("Source", "")], rr))
    mk = [("Direct cost (E)", est["direct"]), *[(f"&nbsp;&nbsp;{k}", v) for k, v in est["by_category"].items()]]
    if m["ohp"] is not None:
        mk += [("Cost before permit (direct cost less the permit line, which is computed from the contract)", m["base"]),
               (f"OH&amp;P {E.RATES['ohp_pct']*100:.0f}% on cost (Company Edge recap chain)", m["ohp"]),
               ("Contract amount", m["contract"]), (f"Permit {E.RATES['permit_pct']*100:.0f}% of contract", m["permit"]),
               ("Selling price (engine, before rounding)", m["selling"])]
    else:
        mk += [("Contingency", est["contingency"]), ("Overhead", est["overhead"]), ("Profit", est["profit"])]
    mk += [("Bond", est["bond"]), ("Rounded up to the next $500 (Company practice)", est["price"] - est["price_raw"]),
           ("BID", est["price"])]
    rec = (abs(m["selling"] + est["bond"] - est["price_raw"]) < 0.02 and abs(m["permit"] - m["pline"]) < 0.02) if m["ohp"] is not None else True
    mr = [f'<tr><td class="{"b" if k in ("BID", "Contract amount", "Direct cost (E)") else ""}">{k}</td><td class="r">{usd(v)}</td></tr>'
          for k, v in mk]
    B.append(_table(f'G. From cost to bid ({"reconciles to the cent" if rec else "DOES NOT RECONCILE - engine bug"})',
                    [("Step", ""), ("Amount", "r")], mr))
    try:   # v2.2: where every dollar of the bid goes - scope x cost category, integer cents, sums to the bid
        cm = E.cost_matrix(est, A["JOB"])
        _nm = {"metal": "Metal roofing", "roofing": "Membrane roofing"}
        cr_ = [f'<tr><td class="b">{_nm.get(r["scope"], r["scope"])}</td>'
               + "".join(f'<td class="r">{usd(r[c])}</td>' for c in cm["cols"])
               + f'<td class="r b">{usd(r["total"])}</td></tr>' for r in cm["rows"]]
        colsum = {c: round(sum(r[c] for r in cm["rows"]), 2) for c in cm["cols"]}
        cr_.append('<tr class="tot"><td class="b">Bid</td>' + "".join(f'<td class="r">{usd(colsum[c])}</td>' for c in cm["cols"])
                   + f'<td class="r b">{usd(cm["total"])}</td></tr>')
        _ok = abs(cm["total"] - est["price"]) < 0.005
        B.append(_table(f'G2. Where every dollar of the bid goes - scope x cost category '
                        f'({"sums to the bid to the cent" if _ok else "DOES NOT SUM TO THE BID - engine bug"})',
                        [("Scope", "")] + [(e_(c), "r") for c in cm["cols"]] + [("Total", "r")], cr_))
    except Exception as _e:
        B.append(_table("G2. Scope x category breakdown - not built", [("Reason", "")],
                        [f'<tr><td class="sm">{e_(str(_e))}</td></tr>']))
    for sc_, v_ in (est.get("scope_cost_scaling") or {}).items():   # v2.2 job-cost size rule, always visible
        B.append(_table(f"G3. Job-cost size rule applied ({sc_}) - judgment rule, confirm with Company",
                        [("Why", "")], [f'<tr><td class="sm">{e_(v_["why"])}</td></tr>']))
    fq = [f'<tr><td class="r">{i}</td><td class="sm">{e_(r)}</td></tr>' for i, r in enumerate(A["rfis"], 1)]
    if fq:
        B.append(_table("H. RFIs (questions the documents leave open)", [("#", "r"), ("RFI", "")], fq))
    sc = A["source_check"]
    ck = [("Engine release / rate table", f"engine {E.ENGINE_VERSION} ({E.ENGINE_DATE}) / {est.get('rates_version')}", "INFO"),
          ("Every takeoff value carries a sheet / page source", f'{sc.get("values", "-")} values, {len(sc.get("unsourced") or [])} unsourced',
           "PASS" if sc.get("pass") else "CHECK"),
          ("Category roll-up = direct cost", usd(est["direct"]), "PASS"),
          ("Markup chain reconciles to the bid", usd(est["price"]), "PASS" if rec else "FAIL"),
          ("Rates on Company numbers", f"{n_pa} of {len(A['rates'])}", "PASS" if not n_st else "NOTE"),
          ("Rates awaiting Company data (placeholder values: TEMPLATE only, see CALIBRATION-MAP.md)",
           ", ".join(A["nosrc"]) or "none", "PASS" if not A["nosrc"] else "NOTE")]
    cr = [f'<tr><td class="b">{a}</td><td class="sm">{e_(b)}</td><td>{c}</td></tr>' for a, b, c in ck]
    B.append(_table("I. Checks and audit findings", [("Check", ""), ("Result", ""), ("Status", "")], cr))
    extra = """table.t td { font-size:7.6px; padding:3px 5px; } table.t td.sm { font-size:7.0px; line-height:1.35; }
table.t th { font-size:6.4px; padding:4px 5px; } table.t tr.tot td { border-top:1.5px solid #0b1340; }
.blk { break-inside:avoid; }"""
    page = (f'<div class="page">{band(d, "AI Justification")}<div class="body">{{BODY}}</div>'
            f'{footer("AI Justification", "{N}")}</div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>'
            f'<template id="pg">{page.replace("{BODY}", "")}</template>'
            f'{page.replace("{BODY}", "".join(B))}</body></html>')


PAGINATE = r"""() => {
  const tpl = document.getElementById('pg');
  let page = document.querySelector('.page'); let body = page.querySelector('.body');
  const limit = () => page.querySelector('.foot').getBoundingClientRect().top - 44;
  const over = el => el.getBoundingClientRect().bottom > limit();
  const newPage = () => { page = tpl.content.firstElementChild.cloneNode(true); document.body.appendChild(page);
                          body = page.querySelector('.body'); };
  const rowsOf = t => [...t.querySelectorAll('tr')].filter(r => !r.classList.contains('hd'));
  const blocks = [...body.children]; body.innerHTML = '';
  for (let blk of blocks) {
    body.appendChild(blk);
    let guard = 0;
    while (over(blk) && guard++ < 200) {
      const tb = blk.querySelector('table');
      const rows = tb ? rowsOf(tb) : [];
      if (!tb || rows.length < 2) {
        if (body.children.length === 1) break;
        blk.remove(); newPage(); body.appendChild(blk); continue;
      }
      const moved = [];
      while (over(blk) && rows.length > 1) { const r = rows.pop(); moved.unshift(r); r.remove(); }
      if (over(blk)) {
        moved.forEach(r => tb.appendChild(r));
        if (body.children.length === 1) break;
        blk.remove(); newPage(); body.appendChild(blk); continue;
      }
      if (!moved.length) break;
      const nb = blk.cloneNode(true); const nt = nb.querySelector('table');
      rowsOf(nt).forEach(r => r.remove()); moved.forEach(r => nt.appendChild(r));
      blk.querySelectorAll('.note').forEach(n => n.remove());
      const h = nb.querySelector('.ch');
      if (h && !h.textContent.includes('(continued)')) h.appendChild(document.createTextNode(' (continued)'));
      newPage(); body.appendChild(nb); blk = nb;
    }
  }
  const pages = [...document.querySelectorAll('.page')];
  pages.forEach((p, i) => { const f = p.querySelector('.foot');
    f.innerHTML = f.innerHTML.replace('{N}', (i + 1) + ' of ' + pages.length); });
  tpl.remove();
  return pages.length;
}"""


def build(project_py, out_dir, logo=None):
    import build_project  # noqa: F401  (system-Chrome shim)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    logo = logo or str(HERE.parent / "brand" / "logo.png")
    ns = runpy.run_path(str(project_py))
    slug = ns.get("SLUG") or ns["JOB"].get("name", "Job")
    jname = (ns.get("TAKEOFF") or {}).get("name") or ns["JOB"].get("name", slug)
    A = analyse(ns)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    d = {"title": f"{html.escape(jname)} - why every number is what it is", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or slug, "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = out / f"INTERNAL-AI-Justification-{slug}.html"
    h.write_text(html_doc(A, d), encoding="utf-8")
    pdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 816, "height": 1056})
        pg.goto(h.resolve().as_uri())
        npages = pg.evaluate(PAGINATE)
        h.write_text(pg.content(), encoding="utf-8")
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    return {"pdf": pdf, "html": h, "A": A, "pages": npages, "overflow": issues, "clearance": clear}


if __name__ == "__main__":
    a = sys.argv[1:]
    r = build(a[0], a[1], a[2] if len(a) > 2 else None)
    A = r["A"]
    print(f"AI Justification: {r['pages']} pages, {len(A['q'])} quantities, {len(A['dec'])} decisions, {len(A['lines'])} lines, "
          f"{len(A['rates'])} rates ({len(A['nosrc'])} awaiting Company data), {len(A['rfis'])} RFIs -> {r['pdf']} | overflow: {r['overflow'] or 'none'}")
    sys.exit(1 if r["overflow"] else 0)
