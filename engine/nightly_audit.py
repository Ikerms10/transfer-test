"""nightly_audit.py - v2.2 ONE command that runs every check the engine has and writes ONE report (Gaizka, 2026-12-18).

    OMP_THREAD_LIMIT=1 python3 nightly_audit.py [--baseline <release dir>] [--full] [--out DIR] [--loops N]

Stages (each PASS / FAIL with its own log; a failed stage never stops the next one):
  1 doctor            setup is READY
  2 system stress     every roof system x 8 job shapes, to the cent (system_stress.py)
  4 gate self-tests   confidential gate positive control
  6 release audits    penny audit + reverse trace + confidential gate + independent audit (no engine code)
  7 regression diff   fresh release vs --baseline release: price / roof SF / every estimate line must be identical
                      unless the change log names the change (release_diff.py)
  8 stability         same job built twice -> identical numbers (determinism)       [--loops >= 2]
  9 QA suite          qa_suite.py --build (all regressions, ~15 min)                   [--full]
Writes <out>/NIGHTLY-AUDIT-<date>.md + .json. Exit 0 only when every stage passed.
"""
from est_paths import EST_DATA, projects_root  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
ZIP = EST_DATA + "/BidFiles_1796786277805.zip"
CALJOB_MAP = EST_DATA + "/projects/CALJOB-LIVE"
EDGE = EST_DATA + "/projects/CALJOB-LIVE/inputs/CALJOB-Edge-Report.pdf"


def sh(cmd, log, timeout=3600, cwd=HERE):
    t0 = time.time()
    env = {**os.environ, "OMP_THREAD_LIMIT": "1", "EST_ENGINE": str(HERE)}
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        out, rc = p.stdout + p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = f"TIMEOUT after {timeout}s\n{e.stdout or ''}", 124
    Path(log).write_text(out)
    return rc, out, round(time.time() - t0)


def last(out, key):
    return next((l.strip() for l in reversed(out.splitlines()) if key in l), "")


def cold_run(slug, out_dir):
    job = projects_root() / slug   # same job-folder rule as new_job.py (est_paths.projects_root)
    shutil.rmtree(job, ignore_errors=True)
    job.mkdir(parents=True)
    for f in ("takeoff_map.json", "bid_facts.json"):
        if (Path(CALJOB_MAP) / f).exists():
            shutil.copy(Path(CALJOB_MAP) / f, job / f)
    cmd = [PY, "new_job.py", ZIP, "--name", "Test Project - CAL the calibration job", "--slug", slug]
    if Path(EDGE).exists():
        cmd += ["--edge", EDGE]
    rc, out, sec = sh(cmd, out_dir / f"{slug}.log", timeout=2400)
    try:
        R = json.loads(out[out.rindex("\n{"):].strip())
    except Exception:
        R = {"status": "NO RESULT"}
    return rc, R, sec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=EST_DATA + "/projects/CALJOB-LIVE/RELEASE-v2.1")
    ap.add_argument("--full", action="store_true", help="also run qa_suite.py --build (~15 min)")
    ap.add_argument("--loops", type=int, default=1, help=">= 2 builds the calibration job twice and checks determinism")
    ap.add_argument("--out", default=str(HERE / "nightly"))
    ap.add_argument("--no-repeat", action="store_true", help="open-jobs stage: skip the second pricing of each job")
    a = ap.parse_args(argv)
    day = datetime.date.today().isoformat()
    out = Path(a.out) / day
    out.mkdir(parents=True, exist_ok=True)
    S = []

    def stage(n, name, ok, detail, sec=0, log=""):
        S.append({"n": n, "stage": name, "pass": bool(ok), "detail": detail, "sec": sec, "log": log})
        print(f"[{n}] {'PASS' if ok else 'FAIL'}  {name}: {detail}", flush=True)

    rc, o, t = sh([PY, "doctor.py"], out / "1-doctor.log")
    stage(1, "Doctor (setup)", rc == 0, last(o, "READY"), t, "1-doctor.log")
    rc, o, t = sh([PY, "system_stress.py", "--md", str(out / "SYSTEM-STRESS.md"), "--json", str(out / "system_stress.json")],
                  out / "2-stress.log")
    stage(2, "System stress (all roof systems)", rc == 0, last(o, "SYSTEM STRESS"), t, "SYSTEM-STRESS.md")
    rc, o, t = sh([PY, "source_audit.py"], out / "3-source.log")
    stage(3, "Source audit (Company rates re-found)", rc == 0, last(o, "SOURCE AUDIT") or last(o, "pass"), t, "3-source.log")
    rc, o, t = sh([PY, "confidential_gate.py", "--selftest"], out / "4-gates.log")
    stage(4, "Gate self-tests", rc == 0, last(o, "SELFTEST"), t, "4-gates.log")

    runs = []
    for i in range(max(1, a.loops)):
        slug = f"NIGHTLY-CALJOB-{i + 1}"
        rc, R, t = cold_run(slug, out)
        runs.append((slug, R))
        stage(5, f"Cold run #{i + 1} (the calibration job from the zip)", R.get("status") == "RELEASED",
              f"{R.get('status')} ${R.get('price', 0):,.0f}, audit {R.get('audit')}, trace {R.get('trace')}, "
              f"confidential {R.get('confidential', 'n/a')}, independent {R.get('independent', 'n/a')}", t, f"{slug}.log")
    rel = Path(runs[0][1].get("out", "")) if runs and runs[0][1].get("out") else None
    if rel and rel.exists():
        # re-audit WITHOUT rebuilding the audit sheet (a rebuilt PDF would no longer be byte-identical to the zip copy)
        rc1, o1, t1 = sh([PY, "-c", "import sys, penny_audit as P; R = P.audit(sys.argv[1]); R = P.post_check(sys.argv[1], R); "
                          "[print(r['status'], r['check'], '' if r['status'] == 'PASS' else r['found']) for r in R['rows']]; "
                          "print(f\"PENNY AUDIT: {'PASS' if not R['fails'] else 'FAIL'} {len(R['rows']) - len(R['fails'])}/{len(R['rows'])}\"); "
                          "sys.exit(1 if R['fails'] else 0)", str(rel)], out / "6-penny.log")
        rc2, o2, t2 = sh([PY, "reverse_trace.py", str(rel)], out / "6-trace.log")
        rc3, o3, t3 = sh([PY, "confidential_gate.py", str(rel)], out / "6-confidential.log")
        rc4, o4, t4 = sh([PY, "-I", str(HERE / "independent_audit.py"), str(rel), "--md", str(out / "INDEPENDENT-AUDIT.md")],
                         out / "6-independent.log")
        stage(6, "Release audits (penny / trace / confidential / independent)", rc1 == 0 and rc2 == 0 and rc3 == 0 and rc4 == 0,
              f"{last(o1, 'PENNY AUDIT')} · {last(o2, 'REVERSE TRACE')} · {last(o3, 'CONFIDENTIAL GATE')} · "
              f"{last(o4, 'INDEPENDENT AUDIT')}", t1 + t2 + t3 + t4, "6-*.log")
        if a.baseline and Path(a.baseline).exists():
            rc, o, t = sh([PY, "release_diff.py", a.baseline, str(rel), "--md", str(out / "RELEASE-DIFF.md")],
                          out / "7-diff.log")
            stage(7, "Regression diff vs baseline", rc == 0, last(o, "RELEASE DIFF"), t, "RELEASE-DIFF.md")
        if len(runs) > 1 and runs[1][1].get("out"):
            rc, o, t = sh([PY, "release_diff.py", str(rel), runs[1][1]["out"]], out / "8-stability.log")
            stage(8, "Determinism (two identical builds)", rc == 0, last(o, "RELEASE DIFF"), t, "8-stability.log")
    else:
        stage(6, "Release audits", False, "no release folder from the cold run")
    # 2.5: every OPEN job, not only the test job (rates drift, penny, trace, independent, repeatable)
    rc, o, t = sh([PY, "open_jobs.py"] + (["--no-repeat"] if a.no_repeat else []), out / "10-open-jobs.log", timeout=14400)
    stage(10, "Open jobs (every job still out for bid)", rc == 0, last(o, "OPEN JOBS AUDIT"), t, "10-open-jobs.log")
    if a.full:
        rc, o, t = sh([PY, "qa_suite.py", "--build"], out / "9-qa.log", timeout=7200)
        stage(9, "QA suite (all regressions)", rc == 0 and "QA SUITE: PASS" in o, last(o, "QA SUITE"), t, "9-qa.log")

    ok = all(s["pass"] for s in S)
    md = [f"# Nightly audit - {day} - engine {__import__('roofing_estimator').ENGINE_VERSION}", "",
          f"**Result: {'ALL PASS' if ok else 'FAIL - see the failed stages'}** "
          f"({sum(s['pass'] for s in S)}/{len(S)} stages, {sum(s['sec'] for s in S) // 60} min)", "",
          "| # | Stage | Result | Detail | Time | Log |", "|---|---|---|---|---:|---|"]
    md += [f"| {s['n']} | {s['stage']} | {'PASS' if s['pass'] else '**FAIL**'} | {s['detail']} | {s['sec']} s | {s['log']} |"
           for s in S]
    (out / f"NIGHTLY-AUDIT-{day}.md").write_text("\n".join(md) + "\n")
    (out / f"NIGHTLY-AUDIT-{day}.json").write_text(json.dumps(S, indent=1))
    print(f"NIGHTLY AUDIT: {'PASS' if ok else 'FAIL'} -> {out / f'NIGHTLY-AUDIT-{day}.md'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
