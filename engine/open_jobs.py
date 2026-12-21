#!/usr/bin/env python3
"""open_jobs.py - 2.5 nightly audit of EVERY open job (not only the the calibration job test job).

Open job = a job folder (est_paths.projects_root()/<SLUG>/) with a released BID-* folder whose bid-desk status is open or
submitted; a job not on the bid desk counts as open when its latest release is <= 45 days old. For each one, on its
LATEST release, with no rebuild:
  A1 rates drift   - project.py re-priced with TODAY's rates (repeat_check.fingerprint) vs the released price;
                     different = "re-run before the bid goes out" (e.g. Company data loaded since the release)
  A2 penny audit   - every sheet re-added in cents (penny_audit.audit + post_check)
  A3 reverse trace - reverse_trace.py <release>
  A4 independent   - independent_audit.py (python -I, no engine imports)
  A5 repeatable    - the job priced again from its own PDFs + map in a fresh process (repeat_check.check); --no-repeat skips
Writes <company>/audits/OPEN-JOBS-<date>.md + .json (the daily briefing and the office job board read it).
CLI: python3 open_jobs.py [--no-repeat] [--days 45] [--out DIR]
"""
import argparse, datetime, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import est_paths  # noqa: E402

PY = sys.executable
SKIP = ("NIGHTLY-", "QA-", "TEST-", "DRILL-", "E2E-")


def releases(job):
    """Released BID-* folders of a job, newest first (released = has project/ and a penny-audit record)."""
    out = [d for d in job.glob("BID-*") if d.is_dir() and (d / "project" / "project.py").exists()
           and any(d.glob("INTERNAL-Penny-Audit-*.json"))]
    return sorted(out, key=lambda d: (d.name, d.stat().st_mtime), reverse=True)


def desk():
    try:
        import team, bid_desk as BD
        p = Path(team.bid_log_path())
        return {r["slug"]: r for r in BD.load(p)} if p.exists() else {}
    except Exception:
        return {}


def open_jobs(days=45, root=None):
    root = Path(root or est_paths.projects_root())
    D, today, out = desk(), datetime.date.today(), []
    for job in sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []:
        if job.name.upper().startswith(SKIP):   # engine self-test jobs are not Company bids
            continue
        R = releases(job)
        if not R:
            continue
        st = (D.get(job.name) or {}).get("status")
        age = (today - datetime.date.fromtimestamp(R[0].stat().st_mtime)).days
        if st in ("won", "lost", "no-bid") or (st is None and age > days):
            continue
        out.append({"slug": job.name, "job": job, "release": R[0], "desk": st or "not on bid desk", "age_days": age})
    return out


def _sh(cmd, cwd=HERE, timeout=1800):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(cwd), timeout=timeout)
        lines = [l for l in (r.stdout or "").splitlines() if l.strip()]
        return r.returncode, (lines[-1] if lines else (r.stderr or "").strip()[-200:])
    except subprocess.TimeoutExpired:
        return 99, "timeout"


def audit(j, repeat=True):
    import repeat_check as RC
    rel = j["release"]
    rows = []
    pj = json.loads(next(rel.glob("INTERNAL-Penny-Audit-*.json")).read_text())
    released = pj.get("price")
    try:
        now = RC.fingerprint(rel / "project")["price"]
        rows.append(("A1", "rates drift", released == now,
                     f"released ${released:,.0f}, today's rates ${now:,.0f}" + ("" if released == now else " - RE-RUN BEFORE SENDING")))
    except Exception as e:
        rows.append(("A1", "rates drift", False, f"re-price failed: {type(e).__name__}: {e}"[:160]))
    rc, o = _sh([PY, "-c", "import sys, penny_audit as P; R = P.audit(sys.argv[1]); R = P.post_check(sys.argv[1], R); "
                 "print(f\"PENNY AUDIT: {'PASS' if not R['fails'] else 'FAIL'} {len(R['rows']) - len(R['fails'])}/{len(R['rows'])}\"); "
                 "sys.exit(1 if R['fails'] else 0)", str(rel)])
    rows.append(("A2", "penny audit", rc == 0, o))
    rc, o = _sh([PY, "reverse_trace.py", str(rel)])
    rows.append(("A3", "reverse trace", rc == 0, o))
    rc, o = _sh([PY, "-I", str(HERE / "independent_audit.py"), str(rel)])
    rows.append(("A4", "independent audit", rc == 0, o))
    if repeat:
        import new_job as NJ
        pdfs, _, _ = NJ.check_pdfs(NJ.order_pdfs(NJ.gather([], j["job"] / "source")))
        mp = j["job"] / "takeoff_map.json"
        T = json.loads((rel / "project" / "takeoff.json").read_text())
        if pdfs:
            rep = RC.check(rel, pdfs, T.get("name") or j["slug"], j["slug"], str(mp) if mp.exists() else None)
            rows.append(("A5", "repeatable", rep["ok"], "identical" if rep["ok"] else "; ".join(rep["diffs"])[:200]))
        else:
            rows.append(("A5", "repeatable", False, "no source PDFs in the job folder"))
    return {"slug": j["slug"], "release": str(rel), "desk": j["desk"], "age_days": j["age_days"], "price": released,
            "ok": all(r[2] for r in rows), "checks": [{"id": a, "name": b, "pass": c, "detail": d} for a, b, c, d in rows]}


def run(repeat=True, days=45, out=None, root=None):
    day = datetime.date.today().isoformat()
    out = Path(out or est_paths.company_dir() / "audits"); out.mkdir(parents=True, exist_ok=True)
    res = [audit(j, repeat) for j in open_jobs(days, root)]
    md = [f"# Open jobs audit - {day}", "", f"{len(res)} open job(s); {sum(r['ok'] for r in res)} all-pass. "
          "Checks run on each job's latest release, nothing rebuilt.", "",
          "| Job | Bid desk | Release | Price | Result | Failed checks |", "|---|---|---|---:|---|---|"]
    for r in res:
        bad = "; ".join(f"{c['id']} {c['name']}: {c['detail']}" for c in r["checks"] if not c["pass"]) or "-"
        md.append(f"| {r['slug']} | {r['desk']} | {Path(r['release']).name} | ${r['price'] or 0:,.0f} | "
                  f"{'PASS' if r['ok'] else '**FAIL**'} | {bad} |")
    if not res:
        md.append("| - | - | - | - | no open job | - |")
    (out / f"OPEN-JOBS-{day}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / f"OPEN-JOBS-{day}.json").write_text(json.dumps({"day": day, "jobs": res}, indent=1, default=str), encoding="utf-8")
    ok = all(r["ok"] for r in res)
    print(f"OPEN JOBS AUDIT: {'PASS' if ok else 'FAIL'} {sum(r['ok'] for r in res)}/{len(res)} -> {out / f'OPEN-JOBS-{day}.md'}")
    return ok, res


def latest(out=None):
    d = Path(out or est_paths.company_dir() / "audits")
    f = sorted(d.glob("OPEN-JOBS-*.json")) if d.exists() else []
    return json.loads(f[-1].read_text()) if f else None


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="nightly audit of every open job")
    ap.add_argument("--no-repeat", action="store_true"); ap.add_argument("--days", type=int, default=45)
    ap.add_argument("--out"); ap.add_argument("--root")
    a = ap.parse_args()
    ok, _ = run(not a.no_repeat, a.days, a.out, a.root)
    sys.exit(0 if ok else 1)
