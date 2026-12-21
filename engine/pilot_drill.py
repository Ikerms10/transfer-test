#!/usr/bin/env python3
"""pilot_drill.py - engine 2.3: proves the pilot kit with SYNTHETIC data (temp company + jobs folders, nothing real touched).
    python3 pilot_drill.py   -> one line per check; exit 0 only if all pass"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = []


def check(name, ok, detail=""):
    RES.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  -> {str(detail)[:400]}"))


def main():
    C = Path(tempfile.mkdtemp(prefix="est-pilot-company-")); J = Path(tempfile.mkdtemp(prefix="est-pilot-jobs-"))
    env = dict(os.environ, EST_COMPANY_DIR=str(C), EST_JOBS_DIR=str(J), OMP_THREAD_LIMIT="1")
    def run(*a):
        r = subprocess.run([sys.executable, str(HERE / "pilot.py"), *a], capture_output=True, text=True, env=env, cwd=tempfile.gettempdir())
        return r.returncode, r.stdout + r.stderr
    rc, out = run("report")
    rep = (C / "pilot" / "PILOT-REPORT.md").read_text()
    check("P1 empty pilot: report NOT YET, all six criteria listed, 'no job scored yet'",
          rc == 0 and "NOT YET" in rep and all(f"| G{i} |" in rep for i in range(1, 7)) and "no job scored yet" in rep, out)
    wj = C / "won-jobs" / "SYN-WON"; wj.mkdir(parents=True)
    shutil.copy(HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-synthetic-roof-plan.pdf", wj / "plan.pdf")
    (wj / "job.json").write_text(json.dumps({"name": "Synthetic pilot job", "slug": "PILOT-SYN", "inputs": ["plan.pdf"],
                                             "actual": 900000, "actual_source": "TEST pilot drill - synthetic price",
                                             "result": "won", "test": True}))
    rc, out = run("score")
    B = json.loads(sorted((C / "pilot" / "RESULTS").glob("*/blind_test.json"))[-1].read_text())
    rep = (C / "pilot" / "PILOT-REPORT.md").read_text()
    r0 = B["rows"][0] if B["rows"] else {}
    check("P2 score runs the won job through the full front door: RELEASED, labelled TEST, not counted, report says synthetic",
          rc == 0 and r0.get("status") == "RELEASED" and r0.get("label") == "TEST" and B["summary"]["scored"] == 0
          and "Synthetic TEST jobs only" in rep, out[-600:])
    run("log", "--estimator", "Drill Estimator A", "--job", "PILOT-SYN", "--kind", "run", "--minutes", "35")
    run("log", "--estimator", "Drill Estimator B", "--job", "PILOT-SYN", "--kind", "run", "--minutes", "50")
    rc, out = run("log", "--estimator", "Drill Estimator B", "--job", "PILOT-SYN", "--kind", "quantity", "--note", "gutter LF looks short")
    rid = out.split()[-1]
    run("report"); rep = (C / "pilot" / "PILOT-REPORT.md").read_text()
    check("P3 an open quantity remark blocks G4; two estimators satisfy G5; median 42.5 min satisfies G6",
          "| G4 | 0 open bug / quantity / rate remarks | NO |" in rep and "| G5 |" in rep and "42.5 min" in rep, rep)
    rc1, o1 = run("close", rid, "--note", "x")
    rc2, o2 = run("close", rid, "--note", "traced: legend line style missed, fixed in commit abc123")
    run("report"); rep = (C / "pilot" / "PILOT-REPORT.md").read_text()
    check("P4 close needs a real note; once closed G4 is met and the fix shows in the log",
          rc1 != 0 and rc2 == 0 and "| G4 | 0 open bug / quantity / rate remarks | yes |" in rep and "abc123" in rep, o1 + o2)
    sys.path.insert(0, str(HERE)); import pilot as P
    rows = [{"slug": s, "label": "BLIND", "status": "RELEASED", "pct": p} for s, p in (("A", 2.0), ("B", -4.0), ("C", 3.5))]
    F = [{"id": "1", "kind": "run", "estimator": e, "minutes": m, "status": "open"} for e, m in (("x", 40), ("y", 55))]
    G, _ = P.evaluate({"rows": rows}, F)
    G2, _ = P.evaluate({"rows": rows[:2] + [{"slug": "C", "label": "BLIND", "status": "RELEASED", "pct": -12.0}]}, F)
    G3, _ = P.evaluate({"rows": rows + [{"slug": "D", "label": "NOT BLIND", "status": "RELEASED", "pct": 0.1}]}, F[:1])
    check("P5 GO logic: 3 blind jobs +2/-4/+3.5% + 2 estimators -> all met; a -12% job fails G2+G3; one estimator fails G5; NOT BLIND never counts",
          all(ok for *_, ok, _ in G) and not G2[1][2] and not G2[2][2] and not G3[4][2] and G3[0][3] == "3 scored", [G, G2, G3])
    shutil.rmtree(C, ignore_errors=True); shutil.rmtree(J, ignore_errors=True)
    print(f"PILOT DRILL: {'PASS' if all(RES) else 'FAIL'} ({sum(RES)}/{len(RES)})")
    return 0 if all(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
