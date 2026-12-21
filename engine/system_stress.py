"""system_stress.py - v2.2 stress test of EVERY roof system the estimator prices (Gaizka overnight audit, 2026-12-18).

For each system key in roofing_estimator.SYSTEMS it prices a set of synthetic jobs (small / typical / large, with and
without tear-off, HVHZ county, tax-exempt, bond, steep pitch, multi-section, mixed systems) and checks, to the cent:

  S1 no exception, price > 0            S2 price = round-UP to $500 of price_raw (service jobs excepted)
  S3 SOV rows sum to the price          S4 by_category re-adds to direct; lines re-add to direct
  S7 $/SF inside the public sanity band (advisory: logged, never auto-"fixed" - a band is not a price)
  S8 monotonic: bigger roof -> higher price; tear-off -> higher; HVHZ -> not lower; bond -> higher
  S9 report_md() renders and names every line

Usage:  python3 system_stress.py [--json OUT.json] [--md OUT.md]      exit 0 = every hard check passed
No Company data is invented: this only exercises the rates already in the engine. Seed-priced systems are reported as SEED.
"""
import argparse
import copy
import json
import math
import sys

import roofing_estimator as RE

HARD = ("S1", "S2", "S3", "S4", "S5", "S6", "S8", "S9")


def _sec(system, sf=10000, **kw):
    steep = system in RE.STEEP
    s = {"name": "Roof A", "plan_sf": sf, "slope": 6.0 if steep else (6.0 if system.startswith("SSMR") else 0.25),
         "tearoff": "none", "tearoff_layers": 0, "system": system,
         "pipe": 6, "curb": 3, "drain": 0 if (steep or system.startswith("SSMR")) else 4, "scupper": 0,
         "edge_lf": round(4 * math.sqrt(sf)), "coping_lf": 0, "wall_flash_lf": 0}
    if not steep and not system.startswith("SSMR") and system not in ("SILICONE", "ACRYLIC"):
        s.update({"insul_avg_in": 3.0, "tapered": False, "coverboard": True})
    if system.startswith("SSMR"):
        s.update({"insul_avg_in": 3.0, "gutter_lf": round(sf ** 0.5 * 2)})
    s.update(kw)
    return s


def _job(name, sections, **kw):
    j = {"name": name, "crews": 1, "crane_days": 0, "warranty_years": 20, "hvhz": False, "bond": False,
         "county": "Orange", "sections": sections}
    j.update(kw)
    return j


def cases(system):
    tear = {"SHINGLE-ARCH": "shingle", "TILE-CONCRETE": "tile", "SBS-2PLY": "modbit", "BUR-4PLY": "bur_gravel"}.get(
        system, "singleply")
    yield "small 1,500 SF", _job("small", [_sec(system, 1500)])
    yield "typical 10,000 SF", _job("typical", [_sec(system, 10000)])
    yield "large 120,000 SF", _job("large", [_sec(system, 120000)], crews=3, crane_days=6)
    if system not in ("SILICONE", "ACRYLIC"):
        yield "tear-off 1 layer", _job("tear", [_sec(system, 10000, tearoff=tear, tearoff_layers=1)])
    yield "HVHZ Miami-Dade", _job("hvhz", [_sec(system, 10000)], county="Miami-Dade", hvhz=True)
    yield "tax-exempt (DMP)", _job("exempt", [_sec(system, 10000)], tax_exempt=True)
    yield "bond", _job("bond", [_sec(system, 10000)], bond=True)
    yield "two sections", _job("two", [_sec(system, 6000), dict(_sec(system, 4000), name="Roof B")])


def check_case(label, job):
    out = {"case": label, "fails": [], "notes": []}
    try:
        est = RE.estimate(job)
    except Exception as e:   # S1
        out["fails"].append(f"S1 exception: {type(e).__name__}: {e}")
        return out, None
    P = est["price"]
    out.update(price=P, per_sf=est["per_sf"], seed=est["seed_rates"], seed_keys=est["seed_keys"])
    if not P > 0:
        out["fails"].append("S1 price <= 0")
    step = 500
    if P != math.ceil(round(est["price_raw"], 2) / step) * step:
        out["fails"].append(f"S2 price {P} != ceil500({est['price_raw']})")
    sov = RE.to_sov(est)
    _c = lambda v: int(round(float(str(v).replace("$", "").replace(",", "")) * 100))
    sov_c = sum(_c(r[2]) for r in sov if len(r) < 4)
    tot = [r for r in sov if len(r) >= 4]
    if not tot or _c(tot[0][2]) != int(round(P * 100)):
        out["fails"].append(f"S3 SOV total row {tot[0][2] if tot else 'missing'} != price {P:,.2f}")
    if sov_c != int(round(P * 100)):
        out["fails"].append(f"S3 SOV sum {sov_c / 100:,.2f} != price {P:,.2f}")
    lines_c = sum(int(round(l[5] * 100)) for l in est["lines"])
    cat_c = sum(int(round(v * 100)) for v in est["by_category"].values())
    dir_c = int(round(est["direct"] * 100))
    if abs(lines_c - dir_c) > 1 or abs(cat_c - dir_c) > 1:
        out["fails"].append(f"S4 lines {lines_c} / categories {cat_c} vs direct {dir_c} (cents)")
    for l in est["lines"]:
        if int(round(l[2] * l[4] * 100 + 1e-6)) != int(round(l[5] * 100)) and abs(l[2] * l[4] - l[5]) > 0.011:
            out["fails"].append(f"S5 line '{l[1]}' {l[2]} x {l[4]} != {l[5]}")
    if est["seed_keys"] and not est["seed_rates"]:
        out["fails"].append("S6 seed keys used but job not flagged seed")
    band = RE.SANITY_BANDS.get(RE.BAND_OF.get(RE.system_key(job["sections"][0]["system"]), "low-slope")) \
        if RE.BAND_OF.get(RE.system_key(job["sections"][0]["system"]), "low-slope") else None
    if band and not (band[0] <= est["per_sf"] <= band[1]):
        out["notes"].append(f"S7 ${est['per_sf']:.2f}/SF outside public band ${band[0]:g}-{band[1]:g} (advisory)")
    try:
        md = RE.report_md(est)
        missing = [l[1] for l in est["lines"] if (l[5] or "exempt" in l[1].lower()) and l[1].split(":")[0][:20] not in md]
        if missing:
            out["fails"].append(f"S9 report_md misses {len(missing)} lines, e.g. {missing[0]!r}")
    except Exception as e:
        out["fails"].append(f"S9 report_md: {type(e).__name__}: {e}")
    return out, est


def run():
    res = {"systems": {}, "mixed": [], "hard_fails": 0, "notes": 0}
    for system in sorted(RE.SYSTEMS):
        rows, P = [], {}
        for label, job in cases(system):
            r, est = check_case(label, job)
            rows.append(r)
            P[label] = r.get("price")
        # S8 monotonic checks
        def mono(a, b, strict, why):
            if P.get(a) is None or P.get(b) is None:
                return
            if (P[b] <= P[a]) if strict else (P[b] < P[a]):
                rows.append({"case": f"S8 {why}", "fails": [f"S8 {why}: {b} ${P[b]:,} vs {a} ${P[a]:,}"], "notes": []})
        mono("small 1,500 SF", "typical 10,000 SF", True, "bigger roof costs more")
        mono("typical 10,000 SF", "large 120,000 SF", True, "bigger roof costs more")
        mono("typical 10,000 SF", "tear-off 1 layer", True, "tear-off adds cost")
        mono("typical 10,000 SF", "HVHZ Miami-Dade", False, "HVHZ not cheaper")
        mono("typical 10,000 SF", "bond", True, "bond adds cost")
        mono("tax-exempt (DMP)", "typical 10,000 SF", True, "sales tax adds cost")
        res["systems"][system] = rows
    # mixed-system jobs (metal + membrane, like the calibration job; coating + low-slope)
    for label, secs in (("SSMR + SBS (CALJOB-like)", [_sec("SSMR-24GA-SA", 20000), dict(_sec("SBS-2PLY", 8000), name="Low")]),
                        ("TPO + PVC", [_sec("TPO-60-MF", 9000), dict(_sec("PVC-60-MF", 3000), name="B")]),
                        ("shingle + SBS low", [_sec("SHINGLE-ARCH", 5000), dict(_sec("SBS-2PLY", 1200), name="Flat")])):
        r, _ = check_case(label, _job(label, secs))
        res["mixed"].append(r)
    for rows in list(res["systems"].values()) + [res["mixed"]]:
        for r in rows:
            res["hard_fails"] += len(r["fails"])
            res["notes"] += len(r["notes"])
    return res


def to_md(res):
    out = ["# System stress test (engine %s, rates %s)" % (RE.ENGINE_VERSION, RE.RATES["meta"]["version"]), "",
           f"Hard fails: **{res['hard_fails']}** · advisory notes: {res['notes']}", "",
           "| System | Case | Price | $/SF | Rates | Result |", "|---|---|---:|---:|---|---|"]
    for sysk, rows in list(res["systems"].items()) + [("MIXED", res["mixed"])]:
        for r in rows:
            rr = "; ".join(r["fails"]) or ("; ".join(r["notes"]) or "OK")
            out.append(f"| {sysk} | {r['case']} | {('$%s' % format(r['price'], ',')) if r.get('price') else '-'} | "
                       f"{r.get('per_sf', '-')} | {'SEED' if r.get('seed') else 'Company'} | {rr} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--json"); ap.add_argument("--md")
    a = ap.parse_args()
    res = run()
    if a.json:
        open(a.json, "w").write(json.dumps(res, indent=1, default=str))
    if a.md:
        open(a.md, "w").write(to_md(res))
    print(f"SYSTEM STRESS: {'PASS' if not res['hard_fails'] else 'FAIL'} - {len(res['systems'])} systems, "
          f"{sum(len(v) for v in res['systems'].values()) + len(res['mixed'])} cases, {res['hard_fails']} hard fails, "
          f"{res['notes']} advisory notes")
    sys.exit(0 if not res["hard_fails"] else 1)
