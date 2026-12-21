#!/usr/bin/env python3
"""blind_test.py - engine 1.31 (Gaizka): blind accuracy test on jobs Company already priced.

    python3 blind_test.py <tests dir> [--out DIR]          # every <tests dir>/<JOB>/job.json
    python3 blind_test.py --template <tests dir>           # writes TEMPLATE/job.json to fill

Each job folder holds the bid set (zip or PDFs, in the folder or listed in job.json "inputs") and job.json:
    {"name": "...", "slug": "...", "inputs": ["BidFiles.zip"], "map": "takeoff_map.json" (optional, confirmed map),
     "result": "won" | "lost" | "unknown", "test": false}
Rules (so the number means something):
  - no "actual" or no "actual_source" -> AWAITING Company DATA (refused, never guessed)
  - a job the RATES were built from (CAL_SOURCES names it) is run but labelled NOT BLIND and left out of the average
  - "test": true jobs (synthetic) are labelled TEST and left out of the average
  - each job runs the full new_job front door (reverse trace + penny audit gate); only RELEASED jobs are scored
Writes BLIND-TEST-REPORT.md + blind_test.json: per job engine price, actual, gap %, AACE verdict, scopes, status, and
the blind average / spread over the scored jobs.
"""
import argparse, json, re, statistics, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roofing_estimator as E   # noqa: E402

TEMPLATE = {"name": "[JOB NAME TBD]", "slug": "[SLUG TBD]", "inputs": ["[BID SET ZIP OR PDFs TBD]"], "map": None,
            "actual": None, "actual_scopes": None, "actual_source": "[Company BID DOCUMENT + DATE TBD]",
            "result": "unknown", "test": False}


def rate_jobs():
    """Words naming the job(s) the RATES came from: every CAL_SOURCES note names its job as 'job: <name>;'."""
    txt = " ".join(str(v) for v in E.CAL_SOURCES.values()).lower()
    return sorted(set(re.findall(r"job: ([a-z0-9 _-]+);", txt)))


def not_blind(job):
    s = (job.get("name", "") + " " + job.get("slug", "")).lower()
    return any(w in s for w in rate_jobs())


def check(job):
    """Refusals before anything runs."""
    why = []
    if not isinstance(job.get("actual"), (int, float)) or job["actual"] <= 0:
        why.append("AWAITING Company DATA: the price Company bid (actual)")
    src = str(job.get("actual_source") or "")
    if not src or "TBD" in src:
        why.append("AWAITING Company DATA: the document the price comes from (actual_source)")
    if not job.get("inputs"):
        why.append("AWAITING Company DATA: the bid set (inputs)")
    if any("TBD" in str(x) for x in [job.get("name", ""), job.get("slug", "")] + list(job.get("inputs") or [])):
        why.append("template placeholders still open")
    return why


def run_one(folder, out_root):
    import new_job as NJ, actual_compare as AC
    job = json.loads((folder / "job.json").read_text())
    row = {"folder": folder.name, "name": job.get("name"), "slug": job.get("slug"), "actual": job.get("actual"),
           "source": job.get("actual_source"), "result": job.get("result", "unknown"),
           "label": "TEST" if job.get("test") else ("NOT BLIND" if not_blind(job) else "BLIND")}
    bad = check(job)
    if bad:
        row.update(status="REFUSED", why=bad)
        return row
    ins = [str(folder / x) if not Path(x).is_absolute() else x for x in job["inputs"]]
    mp = job.get("map")
    mp = str(folder / mp) if mp and not Path(mp).is_absolute() else mp
    t0 = time.time()
    R = NJ.run(ins, job["name"], slug=job["slug"], map_path=mp, out=str(out_root / job["slug"]),
               actual=job["actual"], actual_scopes=job.get("actual_scopes"), actual_source=job["actual_source"],
               same_job_rates=(row["label"] == "NOT BLIND"))
    row.update(status=R["status"], seconds=round(time.time() - t0), out=R.get("out"), trace=R.get("trace"),
               audit=R.get("audit"), next=R.get("next"))
    if R["status"] == "RELEASED":
        row.update(price=None, gap=R.get("actual_gap"), pct=R.get("actual_gap_pct"), verdict=R.get("actual_verdict"))
        aj = next(Path(R["out"]).glob("INTERNAL-Penny-Audit-*.json"), None)
        if aj:
            row["price"] = json.loads(aj.read_text()).get("price")
        if row["price"] and row["pct"] is not None:   # penny check: gap re-derived from the two prices
            pct = (row["price"] - job["actual"]) / job["actual"] * 100
            row["recheck"] = abs(pct - row["pct"]) < 0.01
    return row


def summary(rows):
    sc = [r for r in rows if r.get("status") == "RELEASED" and r["label"] == "BLIND" and r.get("pct") is not None]
    if not sc:
        return {"scored": 0, "note": "no blind job scored yet - add Company past jobs the rates were not built from"}
    p = [r["pct"] for r in sc]
    return {"scored": len(sc), "mean_pct": round(statistics.mean(p), 2), "mean_abs_pct": round(statistics.mean(map(abs, p)), 2),
            "spread_pct": round(statistics.pstdev(p), 2) if len(p) > 1 else None,
            "in_aace": sum(1 for x in p if -10 <= x <= 15)}


def report(rows, S):
    L = ["# Blind test - engine vs the company's own prices", "",
         f"Engine {E.ENGINE_VERSION}; rates {E.RATES['meta']['version']} (built from: {', '.join(rate_jobs()) or 'none'}).",
         "Only RELEASED jobs labelled BLIND count in the average. NOT BLIND = the rates came from that job; TEST = synthetic.", "",
         "| Job | Label | Status | Engine | Company | Gap % | Verdict | Trace | Audit |", "|---|---|---|---:|---:|---:|---|---|---|"]
    for r in rows:
        L.append(f"| {r['name']} | {r['label']} | {r['status']} | " +
                 (f"${r['price']:,.0f}" if r.get("price") else "-") + " | " +
                 (f"${r['actual']:,.0f}" if isinstance(r.get("actual"), (int, float)) else "-") + " | " +
                 (f"{r['pct']:+.1f}%" if r.get("pct") is not None else "-") + f" | {r.get('verdict') or '; '.join(r.get('why') or []) or '-'}"
                 f" | {r.get('trace') or '-'} | {r.get('audit') or '-'} |")
    L += ["", "## Summary", "", "```", json.dumps(S, indent=1), "```"]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("tests", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--template")
    a = ap.parse_args(argv)
    if a.template:
        t = Path(a.template) / "TEMPLATE"; t.mkdir(parents=True, exist_ok=True)
        (t / "job.json").write_text(json.dumps(TEMPLATE, indent=1))
        print(f"template -> {t / 'job.json'}")
        return 0
    root = Path(a.tests); out = Path(a.out or root / "RESULTS"); out.mkdir(parents=True, exist_ok=True)
    rows = [run_one(f, out) for f in sorted(root.iterdir()) if f.is_dir() and (f / "job.json").exists()]
    S = summary(rows)
    (out / "BLIND-TEST-REPORT.md").write_text(report(rows, S), encoding="utf-8")
    (out / "blind_test.json").write_text(json.dumps({"rows": rows, "summary": S}, indent=1, default=str))
    for r in rows:
        print(r["folder"], r["label"], r["status"], r.get("pct"), r.get("why") or "")
    print("BLIND TEST:", json.dumps(S))
    return 0


if __name__ == "__main__":
    sys.exit(main())
