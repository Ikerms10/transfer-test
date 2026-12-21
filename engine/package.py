#!/usr/bin/env python3
"""package.py - v1.19 (Gaizka): one unified PDF per job - cover + contents + every sheet, bookmarked.

    python3 package.py <release_dir> [project.py] [logo]
    (new_job.py writes it last, after every sheet passed QA)

Output: INTERNAL-Bid-Package-<slug>.pdf. INTERNAL because it carries internal sheets - the client gets the Bid PDF alone.
Sheets are copied page for page (no re-render), so every number is the one already QA'd in its own sheet.
"""
import datetime, html, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDER = [  # (file prefix, title, what it is)
    ("EST-Bid-", "Client Bid", "The proposal that goes to the GC / owner."),
    ("EST-PM-Summary-", "PM Summary", "Internal handoff: budget, schedule, procurement, open items."),
    ("INTERNAL-AI-Justification-", "AI Justification", "Why every number is what it is: source, rule, rate, markup."),
    ("INTERNAL-Penny-Audit-", "Penny Audit", "Independent re-check of every number on every sheet, to the cent."),
    ("INTERNAL-Reverse-Trace-", "Reverse Trace", "The finished package walked back to the drawings, layer by layer."),
    ("EST-Mismatch-Report-", "Drawing Check", "Reverse check: the finished bid re-read against the drawings."),
    ("EST-Material-List-", "Material List", "Every material, waste, order packs and price source."),
    ("EST-Supplier-RFQ-", "Supplier RFQ", "Quantities for supplier quotes (no prices)."),
    ("INTERNAL-Finance-Dashboard-", "Finance Dashboard", "Cost breakdown, $/SF, rate status, bid status."),
    ("INTERNAL-Project-Check-List-", "Project Check List", "Company&rsquo;s project check list, filled from the takeoff."),
    ("INTERNAL-Please-Trace-", "Please Trace", "Measured quantities ranked by dollars riding on each."),
    ("INTERNAL-Edge-vs-Takeoff-", "Edge vs Drawing Takeoff", "Company&rsquo;s own Edge takeoff priced next to ours."),
    ("INTERNAL-Bid-vs-Actual-", "Bid vs Company Actual", "Engine price against Company&rsquo;s real number."),
]


def sheets(rel):
    rel = Path(rel)
    out = []
    for pre, title, what in ORDER:
        f = sorted(p for p in rel.glob(f"{pre}*.pdf"))
        if f:
            out.append((f[0], title, what))
    return out


def cover_html(d, items, kp):
    from pm_summary_template import house_css, band, footer
    kpis = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{k}</div></div>' for k, v in kp)
    rows = "".join(f'<tr><td class="r">{i}</td><td class="b">{t}</td><td>{w}</td><td class="r">{p}</td><td class="r">{n}</td></tr>'
                   for i, (t, w, p, n) in enumerate(items, 1))
    body = (f'<div class="kpis">{kpis}</div>'
            '<div class="card"><div class="ch"><span class="sq"></span>Contents</div><table class="t">'
            '<tr><th class="r">#</th><th>Sheet</th><th>What it is</th><th class="r">Starts on page</th><th class="r">Pages</th></tr>'
            f'{rows}</table><div class="note">Every sheet is the released, QA-passed file, copied page for page. The client '
            'receives the Client Bid alone; everything else is internal to Company.</div></div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}</style></head><body>'
            f'<div class="page">{band(d, "Bid Package")}<div class="body">{body}</div>{footer("Bid Package", 1)}</div></body></html>')


def build(rel, project_py=None, logo=None):
    import pymupdf
    import build_project  # noqa: F401
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    rel = Path(rel)
    logo = logo or str(HERE.parent / "brand" / "logo.png")
    S = sheets(rel)
    if not S:
        raise FileNotFoundError(f"no sheets in {rel}")
    slug = S[0][0].stem.split("EST-Bid-")[-1]
    ns = runpy.run_path(str(project_py)) if project_py else {}
    jname = (ns.get("TAKEOFF") or {}).get("name") or (ns.get("JOB") or {}).get("name") or slug
    kp = []
    if ns.get("JOB"):
        import roofing_estimator as E
        e = E.estimate(ns["JOB"])
        kp = [("Bid", f"${e['price']:,.0f}"), ("Roof area (SF)", f"{e['roof_sf']:,.0f}"), ("$ / SF", f"${e['per_sf']:,.2f}"),
              ("RFIs", str(len((ns.get("TAKEOFF") or {}).get("rfis") or []))), ("Sheets", str(len(S)))]
    docs = [pymupdf.open(str(f)) for f, _, _ in S]
    start, items = 2, []
    for (f, t, w), dd in zip(S, docs):
        items.append((t, w, start, dd.page_count)); start += dd.page_count
    d = {"title": f"{html.escape(jname)} - complete bid package", "client_name": "Internal (Company estimating)",
         "proposal_no": (ns.get("BID") or {}).get("proposal_no") or slug, "issue_date": datetime.date.today().strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    h = rel / f".cover-{slug}.html"
    h.write_text(cover_html(d, items, kp), encoding="utf-8")
    cpdf = h.with_suffix(".pdf")
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(cpdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    clear, issues = qa_pm(h)
    out = pymupdf.open(str(cpdf))
    toc = [[1, "Contents", 1]]
    for (f, t, w), dd, (_, _, st, n) in zip(S, docs, items):
        out.insert_pdf(dd)
        toc.append([1, html.unescape(t), st])
    out.set_toc(toc)
    out.set_metadata({"title": f"{jname} - bid package", "author": "Example Roofing Co. (engine)",
                      "subject": "INTERNAL - not for client"})
    pdf = rel / f"INTERNAL-Bid-Package-{slug}.pdf"
    out.save(str(pdf), garbage=3, deflate=True)
    total = out.page_count
    out.close(); [x.close() for x in docs]
    h.unlink(missing_ok=True); cpdf.unlink(missing_ok=True)
    return {"pdf": pdf, "pages": total, "sheets": [t for _, t, _ in S], "items": items, "overflow": issues}


if __name__ == "__main__":
    a = sys.argv[1:]
    r = build(a[0], a[1] if len(a) > 1 else None, a[2] if len(a) > 2 else None)
    print(f"Bid package: {r['pages']} pages, {len(r['sheets'])} sheets -> {r['pdf']} | overflow: {r['overflow'] or 'none'}")
    sys.exit(1 if r["overflow"] else 0)


def make_zip(rel, slug=None):
    """v1.21: one zip per job, laid out for management:
        1 - SEND TO CLIENT/   the client bid alone
        2 - BID PACKAGE (all sheets in one PDF)/
        3 - SHEETS/           every sheet on its own, numbered in package order (+ Material List .xlsx)
    Files are the released ones, byte for byte."""
    import zipfile
    rel = Path(rel)
    S = sheets(rel)
    slug = slug or S[0][0].stem.split("EST-Bid-")[-1]
    z = rel / f"EST-Bid-{slug}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as Z:
        bid = next((f for f, t, _ in S if t == "Client Bid"), None)
        if bid:
            Z.write(bid, f"1 - SEND TO CLIENT/{bid.name}")
        pk = rel / f"INTERNAL-Bid-Package-{slug}.pdf"
        if pk.exists():
            Z.write(pk, f"2 - BID PACKAGE (all sheets in one PDF)/{pk.name}")
        for i, (f, t, _) in enumerate(S, 1):
            Z.write(f, f"3 - SHEETS/{i:02d} {html.unescape(t)} - {f.name}")
        for x in sorted(list(rel.glob("*.xlsx")) + list(rel.glob("INTERNAL-Takeoff-Export-*.csv"))):
            Z.write(x, f"3 - SHEETS/{x.name}")
    return z
