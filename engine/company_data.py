#!/usr/bin/env python3
"""company_data.py - engine 2.3 (Gaizka, the owner 2026-12-18: "build the architecture now, so when we have the company's data it's just
upload it and save it and all is programmed").

ONE front door for every piece of Company company data. Nothing is typed into code; everything is checked, staged,
priced against the regression jobs, then saved with a history copy (undo) and a log line.

    python3 company_data.py kit     [--out DIR]   -> the upload kit: what to send + fill-in files (rates workbook, company
                                                facts, suppliers, won-job template)
    python3 company_data.py status  [--out DIR]   -> DATA-STATUS.md: what is on record, what is still missing (per system)
    python3 company_data.py ingest  [DROP] [--accept-change 15] [--accept-rate-change 50] [--who NAME]
                                             -> reads every file in DROP (default <company dir>/DROP):
         *.xlsx with a "Slots" sheet   rates      -> calibration_map.apply_xlsx (value + source document per row)
         company_facts*.json           facts      -> bid credentials ([INSURANCE ... TBD] etc.), source required
         suppliers*.json               suppliers  -> RFQ addressees, "who at Company confirmed it" required
         <folder>/job.json             won job    -> pilot / blind-test set (price + its document required)
         anything else (PDF, xlsx ...) source doc -> filed under source-docs/<date>/ so every source text can be found
       Then: staged copy -> engine re-imported on it -> every regression job + every released job re-priced.
       than --accept-rate-change % (50, typo/unit guard) -> NOTHING is saved (HELD), report says why.
       Otherwise the company files are replaced, the old ones kept in history/<stamp>/, the drop files moved to
       DROP/_done/<stamp>/, and INGEST-<stamp>.md + a fresh DATA-STATUS.md are written.
    python3 company_data.py undo                  -> restores the company files from the last history copy

Company dir = EST_COMPANY_DIR (multi-user: one reviewed folder or private repo for all estimators), else engine/calibration.
Exit codes: 0 saved / nothing to do · 1 saved with refused rows · 2 HELD (nothing saved) · 3 usage error.
"""
import argparse, datetime, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import est_paths as PP   # noqa: E402

COMPANY_FILES = ("rates_intake.json", "company_facts.json", "suppliers.json", "CALIBRATION-LOG.md")
REGRESSION_JOBS = ("SAMPLE", "SAMPLE-STEEP", "TEST-SYNTH")


def company():
    return PP.company_dir()


def stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")


# ---------------------------------------------------------------- pricing probe (fresh process per company dir)
PROBE = r'''
import json, runpy, sys, copy
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import roofing_estimator as E
out = {}
def run(name, job):
    try:
        e = E.estimate(job); out[name] = {"price": e["price"], "seed": bool(e.get("seed_keys"))}
    except Exception as x:
        out[name] = {"error": f"{type(x).__name__}: {x}"[:300]}
run("SAMPLE", E.EXAMPLE_JOB)
for slug in ("SAMPLE-STEEP", "TEST-SYNTH"):
    run(slug, runpy.run_path(str(Path(sys.argv[1]) / "projects" / slug / "project.py"))["JOB"])
w = copy.deepcopy(E.EXAMPLE_JOB); w["sections"][0]["wind_zones"] = {"perim_pct": 0.2, "corner_pct": 0.05}; run("SAMPLE+WIND", w)
from takeoff_run import job_from_takeoff
for name, f in json.loads(sys.argv[2]).items():
    run(name, job_from_takeoff(json.loads(Path(f).read_text())))
print("PROBE" + json.dumps({"rates": E.RATES["meta"]["version"], "jobs": out}))
'''


def released_jobs():
    """Latest released takeoff per job folder (so new data is tested on real jobs too, e.g. the calibration job)."""
    out = {}
    root = PP.projects_root()
    if not root.exists():
        return out
    for job in sorted(p for p in root.iterdir() if p.is_dir()):
        cands = sorted(job.glob("BID-*/project/takeoff.json")) + sorted(job.glob("RELEASE*/project/takeoff.json"))
        if cands:
            out[f"{job.name} (latest release)"] = str(cands[-1])
    return out


def probe(company_dir):
    env = dict(os.environ, EST_COMPANY_DIR=str(company_dir), OMP_THREAD_LIMIT="1")
    r = subprocess.run([sys.executable, "-c", PROBE, str(HERE), json.dumps(released_jobs())], capture_output=True,
                       text=True, env=env, cwd=tempfile.gettempdir())
    line = next((l for l in r.stdout.splitlines() if l.startswith("PROBE")), None)
    if not line:
        return {"error": (r.stderr or r.stdout)[-800:]}
    return json.loads(line[5:])


# ---------------------------------------------------------------- the four data kinds
def _ok_source(s):
    s = str(s or "").strip()
    return len(s) >= 8 and "TBD" not in s


def merge_facts(stage, items, refused):
    import proposal_template as T
    f = stage / "company_facts.json"
    cur = {x["token"]: x for x in (json.loads(f.read_text()) if f.exists() else [])}
    n = 0
    for x in items:
        t = x.get("token")
        if t not in T.FACT_TOKENS:
            refused.append(("company fact", str(t), f"unknown token - allowed: {', '.join(T.FACT_TOKENS)}")); continue
        if not str(x.get("value") or "").strip() or "TBD" in str(x.get("value")):
            continue
        if not _ok_source(x.get("source")):
            refused.append(("company fact", t, "no written source document - stays [TBD] on the bid")); continue
        cur[t] = {"token": t, "value": x["value"], "source": x["source"]}; n += 1
    f.write_text(json.dumps(list(cur.values()), indent=1), encoding="utf-8")
    return n


def merge_suppliers(stage, items, refused):
    f = stage / "suppliers.json"
    cur = {x["name"]: x for x in (json.loads(f.read_text()) if f.exists() else [])}
    n = 0
    for x in items:
        nm = str(x.get("name") or "")
        if not nm or "TBD" in nm:
            continue
        if not _ok_source(x.get("source")):
            refused.append(("supplier", nm, "needs 'source': who at Company confirmed this supplier, and when")); continue
        if not x.get("groups"):
            refused.append(("supplier", nm, "needs 'groups' (metal / membrane / insulation ...)")); continue
        cur[nm] = x; n += 1
    f.write_text(json.dumps(list(cur.values()), indent=1), encoding="utf-8")
    return n


def add_won_job(stage_jobs, folder, refused):
    import blind_test as BT
    job = json.loads((folder / "job.json").read_text())
    why = BT.check(job)
    missing = [i for i in (job.get("inputs") or []) if not (folder / i).exists() and not Path(i).exists()]
    if missing:
        why.append(f"bid set file(s) not in the folder: {missing}")
    if why:
        refused.append(("won job", folder.name, "; ".join(why))); return 0
    dest = stage_jobs / folder.name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(folder, dest)
    return 1


# ---------------------------------------------------------------- ingest
def _locked(fn, what):
    """2.4: one company-data change at a time across all estimators (a second one is refused, naming who holds it)."""
    import team
    try:
        team.require("load_data")   
    except team.NotAllowed as e:
        print(f"REFUSED - {e}"); return 6
    try:
        with team.lock(company() / ".company_data.lock", what):
            return fn()
    except team.Busy as e:
        print(f"REFUSED - {e}"); return 5


def ingest(drop=None, accept=15.0, who="company_data ingest", out=None, rate_limit=50.0):
    return _locked(lambda: _ingest(drop, accept, who, out, rate_limit), f"company_data ingest ({who})")


def undo():
    return _locked(_undo, "company_data undo")


def _ingest(drop=None, accept=15.0, who="company_data ingest", out=None, rate_limit=50.0):
    import calibration_map as CM
    C = company(); C.mkdir(parents=True, exist_ok=True)
    drop = Path(drop or C / "DROP"); drop.mkdir(parents=True, exist_ok=True)
    items = sorted(p for p in drop.iterdir() if not p.name.startswith(("_", ".")))
    st = stamp(); rep = Path(out or C / "reports"); rep.mkdir(parents=True, exist_ok=True)
    if not items:
        print(f"Nothing in {drop} - put Company files there (see `company_data.py kit`)."); return 0
    stage = Path(tempfile.mkdtemp(prefix="est-company-stage-"))
    for f in COMPANY_FILES:
        if (C / f).exists():
            shutil.copy2(C / f, stage / f)
    if not (stage / "CALIBRATION-LOG.md").exists() and (HERE / "CALIBRATION-LOG.md").exists():
        shutil.copy2(HERE / "CALIBRATION-LOG.md", stage / "CALIBRATION-LOG.md")
    stage_jobs = stage / "won-jobs"; stage_jobs.mkdir()
    rate_moves = []
    done, refused, docs, counts = [], [], [], {"rates": 0, "facts": 0, "suppliers": 0, "won jobs": 0, "source docs": 0}
    for p in items:
        try:
            if p.is_dir() and (p / "job.json").exists():
                counts["won jobs"] += add_won_job(stage_jobs, p, refused)
            elif p.suffix.lower() == ".xlsx" and _has_slots(p):
                ap, rf = CM.apply_xlsx(p, intake=stage / "rates_intake.json", log=stage / "CALIBRATION-LOG.md", who=who)
                counts["rates"] += len(ap); refused += [("rate", k, why) for k, why in rf]
                rate_moves += [(k, old, new) for k, old, new, _src in ap]
            elif p.suffix.lower() == ".json" and p.name.lower().startswith("company_facts"):
                counts["facts"] += merge_facts(stage, json.loads(p.read_text()), refused)
            elif p.suffix.lower() == ".json" and p.name.lower().startswith("suppliers"):
                counts["suppliers"] += merge_suppliers(stage, json.loads(p.read_text()), refused)
            elif p.is_file():
                docs.append(p); counts["source docs"] += 1
            else:
                refused.append(("file", p.name, "folder without job.json - a won job needs job.json (see kit)"))
            done.append(p)
        except Exception as e:   # a broken file never stops the others; it is named
            refused.append(("file", p.name, f"could not read: {type(e).__name__}: {e}"[:200]))
    # ---- impact: engine re-imported on the staged data, every regression + released job re-priced
    before, after = probe(C), probe(stage)
    held = []
    import roofing_estimator as E
    for k, old, new in rate_moves:   
        if k in E.CALIBRATED and isinstance(old, (int, float)) and old and isinstance(new, (int, float)) \
                and abs(new / old - 1) * 100 > rate_limit:
            held.append(f"rate {k}: {old} -> {new} ({(new / old - 1) * 100:+.0f}%) changes a Company-documented rate by more "
                        f"than {rate_limit:g}% - check units/typo, or rerun with --accept-rate-change after review")
    if "error" in after:
        held.append(f"the engine does not load with the new data: {after['error']}")
    rows = []
    for name, b in (before.get("jobs") or {}).items():
        a = (after.get("jobs") or {}).get(name, {})
        if "error" in a:
            held.append(f"{name}: {a['error']}"); rows.append((name, b.get("price"), None, None)); continue
        if b.get("price") and a.get("price"):
            ch = (a["price"] / b["price"] - 1) * 100
            rows.append((name, b["price"], a["price"], ch))
            if abs(ch) > accept:
                held.append(f"{name} moves {ch:+.1f}% (limit +/-{accept:g}%): check the uploaded numbers, or rerun with "
                            f"--accept-change {abs(ch) + 1:.0f} after review")
    saved = not held and any(counts.values())
    if saved:
        hist = C / "history" / st; hist.mkdir(parents=True)
        for f in COMPANY_FILES:
            if (C / f).exists():
                shutil.copy2(C / f, hist / f)
            if (stage / f).exists():
                shutil.copy2(stage / f, C / f)
        for j in stage_jobs.iterdir():
            d = C / "won-jobs" / j.name
            if d.exists():
                shutil.rmtree(d)
            shutil.copytree(j, d)
        sd = C / "source-docs" / st[:10]; sd.mkdir(parents=True, exist_ok=True)
        for p in docs:
            shutil.copy2(p, sd / p.name)
        dn = drop / "_done" / st; dn.mkdir(parents=True)
        for p in done:
            shutil.move(str(p), dn / p.name)
    shutil.rmtree(stage, ignore_errors=True)
    verdict = "SAVED" if saved else ("HELD - nothing saved" if held else "NOTHING NEW - nothing saved")
    L = [f"# Company data ingest {st} - {verdict}", "",
         f"Drop folder: `{drop}` · company data: `{C}` · rates before {before.get('rates')} · after {after.get('rates')}", "",
         "| Kind | Saved |", "| --- | ---: |"] + [f"| {k} | {v} |" for k, v in counts.items()]
    L += ["", "## Price check (every regression job + every released job)", "", "| Job | Before | After | Change |",
          "| --- | ---: | ---: | ---: |"]
    L += [f"| {n} | {_m(b)} | {_m(a)} | {'' if c is None else f'{c:+.2f}%'} |" for n, b, a, c in rows]
    if held:
        L += ["", "## HELD - why", ""] + [f"- {h}" for h in held]
    if refused:
        L += ["", "## Refused rows (fix and drop again)", "", "| Kind | Item | Why |", "| --- | --- | --- |"]
        L += [f"| {k} | {i} | {w} |" for k, i, w in refused]
    if saved:
        L += ["", f"Undo: `python3 company_data.py undo` (restores history/{st}). Next: QA `OMP_THREAD_LIMIT=1 python3 "
              f"qa_suite.py --build` tests the engine; jobs priced from now on use the new data."]
    (rep / f"INGEST-{st}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    status(rep)
    print("\n".join(L[:1] + [f"{k}: {v}" for k, v in counts.items()] + held[:5] + [f"REFUSED {k} {i}: {w}" for k, i, w in refused[:10]]))
    print(f"report: {rep / f'INGEST-{st}.md'}")
    return 2 if held else (1 if refused else 0)


def _has_slots(p):
    try:
        from openpyxl import load_workbook
        return "Slots" in load_workbook(p, read_only=True).sheetnames
    except Exception:
        return False


def _m(x):
    return "" if x is None else f"${x:,.0f}"


def _undo():
    C = company(); H = sorted(h for h in (C / "history").glob("*") if not h.name.startswith("_undone")) if (C / "history").exists() else []   # undo twice = two steps back
    if not H:
        print("No history copy - nothing to undo."); return 3
    last = H[-1]
    for f in COMPANY_FILES:
        if (last / f).exists():
            shutil.copy2(last / f, C / f)
        elif (C / f).exists():
            (C / f).unlink()
    shutil.move(str(last), C / "history" / f"_undone-{last.name}")
    print(f"Restored company data from history/{last.name}."); return 0


# ---------------------------------------------------------------- status: what is on record, what is missing
def status(out=None):
    import calibration_map as CM, proposal_template as T, rfq as RQ, blind_test as BT
    C = company(); out = Path(out or C / "reports"); out.mkdir(parents=True, exist_ok=True)
    S = CM.slots(); RD = CM.readiness(S)
    facts, _ = T.company_facts()   # same rule as the bid: TEST-sourced facts do not count
    sup = RQ.suppliers(C / "suppliers.json")
    jobs = []
    for j in sorted((C / "won-jobs").glob("*/job.json")) if (C / "won-jobs").exists() else []:
        x = json.loads(j.read_text()); jobs.append((j.parent.name, "ready" if not BT.check(x) else "; ".join(BT.check(x))))
    n = {s: sum(r["status"] == s for r in S) for s in (CM.P_A, CM.STARTER, CM.AWAIT)}
    L = [f"# Company data status - {datetime.date.today():%Y-%m-%d}", "",
         f"Rates: **{n[CM.P_A]} of {len(S)}** slots on Company documents · {n[CM.STARTER]} public starter · "
         f"{n[CM.AWAIT]} awaiting Company data. Company facts: **{len(facts)} of {len(T.FACT_TOKENS)}**. Confirmed suppliers: "
         f"**{len(sup)}**. Won jobs for the pilot: **{sum(s == 'ready' for _, s in jobs)}** ready.", "",
         "## Rates by roof system / module", "", "| System / module | Slots | On Company data | Ready |", "| --- | ---: | ---: | ---: |"]
    L += [f"| {r['name']} | {r['slots']} | {r[CM.P_A]} | {r['ready_pct']}% |" for r in RD]
    L += ["", "## Still missing (send the document named; fill the row in Calibration-Intake.xlsx)", "",
          "| Slot | What | Unit | Company document that fills it |", "| --- | --- | --- | --- |"]
    L += [f"| {s['key']} | {s['what']} | {s['unit']} | {s['needs']} |" for s in S if s["status"] != CM.P_A]
    L += ["", "## Company facts on the bid", ""] + [f"- {t}: " + ("on record" if t in facts else "MISSING (stays as [TBD])")
                                                   for t in T.FACT_TOKENS]
    L += ["", "## Won jobs (pilot / blind test)", ""] + ([f"- {a}: {b}" for a, b in jobs] or ["- none yet"])
    (out / "DATA-STATUS.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(L[2]); print(f"-> {out / 'DATA-STATUS.md'}")
    return 0


# ---------------------------------------------------------------- kit: what Company sends, ready to fill
KIT_README = """# Company data upload kit

Fill what you have, drop the files in the DROP folder, run `python3 company_data.py ingest`. Every number needs the
document it comes from (name, date, page/line) - a row without one is refused, never guessed.

| File | What it fills | Who at Company |
| --- | --- | --- |
| Calibration-Intake.xlsx | Every rate the engine prices with: labor, production per system, material, waste, crane, haul, markup, service + job accounting slots | Chief estimator |
| company_facts.json | The [TBD] lines on every bid: insurance, years in business, references, manufacturer certifications | Owner / office |
| suppliers.json | Who receives the material RFQ (name, contact, branch, product groups) | Purchasing |
| WON-JOB-TEMPLATE/job.json | One folder per past job: the bid set + the price Company bid + its document. Drives the pilot's blind test | Estimators |
| Any PDF / spreadsheet | Source documents (Edge recaps, supplier quotes, rate sheets). Filed so every "source" can be opened | Anyone |

After each upload: `reports/INGEST-<date>.md` (what was saved, refused, how every test job's price moved) and
`reports/DATA-STATUS.md` (what is still missing). `python3 company_data.py undo` restores the previous data.
"""


def kit(out=None):
    import calibration_map as CM, blind_test as BT, rfq as RQ
    C = company(); out = Path(out or C / "UPLOAD-KIT"); out.mkdir(parents=True, exist_ok=True)
    CM.build(out)
    (out / "company_facts.json").write_text((HERE / "calibration" / "company_facts.TEMPLATE.json").read_text())
    (out / "suppliers.json").write_text(json.dumps(RQ.SUPPLIER_TEMPLATE, indent=1))
    (out / "WON-JOB-TEMPLATE").mkdir(exist_ok=True)
    (out / "WON-JOB-TEMPLATE" / "job.json").write_text(json.dumps(BT.TEMPLATE, indent=1))
    (out / "README.md").write_text(KIT_README)
    (C / "DROP").mkdir(parents=True, exist_ok=True)
    print(f"Upload kit -> {out} (drop filled files in {C / 'DROP'})"); return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    k = sp.add_parser("kit"); k.add_argument("--out")
    s = sp.add_parser("status"); s.add_argument("--out")
    i = sp.add_parser("ingest"); i.add_argument("drop", nargs="?"); i.add_argument("--accept-change", type=float, default=15.0)
    i.add_argument("--accept-rate-change", type=float, default=50.0)
    i.add_argument("--who", default="company_data ingest"); i.add_argument("--out")
    sp.add_parser("undo")
    x = ap.parse_args(argv)
    if x.cmd == "kit":
        return kit(x.out)
    if x.cmd == "status":
        return status(x.out)
    if x.cmd == "undo":
        return undo()
    return ingest(x.drop, x.accept_change, x.who, x.out, x.accept_rate_change)


if __name__ == "__main__":
    sys.exit(main())
