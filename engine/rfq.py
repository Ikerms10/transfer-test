#!/usr/bin/env python3
"""
=======================================================================================
One data source: RFQ lines come ONLY from material_list.material_list(est, job) (Master Prompt 1).

    from rfq import rfq_lines, build_rfq_pdf, load_quotes, add_quote, apply_quotes, compare_quotes, build_comparison_pdf

RFQ (goes OUTSIDE Company, to suppliers)
- One line per material (same RATES key + spec), quantities summed across roof sections = Material List exactly.
- Shows item, specification, approved manufacturers, unit, quantity, order packs, and BLANK unit price / lead time / notes.
- Never shows Company cost, average price, margin, or the word SEED (rfq_text_qa enforces).
- Unknowns are visible placeholders: [SUPPLIER TBD], [QUOTE DUE DATE TBD], [DELIVERY WINDOW TBD], [APPROVED MANUFACTURERS TBD].

Quote intake (INTERNAL)
- Quotes live next to project.py in quotes.json (the project's record). add_quote() validates and appends.
  Quote format: {"supplier": str, "date": "YYYY-MM-DD", "quote_no": str, "status": "TEST"|"REAL",
                 "lines": {"<RATES key>": {"unit_price": float, "unit": "<estimate unit or pack unit>", "lead_days": int}},
                 "exclusions": [str], "valid_until": "YYYY-MM-DD"}
  "unit" may be the estimate unit (sf, lf, ea) or the pack unit on the RFQ (roll, board, stick, sq, bundle); pack prices are
  converted with material_list.PACKS. Polyiso is quoted per SF per inch of thickness (flat stock basis, as RATES).
- compare_quotes(): side-by-side extended price per line, missing lines, lead times, exclusions, complete-coverage totals.
- Choice: project CHOSEN_QUOTE = {"<key>": "<supplier>"} or "lowest" (default) = lowest complete supplier; lines that
  supplier lacks fall back to the next-lowest quote, else SEED. apply_quotes() returns a per-job COPY of RATES (RATES itself
  is never changed) and the job's vendor_quotes map that material_list uses for the price-source column.
"""
import copy, json, math, re
from datetime import date
from pathlib import Path
from material_list import PACKS, COVERAGE

PH = {"supplier": "[SUPPLIER TBD]", "contact": "[SUPPLIER CONTACT TBD]", "due": "[QUOTE DUE DATE TBD]",
      "window": "[DELIVERY WINDOW TBD]", "mfr": "[APPROVED MANUFACTURERS TBD]", "bid": "[BID DATE TBD]"}


# ---------------------------------------------------------------- RFQ lines (from the material list only)
def rfq_lines(ml):
    lines, idx = [], {}
    for r in ml["rows"]:
        if not r["key"]:
            continue                                   # sales tax / premiums are not supplier items
        base = r["key"].split(" + ")[0]
        spec = r["spec"].split(" — wind-zone add")[0]
        spec = re.sub(r" \u2014 rake length on slope add.*$", "", spec)   # 1.30: slope add is the same trim stock -> one order line
        k = (base, spec, r.get("layers", 1), "tapered_premium" in r["key"])
        if k not in idx:
            idx[k] = len(lines)
            lines.append({"key": base, "full_key": r["key"], "spec": spec, "unit": r["unit"], "qty": 0.0, "sections": [],
                          "layers": r.get("layers", 1)})
        L = lines[idx[k]]
        L["qty"] = round(L["qty"] + r["qty"], 2)
        if r["section"] not in L["sections"]:
            L["sections"].append(r["section"])
    for i, L in enumerate(lines, 1):
        L["id"] = f"L{i:02d}"
        if L["key"] in PACKS:
            pu, per, pdesc = PACKS[L["key"]]
            lay = L["layers"] if L["key"] == "mat_sf.polyiso_per_inch" else 1   # 1.30: same pack math as the Material List
            L["order"] = f"{math.ceil(L['qty'] * lay / per - 1e-9):,} {pu}" + ("" if pu in ("ea", "sf") else f" ({pdesc})")
            if lay > 1:
                L["order"] += f" \u2014 {lay} layers"
            if "tapered_premium" in L["full_key"]:
                L["order"] = f"{L['qty']:,.0f} sf \u2014 per supplier tapered layout"
            L["pack_unit"], L["pack_per"] = pu, per
        else:
            L["order"] = f"{L['qty']:,.0f} {L['unit']} — {COVERAGE.get(L['key'], 'per supplier')}"
            L["pack_unit"], L["pack_per"] = None, None
        L["inches"] = 1.0
        if L["key"] == "mat_sf.polyiso_per_inch":
            m = re.search(r'([\d.]+)"', L["spec"])
            L["inches"] = float(m.group(1)) if m else 1.0          # extended = price/SF-inch x SF x inches
            L["price_basis"] = ("lump sum per tapered layout (show board count)" if "tapered_premium" in L["full_key"]
                                else "$ per SF per inch (flat stock)")   # 1.30: one basis per line
        else:
            L["price_basis"] = f"$ per {L['pack_unit'] or L['unit']}"
    return lines


def _manufacturers(PM, RFQ, ns=None):
    if RFQ.get("manufacturers"):
        return RFQ["manufacturers"]
    for a, b in PM.get("facts", []):
        if "manufactur" in a.lower() and "TBD" not in b:
            return b
    sc = ((ns or {}).get("TAKEOFF") or {}).get("spec_check") or {}   # 2.4: read from the Div 07 spec book, cited
    if sc.get("basis"):
        return "; ".join(sc["basis"]) + " - or an approved equal per the specifications"
    return PH["mfr"]


SUPPLIERS_FILE = __import__("est_paths").company_dir() / "suppliers.json"   # 2.3: EST_COMPANY_DIR or engine/calibration
SUPPLIER_TEMPLATE = [{"name": "[SUPPLIER NAME TBD]", "contact": "[CONTACT TBD]", "email": "[EMAIL TBD]",
                      "phone": "[PHONE TBD]", "branch": "[BRANCH / CITY TBD]", "groups": ["metal", "membrane", "insulation"],
                      "source": "[WHO AT Company CONFIRMED THIS SUPPLIER, DATE TBD]"}]


def suppliers(path=None):
    """1.31: the company's supplier list (calibration/suppliers.json). An entry counts only with a real name and a source
    (who at Company confirmed it); template rows and unsourced rows are ignored, so the RFQ keeps [SUPPLIER TBD]."""
    f = Path(path or SUPPLIERS_FILE)
    if not f.exists():
        return []
    ok = []
    for x in json.loads(f.read_text() or "[]"):
        if any("TBD" in str(x.get(k, "")) for k in ("name", "source")) or len(str(x.get("source", ""))) < 8:
            continue
        ok.append(x)
    return ok


def rfq_header(ns, BID, PM):
    R = dict(ns.get("RFQ", {}))
    S = suppliers()
    if S and "supplier" not in R:   # 1.31: one RFQ addressed to every confirmed supplier, each quotes the same lines
        R["supplier"] = " / ".join(x["name"] for x in S)
        cts = [f"{x['name']}: " + ", ".join(str(x[k]) for k in ("contact", "email", "phone") if x.get(k) and "TBD" not in str(x[k]))
               for x in S]
        if any(c.split(": ", 1)[1] for c in cts):
            R["contact"] = "; ".join(c for c in cts if c.split(": ", 1)[1])
    bid_date = next((b for a, b, *_ in PM.get("facts", []) if a.lower().startswith("bid due") and "TBD" not in b), PH["bid"])
    return {"supplier": R.get("supplier", PH["supplier"]), "contact": R.get("contact", PH["contact"]),
            "quote_due": R.get("quote_due", PH["due"]), "delivery_address": R.get("delivery_address", BID["site"]),
            "delivery_window": R.get("delivery_window", PH["window"]), "bid_date": R.get("bid_date", bid_date),
            "manufacturers": _manufacturers(PM, R, ns), "tax_exempt": bool(ns.get("JOB", {}).get("tax_exempt")),
            "details": __import__("html").escape(((ns.get("TAKEOFF") or {}).get("detail_check") or {}).get("rfq") or "")}


def build_rfq_html(lines, h, d, split=None, response=True):
    """split (v1.16): rows after this index continue on page 2 (long material lists) - chosen by build_rfq_pdf
    from the measured footer clearance, never guessed."""
    from pm_summary_template import house_css, band, footer
    info = [("To", f'{h["supplier"]} &nbsp;&bull;&nbsp; {h["contact"]}'), ("Project", d["title"]),
            ("Project location / delivery", h["delivery_address"]), ("Delivery window", h["delivery_window"]),
            ("Bid date", h["bid_date"]), ("Quote due", h["quote_due"]),
            ("Approved manufacturers", h["manufacturers"]), ("Company reference", f'Proposal No. {d["proposal_no"]}')]
    if h.get("details"):   # 2.5: sheet-metal call-outs read off the roof detail sheets (detail_reader)
        info.insert(-1, ("Per roof details", h["details"]))
    facts = "".join(f'<tr><td class="fl">{a}</td><td class="fv">{b}</td></tr>' for a, b in info)
    head = ('<tr><th>Line</th><th>Item / specification</th><th>Unit</th><th class="r">Quantity</th><th>Order (packs)</th>'
            '<th>Price basis</th><th class="blank">Unit price</th><th class="blank">Lead time</th><th class="blank">Notes</th></tr>')
    rowf = lambda L: (f'<tr><td class="b">{L["id"]}</td><td class="b">{L["spec"]}</td><td>{L["unit"]}</td>'
                      f'<td class="r">{L["qty"]:,.2f}</td><td class="sm">{L["order"]}</td><td class="sm">{L["price_basis"]}</td>'
                      f'<td class="blank"></td><td class="blank"></td><td class="blank"></td></tr>')
    split = len(lines) if split is None else split
    rows = "".join(rowf(L) for L in lines[:split])
    rows2 = "".join(rowf(L) for L in lines[split:])
    tax = ("This project is <b>tax-exempt</b> (owner direct purchase) &mdash; quote without sales tax; certificate to follow."
           if h["tax_exempt"] else "Show Florida sales tax as a separate line.")
    terms = ["Quote the specified product or an approved manufacturer listed above; name any substitution clearly.",
             "Prices delivered to the project location above, including freight and any crane/boom delivery noted.",
             tax, "State quote validity (30 days requested), lead time per line, and any exclusions.",
             "Quantities are estimates from the drawings; Company confirms final order quantities on award.",
             "Reply to Example Roofing Co. &mdash; info@example.com &bull; (000) 000-0000."]
    instr = (f'<div class="card"><div class="ch"><span class="sq"></span>Quote instructions</div>'
             f'<ul class="ul">{"".join(f"<li>{t}</li>" for t in terms)}</ul></div>')
    if response:   
        fields = [("Supplier", "Quoted by / phone / email"), ("Quote no. and date", "Valid until"),
                  ("Freight and delivery terms", "Lead time (longest line)"),
                  ("Total quoted, before tax", "Substitutions / exclusions")]
        instr += ('<div class="card"><div class="ch"><span class="sq"></span>Supplier response (please complete)</div>'
                  '<table class="t resp">' + "".join(f'<tr><td class="b">{a}</td><td class="blank"></td><td class="b">{b}</td>'
                                                     f'<td class="blank"></td></tr>' for a, b in fields) + '</table></div>')
    body = (f'<div class="card"><div class="ch"><span class="sq"></span>Request for Quotation</div><table class="f">{facts}</table></div>'
            f'<div class="card"><div class="ch"><span class="sq"></span>Materials to quote</div><table class="t rq">{head}{rows}</table></div>')
    body2 = ""
    if rows2:
        body2 = (f'<div class="card"><div class="ch"><span class="sq"></span>Materials to quote (continued)</div>'
                 f'<table class="t rq">{head}{rows2}</table></div>{instr}')
    else:
        body += instr
    extra = (".rq td, .rq th { font-size:8.2px !important; padding:4px 5px !important; } "
             ".rq td.blank { border:1px solid #cfd6dd; background:#fff; min-width:48px; } .rq th.blank { min-width:48px; } "
             ".resp td { height:26px; font-size:8.2px !important; } .resp td.blank { border:1px solid #cfd6dd; width:30%; }")
    pg = (f'<div class="page">{band(d, "Request for Quotation &mdash; Materials", chip="Supplier RFQ")}'
          f'<div class="body">{body}</div>{footer("Supplier RFQ", 1, internal=False)}</div>')
    if body2:
        pg += (f'<div class="page">{band(d, "Request for Quotation &mdash; Materials", chip="Supplier RFQ")}'
               f'<div class="body">{body2}</div>{footer("Supplier RFQ", 2, internal=False)}</div>')
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>{pg}</body></html>'


def _render(html, out_path, logo_path, d):
    from playwright.sync_api import sync_playwright
    tmp = Path(out_path).with_suffix(".html")
    tmp.write_text(html, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(tmp.resolve().as_uri())
        pg.pdf(path=str(out_path), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    return out_path


def build_rfq_pdf(lines, h, d, out_path, logo_path):
    from proposal_template import _logo_uri
    d = dict(d); d["_logo"] = _logo_uri(logo_path)
    from pm_summary_template import qa_pm
    tmp = Path(out_path).with_suffix(".html")
    html = build_rfq_html(lines, h, d)
    tmp.write_text(html, encoding="utf-8")
    if qa_pm(tmp)[1]:   # v2.2: one page without the response block, if that fits
        html1 = build_rfq_html(lines, h, d, response=False)
        tmp.write_text(html1, encoding="utf-8")
        if not qa_pm(tmp)[1]:
            html = html1
    if qa_pm(tmp)[1]:   # v1.16: does not fit one page -> continue the table on page 2, largest split that fits
        for k in range(len(lines) - 1, 0, -1):
            html = build_rfq_html(lines, h, d, split=k)
            tmp.write_text(html, encoding="utf-8")
            if not qa_pm(tmp)[1]:
                break
    return _render(html, out_path, logo_path, d)


RFQ_NEVER = ["seed", "margin", "profit", "overhead", "average cost", "average price", "avg unit", "avg cost", "unit cost", "markup",
             "calibrat", "internal", "estimate material", "extended"]


def rfq_text_qa(text):
    """Supplier-facing: no internal prices or words. Any $amount is a leak (the RFQ has blank price columns)."""
    f = []
    if re.search(r"\$\s?\d", text):
        f.append("RFQ shows a dollar amount (internal price leak)")
    for w in RFQ_NEVER:
        if re.search(r"\b" + re.escape(w), text, re.I):
            f.append(f"RFQ contains internal word {w!r}")
    return f


# ---------------------------------------------------------------- quote intake
def quotes_path(project_py):
    return Path(project_py).with_name("quotes.json")


def load_quotes(project_py):
    p = quotes_path(project_py)
    return json.loads(p.read_text()) if p.exists() else []


def add_quote(project_py, quote, lines):
    """Validate and append a supplier quote to the project's quotes.json (the project record)."""
    keys = {L["key"]: L for L in lines}
    for k in ("supplier", "date", "lines"):
        if not quote.get(k):
            raise ValueError(f"quote missing {k}")
    for k, q in quote["lines"].items():
        if k not in keys:
            raise ValueError(f"quote line {k} is not on the RFQ")
        if not isinstance(q.get("unit_price"), (int, float)) or q["unit_price"] < 0:
            raise ValueError(f"quote line {k}: unit_price must be a number")
        L = keys[k]
        if q.get("unit", L["unit"]) not in (L["unit"], L["pack_unit"]):
            raise ValueError(f"quote line {k}: unit {q.get('unit')} is neither {L['unit']} nor {L['pack_unit']}")
    quote.setdefault("status", "REAL"); quote.setdefault("exclusions", [])
    allq = load_quotes(project_py)
    allq = [q for q in allq if not (q["supplier"] == quote["supplier"] and q.get("quote_no") == quote.get("quote_no"))]
    allq.append(quote)
    quotes_path(project_py).write_text(json.dumps(allq, indent=2))
    return allq


def unit_price_est(q, L):
    """Quoted price converted to the estimator's unit for that line."""
    if q.get("unit", L["unit"]) == L["unit"] or not L["pack_per"]:
        return q["unit_price"]
    return q["unit_price"] / L["pack_per"]


def compare_quotes(quotes, lines):
    """Side-by-side comparison. Returns rows + per-supplier totals (complete coverage only counts as complete)."""
    sups = [q["supplier"] for q in quotes]
    rows, tot, missing = [], {s: 0.0 for s in sups}, {s: [] for s in sups}
    for L in lines:
        cells = {}
        for q in quotes:
            ql = q["lines"].get(L["key"])
            if ql:
                ext = round(unit_price_est(ql, L) * L["qty"] * L.get("inches", 1.0), 2)
                cells[q["supplier"]] = {"unit": unit_price_est(ql, L), "ext": ext, "lead": ql.get("lead_days")}
                tot[q["supplier"]] += ext
            else:
                missing[q["supplier"]].append(L["id"])
        best = min(cells, key=lambda s: cells[s]["ext"]) if cells else None
        rows.append({"line": L, "cells": cells, "best": best})
    complete = [s for s in sups if not missing[s]]
    rec = min(complete, key=lambda s: tot[s]) if complete else None
    return {"suppliers": sups, "rows": rows, "totals": {s: round(v, 2) for s, v in tot.items()}, "missing": missing,
            "complete": complete, "recommended": rec,
            "exclusions": {q["supplier"]: q.get("exclusions", []) for q in quotes},
            "status": {q["supplier"]: q.get("status", "REAL") for q in quotes},
            "dates": {q["supplier"]: q.get("date", "") for q in quotes}}


def choose(cmp, choice="lowest"):
    """Per RATES key -> supplier. 'lowest' = recommended complete supplier, gaps filled by the lowest other quote."""
    out = {}
    for r in cmp["rows"]:
        k = r["line"]["key"]
        if isinstance(choice, dict) and k in choice and choice[k] in r["cells"]:
            out[k] = choice[k]
        elif cmp["recommended"] and cmp["recommended"] in r["cells"]:
            out[k] = cmp["recommended"]
        elif r["best"]:
            out[k] = r["best"]
    return out


def apply_quotes(rates, quotes, lines, choice="lowest"):
    """Return (rates COPY with chosen quoted prices, vendor_quotes map for material_list, comparison)."""
    if not quotes:
        return rates, {}, None
    cmp = compare_quotes(quotes, lines)
    pick = choose(cmp, choice)
    R = copy.deepcopy(rates)
    vq = {}
    for r in cmp["rows"]:
        k = r["line"]["key"]
        if k not in pick:
            continue
        s = pick[k]
        grp, name = k.split(".")
        R[grp][name] = round(r["cells"][s]["unit"], 4)
        vq[k] = {"supplier": s, "date": cmp["dates"][s], "status": cmp["status"][s]}
    return R, vq, cmp


def build_comparison_html(cmp, d, pick):
    from pm_summary_template import house_css, band, footer
    S = cmp["suppliers"]
    head = "<tr><th>Line</th><th>Item</th><th class=\"r\">Qty</th>" + "".join(
        f'<th class="r">{s}{" (TEST)" if cmp["status"][s] == "TEST" else ""}</th>' for s in S) + "<th>Used</th></tr>"
    body = ""
    for r in cmp["rows"]:
        L = r["line"]
        cells = "".join((f'<td class="r{" best" if s == r["best"] else ""}">${r["cells"][s]["ext"]:,.2f}'
                         f'<br><span class="lt">{r["cells"][s]["lead"] or "—"} days</span></td>') if s in r["cells"]
                        else '<td class="r miss">missing</td>' for s in S)
        used = pick.get(L["key"], "SEED (no quote)")
        body += f'<tr><td class="b">{L["id"]}</td><td>{L["spec"]}</td><td class="r">{L["qty"]:,.0f} {L["unit"]}</td>{cells}<td class="sm">{used}</td></tr>'
    body += ('<tr class="tot"><td></td><td>Total of quoted lines</td><td></td>' +
             "".join(f'<td class="r">${cmp["totals"][s]:,.2f}</td>' for s in S) + "<td></td></tr>")
    summ = [("Complete quotes", ", ".join(cmp["complete"]) or "none"),
            ("Recommended (lowest complete)", cmp["recommended"] or "none — gaps filled line by line"),
            ("Missing lines", "; ".join(f"{s}: {', '.join(m) or 'none'}" for s, m in cmp["missing"].items())),
            ("Exclusions", "; ".join(f"{s}: {', '.join(e) or 'none'}" for s, e in cmp["exclusions"].items()))]
    facts = "".join(f'<tr><td class="fl">{a}</td><td class="fv">{b}</td></tr>' for a, b in summ)
    test = ('<div class="seed"><b>TEST quote data:</b> at least one quote is marked TEST (made-up, for pipeline testing). '
            'Never use for a real bid.</div>') if "TEST" in cmp["status"].values() else ""
    html_body = (f'{test}<div class="card"><div class="ch"><span class="sq"></span>Quote leveling summary</div><table class="f">{facts}</table></div>'
                 f'<div class="card"><div class="ch"><span class="sq"></span>Side by side (extended at estimate quantity)</div>'
                 f'<table class="t cq">{head}{body}</table><div class="note">Lowest price per line highlighted. Chosen prices replace '
                 f'the SEED averages in the estimate, bid, PM summary and Material List.</div></div>')
    extra = (".cq td, .cq th { font-size:8.2px !important; padding:4px 5px !important; } .cq td.best { background:#e8f4ec; } "
             ".cq td.miss { color:#a23b32; font-style:italic; } .cq .lt { font-size:7px; color:#8a98a5; } "
             ".cq tr.tot td { background:" + "#14206a; color:#fff; font-weight:800; }")
    pg = (f'<div class="page">{band(d, "Supplier Quote Comparison")}<div class="body">{html_body}</div>'
          f'{footer("Quote Comparison", 1)}</div>')
    return f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>{pg}</body></html>'


def build_comparison_pdf(cmp, d, pick, out_path, logo_path):
    from proposal_template import _logo_uri
    d = dict(d); d["_logo"] = _logo_uri(logo_path)
    return _render(build_comparison_html(cmp, d, pick), out_path, logo_path, d)
