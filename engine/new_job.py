"""
new_job.py - v1.17 (2026-12-09): the ONE front door for a new invitation to bid.

    python3 new_job.py <zip | folder | pdf ...> --name "Project Name" [--slug SLUG] [--map takeoff_map.json]
                       [--practice] [--out DIR] [--edge EDGE.pdf]

Step 1 (always): unzip every zip into projects/<SLUG>/source/, collect every PDF, put them in reading order:
        current drawings -> drawings in OLD / SUPERSEDED / VOID folders -> spec books. (takeoff_run.index also lets
        the newest file date win when two sheets share a number; an OLD folder always loses.)
Step 2: no takeoff map yet -> map_assist.py writes projects/<SLUG>/map/ (MAP-ASSIST.md, sheet pictures with shape
        ids, takeoff_map.SKELETON.json). Claude reviews the pictures, writes projects/<SLUG>/takeoff_map.json
        (pointers only - never a typed quantity) and runs this command again. Exit code 2 = "map needed".
        A roof plan that prints "ROOF AREA X - n SF" tags needs no map (auto mode) - tried first.
Step 3: map present -> autofix.py builds the documents in a staging folder, fixes what it can from the sources,
          1 Bid  2 PM Summary  3 Material List (+xlsx)  4 Supplier RFQ  5 Drawing Check Report
          6 INTERNAL Finance Dashboard  7 INTERNAL Project Check List   (+ Internal-Estimate md, AUTOFIX-LOG.md)
          + INTERNAL Please Trace (v1.17): one page, every measured / counted / allowance quantity ranked by the dollars
            riding on it (trace_list.py) - what the estimator traces in Edge first.
          already priced, engine vs their number, AACE 18R-97 verdict, drivers ranked by $ riding.
          (text layer or OCR), every row re-found in the same report, priced with the same rates next to ours.
Prints a one-screen summary: price, $/SF, sections, RFIs, time.
"""
import argparse, json, re, shutil, sys, time, zipfile
from est_paths import projects_root
from datetime import date
from pathlib import Path
import pymupdf

HERE = Path(__file__).resolve().parent
OLD_DIR = re.compile(r"(^|/)(old|superseded|void|previous|archive)[^/]*(/|$)", re.I)


def slugify(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:60] or "JOB"


def gather(inputs, src_dir):
    """Unzip (nested zips too, one level) and return every PDF path."""
    src_dir = Path(src_dir); src_dir.mkdir(parents=True, exist_ok=True)
    pdfs = []
    def take_zip(z, dest):
        if dest.exists():
            shutil.rmtree(dest)
        with zipfile.ZipFile(z) as Z:
            for m in Z.infolist():   # no absolute paths / .. (zip-slip)
                if m.filename.startswith("/") or ".." in Path(m.filename).parts:
                    continue
                Z.extract(m, dest)
        for inner in sorted(dest.rglob("*.zip")):
            take_zip(inner, inner.with_suffix(""))
    for x in inputs:
        p = Path(x)
        if p.suffix.lower() == ".zip":
            take_zip(p, src_dir / p.stem)
        elif p.is_dir():
            pass
        elif p.suffix.lower() == ".pdf":
            pdfs.append(p)
    roots = [Path(x) for x in inputs if Path(x).is_dir()] + [src_dir]
    for r in roots:
        pdfs += [q for q in r.rglob("*") if q.suffix.lower() == ".pdf" and "__MACOSX" not in q.parts]
    seen, out = set(), []
    for q in pdfs:
        k = q.resolve()
        if k not in seen:
            seen.add(k); out.append(q)
    return out


def is_spec(p):
    if re.search(r"spec|project ?manual|div(ision)? ?0?\d", p.name, re.I):
        return True
    try:
        with pymupdf.open(str(p)) as d:
            if d.page_count < 40:
                return False
            r = d[min(5, d.page_count - 1)].rect
            return r.width < 1000 and r.height < 1300          # letter-size pages in bulk = spec book
    except Exception:
        return False


def order_pdfs(pdfs):
    def key(p):
        old = bool(OLD_DIR.search(p.as_posix()))
        return (2 if is_spec(p) else (1 if old else 0), p.as_posix().lower())
    return [str(p) for p in sorted(pdfs, key=key)]


def check_pdfs(pdfs):
    """v1.17c (Gaizka stress test): a corrupt / password-protected / empty PDF must not crash the run.
    Returns (readable, skipped[(name, reason)], drawing_pages) - drawing pages = larger than letter/legal."""
    ok, bad, dwg = [], [], 0
    import hashlib
    seen = {}
    for p in pdfs:
        try:   # 1.30: the same file sent twice (e.g. "A190.pdf" + "A190 (1).pdf") is read once, never priced twice
            h = hashlib.sha256(Path(p).read_bytes()).hexdigest()
        except OSError:
            h = None
        if h and h in seen:
            bad.append((Path(p).name, f"duplicate of {seen[h]} (same file, read once)")); continue
        if h:
            seen[h] = Path(p).name
        try:
            with pymupdf.open(str(p)) as d:
                if d.needs_pass:
                    bad.append((Path(p).name, "password-protected")); continue
                if d.page_count == 0:
                    bad.append((Path(p).name, "no pages")); continue
                dwg += sum(1 for pg in d if pg.rect.width > 1000 or pg.rect.height > 1300)
            ok.append(p)
        except Exception as e:
            bad.append((Path(p).name, f"cannot be opened ({type(e).__name__})"))
    return ok, bad, dwg


def checklist(project_py, out, logo):
    import checklist as CL
    return CL.build(project_py, out, logo)


def run(inputs, name, slug=None, map_path=None, practice=False, out=None, logo=None, quiet=True, edge=None,
        actual=None, actual_scopes=None, actual_source=None, same_job_rates=False):
    """2.4 (10-20 estimators): one run per job folder at a time (a second one gets status BUSY, exit 5, naming who
    holds it), every run logged to <company dir>/runs/RUN-LOG.jsonl, and the bid desk record (if one exists for the
    slug) gets the engine price of the latest run."""
    import team
    t0 = time.time()
    slug = slug or slugify(name)
    job = projects_root() / slug
    job.mkdir(parents=True, exist_ok=True)
    try:
        with team.lock(job / ".new_job.lock", f"new_job {slug}"):
            R = _run(inputs, name, slug, map_path, practice, out, logo, quiet, edge, actual, actual_scopes,
                     actual_source, same_job_rates)
    except team.Busy as e:
        R = {"slug": slug, "job_dir": str(job), "status": "BUSY", "next": str(e), "seconds": round(time.time() - t0)}
    try:
        import roofing_estimator as _E
        team.log_run({"slug": slug, "job": name, "status": R.get("status"), "price": R.get("price"),
                      "seconds": R.get("seconds", round(time.time() - t0)), "engine": _E.ENGINE_VERSION,
                      "out": R.get("out"),
                      "why": "; ".join(map(str, R.get("unfixable") or []))[:200] or (R.get("next") or "")[:200]
                      if R.get("status") != "RELEASED" else None})
        if R.get("status") == "RELEASED":
            R["bid_desk"] = "updated" if team.track_bid(slug, R.get("price"), R["status"]) else "no bid-desk record"
    except Exception as e:   # logging never blocks a release
        R["run_log_error"] = f"{type(e).__name__}: {e}"[:160]
    return R


def _run(inputs, name, slug=None, map_path=None, practice=False, out=None, logo=None, quiet=True, edge=None,
         actual=None, actual_scopes=None, actual_source=None, same_job_rates=False):
    import takeoff_run as TR, autofix as AF, map_assist as MA
    t0 = time.time()
    import doctor   # engine 1.23: a fresh machine fails here in seconds with the exact fix, not mid-build
    missing = [(n, fx) for n, ok, fx, need in doctor.checks() if need and not ok]
    if missing:
        return {"status": "SETUP NEEDED", "missing": missing, "next": "run: python3 doctor.py, apply the fixes, rerun",
                "seconds": round(time.time() - t0)}
    slug = slug or slugify(name)
    job = projects_root() / slug   # 2.2.1: EST_JOBS_DIR / EST_DATA_DIR/projects / beside the install / engine/projects
    job.mkdir(parents=True, exist_ok=True)
    logo = logo or str(HERE.parent / "brand" / "logo.png")
    pdfs = order_pdfs(gather(inputs, job / "source"))
    pdfs, skipped, dwg = check_pdfs(pdfs)
    R = {"slug": slug, "job_dir": str(job), "pdfs": len(pdfs), "skipped": skipped}
    if not pdfs:
        R.update(status="NO PDFS", next="the inputs hold no readable PDF files" +
                 (f" ({len(skipped)} unreadable: " + "; ".join(f"{n} {w}" for n, w in skipped) + ")" if skipped else ""))
        return R
    if not dwg and not map_path:   # spec books / contracts only: nothing to take off - stop in seconds, say what is missing
        R.update(status="NO DRAWINGS", seconds=round(time.time() - t0),
                 next="these PDFs hold no drawing sheets (all letter/legal pages: specs, contract, forms) - send the "
                      "drawing set (roof plan, details, sections) and run new_job.py again")
        return R
    map_path = map_path or (str(job / "takeoff_map.json") if (job / "takeoff_map.json").exists() else None)
    if not map_path:   # auto mode works only on plans that print ROOF AREA tags - try it, cheaply
        try:
            T, _ = TR.run(pdfs, name, slug=slug, out_dir=str(job / "map" / "auto-try"), auto=True)
            ok = bool(T["sections"])
        except Exception:
            ok = False
        if not ok:
            A = MA.run(pdfs, job / "map")
            if not A.get("roof_plans") and not A.get("candidates"):   # 1.30: nothing to map - ask for the roof plan
                R.update(status="NO ROOF PLAN", seconds=round(time.time() - t0), assist=A,
                         next=f"no roof plan sheet and no roof outline found in {len(pdfs)} readable PDF(s) - ask for the "
                              "roof plan sheet(s) and run new_job.py again (see " + str(job / "map" / "MAP-ASSIST.md") + ")")
                return R
            R.update(status="MAP NEEDED", seconds=round(time.time() - t0), assist=A,
                     next=f"review {job/'map'/'MAP-ASSIST.md'} + map/map_assist/*.png, write {job/'takeoff_map.json'} "
                          f"(start from " + ("takeoff_map.AUTO.json - every roof already found and measured" if A.get("auto_roofs") else
                          "takeoff_map.SKELETON.json") + "), then run new_job.py again")
            return R
    out = Path(out or job / f"BID-{date.today():%Y-%m-%d}")
    try:
        r = AF.run(pdfs, name, str(out), logo, slug=slug, map_path=map_path, practice=practice, quiet=quiet)
    except Exception as e:   # v1.17c: never a bare traceback - say what failed and what to do; nothing is released
        import traceback
        (job / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
        hint = ("fix the system name in takeoff_map.json (use an engine key) or make that roof an RFI"
                if type(e).__name__ == "UnknownSystem" else f"see {job / 'ERROR.txt'}")
        R.update(status="ERROR", error=f"{type(e).__name__}: {e}", next=hint, seconds=round(time.time() - t0))
        return R
    R.update(status="RELEASED" if r["pass"] else "NOT RELEASED", out=str(out), rounds=r["rounds"],
             unfixable=r.get("unfixable"))
    # with shaded roof area in no priced roof, a roof priced from a schedule without an outline, or an area whose
    # pixel re-count disagrees by > 1.5% is not a release - the bid would show wrong square footage.
    tj = out / "project" / "takeoff.json"
    if tj.exists():
        _tj = json.loads(tj.read_text())
        cov = _tj.get("coverage") or {}
        sc = _tj.get("spec_check") or {}   # 2.4: spec-vs-drawing findings (internal; the estimator answers them)
        R.update(spec_sections=sc.get("sections"), spec_rfis=sc.get("rfis", []))
        rv = _tj.get("revisions") or {}
        R.update(addenda=rv.get("documents", []), roof_sheets_reissued=rv.get("roof_sheets_changed"))
        R.update(coverage=cov.get("status"),
                 seam_check=[f"{x['seams']} seams / {x['seam_sf']:,.0f} SF, {x['outside_sf']:,.0f} SF outside"
                             for x in cov.get("seams", [])])   # v2.1
        if cov.get("status") == "FAIL":
            why = [f"UNASSIGNED ROOF AREA {u['sf']:,.0f} SF on {u['page']} (shapes {', '.join(u['shapes'])})"
                   for u in cov.get("uncovered", [])]
            why += [f"NOT OUTLINED: {x['section']} priced from {x['basis']}" for x in cov.get("not_outlined", [])]
            why += [f"AREA CROSS-CHECK: {x['section']} priced {x['priced_sf']:,} SF vs pixel count {x['pixel_sf']:,} SF"
                    for x in cov.get("raster", []) if not x["ok"]]
            why += [f"SEAMED METAL OUTSIDE THE ROOFS: {x['outside_sf']:,.0f} SF of standing-seam hatch on {x['sheet']} "
                    f"past the outlines of {', '.join(x['roofs'][:2]) or 'no roof'}" for x in cov.get("seams", []) if not x["ok"]]
            R.update(status="NOT RELEASED", unfixable=(R.get("unfixable") or []) + why)
    if R.get("status") == "RELEASED":   # 2.5: priced a second time from scratch in a fresh process - must match exactly
        import repeat_check as RC
        rep = RC.check(out, pdfs, name, slug, map_path)
        R.update(repeat_check="IDENTICAL" if rep["ok"] else "DIFFERENT", repeat_seconds=rep.get("seconds"))
        if not rep["ok"]:
            R.update(status="NOT RELEASED", unfixable=(R.get("unfixable") or []) +
                     ["NOT REPEATABLE: a second run from scratch gave different numbers - " + "; ".join(rep["diffs"][:4])])
    if skipped and out.exists():   # 1.30: every input file that was not read is named in the release log
        with open(out / "AUTOFIX-LOG.md", "a") as f:
            f.write("\n## Input files not read\n" + "".join(f"- {n}: {w}\n" for n, w in skipped))
    if r["pass"]:
        ppy = out / "project" / "project.py"
        checklist(str(ppy), str(out), logo)
        import trace_list as TL   # v1.17: INTERNAL Please Trace - measured quantities ranked by $ riding on them
        tl = TL.build(str(ppy), str(out), logo)
        R.update(trace_items=len(tl["rows"]), trace_overflow=tl["overflow"])
        import justification as JU   # v1.19: INTERNAL AI Justification - every number with its source, rule, rate, markup
        ju = JU.build(str(ppy), str(out), logo)
        R.update(justification_pages=ju["pages"], justification_nosource=ju["A"]["nosrc"], justification_overflow=ju["overflow"])
        import runpy, roofing_estimator as RE
        J = runpy.run_path(str(ppy))["JOB"]
        e = RE.estimate(J)
        T = json.loads((out / "project" / "takeoff.json").read_text())
        R.update(price=e.get("price") or e.get("total"), per_sf=e.get("per_sf"), sections=[s["name"] for s in J["sections"]],
                 rfis=len(T["rfis"]), seed_keys=sorted(e.get("seed_keys") or []),
                 files=sorted(f.name for f in out.iterdir() if f.is_file()))
        if edge:   
            import edge_report as ER
            x = ER.build(edge, str(ppy), str(out), logo)
            # release until the difference is traced (trim lengths are reported, not gated: many are undimensioned)
            far = [r for r in x["rows"] if r["key"] in ("area_metal", "area_membrane") and r["pct"] is not None
                   and abs(r["pct"]) > 10]
            if far:
                R.update(status="NOT RELEASED", unfixable=(R.get("unfixable") or []) + [
                    f"AREA vs Company EDGE: {r['label']} ours {r['ours']:,.0f} vs Edge {r['edge']:,.0f} ({r['pct']:+.1f}%)"
                    for r in far])
            R.update(edge_area=[(r["label"], r["ours"], r["edge"], round(r["pct"], 1)) for r in x["rows"]
                                if r["key"] in ("area_metal", "area_membrane")])
            R.update(edge_price=x["P"]["edge"]["price"], edge_rows=sum(len(p["rows"]) for p in x["R"]["pages"]),
                     edge_refound=sum(r["confirmed"] for p in x["R"]["pages"] for r in p["rows"]),
                     edge_overflow=x["overflow"], files=sorted(f.name for f in out.iterdir() if f.is_file()))
        if actual:   
            import actual_compare as AC
            x = AC.build(str(ppy), str(out), float(str(actual).replace("$", "").replace(",", "")),
                         AC.parse_scopes(actual_scopes), logo, actual_source, same_job_rates)
            R.update(actual=x["A"]["actual"], actual_gap=round(x["A"]["gap"], 2), actual_gap_pct=round(x["A"]["pct"], 2),
                     actual_verdict=x["A"]["verdict"], actual_overflow=x["overflow"],
                     files=sorted(f.name for f in out.iterdir() if f.is_file()))
    if R.get("status") == "RELEASED":   # v1.19: one bookmarked PDF with every released sheet (built last)
        import package as PK, penny_audit as PA, reverse_trace as RT
        import takeoff_export as TX   
        R.update(takeoff_export=TX.build(str(out), slug)["rows"])
        rt = RT.build(str(out), logo, src=[str(job / "source")] + sorted({str(Path(x).parent) for x in pdfs}))   # 1.29: release gate - the package traced back to the drawings
        R.update(trace=f"{len(rt['rows']) - len(rt['fails'])}/{len(rt['rows'])}", trace_sheet_overflow=rt.get("overflow"),
                 files=sorted(f.name for f in out.iterdir() if f.is_file()))
        pa = PA.build(str(out), logo)   # 1.26: independent to-the-penny audit of every sheet, before the package
        pk = PK.build(str(out), str(out / "project" / "project.py"), logo)
        R.update(package=str(pk["pdf"]), package_pages=pk["pages"], package_overflow=pk["overflow"],
                 zip=str(PK.make_zip(str(out))))
        pa = PA.post_check(str(out), pa)   # package page count + zip byte identity
        R.update(audit=f"{len(pa['rows']) - len(pa['fails'])}/{len(pa['rows'])}", audit_overflow=pa.get("overflow"),
                 files=sorted(f.name for f in out.iterdir() if f.is_file()))
        if pa["fails"] or pa.get("overflow"):   # a release that fails its own audit is not a release
            R.update(status="NOT RELEASED", unfixable=[f'PENNY AUDIT: {r["check"]} (expected {r["expected"]}, found '
                                                      f'{r["found"]})' for r in pa["fails"]] + list(pa.get("overflow") or []))
        import independent_audit as IA   # v2.2b: second auditor, no engine code, re-derives every number from the files
        ia = IA.run(str(out))
        R.update(independent=f"{len(ia['rows']) - len(ia['fails'])}/{len(ia['rows'])}")
        if ia["fails"]:
            R.update(status="NOT RELEASED", unfixable=(R.get("unfixable") or []) + [
                f"INDEPENDENT AUDIT: {r['check']} -> {r['detail']}" for r in ia["fails"]])
        import confidential_gate as CG   # v2.2: no confidential benchmark price on any released file (the owner 2026-12-12)
        cg = CG.scan(str(out), allow_actual=bool(actual))
        R.update(confidential=f"{cg['files']} files, {len(cg['hits'])} hits")
        if not cg["pass"]:
            R.update(status="NOT RELEASED", unfixable=(R.get("unfixable") or []) + [
                f"CONFIDENTIAL GATE: {f} - {why}" for f, why in cg["hits"]])
        if rt["fails"] or rt.get("overflow"):   # 1.29: a release that does not trace back to its drawings is not a release
            R.update(status="NOT RELEASED", unfixable=(R.get("unfixable") or []) + [
                f'REVERSE TRACE {r["layer"]}: {r["check"]} -> {str(r["detail"])[:200]}' for r in rt["fails"]]
                + list(rt.get("overflow") or []))
    import roofing_estimator as _RE
    R["engine"] = _RE.ENGINE_VERSION
    R["seconds"] = round(time.time() - t0)
    return R


def main(argv=None):
    ap = argparse.ArgumentParser(description="New invitation to bid -> 7 Company sheets")
    ap.add_argument("inputs", nargs="+"); ap.add_argument("--name", required=True)
    ap.add_argument("--slug"); ap.add_argument("--map"); ap.add_argument("--practice", action="store_true")
    ap.add_argument("--out"); ap.add_argument("--logo")
    ap.add_argument("--edge", help="Company Edge report PDF -> 8th sheet: INTERNAL Edge vs Drawing Takeoff")
    ap.add_argument("--actual", help="the company's real price for this job -> INTERNAL Bid vs Actual sheet")
    ap.add_argument("--actual-scopes", help="Company scope totals, e.g. metal=300000,roofing=200000")
    ap.add_argument("--actual-source", help="where the actual price comes from, e.g. 'Company won bid to <GC>, 11/23/2026'")
    ap.add_argument("--same-job-rates", action="store_true",
                    help="the rate table was calibrated on this same job: the sheet says it tests the takeoff, not the rates")
    a = ap.parse_args(argv)
    # 1.24 (live rehearsal): run from a local folder. On a network-mounted engine folder os.getcwd() can fail mid-run
    # (seen in the Edge OCR step: FileNotFoundError from os.path.abspath); every path is made absolute first.
    import os, tempfile
    ab = lambda x: str(Path(x).expanduser().resolve()) if x else x
    a.inputs = [ab(x) for x in a.inputs]
    a.map, a.out, a.logo, a.edge = ab(a.map), ab(a.out), ab(a.logo), ab(a.edge)
    os.chdir(tempfile.gettempdir())
    R = run(a.inputs, a.name, a.slug, a.map, a.practice, a.out, a.logo, quiet=False, edge=a.edge,
            actual=a.actual, actual_scopes=a.actual_scopes, actual_source=a.actual_source,
            same_job_rates=a.same_job_rates)
    print(json.dumps(R, indent=1, default=str))
    return {"RELEASED": 0, "MAP NEEDED": 2, "NO DRAWINGS": 3, "NO ROOF PLAN": 3, "SETUP NEEDED": 4,
            "BUSY": 5}.get(R["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
