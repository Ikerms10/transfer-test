#!/usr/bin/env python3
"""price_band.py - 2.5 price confidence band, data-ready: fills itself from BLIND tests (pilot.py score / blind_test.py).

band for a new job at engine price X is the range of Company prices those gaps imply:
    n < 10  -> low / high = smallest / largest gap seen;   n >= 10 -> 10th / 90th percentile (one outlier cannot set it)
Fewer than MIN_JOBS -> status AWAITING BLIND JOBS, no band (never a guessed +/- %). NOT BLIND / TEST jobs never count.
Internal only (PM rate-status box + AI Justification); never printed on a client bid.
CLI: python3 price_band.py <engine price>
"""
import json, math, statistics, sys

MIN_JOBS = 3


def gaps():
    import pilot as PL
    B, _ = PL.last_score()
    return [r["pct"] / 100.0 for r in B.get("rows", [])
            if r.get("status") == "RELEASED" and r.get("label") == "BLIND" and isinstance(r.get("pct"), (int, float))]


def _r500(x):
    return int(math.ceil(x / 500.0) * 500)


def band(price, g=None):
    g = sorted(gaps() if g is None else g)
    n = len(g)
    if n < MIN_JOBS:
        return {"status": "AWAITING BLIND JOBS", "n": n, "need": MIN_JOBS,
                "line": f"Price band: awaiting {MIN_JOBS} blind Company jobs ({n} scored)."}
    if n >= 10:
        q = statistics.quantiles(g, n=10)
        lo_g, hi_g = q[0], q[-1]
    else:
        lo_g, hi_g = g[0], g[-1]
    med = statistics.median(g)
    lo, hi, mid = _r500(price / (1 + hi_g)), _r500(price / (1 + lo_g)), _r500(price / (1 + med))
    return {"status": "BAND", "n": n, "low": lo, "high": hi, "centre": mid,
            "gaps_pct": [round(x * 100, 2) for x in g],
            "line": f"Likely Company price ${lo:,}-${hi:,} (centre ${mid:,}; {n} blind jobs)."}


if __name__ == "__main__":
    print(json.dumps(band(float(sys.argv[1])), indent=1))
