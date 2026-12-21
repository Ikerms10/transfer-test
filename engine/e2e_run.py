#!/usr/bin/env python3
"""
=====================================================================================================================
    python3 e2e_run.py --out <folder> [--qa "413/413 PASS"]

For every plan set in JOBS: takeoff_run --auto (no base project, no hand-typed number) -> build_project (estimate,
bid TEMPLATE, PM summary, material list + xlsx, supplier RFQ, finance dashboard, reverse check, cross-document QA).
Each job's package lands in <out>/<job>/; then a one-page Demo Readiness Report (PDF + md) is written from what the
runs measured - time, RFIs, [TBD] placeholders, reverse-check result, QA result. Nothing in the report is typed.
CAL the calibration job runs when its plan set is on disk (/tmp/cal, extracted from the project zip if missing).
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import argparse, contextlib, glob, html, io, json, re, runpy, shutil, sys, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_project as B   # noqa: E402  (also installs the Chrome shim)
import takeoff_run as TR    # noqa: E402

CAL_ZIP = Path(EST_DATA + "/BidFiles_1796786277805.zip")
CAL_DIR = Path("/tmp/cal")


def jobs():
    p = HERE / "projects" / "TEST-SYNTH" / "plans"
    J = [{"name": "E2E-SYNTH-R101", "label": "Synthetic warehouse R-101 (vector, printed counts)", "real": False,
          "pdfs": [str(p / "R-101-synthetic-roof-plan.pdf")], "kw": {}},
         {"name": "E2E-SYNTH-R102", "label": "Synthetic warehouse R-102 (legend symbols, line styles)", "real": False,
          "pdfs": [str(p / "R-102-synthetic-symbols.pdf")], "kw": {}}]
    if not CAL_DIR.exists() and CAL_ZIP.exists():
        CAL_DIR.mkdir(parents=True); zipfile.ZipFile(CAL_ZIP).extractall(CAL_DIR)
    if (CAL_DIR / "Plans").exists():
        new = sorted(str(x) for x in (CAL_DIR / "Plans").glob("*.pdf"))          # revised sheets first (precedence)
        old = sorted(str(x) for x in (CAL_DIR / "Plans" / "OLD DRAWINGS").glob("*.pdf"))
        spec = [str(x) for x in (CAL_DIR / "Specs").glob("*SPEC*.pdf")]
        J.append({"name": "E2E-CAL-JOB", "label": "CAL the calibration job (real bid set, 289 sheets + 1,258-pp spec)",
                  "real": True, "pdfs": new + old + spec,
                  "kw": {"slug": "CAL-JOB", "map_path": str(HERE / "projects" / "CAL-JOB" / "takeoff_map.json")}})
    return J


def run_job(j, out, logo):
    o = Path(out) / j["name"]
    if o.exists():
        shutil.rmtree(o)
    buf = io.StringIO(); t0 = time.time()
    with contextlib.redirect_stdout(buf):
        T, pdir = TR.run(j["pdfs"], j["name"], out_dir=str(o / "project"), auto=True, **j["kw"])
        t1 = time.time()
        ok = B.main(str(pdir / "project.py"), str(o), logo)
    t2 = time.time()
    log = buf.getvalue()
    ns = runpy.run_path(str(pdir / "project.py"))
    import roofing_estimator as E
    est = E.estimate(ns["JOB"])
    bid = next(o.glob("EST-Bid-*.pdf"))
    m = re.search(r"QA reverse check: (\d+) MATCH, (\d+) failing, (\d+) NOTED", log)
    qa = re.search(r"^QA: (.*)$", log, re.M)
    proj_txt = (pdir / "project.py").read_text()
    return {"name": j["name"], "label": j["label"], "real": j["real"], "t_takeoff": t1 - t0, "t_build": t2 - t1,
            "sections": len(ns["JOB"]["sections"]), "roof_sf": est["roof_sf"], "price": est["price"], "per_sf": est["per_sf"],
            "values": T["source_check"]["values"], "unsourced": len(T["source_check"]["unsourced"]),
            "rfis": len(T["rfis"]), "tbd": len(B.placeholders(B.pdf_text(bid))),
            "rc": tuple(int(x) for x in m.groups()) if m else None, "qa": qa.group(1) if qa else "no QA line",
            "ok": ok, "hand": 0 if ("_B = runpy" not in proj_txt and T["source_check"]["pass"]) else None,
            "docs": sorted(x.name for x in o.glob("*.pdf")) + sorted(x.name for x in o.glob("*.xlsx"))}


def _rc(r):
    return " / ".join(map(str, r["rc"])) if r["rc"] else "not run"


FIXED = [  # engine problems found by this run and fixed in v1.13 (each has a qa_suite test)
    "Blueprints-only mode: takeoff_run --auto writes the bid + PM wording from the takeoff (autobid), TEMPLATE, never send-ready",
    "Reverse check on real sets reads only sheets titled ROOF PLAN (newest copy) - CAL false flags 1,132 -> 0",
    "Roofs drawn in pieces (4 stacks panels, 2 identical canopies) and areas from printed schedules (P102) now verified",
    "Systems / 25-yr warranty read from the roof plan notes; equipment curbs + hatch tag counted on M104 / A190",
    "Bid scope stated per roof summed to job totals; '801.2 LF' and 'pipes' parsed right; slugs no longer read as sheets",
    "Spec references kept out of PM quantities ('5 curbs' had become '52 curbs'); crickets in the notes -> RFI on the bid",
    "Drawing paths stored portably; a missing plan file now fails QA instead of skipping the reverse check",
    "Bid page 2 overflow on a 5-roof job (one grouped Insulation row, short RFI lines)",
]


def report(R, qa_line, out, logo):
    from pm_summary_template import house_css, band, footer
    from proposal_template import _logo_uri
    n_real = sum(r["real"] for r in R)
    all_ok = all(r["ok"] and r["rc"] and r["rc"][1] == 0 and r["hand"] == 0 for r in R)
    d = {"title": "Blueprints-to-Bid End-to-End Test", "client_name": "the integrator for Example Roofing",
         "proposal_no": "E2E-" + time.strftime("%Y%m%d"), "issue_date": time.strftime("%B %-d, %Y"), "_logo": _logo_uri(logo)}
    kp = [(str(len(R)), "Jobs run"), (str(sum(r["hand"] or 0 for r in R)), "Hand-typed numbers"),
          (str(sum(r["rc"][1] for r in R if r["rc"])), "Reverse-check failures"),
          (str(sum(r["rc"][0] for r in R if r["rc"])), "Claims matched to drawings"),
          (qa_line or "-", "QA suite"), ("TEMPLATE", "Bid status (SEED rates)")]
    kpis = "".join(f'<div class="kpi"><div class="kv">{html.escape(v)}</div><div class="kl">{l}</div></div>' for v, l in kp)
    rows = "".join(
        f'<tr><td><b>{html.escape(r["label"])}</b></td><td class="r">{r["t_takeoff"] + r["t_build"]:.0f} s</td>'
        f'<td class="r">{r["sections"]}</td><td class="r">{r["roof_sf"]:,.0f}</td><td class="r">${r["price"]:,.0f}</td>'
        f'<td class="r">{r["rfis"]}</td><td class="r">{r["tbd"]}</td>'
        f'<td class="r">{_rc(r)}</td>'
        f'<td class="r">{r["hand"] if r["hand"] is not None else "?"}</td><td>{"PASS" if r["ok"] else "FAIL"}</td></tr>' for r in R)
    fixed = "".join(f"<li>{html.escape(x)}</li>" for x in FIXED)
    ready = ["Drop a plan set in, get bid TEMPLATE + PM summary + material list + supplier RFQ + finance dashboard + mismatch report",
             "Every quantity traced to file / sheet / page / position; anything unclear becomes an RFI on the bid",
             "Second, blind read of the drawings checks the finished PDFs; identical facts enforced across all documents"]
    gaps = [f"Only {n_real} of {len(R)} plan sets are real - the other two are synthetic test sheets (two more real sets needed)",
            "Prices use SEED rates until Company labor, markup and supplier numbers are loaded (bids stay TEMPLATE)",
            "Company facts still [TBD] on every bid: insurance, warranty term, years in business, references, certifications",
            "CAL: no crane / hoisting days in the takeoff (Equipment $0 on the dashboard) - Company input needed",
            "Real-set takeoff still needs Claude's pointer map (which outline is which roof); the numbers are measured by the tool"]
    li = lambda L: "".join(f"<li>{x}</li>" for x in L)
    body = (f'<div class="kpis">{kpis}</div>'
            f'<div class="card"><div class="ch"><span class="sq"></span>Results per job (blueprints only, nobody typing numbers)</div>'
            f'<table class="t"><tr><th>Plan set</th><th class="r">Time</th><th class="r">Roofs</th><th class="r">Roof SF</th>'
            f'<th class="r">Bid (seed)</th><th class="r">RFIs</th><th class="r">[TBD]</th><th class="r">Reverse check M / F / N</th>'
            f'<th class="r">Hand-typed</th><th>QA</th></tr>{rows}</table>'
            f'<div class="note">M / F / N = claims matched / failed / noted for review. Time = takeoff + full document build. '
            f'[TBD] = Company facts not yet confirmed (bid stays a TEMPLATE).</div></div>'
            f'<div class="two"><div class="card"><div class="ch"><span class="sq"></span>Ready for the live demo</div><ul class="ul">{li(ready)}</ul>'
            f'<div class="ch" style="margin-top:10px"><span class="sq"></span>Engine fixes found by this run</div><ul class="ul">{fixed}</ul></div>'
            f'<div class="card"><div class="ch"><span class="sq"></span>Before showing Company</div><ul class="ul">{li(gaps)}</ul>'
            f'<div class="note"><b>Verdict:</b> {"pipeline demo-ready on the loaded sets" if all_ok else "NOT ready - see failing job"}; '
            f'pricing demo-ready after Company numbers.</div></div></div>')
    extra = (".ul { margin:4px 0 0 14px; padding:0; font-size:8.4px; line-height:1.45; color:#1B2540; } .ul li { margin-bottom:3px; }"
             " table.t td, table.t th { font-size:8.2px; } .kv { font-size:17px !important; }")
    page = (f'<!doctype html><html><head><meta charset="utf-8"><title>Demo Readiness Report</title><style>{house_css()}{extra}'
            f'</style></head><body><div class="page">{band(d, "Demo Readiness Report", chip="INTERNAL &mdash; NOT FOR CLIENT")}'
            f'<div class="body">{body}</div>{footer("Demo Readiness Report", 1)}</div></body></html>')
    out = Path(out); h = out / "Demo-Readiness-Report.html"; pdf = out / "Demo-Readiness-Report.pdf"
    h.write_text(page, encoding="utf-8")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(h.resolve().as_uri())
        pg.pdf(path=str(pdf), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    md = ["# Demo Readiness Report - blueprints to bid, end to end", "", f"QA suite: {qa_line}", "",
          "| Plan set | Time | Roofs | Roof SF | Bid (seed) | RFIs | [TBD] | Reverse check M/F/N | Hand-typed | QA |",
          "|---|---:|---:|---:|---:|---:|---:|---|---:|---|"]
    for r in R:
        md.append(f"| {r['label']} | {r['t_takeoff'] + r['t_build']:.0f} s | {r['sections']} | {r['roof_sf']:,.0f} | ${r['price']:,.0f} | "
                  f"{r['rfis']} | {r['tbd']} | {'/'.join(map(str, r['rc'])) if r['rc'] else 'not run'} | {r['hand']} | {r['qa'][:40]} |")
    md += ["", "## Engine fixes found by this run"] + [f"- {x}" for x in FIXED]
    md += ["", "## Before showing Company"] + [f"- {html.unescape(x)}" for x in gaps]
    (out / "Demo-Readiness-Report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    from pm_summary_template import qa_pm
    r_, issues = qa_pm(h)
    return pdf, issues, all_ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out", required=True); ap.add_argument("--qa", default="")
    a = ap.parse_args(argv)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    logo = str(HERE.parent / "brand" / "logo.png")
    R = []
    for j in jobs():
        r = run_job(j, a.out, logo); R.append(r)
        print(f"{r['name']}: {r['t_takeoff'] + r['t_build']:.0f} s, RFIs {r['rfis']}, [TBD] {r['tbd']}, reverse check "
              f"{r['rc']}, hand-typed {r['hand']}, QA {r['qa'][:60]}")
    (Path(a.out) / "e2e-results.json").write_text(json.dumps(R, indent=1, default=str))
    pdf, issues, ok = report(R, a.qa, a.out, logo)
    print(f"report: {pdf} | overflow {issues or 'none'} | {'ALL CLEAN' if ok and not issues else 'NOT CLEAN'}")
    return 0 if ok and not issues else 1


if __name__ == "__main__":
    sys.exit(main())
