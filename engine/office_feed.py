#!/usr/bin/env python3
"""office_feed.py - 2.5 the engine's read-only feed for the 3D office (office-ui server calls it; JSON on stdout).

  work      each desk's latest real work on the newest released job, every item with its citation
            (sheet / page / file) - Estimating (takeoff + price), Compliance (spec / detail / wind checks), QA (penny,
            trace, independent, repeat), Bid Desk, PM (RFIs), Procurement (RFQ), Accounting (cost by scope / category),
            Scheduling (work days by scope), Data Tracking (rate status), Improvement (nightly), Gaizka (briefing)
  board     job board wall: bid desk rows + last runs + open-jobs audit result per job
  briefing  today's Gaizka briefing (built if missing)
  whoami    user + role (estimator / chief) for the office's buttons
Nothing here writes engine data except `briefing` (its own file). Confidential filtering happens in the office server.
"""
import json, os, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import est_paths  # noqa: E402


def _cite(s):
    if not s:
        return ""
    return f"{s.get('sheet') or s.get('file', '')} p.{s.get('page')}" + (f" \u2014 \u201c{str(s.get('evidence'))[:60]}\u201d"
                                                                         if s.get("evidence") else "")


def latest_release():
    import open_jobs as OJ
    J = OJ.open_jobs(days=3650)
    if not J:
        return None, None
    j = max(J, key=lambda x: x["release"].stat().st_mtime)
    return j, j["release"]


def work():
    import roofing_estimator as E
    j, rel = latest_release()
    if rel is None:
        return {"job": None, "note": "no released job yet - run new_job.py on an invitation to bid", "desks": {}}
    P = rel / "project"
    T = json.loads((P / "takeoff.json").read_text())
    cwd = os.getcwd()
    try:
        os.chdir(P); J = runpy.run_path(str(P / "project.py"))["JOB"]
    finally:
        os.chdir(cwd)
    e = E.estimate(J)
    W = {}
    val = lambda x: x.get("value") if isinstance(x, dict) else x
    W["estimating"] = [{"text": f"{s['name']}: {val(s.get('plan_sf')) or 0:,.0f} SF, {val(s.get('system_key')) or val(s.get('system')) or 'system RFI'}",
                        "cite": _cite(((s.get("plan_sf") or {}).get("sources") or [{}])[0])} for s in T["sections"]]
    W["estimating"].append({"text": f"Bid price ${e['price']:,.0f} ({e['roof_sf']:,.0f} SF, ${e['per_sf']:.2f}/SF)",
                            "cite": f"{rel.name}/EST-Bid-*.pdf"})
    sc = T.get("spec_check") or {}; dc = T.get("detail_check") or {}; wc = T.get("wind_check") or {}
    W["compliance"] = ([{"text": f"Spec: {x}", "cite": "INTERNAL-Spec-Schedule"} for x in sc.get("basis", [])[:2]] +
                       [{"text": f"Spec vs drawings: {x}", "cite": "SPEC-SCHEDULE.json"} for x in sc.get("rfis", [])[:3]] +
                       ([{"text": f"Details read: {', '.join(dc.get('sheets', []))} ({len(dc.get('components', []))} components)",
                          "cite": "DETAIL-SCHEDULE.json"}] if dc.get("sheets") else []) +
                       ([{"text": f"RFQ sheet metal: {dc['rfq']}", "cite": "details"}] if dc.get("rfq") else []) +
                       [{"text": f"Wind/approvals: {x}", "cite": "WIND-ZONES.json"} for x in wc.get("rfis", [])[:3]])
    qa = []
    pa = next(rel.glob("INTERNAL-Penny-Audit-*.json"), None)
    if pa:
        R = json.loads(pa.read_text())
        rows = R.get("rows", [])
        qa.append({"text": f"Penny audit {len(rows) - len(R.get('fails', []))}/{len(rows)} pass", "cite": pa.name})
    rt = next(rel.glob("REVERSE-TRACE-*.json"), None)
    if rt:
        R = json.loads(rt.read_text())
        n = len(R.get("rows", [])); f = len(R.get("fails", []))
        qa.append({"text": f"Reverse trace {n - f}/{n} checks pass (sheets back to the drawings)", "cite": rt.name})
    rc = rel / "REPEAT-CHECK.json"
    if rc.exists():
        R = json.loads(rc.read_text())
        qa.append({"text": f"Priced twice from scratch: {'identical' if R['ok'] else 'DIFFERENT'} ({R.get('seconds')} s)",
                   "cite": rc.name})
    W["qa"] = qa
    rfis = list(T.get("rfis") or [])
    W["pm"] = [{"text": f"{len(rfis)} open RFIs on the PM log", "cite": "PM Summary RFI log"}] + \
              [{"text": r[:150], "cite": "takeoff RFI"} for r in rfis[:4]]
    mats = [l for l in e["lines"] if l[0] == "Material"]
    W["procurement"] = [{"text": f"{len(mats)} material lines on the Supplier RFQ", "cite": f"{rel.name}/EST-Supplier-RFQ-*.pdf"}]
    split = E.scope_split(e, J)
    W["accounting"] = [{"text": f"{k.capitalize()} scope ${v:,.0f}", "cite": "estimate scope_split"} for k, v in split.items()] + \
                      [{"text": f"{c}: ${a:,.0f}", "cite": "estimate by_category"} for c, a in list(e["by_category"].items())[:5]]
    W["scheduling"] = [{"text": f"{k.capitalize()}: {v['days']} working days ({v['labor_md']:,.1f} man-days at {v['crew']} men)",
                        "cite": "Company crews (RATES schedule_crew)"} for k, v in (e.get("schedule") or {}).items()] or \
                      [{"text": f"{e['work_days']} working days", "cite": "estimate"}]
    W["data_tracking"] = [{"text": f"{len(E.CAL_SOURCES)} rates on Company documents; {len(e.get('seed_keys') or [])} rate(s) on this job "
                                   "not on Company data yet", "cite": "CAL_SOURCES / AI Justification"}]
    try:
        import price_band as PB
        W["data_tracking"].append({"text": PB.band(e["price"])["line"], "cite": "price_band.py (blind tests)"})
    except Exception:
        pass
    try:
        import team, bid_desk as BD
        p = Path(team.bid_log_path())
        log = BD.load(p) if p.exists() else []
        W["bid_desk"] = [{"text": f"{r['job']} - {r['status']} - due {r['due']}" + (f" - engine ${r['engine_price']:,.0f}"
                          if r.get("engine_price") else ""), "cite": "bid desk"} for r in log if r["status"] in ("open", "submitted")][:6] \
            or [{"text": "no open bids on the bid desk", "cite": "bid desk"}]
    except Exception:
        W["bid_desk"] = []
    nd = sorted((HERE / "nightly").glob("*/NIGHTLY-AUDIT-*.json")) if (HERE / "nightly").exists() else []
    if nd:
        S = json.loads(nd[-1].read_text())
        W["improvement"] = [{"text": f"Nightly audit: {sum(s['pass'] for s in S)}/{len(S)} stages pass", "cite": nd[-1].name}]
    return {"job": T.get("name"), "slug": j["slug"], "release": rel.name, "engine": T.get("version"), "price": e["price"], "desks": W}


def board():
    import team, open_jobs as OJ
    rows = []
    try:
        import bid_desk as BD
        p = Path(team.bid_log_path())
        for r in (BD.load(p) if p.exists() else []):
            rows.append({"slug": r["slug"], "job": r["job"], "gc": r.get("gc"), "due": r["due"], "status": r["status"],
                         "flag": ", ".join(BD.flags(r)), "engine_price": r.get("engine_price"), "last_run": r.get("last_run")})
    except Exception:
        pass
    L = OJ.latest() or {"jobs": []}
    aud = {x["slug"]: x for x in L["jobs"]}
    for r in rows:
        a = aud.get(r["slug"])
        r["audit"] = None if not a else ("PASS" if a["ok"] else "FAIL")
    return {"bids": rows, "runs": team.runs(12), "audit_day": L.get("day")}


def briefing():
    import briefing as BR, datetime
    f = est_paths.company_dir() / "briefings" / f"BRIEFING-{datetime.date.today()}.md"
    # rebuilt when missing, or when a run, a bid or an audit landed after it (a morning copy must not hide a later run)
    srcs = [est_paths.company_dir() / "runs" / "RUN-LOG.jsonl", est_paths.company_dir() / "audits"]
    try:
        import team
        srcs.append(Path(team.bid_log_path()))
    except Exception:
        pass
    newest = max([p.stat().st_mtime for p in srcs if p.exists()] or [0])
    if not f.exists() or f.stat().st_mtime < newest:
        BR.build()
    return {"date": str(datetime.date.today()), "markdown": f.read_text(encoding="utf-8")}


def whoami():
    import team
    return {"user": team.who(), "role": team.role(), "chief_only": team.CHIEF_ONLY}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "work"
    fn = {"work": work, "board": board, "briefing": briefing, "whoami": whoami}.get(cmd)
    if not fn:
        print(json.dumps({"error": "unknown command"})); sys.exit(2)
    try:
        print(json.dumps(fn(), default=str))
    except Exception as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"[:300]})); sys.exit(1)
