#!/usr/bin/env python3
"""team_drill.py - engine 2.4: proves the multi-user rules with real parallel processes (temp folders only).

    python3 team_drill.py   -> one PASS/FAIL line per check, exit 0 only if all pass
T1 a held lock refuses a second holder and names the first   T2 the lock frees when the holder exits
T3 8 parallel run-log writers -> 8 whole JSON lines           T4 bid desk gets engine_price, bid_amount untouched
T5 a second data upload while one runs is REFUSED (exit 5)    T6 a second new_job on the same job -> BUSY (exit 5)
"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = []


def check(name, ok, detail=""):
    RES.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  -> {str(detail)[:300]}"))


def holder(lockfile, seconds, who):
    code = (f"import sys,time; sys.path.insert(0,{str(HERE)!r}); import team\n"
            f"with team.lock({str(lockfile)!r}, 'drill hold'):\n    print('HELD', flush=True); time.sleep({seconds})\n")
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                         env=dict(os.environ, EST_USER=who), cwd=tempfile.gettempdir())
    assert p.stdout.readline().strip() == "HELD"
    return p


def main():
    tmp = Path(tempfile.mkdtemp(prefix="est-team-drill-"))
    os.environ.update(EST_COMPANY_DIR=str(tmp / "company"), EST_JOBS_DIR=str(tmp / "jobs"))
    sys.path.insert(0, str(HERE))
    import team
    lk = tmp / "x.lock"
    p = holder(lk, 4, "estimator-a")
    try:
        with team.lock(lk, "second"):
            got = "acquired"
    except team.Busy as e:
        got = str(e)
    check("T1 lock held by another process -> refused, names who holds it", "estimator-a" in got and "drill hold" in got, got)
    p.wait()
    try:
        with team.lock(lk, "after"):
            got = "acquired"
    except team.Busy as e:
        got = str(e)
    check("T2 lock frees when the holder exits", got == "acquired", got)

    code = (f"import sys; sys.path.insert(0,{str(HERE)!r}); import team\n"
            "for i in range(25): team.log_run({'slug': 'DRILL', 'status': 'X' * 400, 'i': i})\n")
    ps = [subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ, EST_USER=f"est-{k}")) for k in range(8)]
    [q.wait() for q in ps]
    lines = (Path(os.environ["EST_COMPANY_DIR"]) / "runs" / "RUN-LOG.jsonl").read_text().splitlines()
    ok = len(lines) == 200 and all(json.loads(x)["slug"] == "DRILL" for x in lines)
    check("T3 8 estimators x 25 runs logged in parallel -> 200 whole lines, none interleaved", ok, len(lines))

    import bid_desk as BD
    bl = Path(os.environ["EST_COMPANY_DIR"]) / "bid-desk" / "bid_log.json"
    BD.save(BD.add([], "DRILL-JOB", "Drill job", "Drill GC", "2030-01-01", amount=500000.0, status="submitted"), bl)
    a = team.track_bid("DRILL-JOB", 512345.0, "RELEASED", by="est-1")
    b = team.track_bid("NOPE", 1.0, "RELEASED")
    r = json.loads(bl.read_text())[0]
    check("T4 bid desk: engine price + last run recorded, submitted bid_amount untouched, unknown job ignored",
          a and not b and r["engine_price"] == 512345.0 and r["bid_amount"] == 500000.0 and r["last_run_by"] == "est-1", r)

    import est_paths as PP
    p = holder(PP.company_dir() / ".company_data.lock", 6, "estimator-b")
    out = subprocess.run([sys.executable, str(HERE / "company_data.py"), "ingest"], capture_output=True, text=True,
                         env=dict(os.environ), cwd=tempfile.gettempdir())
    p.wait()
    check("T5 second data upload while one runs -> REFUSED (exit 5), names estimator-b",
          out.returncode == 5 and "estimator-b" in out.stdout, out.stdout[-300:] + out.stderr[-300:])

    import new_job as NJ
    job = PP.projects_root() / "DRILL-BUSY"; job.mkdir(parents=True, exist_ok=True)
    p = holder(job / ".new_job.lock", 6, "estimator-c")
    R = NJ.run([str(tmp / "nothing")], "Drill busy", slug="DRILL-BUSY")
    p.wait()
    last = team.runs(1)[0]
    check("T6 second new_job on the same job -> BUSY naming estimator-c, run logged",
          R["status"] == "BUSY" and "estimator-c" in R["next"] and last["slug"] == "DRILL-BUSY" and last["status"] == "BUSY", R)
    fails = [n for n, ok in RES if not ok]
    print(f"TEAM DRILL: {'PASS' if not fails else 'FAIL'} {len(RES) - len(fails)}/{len(RES)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
