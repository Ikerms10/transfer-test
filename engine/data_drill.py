#!/usr/bin/env python3
"""data_drill.py - engine 2.3: proves the Company data front door end to end with SYNTHETIC data (never the company's).

    python3 data_drill.py            -> temp company dir; kit -> fill -> ingest (saved) -> status -> big change (HELD)
                                        -> bad rows (refused) -> undo; prints one line per check, exit 0 only if all pass
Nothing touches the real company data: EST_COMPANY_DIR is a temp folder for the whole drill.
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = []


def check(name, ok, detail=""):
    RES.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  -> {str(detail)[:300]}"))


def run(*args, env):
    r = subprocess.run([sys.executable, str(HERE / "company_data.py"), *args], capture_output=True, text=True, env=env,
                       cwd=tempfile.gettempdir())
    return r.returncode, r.stdout + r.stderr


def fill(xlsx, rows):
    from openpyxl import load_workbook
    wb = load_workbook(xlsx); ws = wb["Slots"]
    hdr = [c.value for c in ws[1]]; ix = {h: i + 1 for i, h in enumerate(hdr)}
    for r in range(2, ws.max_row + 1):
        k = ws.cell(r, ix["Slot (engine key)"]).value
        if k in rows:
            v, src = rows[k]
            ws.cell(r, ix["Company VALUE"]).value = v
            ws.cell(r, ix["SOURCE DOCUMENT (name, date, page/line)"]).value = src
            ws.cell(r, ix["Doc date"]).value = "2026-12-18"
    wb.save(xlsx)


def main():
    C = Path(tempfile.mkdtemp(prefix="est-drill-company-"))
    env = dict(os.environ, EST_COMPANY_DIR=str(C), OMP_THREAD_LIMIT="1")
    rc, out = run("kit", env=env)
    kit = C / "UPLOAD-KIT"
    check("D1 kit: rates workbook, facts, suppliers, won-job template, README", rc == 0 and all(
        (kit / f).exists() for f in ("Calibration-Intake.xlsx", "company_facts.json", "suppliers.json",
                                     "WON-JOB-TEMPLATE/job.json", "README.md")), out)
    rc, out = run("status", env=env)
    st0 = (C / "reports" / "DATA-STATUS.md").read_text()
    check("D2 status before data: missing-slots table + 0 of 4 company facts", rc == 0 and "| Slot |" in st0 and "0 of 4" in st0, out)

    drop = C / "DROP"
    x = drop / "Calibration-Intake.xlsx"; shutil.copy(kit / "Calibration-Intake.xlsx", x)
    fill(x, {"crane_day": (2100, "TEST drill - synthetic crane quote, 2026-12-18 p.1"),
             "mat_sf.tpo_60": (1.31, "TEST drill - synthetic supplier quote, 2026-12-18 line 4"),
             "prod.tpo_mf": (21, "")})                                  # no source -> refused
    (drop / "company_facts.json").write_text(json.dumps([
        {"token": "[YEARS IN BUSINESS TBD]", "value": "20+", "source": "TEST drill - synthetic company profile p.2"},
        {"token": "[INSURANCE CARRIER & LIMITS TBD]", "value": "X", "source": ""}]))          # no source -> refused
    (drop / "suppliers.json").write_text(json.dumps([
        {"name": "Drill Supply Co", "contact": "A. Test", "groups": ["metal"], "source": "TEST drill - purchasing, 2026-12-18"}]))
    wj = drop / "DRILL-WON-JOB"; wj.mkdir()
    shutil.copy(HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-synthetic-roof-plan.pdf", wj / "plan.pdf")
    (wj / "job.json").write_text(json.dumps({"name": "Drill won job", "slug": "DRILL-WON", "inputs": ["plan.pdf"],
                                             "actual": 900000, "actual_source": "TEST drill - synthetic price",
                                             "result": "won", "test": True}))
    (drop / "Drill-Source-Quote.pdf").write_bytes((HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-synthetic-roof-plan.pdf").read_bytes())
    rc, out = run("ingest", "--who", "drill", env=env)
    rep = sorted((C / "reports").glob("INGEST-*.md"))[-1].read_text()
    intake = json.loads((C / "rates_intake.json").read_text()) if (C / "rates_intake.json").exists() else []
    check("D3 ingest SAVED: 2 rates, 1 fact, 1 supplier, 1 won job, 1 source doc; refused rows named (exit 1)",
          rc == 1 and "SAVED" in rep and {e["key"] for e in intake} == {"crane_day", "mat_sf.tpo_60"}
          and "prod.tpo_mf" in rep and "[INSURANCE CARRIER" in rep and (C / "won-jobs" / "DRILL-WON-JOB" / "job.json").exists()
          and any((C / "source-docs").rglob("Drill-Source-Quote.pdf")), out)
    check("D4 drop folder emptied into _done/<stamp>, history copy kept", not [p for p in drop.iterdir() if p.name != "_done"]
          and (C / "history").exists(), list(drop.iterdir()))
    check("D5 price check table covers the regression jobs", all(j in rep for j in ("SAMPLE", "SAMPLE-STEEP", "TEST-SYNTH")), rep[:400])
    env2 = dict(env)
    r = subprocess.run([sys.executable, "-c", "import roofing_estimator as E, rfq, proposal_template as T;"
                        "print(E.RATES['crane_day'], E.RATES['mat_sf']['tpo_60'], len(rfq.suppliers()), len(T.company_facts()[0]))"],
                       capture_output=True, text=True, env=env2, cwd=str(HERE))
    check("D6 engine now prices with the saved data (crane 2100, TPO 1.31, 1 supplier; TEST fact kept off bids)",
          r.stdout.split() == ["2100", "1.31", "1", "0"], r.stdout + r.stderr)
    st1 = (C / "reports" / "DATA-STATUS.md").read_text()
    check("D7 status after: won job listed ready", "DRILL-WON-JOB: ready" in st1, st1[-300:])

    x2 = drop / "Calibration-Intake.xlsx"; shutil.copy(kit / "Calibration-Intake.xlsx", x2)
    fill(x2, {"labor_rate_mh": (120, "TEST drill - synthetic payroll doubling, 2026-12-18")})
    before = (C / "rates_intake.json").read_text()
    rc, out = run("ingest", env=env)
    rep2 = sorted((C / "reports").glob("INGEST-*.md"))[-1].read_text()
    check("D8 a Company labor rate doubled (typo guard) is HELD: nothing saved, file stays in DROP (exit 2)",
          rc == 2 and "HELD" in rep2 and (C / "rates_intake.json").read_text() == before and x2.exists(), out)
    x2.unlink(missing_ok=True)

    rc, out = run("undo", env=env)
    check("D9 undo restores the company data from before the first save",
          rc == 0 and not (C / "rates_intake.json").exists() and not (C / "suppliers.json").exists(), out)
    shutil.rmtree(C, ignore_errors=True)
    bad = [n for n, ok, _ in RES if not ok]
    print(f"DATA DRILL: {'PASS' if not bad else 'FAIL'} ({len(RES) - len(bad)}/{len(RES)})")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
