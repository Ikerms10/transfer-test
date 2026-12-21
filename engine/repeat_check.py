#!/usr/bin/env python3
"""repeat_check.py - 2.5 repeatability gate: every released job is priced a SECOND time from scratch and must match.

The second pass runs in a fresh Python process (no cache, no state shared with the first run): it re-reads every PDF,
re-runs the takeoff with the same map, and re-prices the job. Compared with the release, to the cent / to the unit:
  - every roof: plan SF, slope, system and every priced quantity (release_diff.QTY_KEYS + head wall / rakes / counts)
  - every estimate line: category, item, quantity, amount
  - the bid price
Any difference = NOT RELEASED (the engine would not give the same answer twice -> a bug to fix, never a bid).

Used by new_job (release gate). CLI: python3 repeat_check.py <release dir> <pdfs...> --name N --slug S [--map M]
"""
import argparse, json, os, runpy, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXTRA = ("head_wall_lf", "high_wall_flash_lf", "overflow_drain", "hatch", "ladder_post", "walkway_sf", "insulation",
         "deck", "underlayment", "lwic", "tapered")


def _val(x):
    return x.get("value") if isinstance(x, dict) else x


def fingerprint(project_dir):
    """takeoff.json + project.py in <project_dir> -> {"sections", "job", "lines", "price"} (numbers only)."""
    import release_diff as RD, roofing_estimator as RE
    p = Path(project_dir)
    T = json.loads((p / "takeoff.json").read_text())
    secs = {s["name"]: {k: _val(s.get(k)) for k in RD.QTY_KEYS + EXTRA if k in s} for s in T.get("sections", [])}
    job = {k: _val(v) for k, v in (T.get("job") or {}).items()}
    cwd = os.getcwd()
    try:
        os.chdir(p)
        J = runpy.run_path(str(p / "project.py"))["JOB"]
    finally:
        os.chdir(cwd)
    e = RE.estimate(J)
    lines = [[l[0], l[1], round(float(l[2]), 4), round(float(l[5]), 2)] for l in e["lines"]]
    return {"sections": secs, "job": job, "lines": lines, "price": e.get("price") or e.get("total")}


def _worker(a):
    import takeoff_run as TR, contextlib, io
    out = Path(a.out)
    with contextlib.redirect_stdout(io.StringIO()):
        TR.run(a.pdfs, a.name, slug=a.slug, map_path=a.map, out_dir=str(out / "project"), auto=True)
    (out / "fingerprint.json").write_text(json.dumps(fingerprint(out / "project"), default=str))


def diff(a, b):
    """Two fingerprints -> list of human-readable differences (empty = identical)."""
    d = []
    if a["price"] != b["price"]:
        d.append(f"price {a['price']} vs {b['price']}")
    for n in sorted(set(a["sections"]) | set(b["sections"])):
        x, y = a["sections"].get(n), b["sections"].get(n)
        if x is None or y is None:
            d.append(f"roof {n}: only in {'second' if x is None else 'first'} run"); continue
        for k in sorted(set(x) | set(y)):
            if json.dumps(x.get(k), sort_keys=True, default=str) != json.dumps(y.get(k), sort_keys=True, default=str):
                d.append(f"{n} {k}: {x.get(k)} vs {y.get(k)}")
    for k in sorted(set(a["job"]) | set(b["job"])):
        if json.dumps(a["job"].get(k), default=str) != json.dumps(b["job"].get(k), default=str):
            d.append(f"job {k}: {a['job'].get(k)} vs {b['job'].get(k)}")
    la, lb = [tuple(x) for x in a["lines"]], [tuple(x) for x in b["lines"]]
    if la != lb:
        only_a = [x for x in la if x not in lb][:5]; only_b = [x for x in lb if x not in la][:5]
        d.append(f"estimate lines differ ({len(la)} vs {len(lb)}): first run only {only_a}; second run only {only_b}")
    return d


def check(release_dir, pdfs, name, slug, map_path=None):
    """Second pass in a fresh process; -> {"ok", "diffs", "seconds", "price"}."""
    import time
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="est-repeat-"))
    cmd = [sys.executable, str(HERE / "repeat_check.py"), "--worker", "--out", str(tmp), "--name", name, "--slug", slug]
    if map_path:
        cmd += ["--map", str(Path(map_path).resolve())]
    r = subprocess.run(cmd + [str(Path(p).resolve()) for p in pdfs], capture_output=True, text=True, cwd=tempfile.gettempdir(),
                       env=dict(os.environ, OMP_THREAD_LIMIT=os.environ.get("OMP_THREAD_LIMIT", "1")))
    fp = tmp / "fingerprint.json"
    if r.returncode != 0 or not fp.exists():
        rep = {"ok": False, "diffs": [f"second run failed: {(r.stderr or r.stdout)[-300:]}"], "seconds": round(time.time() - t0)}
        (Path(release_dir) / "REPEAT-CHECK.json").write_text(json.dumps(rep, indent=1, default=str))
        return rep
    second = json.loads(fp.read_text())
    first = json.loads(json.dumps(fingerprint(Path(release_dir) / "project"), default=str))
    d = diff(first, second)
    rep = {"ok": not d, "diffs": d, "seconds": round(time.time() - t0), "price": first["price"],
           "lines": len(first["lines"]), "roofs": len(first["sections"])}
    (Path(release_dir) / "REPEAT-CHECK.json").write_text(json.dumps(rep, indent=1, default=str))
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="repeatability gate")
    ap.add_argument("release", nargs="?"); ap.add_argument("pdfs", nargs="*")
    ap.add_argument("--worker", action="store_true"); ap.add_argument("--out")
    ap.add_argument("--name", required=True); ap.add_argument("--slug", required=True); ap.add_argument("--map")
    a = ap.parse_args()
    if a.worker:
        a.pdfs = ([a.release] if a.release else []) + a.pdfs
        _worker(a); sys.exit(0)
    rep = check(a.release, a.pdfs, a.name, a.slug, a.map)
    print(json.dumps(rep, indent=1, default=str))
    sys.exit(0 if rep["ok"] else 1)
