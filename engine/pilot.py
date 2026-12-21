#!/usr/bin/env python3
"""pilot.py - engine 2.3 (rollout phase 5): the Company pilot, ready before the data arrives.

one report says GO / NOT YET for the 10-20 seat rollout, with the reason for each criterion.

    python3 pilot.py score   [--jobs DIR]          -> blind test on every won job (default <company>/won-jobs, filled by
                                                       `company_data.py ingest`) -> pilot/RESULTS/<stamp>/ + PILOT-REPORT.md
    python3 pilot.py log     --estimator NAME --job SLUG --kind run|bug|quantity|rate|wording|speed|other
                             [--minutes N] [--note TEXT]        -> one line in pilot/feedback.jsonl (id printed)
    python3 pilot.py close   ID --note "what was done"          -> marks a remark resolved (with the fix)
    python3 pilot.py report                                     -> PILOT-REPORT.md from the last score + the log

GO criteria (Gaizka, 2026-12-18; change only with a reason in the report):
  G3 every scored job inside AACE 18R-97 Class 1 band (-10% .. +15%)
  G4 0 open remarks of kind bug / quantity / rate (wording / speed / other do not block)
  G5 >= 2 different estimators logged a run (the tool works for people other than its builder)
  G6 median estimator minutes per job <= 60 (map review included)
"""
import argparse, datetime, json, statistics, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import est_paths as PP   # noqa: E402

KINDS = ("run", "bug", "quantity", "rate", "wording", "speed", "other")
BLOCKING = ("bug", "quantity", "rate")
CRIT = {"min_jobs": 3, "max_mean_abs": 5.0, "aace": (-10.0, 15.0), "min_estimators": 2, "max_minutes": 60}


def pdir():
    d = PP.company_dir() / "pilot"; d.mkdir(parents=True, exist_ok=True)
    return d


def feedback():
    f = pdir() / "feedback.jsonl"
    rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()] if f.exists() else []
    closed = {r["id"]: r for r in rows if r.get("event") == "close"}
    out = []
    for r in rows:
        if r.get("event") == "close":
            continue
        c = closed.get(r["id"])
        out.append(dict(r, status="closed" if c else "open", resolution=(c or {}).get("note")))
    return out


def log(estimator, job, kind, minutes=None, note=""):
    if kind not in KINDS:
        raise SystemExit(f"kind must be one of {KINDS}")
    if not str(estimator).strip() or not str(job).strip():
        raise SystemExit("estimator and job are required")
    n = len([r for r in feedback()]) + 1
    rid = f"P{n:03d}"
    rec = {"id": rid, "date": f"{datetime.datetime.now():%Y-%m-%d %H:%M}", "estimator": estimator.strip(),
           "job": job.strip(), "kind": kind, "minutes": minutes, "note": note}
    with open(pdir() / "feedback.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"logged {rid}"); return rid


def close(rid, note):
    if not any(r["id"] == rid for r in feedback()):
        raise SystemExit(f"no remark {rid}")
    if len(str(note or "").strip()) < 5:
        raise SystemExit("say what was done (the fix, the commit, or why no change)")
    with open(pdir() / "feedback.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"event": "close", "id": rid, "date": f"{datetime.datetime.now():%Y-%m-%d %H:%M}",
                            "note": note}) + "\n")
    print(f"closed {rid}"); return 0


def score(jobs=None):
    import blind_test as BT
    jobs = Path(jobs or PP.company_dir() / "won-jobs")
    out = pdir() / "RESULTS" / f"{datetime.datetime.now():%Y-%m-%d_%H%M%S}"
    if not jobs.exists() or not any(jobs.glob("*/job.json")):
        print(f"No won jobs in {jobs} - send them through `company_data.py ingest` (WON-JOB-TEMPLATE in the upload kit).")
        report(); return 0
    BT.main([str(jobs), "--out", str(out)])
    return report()


def last_score():
    R = sorted((pdir() / "RESULTS").glob("*/blind_test.json")) if (pdir() / "RESULTS").exists() else []
    return (json.loads(R[-1].read_text()), R[-1].parent) if R else ({"rows": [], "summary": {"scored": 0}}, None)


def evaluate(B, F):
    rows = B["rows"]
    sc = [r for r in rows if r.get("status") == "RELEASED" and r.get("label") == "BLIND" and r.get("pct") is not None]
    p = [r["pct"] for r in sc]
    runs = [r for r in F if r["kind"] == "run"]
    mins = [r["minutes"] for r in runs if isinstance(r.get("minutes"), (int, float))]
    open_block = [r for r in F if r["kind"] in BLOCKING and r["status"] == "open"]
    lo, hi = CRIT["aace"]
    G = [("G1", f">= {CRIT['min_jobs']} blind jobs scored", len(sc) >= CRIT["min_jobs"], f"{len(sc)} scored"),
         ("G2", f"mean absolute gap <= {CRIT['max_mean_abs']:g}%", bool(p) and statistics.mean(map(abs, p)) <= CRIT["max_mean_abs"],
          f"{statistics.mean(map(abs, p)):.2f}%" if p else "no scored job"),
         ("G3", f"every job inside {lo:g}% .. +{hi:g}%", bool(p) and all(lo <= x <= hi for x in p),
          ", ".join(f"{r['slug']} {r['pct']:+.1f}%" for r in sc) or "no scored job"),
         ("G4", "0 open bug / quantity / rate remarks", not open_block, ", ".join(r["id"] for r in open_block) or "none open"),
         ("G5", f">= {CRIT['min_estimators']} estimators ran a job", len({r["estimator"] for r in runs}) >= CRIT["min_estimators"],
          ", ".join(sorted({r["estimator"] for r in runs})) or "no run logged"),
         ("G6", f"median minutes per job <= {CRIT['max_minutes']}", bool(mins) and statistics.median(mins) <= CRIT["max_minutes"],
          f"{statistics.median(mins):g} min over {len(mins)} runs" if mins else "no timed run")]
    return G, sc


def report():
    B, where = last_score()
    F = feedback()
    G, sc = evaluate(B, F)
    go = all(ok for _, _, ok, _ in G)
    test_only = B["rows"] and all(r.get("label") == "TEST" for r in B["rows"])
    L = [f"# Company pilot report - {datetime.date.today():%Y-%m-%d} - {'GO' if go else 'NOT YET'}", "",
         ("**Synthetic TEST jobs only - this shows the pilot machinery works, not that the engine is accurate.**\n"
          if test_only else ""),
         "| # | Criterion | Met | Evidence |", "| --- | --- | --- | --- |"]
    L += [f"| {g} | {c} | {'yes' if ok else 'NO'} | {ev} |" for g, c, ok, ev in G]
    L += ["", "## Jobs", "", "| Job | Label | Status | Engine | Company | Gap | Verdict |", "| --- | --- | --- | ---: | ---: | ---: | --- |"]
    for r in B["rows"]:
        L.append(f"| {r.get('name')} | {r.get('label')} | {r.get('status')} | "
                 + (f"${r['price']:,.0f}" if r.get("price") else "-") + " | "
                 + (f"${r['actual']:,.0f}" if isinstance(r.get("actual"), (int, float)) else "-") + " | "
                 + (f"{r['pct']:+.1f}%" if r.get("pct") is not None else "-") + f" | {r.get('verdict') or '; '.join(r.get('why') or []) or '-'} |")
    if not B["rows"]:
        L.append("| no job scored yet | | | | | | |")
    L += ["", "## Remarks log", "", "| Id | Date | Estimator | Job | Kind | Note | Status |", "| --- | --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r['id']} | {r['date']} | {r['estimator']} | {r['job']} | {r['kind']} | {r['note']}"
          + (f" ({r['minutes']} min)" if r.get("minutes") else "") + f" | {r['status']}"
          + (f": {r['resolution']}" if r.get("resolution") else "") + " |" for r in F] or ["| - | | | | | none yet | |"]
    L += ["", f"Blind-test details: `{where}`" if where else "Blind-test details: none yet (`pilot.py score`)."]
    out = pdir() / "PILOT-REPORT.md"
    out.write_text("\n".join(x for x in L if x is not None) + "\n", encoding="utf-8")
    print(f"PILOT: {'GO' if go else 'NOT YET'} - " + "; ".join(f"{g} {'ok' if ok else ev}" for g, _, ok, ev in G))
    print(f"-> {out}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("score"); s.add_argument("--jobs")
    lg = sp.add_parser("log"); lg.add_argument("--estimator", required=True); lg.add_argument("--job", required=True)
    lg.add_argument("--kind", required=True, choices=KINDS); lg.add_argument("--minutes", type=float); lg.add_argument("--note", default="")
    c = sp.add_parser("close"); c.add_argument("id"); c.add_argument("--note", required=True)
    sp.add_parser("report")
    x = ap.parse_args(argv)
    if x.cmd == "score":
        return score(x.jobs)
    if x.cmd == "log":
        log(x.estimator, x.job, x.kind, x.minutes, x.note); return 0
    if x.cmd == "close":
        return close(x.id, x.note)
    return report()


if __name__ == "__main__":
    sys.exit(main())
