"""One command for an oil & gas job: takeoff -> estimate -> sheets -> gates -> repeat check -> release.

    python3 -m domains.oil_gas.run domains/oil_gas/sample_job --out out/SAMPLE
    python3 -m domains.oil_gas.run <job dir> --out <dir> --client [--calibration company_rates.json]

Exit codes: 0 RELEASED · 1 NOT RELEASED (a gate failed; reasons in RELEASE.json and on screen).
--client builds the client quote as a sendable document: refused (exit 1) while any PLACEHOLDER rate is used.
Without --client the quote is stamped DRAFT and everything is INTERNAL.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kit.core import Gate, fmt, gates  # noqa: E402
from domains.oil_gas.estimator import estimate  # noqa: E402

CLIENT_BANNED = ("margin", "markup", "overhead", "profit", "placeholder", "rate key", "internal", "contingency")


def uc(x):
    return f"${x:,.4f}".rstrip("0").rstrip(".") if x < 1 else f"${x:,.2f}"


def estimate_md(E, R, meta):
    j, c = E.job, E.chain
    o = [f"# INTERNAL ESTIMATE - {j['name']}", "", f"Slug {j['slug']} · {date.today():%Y-%m-%d} · rates {R.fingerprint()}", ""]
    ph = R.placeholders_used()
    if ph:
        o += [f"> **CALIBRATION WARNING - {len(ph)} PLACEHOLDER rate(s) priced this job. Not a client number.**", ""]
    o += ["## Summary", "", "| | $ |", "|---|---:|"]
    for k, v in E.by_category().items():
        o.append(f"| {k} | {fmt(v)} |")
    o += [f"| **Direct cost** | **{fmt(c['direct'])}** |", f"| Contingency | {fmt(c['contingency'])} |",
          f"| Overhead | {fmt(c['overhead'])} |", f"| Profit | {fmt(c['profit'])} |", f"| Bond | {fmt(c['bond'])} |",
          f"| Rounding (up) | {fmt(c['rounding'])} |", f"| **Price** | **{fmt(c['price'])}** |", "",
          f"Craft MH {meta['craft_mh']:,.2f} (piping {meta['mh']['piping']:,.2f} · tank {meta['mh']['tank']:,.2f}) · "
          f"{meta['work_days']} work days · {meta['mandays']} man-days · pipe {meta['pipe_lf']:,.0f} LF", "",
          "## Lines", "", "| # | Category | Item | Qty | Unit | Unit cost | Amount | Rate keys | Quantity source |",
          "|---:|---|---|---:|---|---:|---:|---|---|"]
    for i, ln in enumerate(E.lines, 1):
        o.append(f"| {i} | {ln.category} | {ln.item} | {ln.qty:,.2f} | {ln.unit} | {uc(ln.unit_cost)} | "
                 f"{fmt(ln.amount_c)} | {', '.join(ln.rate_keys)} | {ln.qty_source} |")
    return "\n".join(o) + "\n"


def justification_md(E, R, meta, G):
    o = [f"# INTERNAL AI JUSTIFICATION - {E.job['name']}", "",
         "Every number on every sheet traces to a quantity source and a rate with a status and a source.", "",
         "## A. Rates used", "", "| Key | Value | Unit | Status | Source |", "|---|---:|---|---|---|"]
    for k in sorted(R.used):
        t = R.t[k]
        o.append(f"| {k} | {t['value']} | {t['unit']} | {t['status']} | {t['source']} |")
    o += ["", "## B. Assumptions (judgment, disclosed)", ""] + [f"- {a}" for a in E.assumptions or ["None."]]
    o += ["", "## C. RFIs / open items", ""] + [f"- {r}" for r in E.rfis or ["None."]]
    o += ["", "## D. Markup chain (integer cents)", ""]
    for k, v in E.chain.items():
        o.append(f"- {k}: {fmt(v)}")
    o += ["", "## E. Release gates", "", "| Gate | Result | Detail |", "|---|---|---|"]
    for g in G:
        o.append(f"| {g.name} | {'PASS' if g.ok else 'FAIL'} | {g.detail} |")
    return "\n".join(o) + "\n"


def quote_html(E, R, client):
    j, c = E.job, E.chain
    draft = bool(R.placeholders_used())
    cats = {}
    for ln in E.lines:   # client sees scope groups, never rates or markup
        grp = {"Material": "Materials", "Labor": "Installation labor", "Equipment": "Equipment",
               "Subcontract": "Testing, NDE and foundations", "HSE": "Health, safety and environment",
               "Permits": "Permits", "General Conditions": "Mobilization and site costs"}[ln.category]
        cats[grp] = cats.get(grp, 0) + ln.amount_c
    # spread markup over the groups in proportion so the schedule of values sums to the price exactly
    tot, keys, alloc, run = sum(cats.values()), list(cats), {}, 0
    for k in keys[:-1]:
        alloc[k] = c["price"] * cats[k] // tot
        run += alloc[k]
    alloc[keys[-1]] = c["price"] - run
    rows = "".join(f"<tr><td>{html.escape(k)}</td><td class=n>{fmt(v)}</td></tr>" for k, v in alloc.items())
    rfis = "".join(f"<li>{html.escape(r)}</li>" for r in E.rfis)
    stamp = "<div class=stamp>DRAFT - NOT A PRICE - rates not yet calibrated</div>" if draft else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Quote {html.escape(j['slug'])}</title>
<style>body{{font-family:Inter,Arial,sans-serif;max-width:820px;margin:40px auto;color:#1b2430}}h1{{color:#14304d}}
table{{width:100%;border-collapse:collapse}}td{{border-bottom:1px solid #dde3ea;padding:6px}}.n{{text-align:right}}
.stamp{{border:2px solid #b42318;color:#b42318;padding:8px;font-weight:700;margin:12px 0}}tfoot td{{font-weight:700}}</style>
</head><body>{stamp}<h1>Quote - {html.escape(j['name'])}</h1>
<p>Client: {html.escape(j['client'])} · Site: {html.escape(j['site'])} · Date: {date.today():%B %d, %Y}</p>
<h2>Schedule of values</h2><table>{rows}<tfoot><tr><td>Total</td><td class=n>{fmt(c['price'])}</td></tr></tfoot></table>
<h2>Clarifications and open items</h2><ul>{rfis}</ul>
<p>Quantities are estimated from the documents listed and are subject to field verification.</p>
<h2>How to accept this quote</h2><p>Award by written purchase order, subcontract or notice to proceed referencing
quote {html.escape(j['slug'])}. Valid [VALIDITY PERIOD TBD] from the date above; material escalation per [ESCALATION TERMS TBD].</p>
</body></html>"""


def rfq_md(E):
    o = [f"# REQUEST FOR QUOTE - materials - {E.job['slug']}", "", "Please quote unit price, lead time and freight.",
         "", "| Item | Qty | Unit |", "|---|---:|---|"]
    for ln in E.lines:
        if ln.category == "Material" and ln.unit not in ("$ labor",):
            o.append(f"| {ln.item} | {ln.qty:,.2f} | {ln.unit} |")
    return "\n".join(o) + "\n"


def run(job_dir, out, client=False, calibration=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    E, R, meta = estimate(job_dir, calibration)
    G = gates(E, R, client)
    slug = E.job["slug"]
    q = quote_html(E, R, client)
    import re
    visible = re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", " ", q, flags=re.S)).lower()
    words = [w for w in CLIENT_BANNED if w in visible]
    G.append(Gate("Client words", not words, "no internal words on the quote" if not words else f"found: {words}"))
    # repeat check: a fresh process must price the same job to the cent with identical lines
    cmd = [sys.executable, "-I", "-c",
           "import sys,json;sys.path.insert(0,sys.argv[1]);from domains.oil_gas.estimator import estimate;"
           "E,R,m=estimate(sys.argv[2],sys.argv[3] or None);"
           "print(json.dumps([E.chain['price'],[(l.item,l.amount_c) for l in E.lines]]))",
           str(ROOT), str(job_dir), calibration or ""]
    other = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    mine = [E.chain["price"], [[ln.item, ln.amount_c] for ln in E.lines]]
    G.append(Gate("Repeatable", other == mine, "fresh process re-priced to the cent" if other == mine else "DIFFERENT"))
    files = {f"INTERNAL-ESTIMATE-{slug}.md": estimate_md(E, R, meta),
             f"INTERNAL-JUSTIFICATION-{slug}.md": justification_md(E, R, meta, G),
             f"RFQ-{slug}.md": rfq_md(E),
             f"QUOTE-{slug}{'' if client else '-DRAFT'}.html": q}
    released = all(g.ok for g in G)
    for name, body in files.items():
        (out / name).write_text(body)
    rec = {"slug": slug, "price_cents": E.chain["price"], "released": released,
           "gates": [{"name": g.name, "ok": g.ok, "detail": g.detail} for g in G],
           "placeholder_rates": R.placeholders_used(), "rfis": len(E.rfis), "meta": meta,
           "files": {n: hashlib.sha256(b.encode()).hexdigest()[:16] for n, b in files.items()}}
    (out / "RELEASE.json").write_text(json.dumps(rec, indent=1))
    for g in G:
        print(f"{'PASS' if g.ok else 'FAIL'}  {g.name}: {g.detail}")
    print(f"{'RELEASED' if released else 'NOT RELEASED'} - {slug} {fmt(E.chain['price'])} -> {out}")
    return 0 if released else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--client", action="store_true", help="sendable client quote (refused on placeholder rates)")
    ap.add_argument("--calibration", help="company rates overlay json (COMPANY values with sources)")
    a = ap.parse_args(argv)
    return run(a.job_dir, a.out, a.client, a.calibration)


if __name__ == "__main__":
    sys.exit(main())
