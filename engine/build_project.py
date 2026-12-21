#!/usr/bin/env python3
"""
==================================================================
    python3 build_project.py <project.py> <out_dir> <logo.png>

<project.py> defines three dicts (see projects/SAMPLE/project.py):
    JOB  -> roofing_estimator job (takeoff)            [omit + set BID["total"] etc. if Company gives a price]
    BID  -> proposal_template data dict      (client-facing; price fields auto-filled)
    PM   -> pm_summary_template data dict   (internal; budget/KPIs auto-filled)
Outputs to <out_dir>:
    EST-Bid-<SLUG>.pdf · EST-PM-Summary-<SLUG>.pdf · Internal-Estimate-<SLUG>.md
and runs QA on both (footer clearance >= 40 px, SOV sum = base bid = cover total, license line).
"""
import os, sys, runpy, re, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Cloud-container shim: Playwright's bundled Chromium may be undownloadable; use system Chrome if present.
if os.path.exists("/usr/bin/google-chrome") and not os.environ.get("EST_NO_CHROME_SHIM"):
    from playwright.sync_api._generated import BrowserType
    _orig = BrowserType.launch
    def _launch(self, **kw):
        kw.setdefault("executable_path", "/usr/bin/google-chrome"); kw.setdefault("args", ["--no-sandbox"])
        return _orig(self, **kw)
    BrowserType.launch = _launch

from roofing_estimator import estimate, report_md, to_sov, benchmark
from references import REFERENCES
from proposal_template import build_proposal, qa_overflow, BRAND
from pm_summary_template import build_pm_summary, pm_from_estimate, qa_pm
from material_list import material_list, pm_material_rows, build_material_pdf, build_material_xlsx
import rfq as RFQM


def _num(s):
    return float(re.sub(r"[^0-9.\-]", "", s))


# v1.4 content QA — client bid must read as a quote, carry required language, and leak nothing internal.
BID_MUST = ["How to Accept This Quote", "valid for 90 days", "escalation", "LICENSE-NO-1", "LICENSE-NO-2"]
BID_NEVER = ["overhead", "profit", "margin", "contingency", "internal", "signature", "sign here", "signed by",
             "gaf certified", "google guaranteed", "master elite", "calibrat", "floor price",
             "insured", "certificates of insurance", "years in florida",
             # v1.12 (Master Prompt 8): finance dashboard / cost tracker content can never ride on a client bid
             "finance dashboard", "cost tracker", "not for client", "budget vs actual"]


# visible bracketed tokens, e.g. [INSURANCE CARRIER & LIMITS TBD]. Allowed in template/demo builds, listed on the
# PM summary, and a build with SEND_READY = True FAILS while any remain. Bare "TBD" (no brackets) is not allowed on a bid.
PLACEHOLDER_RE = re.compile(r"\[[^\[\]]*?\bTBD\b[^\[\]]*?\]")


def placeholders(text):
    seen = []
    for m in PLACEHOLDER_RE.findall(text):
        if m not in seen:
            seen.append(m)
    return seen


def _text(html):
    import html as H
    t = re.sub(r"<style.*?</style>|<script.*?</script>|<[^>]+>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", H.unescape(t))


def content_qa(slug, bid_html, pm_html, BID, est, send_ready=False, template=False):
    f = []
    bt, pt = _text(bid_html), _text(pm_html)
    ph = placeholders(bt)
    if send_ready and ph:
        f.append(f"SEND_READY but {len(ph)} placeholder(s) still open: " + ", ".join(ph))
    if re.search(r"\bTBD\b", PLACEHOLDER_RE.sub(" ", bt)):
        f.append("bid has a bare 'TBD' — use a bracketed placeholder like [ITEM TBD]")
    for p_ in ph:
        if p_ not in pt:
            f.append(f"PM summary does not list open placeholder {p_}")
    for w in BID_MUST:
        if w.lower() not in bt.lower():
            f.append(f"bid missing required text: {w!r}")
    for w in BID_NEVER:
        if re.search(r"\b" + re.escape(w), bt, re.I):
            f.append(f"bid contains internal/forbidden text: {w!r}")
    sample = slug.upper().startswith(("SAMPLE", "TEST"))
    # v1.13 (MP7): a generated TEMPLATE (project.py TEMPLATE = True, never SEND_READY, placeholders open) may carry SEED
    # pricing for an internal end-to-end run; it can never be sent. Everything else keeps the original block.
    tmpl_ok = template and not send_ready and bool(ph)
    if est and est["seed_rates"] and not sample and not tmpl_ok:
        f.append("SEED rates on a non-sample client bid — calibrate RATES before sending")
    if re.search(r"\bseed\b", bt, re.I) and not sample:
        f.append("bid mentions seed rates")
    if "internal" not in pt.lower():
        f.append("PM summary not marked internal")
    if est and est["seed_rates"] and not ("calibration warning" in pt.lower() or "rate status" in pt.lower()):
        f.append("PM summary missing seed/calibration warning")
    if BID.get("total") and BID["total"] not in pt:
        f.append(f"PM summary does not show bid price {BID['total']}")
    return f


def pdf_text(path):
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        return re.sub(r"\s+", " ", " ".join(pg.get_text() for pg in doc))


def cross_doc_check(texts, facts):
    """v1.6 one-product rule: the same facts must appear identically in every document of the job.
    texts: {doc name: plain text}; facts: list of (label, value, [doc names that must contain it])."""
    import html as H
    f = []
    for label, value, docs in facts:
        v = re.sub(r"\s+", " ", H.unescape(str(value))).strip()
        for dn in docs:
            if dn in texts and v not in texts[dn] and v not in re.sub(r"-\s+", "-", texts[dn]):   # PDF line-wrap at hyphens
                f.append(f"cross-doc: {label} {v!r} missing from {dn}")
    return f


LAST = {}   # v1.14: the last build's QA failures (autofix.py reads them)


def brand_check(pdfs):
    """v1.14 one design system: every page of every document carries the Company footer with both license numbers, and
    page 1 carries the logo image. Returns failures."""
    import pymupdf
    f = []
    for pdf in pdfs:
        if not Path(pdf).exists():
            continue
        with pymupdf.open(str(pdf)) as doc:
            for i, pg in enumerate(doc, 1):
                t = pg.get_text()
                if "LICENSE-NO-1" not in t or "LICENSE-NO-2" not in t or "Example Roofing" not in t:
                    f.append(f"branding: {Path(pdf).name} page {i} missing the Company footer / license line")
            if doc.page_count and not doc[0].get_images():
                f.append(f"branding: {Path(pdf).name} page 1 has no logo")
    return f


QTY_KEYS = ["drain", "curb", "pipe", "scupper", "vent", "coping_lf", "edge_lf", "wall_flash_lf", "gutter_lf",
            "ridge_lf", "drip_lf", "valley_lf", "walkway_sf", "head_wall_lf"]   # v1.17 head_wall_lf


def quantity_facts(JOB, ml, rfq_lines):
    """v1.9 (MP4): takeoff quantities must reach the material list and the RFQ unchanged.
    Returns (facts for cross_doc_check, data-level failures)."""
    facts, fails = [], []
    for s_ in JOB["sections"]:
        n = s_.get("name", "Roof")
        for k in QTY_KEYS:
            v = s_.get(k)
            if not v:
                continue
            base = k[:-3] if k.endswith(("_lf", "_sf")) else k
            rows = [r for r in ml["sections"].get(n, []) if r["item"] == f"{base} material"]
            if not rows:
                continue          # estimator prices this item inside an assembly - nothing to print
            if abs(rows[0]["net_qty"] - float(v)) > 0.006:
                fails.append(f"cross-doc: {n} {k} takeoff {v} != material list {rows[0]['net_qty']}")
            facts.append((f"{n} {k} quantity", f"{float(v):,.2f} {rows[0]['unit']}", ["material list"]))
    for L in rfq_lines:
        facts.append((f"RFQ qty {L['key']}", f"{L['qty']:,.2f}", ["supplier RFQ"]))
    return facts, fails


def reverse_check_inputs(ns, proj):
    """v1.11: the drawings / specs a project was built from (project.py PLANS / SPECS, paths relative to project.py)."""
    base = Path(proj).resolve().parent
    fix = lambda L: [str(p if Path(p).is_absolute() else (base / p).resolve()) for p in L or []]
    return fix(ns.get("PLANS")), fix(ns.get("SPECS"))


def internal_estimate(ns, out_dir):
    """v1.10 (Master Prompt 5): HOLD job -> INTERNAL estimate only (markdown, seed warning, takeoff RFIs).
    No bid, no PM summary, no supplier documents. Every quantity comes from the generated JOB (takeoff.json)."""
    import roofing_estimator as E
    JOB = ns["JOB"]; T = ns.get("TAKEOFF") or {}
    est = E.estimate(JOB)
    secs = E.by_section(est, JOB)
    manual = list(JOB.get("extras", []))   # hand-typed lines (none allowed for a takeoff-priced section)
    o = [f"# INTERNAL ESTIMATE - {ns.get('SLUG')} - NOT A BID",
         f"> HOLD: {ns['HOLD']}",
         "> Internal only. No client bid, PM summary or supplier RFQ is built while the job is on HOLD.\n",
         E.report_md(est), "\n## Price by roof section (allocated)\n| Section | System | Squares | Allocated | $/SF |\n|---|---|---:|---:|---:|"]
    sysof = {s["name"]: s["system"] for s in JOB["sections"]}
    for n, sq, amt in secs:
        o.append(f"| {n} | {sysof[n]} | {sq:,.1f} | ${amt:,.0f} | ${amt / (sq * 100):.2f} |")
    o.append("\n## Benchmark\n" + "\n".join("- " + x for x in E.benchmark(est, JOB)))

    o.append("\n## New v1.10 seed rates used (sources)\n" + "\n".join(
        f"- `{k}` - {v}" for k, v in E.SEED_SOURCES.items()))
    if T.get("rfis"):
        o.append("\n## Open RFIs from the takeoff (not priced unless stated)\n" + "\n".join(f"{i}. {r}" for i, r in enumerate(T["rfis"], 1)))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    f = out / f"INTERNAL-ESTIMATE-{ns.get('SLUG')}.md"
    f.write_text("\n".join(o) + "\n")
    print(f"INTERNAL estimate written: {f} - ${est['price']:,.0f} (seed rates) - {len(secs)} sections priced, "
          f"{len(manual)} manual lines")
    return est, secs, manual


def build_finance(ns, proj, est, JOB, ml, meta, out, logo, PM=None, send_ready=False, open_ph=(), cmp=None, vb=None):
    """v1.12 (Master Prompt 8): INTERNAL Finance Dashboard (PDF + HTML) from the same estimate + material list, and -
    when the bid is WON (project.py WON = True) or tracker.json exists - the Job Cost Tracker XLSX + budget-vs-actual
    page. Returns {"fails", "text", "pdf", "xlsx", "D"}. Never part of the client bid."""
    import dashboard as DB
    from pm_summary_template import qa_pm
    slug = ns.get("SLUG"); fails = []
    tj = DB.load_tracker(proj)
    if tj is None and ns.get("WON"):
        tj = {"status": "Won - handoff, no actuals posted yet", "retainage_pct": ns.get("RETAINAGE_PCT", 0.0), "lines": {}}
    T = DB.tracker_rows(est, ml, tj) if tj else None
    st = {}
    if PM and PM.get("status"):
        st["Bid stage"] = PM["status"]
    if ns.get("HOLD"):
        st["Bid stage"] = "HOLD - internal estimate only, no client documents"
    else:
        st["Send-ready"] = ("Yes" if send_ready and not open_ph else
                            f"No - TEMPLATE, {len(open_ph)} placeholder(s) open" if open_ph else "No - SEND_READY not set")
    _sk = sorted(est.get("seed_keys") or [])
    import calibration_map as _CM   
    _NP = _CM.non_pa(est)
    st["Rates"] = (f"Company {est.get('rates_version')} except {len(_sk)}: " + "; ".join(
                       f"{_CM.SHORT[k]} {', '.join(v['keys'])} (${v['total']:,.0f} direct)" for k, v in _NP.items() if v["keys"])
                   if est["seed_rates"] and _sk and str(est.get("rates_version", "")).startswith("pa-")
                   else "SEED - not calibrated to Company" if est["seed_rates"] else "Calibrated (Company)")
    st["Supplier quotes"] = (f"applied - recommended {cmp['recommended'] or 'none complete'}" if cmp else "none - list prices")
    st["Material list"] = f"${ml['total']:,.2f} ({len(ml['rows'])} lines)"
    if vb is not None:
        nr = sum(r['result'] == 'RFI' for r in vb['rows'])   # v1.14: disputed quantities named on the bid as RFIs
        st["Reverse check"] = ("PASS - " if not vb["fails"] else f"FAIL - {len(vb['fails'])} item(s), ") + \
            f"{sum(r['result'] == 'MATCH' for r in vb['rows'])} MATCH" + (f", {nr} Quantity RFI (field-verify)" if nr else "")
    elif ns.get("HOLD"):
        st["Reverse check"] = "not run - job on HOLD (no bid to check)"
    else:
        st["Reverse check"] = "not run - no drawings in project"
    zero = [c for c in ("Material", "Labor", "Equipment", "General Cond.") if not est["by_category"].get(c)]
    if zero:   # a $0 core bucket is usually a missing takeoff input (e.g. crane days), never a saving
        st["Check: $0 cost buckets"] = ", ".join(zero) + " = $0 - confirm (e.g. crane / hoisting days not in takeoff)"
    st["Job cost tracker"] = (f"built - {T['status'] or 'live job'}" if T else "not built - bid not won (set WON = True)")
    D = DB.dashboard_data(est, JOB, ml, meta, st, tracker=T)
    pdf = out / f"INTERNAL-Finance-Dashboard-{slug}.pdf"
    DB.build_dashboard(D, pdf, logo)
    r, i = qa_pm(pdf.with_suffix(".html"))
    if i: fails.append(f"finance dashboard overflow {i}")
    xlsx = None
    if T:
        if "TEST" in (T["status"] or "") and not str(slug).upper().startswith(("SAMPLE", "TEST")):
            fails.append("TEST tracker actuals on a real project")
        xlsx = out / f"INTERNAL-Job-Cost-Tracker-{slug}.xlsx"
        DB.build_tracker_xlsx(T, meta, xlsx)
    fails += DB.dashboard_qa(D, est, ml, pdf, T)
    txt = pdf_text(pdf)
    print(f"Finance dashboard: {pdf.name}" + (f" + {xlsx.name}" if xlsx else "") + f" | clearance {r}")
    return {"fails": fails, "text": txt, "pdf": pdf, "xlsx": xlsx, "D": D}


def main(proj, out_dir, logo, internal=False):
    LAST.clear()   # v1.14: fresh per build (autofix.py reads fails / vb_fails)
    ns = runpy.run_path(proj)
    if ns.get("HOLD"):   # v1.8 takeoff_run: job on hold -> validate the takeoff JOB, price nothing, build nothing
        from takeoff_run import validate_job
        errs = validate_job(ns.get("JOB") or {})
        print(f"HOLD - {ns.get('SLUG')}: nothing priced, no PDFs built. {ns['HOLD']}")
        print("JOB from takeoff: " + ("OK - " + str(len(ns["JOB"]["sections"])) + " sections" if not errs else "; ".join(errs)))
        if internal and not errs:   # v1.10: internal estimate only, still no client documents
            est_i, _, _ = internal_estimate(ns, out_dir)
            JOB_i = ns["JOB"]; ml_i = material_list(est_i, JOB_i)     # v1.12: internal finance dashboard too
            from datetime import date
            meta_i = {"title": JOB_i.get("name", ns.get("SLUG")), "client_name": "[CLIENT TBD]",
                      "proposal_no": f"INTERNAL-{ns.get('SLUG')}", "issue_date": date.today().strftime("%B %-d, %Y")}
            f_i = build_finance(ns, proj, est_i, JOB_i, ml_i, meta_i, Path(out_dir), logo)["fails"]
            print("QA (internal):", "PASS" if not f_i else "FAIL " + "; ".join(f_i))
            return not f_i
        return not errs
    slug = ns["SLUG"]; BID = dict(ns["BID"]); PM = dict(ns["PM"]); JOB = ns.get("JOB"); est = None
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    if JOB:
        base_rates = ns.get("RATES_OVERRIDE") or __import__("roofing_estimator").RATES
        est = estimate(JOB, base_rates)
        # v1.7 Master Prompt 2: RFQ lines come from the material list; chosen supplier quotes replace SEED prices
        rfq_lines = RFQM.rfq_lines(material_list(est, JOB))
        quotes = ns.get("VENDOR_QUOTES") or RFQM.load_quotes(proj)
        cmp = None
        if quotes:
            rates_q, vq, cmp = RFQM.apply_quotes(base_rates, quotes, rfq_lines, ns.get("CHOSEN_QUOTE", "lowest"))
            JOB = {**JOB, "vendor_quotes": vq}
            est = estimate(JOB, rates_q)
        P = est["price"]
        BID.setdefault("sov", to_sov(est))
        BID["total"] = f"${P:,.0f}"; BID["total_cents"] = f"${P:,.2f}"
        if est.get("schedule"):   
            _nm = {"metal": "metal roofing", "roofing": "membrane roofing"}
            BID.setdefault("duration", f"Approx. {est['work_days']} working days (" + " + ".join(
                f"{_nm.get(k, k)} {v['days']}" for k, v in est["schedule"].items()) + ")")
        else:
            BID.setdefault("duration", f"Approx. {est['work_days']} working days ({JOB.get('crews',1)} crew{'s' if JOB.get('crews',1)>1 else ''})")
        # v2.2 bid page 4 timeline (Gaizka: page 4 was ~1/3 empty). Durations = the same engine schedule as the cover;
        # pre-construction length is not in the drawings -> "per GC schedule", never a made-up number.
        if est.get("schedule") and "timeline" not in BID and (ns.get("TAKEOFF") or {}).get("bid_timeline", True):
            _tl = [("Award &amp; Submittals", "Per GC schedule", "Submittals, product approvals, wind design."),
                   ("Permit &amp; Mobilization", "After approvals", "Permit, pre-job meeting, staging.")]
            for k, v in est["schedule"].items():
                _tl.append((_nm.get(k, k).capitalize(), f"~{v['days']} working days on roof",
                            f"Average crew of {v['crew']:.0f} (Company crew data)."))
            _tl.append(("Closeout", "At completion", "Punch list, final inspection, warranty."))
            BID["timeline"] = _tl if len(_tl) <= 5 else _tl[:2] + _tl[2:-1][:2] + _tl[-1:]
            BID["_auto_timeline"] = True
        if "payments_fn" in ns:
            BID["payments"] = ns["payments_fn"](P)
        # v1.20 page 3: roof plan key + design basis + price by roof area (Gaizka; engine numbers only)
        if ns.get("TAKEOFF") and BID.get("process_page_break") and "roof_overview" not in BID:
            import autobid as _AB
            BID["roof_overview"] = _AB.roof_overview(ns["TAKEOFF"], JOB, est, reverse_check_inputs(ns, proj)[0], out_dir)   # 1.31a: PLANS relative to project.py, not cwd (new_job runs from /tmp)
            PM.setdefault("roof_overview", BID["roof_overview"])
        # v1.17c cover 'at a glance' strip - every value from the same JOB / estimate as the body
        _plan = sum(s_.get("plan_sf", 0) for s_ in JOB["sections"])
        BID.setdefault("glance", [("Roof areas", f"{len(JOB['sections'])}"), ("Roof area", f"{_plan:,.0f} SF plan"),
                                  ("Schedule", f"{est['work_days']} working days"),
                                  ("Systems", BID.get("proj_type", "").replace(" Roofing", ""))])
        bench = benchmark(est, JOB, REFERENCES)
        PM = {**pm_from_estimate(est), "benchmark": bench, **PM}
        if ns.get("TAKEOFF") and "confidence" not in PM:   # 1.31: how much of the price rests on unprinted quantities
            try:
                import trace_list as _TL
                _rows, _base = _TL.rows({"JOB": JOB, "TAKEOFF": ns["TAKEOFF"]})
                _soft = [r for r in _rows if r.get("usd") and r["conf"] != "high"]
                _usd = sum(r["usd"] for r in _soft)
                if _base and _soft:
                    PM["confidence"] = {"pct_firm": round(100 * (1 - _usd / _base), 1), "usd_soft": round(_usd, 2),
                                        "pct_soft": round(100 * _usd / _base, 1), "n": len(_soft),
                                        "top": [(r["roof"], r["label"], r["value"], r["unit"], r["usd"]) for r in _soft[:3]]}
            except Exception as _e:   # never block a release on an advisory line
                PM["confidence"] = None
        if "price_band" not in PM:   
            try:
                import price_band as _PB
                PM["price_band"] = _PB.band(est["price"])
            except Exception:
                PM["price_band"] = None
        ml = material_list(est, JOB)                        # v1.6 Master Prompt 1 — same estimate, nothing retyped
        if cmp:
            test = "TEST" in cmp["status"].values()
            PM["risks"] = list(PM.get("risks", [])) + [(
                "Supplier quotes applied" + (" (TEST data)" if test else ""),
                f"{len(JOB['vendor_quotes'])} of {len(rfq_lines)} RFQ lines priced from quotes; recommended: "
                f"{cmp['recommended'] or 'none complete'} &mdash; see Quote Comparison", "risk" if test else "ok")]
        if PM.get("procurement"):   # project-specific rows kept; material list summarized in one row (merge, never overwrite)
            PM["procurement"] = list(PM["procurement"]) + [("Materials &mdash; see Material List",
                                                           f"{len(ml['rows'])} lines", f"${ml['total']:,.2f}")]
        else:
            PM["procurement"] = pm_material_rows(ml, slug)
        md = report_md(est) + "\n\n## Benchmark & margin check (deliverable 2)\n" + "\n".join(f"- {b}" for b in bench)
        (out / f"Internal-Estimate-{slug}.md").write_text(md, encoding="utf-8")
        print(report_md(est).split("## Roll-up")[1])
    bid_pdf = out / f"EST-Bid-{slug}.pdf"
    pm_pdf = out / f"EST-PM-Summary-{slug}.pdf"
    build_proposal(BID, bid_pdf, logo)
    if BID.get("timeline") and BID.get("_auto_timeline"):   # v2.2: the timeline is optional - never let it push a page over
        _r, _i = qa_overflow(bid_pdf.with_suffix(".html"))
        if _i:   # try under the process on page 3, else leave it off (schedule stays on the cover + PM)
            BID["timeline_page"] = 3
            build_proposal(BID, bid_pdf, logo)
            _r, _i = qa_overflow(bid_pdf.with_suffix(".html"))
            if _i:
                BID.pop("timeline", None); BID.pop("timeline_page", None)
                build_proposal(BID, bid_pdf, logo)
    send_ready = bool(ns.get("SEND_READY", False))
    open_ph = placeholders(_text(bid_pdf.with_suffix(".html").read_text()))
    if open_ph:
        PM["risks"] = list(PM.get("risks", [])) + [
            (f"Bid placeholders open ({len(open_ph)}) &mdash; NOT send-ready", " &bull; ".join(open_ph) +
             " &mdash; fill with Company-confirmed facts, then set SEND_READY = True", "open")]
    PM.setdefault("title", BID["title"]); PM.setdefault("client_name", BID["client_name"])
    PM.setdefault("proposal_no", BID["proposal_no"]); PM.setdefault("issue_date", BID["issue_date"])
    build_pm_summary(PM, pm_pdf, logo)
    ml_pdf = out / f"EST-Material-List-{slug}.pdf"
    if JOB:
        meta = {k: PM[k] for k in ("title", "client_name", "proposal_no", "issue_date")}
        build_material_pdf(ml, meta, ml_pdf, logo)
        build_material_xlsx(ml, meta, out / f"EST-Material-List-{slug}.xlsx")
        rfq_pdf = out / f"EST-Supplier-RFQ-{slug}.pdf"
        rfq_h = RFQM.rfq_header(ns, BID, PM)
        RFQM.build_rfq_pdf(rfq_lines, rfq_h, meta, rfq_pdf, logo)
        if cmp:
            cmp_pdf = out / f"EST-Quote-Comparison-{slug}.pdf"
            RFQM.build_comparison_pdf(cmp, meta, {k: v["supplier"] for k, v in JOB["vendor_quotes"].items()}, cmp_pdf, logo)

    # ---------------- QA ----------------
    fails = []
    r1, i1 = qa_overflow(bid_pdf.with_suffix(".html")); r2, i2 = qa_pm(pm_pdf.with_suffix(".html"))
    if i1: fails.append(f"bid overflow {i1}")
    if i2: fails.append(f"pm overflow {i2}")
    _ov = BID.get("roof_overview") or {}
    if _ov and reverse_check_inputs(ns, proj)[0]:   # 1.31a standing rule (the owner 2026-12-11): every bid shows the marked-up roof plan
        if _ov.get("caption_error"):
            fails.append(f"roof plan key on bid page 3 failed: {_ov['caption_error']}")
        elif not _ov.get("img"):
            print("QA note: no roof outline found on the roof plan sheet - bid page 3 shows the area table without the plan picture")
    if JOB:
        r3, i3 = qa_pm(ml_pdf.with_suffix(".html"))
        if i3: fails.append(f"material list overflow {i3}")
        if abs(ml["total"] - est["by_category"]["Material"]) > 0.005:
            fails.append(f"material list {ml['total']} != estimate material {est['by_category']['Material']}")
        if any(not r["source"] for r in ml["rows"]):
            fails.append("material row without a price source")
        # RFQ = material list (per item, summed over sections) and no internal prices on the RFQ
        mlq = {}
        for r in ml["rows"]:
            if r["key"]:
                k = r["key"].split(" + ")[0]; mlq[k] = round(mlq.get(k, 0) + r["qty"], 2)
        rq = {}
        for L in rfq_lines:
            rq[L["key"]] = round(rq.get(L["key"], 0) + L["qty"], 2)
        if set(mlq) != set(rq) or any(abs(mlq[k] - rq[k]) > 0.011 for k in mlq):
            fails.append("RFQ quantities do not match the material list")
        rfq_txt = pdf_text(rfq_pdf)
        fails += RFQM.rfq_text_qa(rfq_txt)
        r4, i4 = qa_pm(rfq_pdf.with_suffix(".html"))
        if i4: fails.append(f"RFQ overflow {i4}")
        if cmp:
            r5, i5 = qa_pm(cmp_pdf.with_suffix(".html"))
            if i5: fails.append(f"quote comparison overflow {i5}")
            if "TEST" in cmp["status"].values() and not slug.upper().startswith(("SAMPLE", "TEST")):
                fails.append("TEST quote data on a real project")
            for k, v in JOB["vendor_quotes"].items():
                if not any(r["key"].split(" + ")[0] == k and v["supplier"] in r["source"] for r in ml["rows"]):
                    fails.append(f"quoted price for {k} not shown as supplier quote on the material list")
    cover = _num(BID["total"]); p3 = _num(BID["total_cents"])
    if BID.get("sov"):
        lines = [_num(r[2]) for r in BID["sov"] if len(r) < 4]
        tot = [_num(r[2]) for r in BID["sov"] if len(r) > 3 and r[3] == "total"]
        if abs(sum(lines) - p3) > 0.005 or (tot and abs(tot[0] - p3) > 0.005):
            fails.append(f"SOV {sum(lines)} != base bid {p3}")
    if abs(cover - p3) > 0.5:
        fails.append(f"cover {cover} != page-3 {p3}")
    html = bid_pdf.with_suffix(".html").read_text()
    if "LICENSE-NO-1" not in html or "LICENSE-NO-2" not in html:
        fails.append("license line missing")
    template = bool(ns.get("TEMPLATE", False))
    if template and send_ready:
        fails.append("TEMPLATE project cannot be SEND_READY")
    fails += content_qa(slug, html, pm_pdf.with_suffix(".html").read_text(), BID, est if JOB else None, send_ready, template)
    if JOB:   # cross-document consistency (one data source -> identical facts everywhere)
        texts = {"bid": pdf_text(bid_pdf), "PM summary": pdf_text(pm_pdf), "material list": pdf_text(ml_pdf)}
        ALL = list(texts)
        texts["supplier RFQ"] = rfq_txt
        facts = [("project title", BID["title"], ALL + ["supplier RFQ"]), ("client", BID["client_name"], ALL),
                 ("proposal no.", BID["proposal_no"], ALL + ["supplier RFQ"]), ("bid price", BID["total"], ["bid", "PM summary"]),
                 ("material total", f"${ml['total']:,.2f}", ["PM summary", "material list"]),
                 ("roof area", f"{est['roof_sf']:,.0f} SF", ["PM summary", "material list"])]
        for s_ in JOB["sections"]:
            facts.append((f"system of {s_.get('name','Roof')}", s_["system"], ["PM summary"]))
            facts.append((f"plan SF of {s_.get('name','Roof')}", f"{s_['plan_sf']:,}", ["PM summary"]))
        qf, qfail = quantity_facts(JOB, ml, rfq_lines)
        # v1.11 (Master Prompt 6): reverse check - claims from the FINISHED bid + PM PDFs vs a blind re-reading of the
        # drawings. Any MISMATCH / NOT FOUND / MISSING FROM BID fails QA, exactly like an open placeholder.
        plans = reverse_check_inputs(ns, proj)
        gone = [p_ for p_ in plans[0] + plans[1] if not Path(p_).exists()]
        if gone:   # v1.13: drawings listed but not on this machine (e.g. a new container) - say so, never skip silently
            fails.append(f"reverse check cannot run: {len(gone)} drawing file(s) not on disk (first: {gone[0]}) - "
                         "re-extract the plan set")
            plans = ([], [])
        if plans[0]:
            import verify_bid as VB
            tkj = Path(proj).resolve().parent / "takeoff.json"
            vb = VB.verify(bid_pdf, pm_pdf, plans[0], plans[1],
                           takeoff=json.loads(tkj.read_text()) if tkj.exists() else None,   # v1.16: off-plan parts
                           title=BID.get("title"))   # 1.27: project-name tokens are not sheet references
            vb_pdf = out / f"EST-Mismatch-Report-{slug}.pdf"
            VB.build_report_pdf(vb, meta, vb_pdf, logo)
            r5, i5 = qa_pm(vb_pdf.with_suffix(".html"))
            if i5: fails.append(f"Mismatch Report overflow {i5}")
            texts["mismatch report"] = pdf_text(vb_pdf)
            facts += [("project title (report)", BID["title"], ["mismatch report"]),
                      ("proposal no. (report)", BID["proposal_no"], ["mismatch report"])]
            LAST["vb_fails"] = [dict(r, key=VB.rfi_key(r)) for r in vb["fails"]]   # v1.14: structured, for autofix.py
            fails += [f"reverse check {r['result']}: {r['section']} {r['item']} - bid '{r['bid']}' vs drawings "
                      f"'{r['drawings']}'" for r in vb["fails"]]
            print(f"QA reverse check: {sum(r['result'] == 'MATCH' for r in vb['rows'])} MATCH, {len(vb['fails'])} failing, "
                  f"{sum(r['result'] == 'NOTED' for r in vb['rows'])} NOTED -> {vb_pdf.name}")
        else:
            print("QA note: reverse check not run - no drawings in this project (PLANS); a bid built without drawings "
                  "cannot be checked against them")
        # v1.12 (Master Prompt 8): INTERNAL finance dashboard (+ job cost tracker once the bid is won)
        dash = build_finance(ns, proj, est, JOB, ml, meta, out, logo, PM, send_ready, open_ph, cmp,
                             vb if plans[0] else None)
        fails += dash["fails"]
        texts["finance dashboard"] = dash["text"]
        facts += [("project title (dashboard)", BID["title"], ["finance dashboard"]),
                  ("proposal no. (dashboard)", BID["proposal_no"], ["finance dashboard"]),
                  ("bid price (dashboard)", BID["total"], ["finance dashboard"]),
                  ("material total (dashboard)", f"${ml['total']:,.2f}", ["finance dashboard"])]
        fails += qfail + cross_doc_check(texts, facts + qf)
    fails += brand_check(sorted(out.glob("EST-*.pdf")) + sorted(out.glob("INTERNAL-*.pdf")))
    if ns.get("PRACTICE"):   # v1.14: practice runs - every document must say so (title / proposal no. carry it)
        for pdf in sorted(out.glob("EST-*.pdf")) + sorted(out.glob("INTERNAL-*.pdf")):
            if "PRACTICE" not in pdf_text(pdf):
                fails.append(f"PRACTICE mark missing on {pdf.name}")
    for pdf in (bid_pdf, pm_pdf) + ((ml_pdf, rfq_pdf) if JOB else ()):
        if not pdf.exists() or pdf.stat().st_size < 5000:
            fails.append(f"{pdf.name} missing or empty")
    up = [o[0] for o in BID.get("optionals", []) if "$" in o[-1]]
    if up:
        print(f"QA note: {len(up)} alternates/unit prices on the bid — confirm each is engine-computed or a Company price:", "; ".join(up))
    print("QA bid clearance", r1, "| PM clearance", r2)
    if open_ph and not fails:
        print(f"QA note: TEMPLATE build — {len(open_ph)} placeholder(s) open, NOT send-ready:", ", ".join(open_ph))
    elif not fails:
        print("QA note:", "SEND-READY (no placeholders)" if send_ready else "no placeholders open")
    LAST.update({"fails": list(fails), "out": str(out), "slug": slug})   # v1.14: read by autofix.py
    print("QA:", "PASS" if not fails else "FAIL " + "; ".join(fails))
    if not os.environ.get("EST_KEEP_HTML"):
        for h in list(out.glob("EST-*.html")):
            if h.exists():
                h.unlink()
    return not fails


if __name__ == "__main__":
    sys.exit(0 if main(*sys.argv[1:4], internal="--internal" in sys.argv) else 1)
