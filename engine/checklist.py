"""v1.15 Company Project Check List (INTERNAL) - the company's own one-page intake form, filled from the takeoff.

filled from project.py (JOB + TAKEOFF). Anything the drawings do not state stays a visible [ ... ] blank or an RFI -
takeoff carries them, else the wind RFI.

Usage:  python3 checklist.py <project.py> <out_dir> [logo]
"""
import html, re, runpy, sys
from pathlib import Path

import roofing_estimator as E

HERE = Path(__file__).resolve().parent
BLANK = "[ESTIMATOR TO CONFIRM]"


def _v(d, k):
    x = (d or {}).get(k)
    return x.get("value") if isinstance(x, dict) else x


def _first(F, k):
    x = (F or {}).get(k) or []
    return x[0] if x else None


def fields(ns):
    JOB, T = ns["JOB"], ns.get("TAKEOFF", {})
    F, J = T.get("facts", {}), T.get("job", {})
    est = E.estimate(JOB)
    secs = JOB["sections"]
    tsec = {s.get("name"): s for s in T.get("sections", [])}
    deck_sq = {}
    for s in secs:
        d = str(_v(tsec.get(s["name"]), "deck") or "").lower()
        kind = "Concrete" if "concrete" in d else "Wood" if ("wood" in d or "plywood" in d) else "Metal" if d else None
        if kind:
            deck_sq[kind] = deck_sq.get(kind, 0) + s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25)) / 100
    met = [s for s in secs if E.scope_of(s["system"]) == "metal"]
    low = [s for s in secs if E.scope_of(s["system"]) != "metal"]
    import autobid as AB
    desc = []
    for s in secs:
        ins = _v(tsec.get(s["name"]), "insulation")
        desc.append(f"{s['name']}: {AB.sys_text(s)}" + (" over LWIC" if s.get("lwic") else "")
                    + (f" over {ins}" if ins and not s.get("lwic") else ""))
    g = lambda k: sum(s.get(k, 0) or 0 for s in secs)
    wy = JOB.get("warranty_years")
    vult, risk = _v(J, "wind_vult_mph"), _v(J, "risk_category")
    wz = [r for r in T.get("rfis", []) if "wind" in r.lower() and "zone" in r.lower()]
    fbc = _first(F, "fbc")
    BF = {k: v["value"] for k, v in (T.get("bid_facts") or {}).items()}   # 1.24: sourced client / site facts
    m = re.search(r",\s*([^,]+),\s*(?:FL|Florida)\b", BF.get("site_address", ""))
    city = f"{m.group(1).strip()}, Florida" if m else "[CITY TBD], Florida"
    gc = BF.get("client_name", BLANK)
    rows = [
        ("Project", [("Name of project", T.get("name") or JOB.get("name", BLANK)), ("City / State", city),
                     ("County (sales tax)", JOB.get("county", BLANK)), ("Architect", BLANK), ("General contractor(s)", gc),
                     ("Owner", BLANK)]),
        ("Size & deck", [("Project overall squares", f"{est['roof_sq']:,.1f} SQ (sloped)"),
                         ("Metal deck squares", f"{deck_sq.get('Metal', 0):,.1f} SQ" if deck_sq.get("Metal") else BLANK),
                         ("Concrete deck squares", f"{deck_sq.get('Concrete', 0):,.1f} SQ" if deck_sq.get("Concrete") else "-"),
                         ("Wood deck squares", f"{deck_sq.get('Wood', 0):,.1f} SQ" if deck_sq.get("Wood") else "-")]),
        ("Roof systems", [("Metal roofing manufacturer", "[MANUFACTURER - per spec / supplier quote]" if met else "-"),
                          ("Low slope manufacturer", "[MANUFACTURER - per spec / supplier quote]" if low else "-"),
                          ("Shingles / tile", "-")]
         + [(f"System {chr(65 + i)}", d) for i, d in enumerate(desc[:5])]),
        ("Warranty", [("Manufacturer warranty", f"{wy}-yr NDL" if wy else "[TERM - see warranty RFI]"),
                      ("Wind rider / MPH", "[PER SPEC]"), ("Roof contractor warranty", "2 yr (Company standard)"),
                      ("Factory Mutual insured", "No (FM assemblies excluded)" if not _first(F, "fm_ul") else
                       "[FM named in spec - confirm]")]),
        ("Wind", [("Wind velocity zone (risk / exposure)", f"Risk {risk}" if risk else BLANK),
                  ("Ultimate wind speed", f"{vult} mph" if vult else BLANK),
                  ("Uplift pressures field / perimeter / corner (ASD = ult x 0.6)",
                   "RFI - zone widths not drawn" if wz else BLANK),
                  ("Code", fbc["value"] + f" ({fbc['sheet']})" if fbc else BLANK)]),
        ("Structure", [("Steel bar joist spacing", BLANK), ("Metal deck gauge", BLANK), ("Metal deck ksi", BLANK)]),
        ("Metal & accessories", [("Metal coping type", f"{g('coping_lf'):,.0f} LF - [TYPE PER SPEC]" if g("coping_lf") else "RFI - not measured"),
                                 ("Coping wind warranty", "[PER SPEC]"),
                                 ("Wood blocking in contract", f"{g('blocking_lf'):,.0f} LF" if g("blocking_lf") else "RFI - not quantified"),
                                 ("Roof hatches", f"{g('hatch'):.0f} (type / size per spec)" if g("hatch") else "None on takeoff"),
                                 ("Walkpads", f"{g('walkway_sf'):,.0f} SF" if g("walkway_sf") else "None on takeoff")]),
    ]
    return rows


def html_doc(ns, d):
    from pm_summary_template import house_css, band, footer
    e = lambda s: html.escape(str(s))
    cards = []
    for title, fs in fields(ns):
        tr = "".join(f'<tr><td class="fl">{e(k)}</td><td class="fv">{e(v)}</td></tr>' for k, v in fs)
        cards.append(f'<div class="card"><div class="ch"><span class="sq"></span>{e(title)}</div><table class="f">{tr}</table></div>')
    note = ('<div class="note">Company intake form (same fields as Company\'s own Project Check List), filled from the takeoff. '
            'Bracketed items are not on the drawings: the estimator fills them before pricing. Nothing is guessed.</div>')
    body = note + "".join(cards)
    extra = "table.f td { font-size:8.6px !important; padding:3.2px 7px !important; } .card { margin-top:8px; }"
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head><body>'
            f'<div class="page">{band(d, "Project Check List")}<div class="body">{body}</div>'
            f'{footer("Project Check List", 1)}</div></body></html>')


def build(project_py, out_dir, logo):
    import build_project  # noqa: F401  (system-Chrome shim in cloud containers)
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    ns = runpy.run_path(str(project_py))
    slug = ns.get("SLUG") or ns["JOB"].get("name", "Job")
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    d = {"title": __import__("html").escape((ns.get("TAKEOFF") or {}).get("name") or ns["JOB"].get("name", slug)), "client_name": "Internal intake", "proposal_no": (ns.get("BID") or {}).get("proposal_no") or slug,
         "issue_date": __import__("datetime").date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = out / f"INTERNAL-Project-Check-List-{slug}.html"
    h.write_text(html_doc(ns, d), encoding="utf-8")
    pdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    return {"pdf": pdf, "html": h, "overflow": issues, "clearance": clear}


if __name__ == "__main__":
    a = sys.argv[1:]
    r = build(a[0], a[1], a[2] if len(a) > 2 else str(HERE.parent / "brand" / "logo.png"))
    print("Check list:", r["pdf"], "| overflow:", r["overflow"] or "none")
    sys.exit(1 if r["overflow"] else 0)
