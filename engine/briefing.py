#!/usr/bin/env python3
"""briefing.py - 2.5 Gaizka's daily briefing: one page an estimator or the chief reads first thing.

Sections (each line says where it came from; nothing typed):
  1 Bids due      - bid desk: open bids, MISSED DUE DATE / DUE SOON first, then the next 7 days
  2 Last 24 h     - company run log (team.runs): who ran which job, status, price; NOT RELEASED runs with the reason
  3 Open RFIs     - each open job's latest release: client RFIs + spec / detail / area / wind findings (count + top 3)
  4 Audit flags   - last open-jobs audit (open_jobs.latest) failures, rates drift first; last nightly audit result
  5 Data + pilot  - blind jobs scored / price band status, pilot GO criteria met
Writes <company>/briefings/BRIEFING-<date>.md + .json. CLI: python3 briefing.py [--out DIR] [--print]
"""
import argparse, datetime, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import est_paths  # noqa: E402


def _safe(fn, default):
    try:
        return fn()
    except Exception as e:   # a briefing never fails because one source is missing - it says so
        return default if default is not None else {"error": f"{type(e).__name__}: {e}"[:160]}


def bids(today):
    import team, bid_desk as BD
    p = Path(team.bid_log_path())
    if not p.exists():
        return {"note": "no bid desk log yet (bid_desk.py add ...)", "rows": []}
    log = BD.load(p)
    rows = []
    for r in log:
        if r["status"] != "open":
            continue
        f = BD.flags(r, today)
        days = (BD._d(r["due"]) - today).days
        if f or days <= 7:
            rows.append({"slug": r["slug"], "job": r["job"], "gc": r.get("gc"), "due": r["due"], "days": days,
                         "flag": ", ".join(f), "engine_price": r.get("engine_price"), "last_run": r.get("last_run")})
    rows.sort(key=lambda x: x["days"])
    return {"rows": rows, "open": sum(1 for r in log if r["status"] == "open")}


def runs24(now):
    import team
    out = []
    for r in team.runs(200):
        try:
            t = datetime.datetime.fromisoformat(r["when"])
        except Exception:
            continue
        if (now - t).total_seconds() <= 86400:
            out.append({k: r.get(k) for k in ("when", "who", "slug", "status", "price", "seconds", "why")})
    return out


def rfis():
    import open_jobs as OJ
    out = []
    for j in OJ.open_jobs():
        T = json.loads((j["release"] / "project" / "takeoff.json").read_text())
        lst = list(T.get("rfis") or [])
        for k, lab in (("spec_check", "spec"), ("detail_check", "details"), ("wind_check", "wind/approval")):
            lst += [f"[{lab}] {x}" for x in (T.get(k) or {}).get("rfis", [])]
        lst += [f"[area] {x['rfi']}" for x in (T.get("coverage") or {}).get("two_method", []) if x.get("rfi")]
        out.append({"slug": j["slug"], "release": j["release"].name, "count": len(lst), "top": lst[:3]})
    return out


def audits():
    import open_jobs as OJ
    L = OJ.latest()
    fails = []
    if L:
        for j in L["jobs"]:
            for c in j["checks"]:
                if not c["pass"]:
                    fails.append({"slug": j["slug"], "check": f"{c['id']} {c['name']}", "detail": c["detail"]})
        fails.sort(key=lambda x: x["check"] != "A1 rates drift")
    nd = sorted((HERE / "nightly").glob("*/NIGHTLY-AUDIT-*.json")) if (HERE / "nightly").exists() else []
    night = None
    if nd:
        S = json.loads(nd[-1].read_text())
        night = {"file": nd[-1].name, "pass": sum(s["pass"] for s in S), "stages": len(S)}
    return {"open_jobs_day": (L or {}).get("day"), "fails": fails, "nightly": night}


def data():
    import price_band as PB, pilot as PL
    g = PB.gaps()
    G, _ = PL.evaluate(*[PL.last_score()[0], PL.feedback()])
    return {"blind_jobs": len(g), "band": "ready" if len(g) >= PB.MIN_JOBS else f"awaiting {PB.MIN_JOBS - len(g)} more blind job(s)",
            "pilot_go": f"{sum(1 for x in G if x[2])}/{len(G)} criteria met"}


def build(out=None, now=None):
    now = now or datetime.datetime.now()
    today = now.date()
    B = {"date": today.isoformat(), "bids": _safe(lambda: bids(today), {"rows": []}), "runs": _safe(lambda: runs24(now), []),
         "rfis": _safe(rfis, []), "audits": _safe(audits, {"fails": []}), "data": _safe(data, {})}
    L = [f"# Gaizka daily briefing - {today:%A %B %d, %Y}", ""]
    L += ["## 1. Bids due (bid desk)", ""]
    if B["bids"].get("rows"):
        L += [f"- {'**' + r['flag'] + '** ' if r['flag'] else ''}{r['job']} ({r['slug']}) for {r['gc'] or 'GC?'} - due {r['due']}"
              f" ({r['days']:+d} d)" + (f"; engine ${r['engine_price']:,.0f}" if r.get("engine_price") else "; not run yet")
              for r in B["bids"]["rows"]]
    else:
        L.append(f"- nothing due in the next 7 days ({B['bids'].get('open', 0)} open bids)" if "note" not in B["bids"]
                 else f"- {B['bids']['note']}")
    L += ["", "## 2. Runs in the last 24 hours (run log)", ""]
    L += [f"- {r['when'][11:16]} {r['who']}: {r['slug']} {r['status']}" + (f" ${r['price']:,.0f}" if r.get("price") else "")
          + (f" - {r['why']}" if r.get("why") else "") for r in B["runs"]] or ["- no runs"]
    L += ["", "## 3. Open RFIs per open job (latest release)", ""]
    for r in B["rfis"]:
        L.append(f"- {r['slug']} ({r['release']}): {r['count']} open")
        L += [f"  - {x[:140]}" for x in r["top"]]
    if not B["rfis"]:
        L.append("- no open job with a release")
    A = B["audits"]
    L += ["", "## 4. Audit flags", ""]
    L += [f"- **{f['slug']}** {f['check']}: {f['detail']}" for f in A.get("fails", [])] or \
         [f"- open-jobs audit {A.get('open_jobs_day') or 'not run yet'}: no failures"]
    if A.get("nightly"):
        L.append(f"- last nightly audit {A['nightly']['file']}: {A['nightly']['pass']}/{A['nightly']['stages']} stages pass")
    D = B["data"]
    L += ["", "## 5. Data and pilot", "", f"- blind Company jobs scored: {D.get('blind_jobs', 0)}; price band {D.get('band', '?')}",
          f"- pilot GO: {D.get('pilot_go', '?')}"]
    out = Path(out or est_paths.company_dir() / "briefings"); out.mkdir(parents=True, exist_ok=True)
    (out / f"BRIEFING-{today}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (out / f"BRIEFING-{today}.json").write_text(json.dumps(B, indent=1, default=str), encoding="utf-8")
    return B, out / f"BRIEFING-{today}.md"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Gaizka daily briefing")
    ap.add_argument("--out"); ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    B, f = build(a.out)
    print(f.read_text() if a.print else f"BRIEFING: {f}")
