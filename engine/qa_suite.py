#!/usr/bin/env python3
"""
====================================================================
    python3 qa_suite.py            # math + rates + knowledge/intake checks (fast, no browser)
    python3 qa_suite.py --build    # also builds all sample projects and runs content QA (needs Chrome)

Every check recomputes a number independently from its inputs instead of trusting the engine's own output.
Exit code 0 only if every check passes. Run before any delivery and after any change to RATES, templates or rules.
"""
import os as _os, tempfile as _tf
if _os.environ.get("QA_USE_COMPANY_DATA") != "1":   
    _os.environ["EST_COMPANY_DIR"] = _tf.mkdtemp(prefix="est-qa-company-")   # facts, suppliers) is checked by company_data.py
from est_paths import EST_DATA, projects_root  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import contextlib, copy, io, json, math, re, runpy, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roofing_estimator as E

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def close(a, b, tol=0.011):
    return abs(a - b) <= tol


# ---------------------------------------------------------------- jobs under test
def jobs():
    out = {"SAMPLE": E.EXAMPLE_JOB}
    for slug in ("SAMPLE-STEEP", "TEST-SYNTH"):
        ns = runpy.run_path(str(HERE / "projects" / slug / "project.py"))
        out[slug] = ns["JOB"]
    wz = copy.deepcopy(E.EXAMPLE_JOB)
    wz["sections"][0]["wind_zones"] = {"perim_pct": 0.20, "corner_pct": 0.05}
    out["SAMPLE+WIND"] = wz
    hv = copy.deepcopy(E.EXAMPLE_JOB); hv["hvhz"] = True; hv["bond"] = True; hv["county"] = "Broward"
    out["SAMPLE+HVHZ+BOND"] = hv
    dv = copy.deepcopy(E.EXAMPLE_JOB); dv["county"] = "Duval"; out["SAMPLE+DUVAL"] = dv
    ex = copy.deepcopy(E.EXAMPLE_JOB); ex["tax_exempt"] = True; out["SAMPLE+TAX-EXEMPT"] = ex
    return out


EST_REGRESSION = {"SAMPLE [Company]": 673500.0, "SAMPLE-STEEP [Company]": 205000.0, "TEST-SYNTH [Company]": 1219500.0,
                 "SAMPLE+WIND [Company]": 692500.0}   
REGRESSION = {"SAMPLE": 580500.0, "SAMPLE-STEEP": 141000.0, "TEST-SYNTH": 1094500.0, "SAMPLE+WIND": 598000.0}


# ---------------------------------------------------------------- A. estimator math
def test_math(name, job, R=E.SEED_RATES):
    e = E.estimate(job, R)
    pa = R.get("markup_model") == "ohp_on_cost"
    L = e["lines"]
    # A1 every line = qty x unit cost (qty shown rounded to 0.01 → tolerance scales with unit cost)
    bad = [l for l in L if abs(l[2] * l[4] - l[5]) > abs(l[4]) * 0.006 + 0.011]
    check(f"{name} A1 line amount = qty x unit", not bad, str(bad[:2]))
    # A2 sum of lines = direct; categories reconcile
    check(f"{name} A2 lines sum = direct", close(sum(l[5] for l in L), e["direct"], 0.05))
    check(f"{name} A3 categories sum = direct", close(sum(e["by_category"].values()), e["direct"], 0.05))
    # A4 markup chain (order: direct → contingency → cost → overhead on cost → profit on cost+OH → bond on all)
    if pa:   
        permit = [l[5] for l in L if l[1].startswith("Permit")][0]
        cost0 = round(e["direct"] - permit, 2)
        oh = round(cost0 * R["ohp_pct"], 2); contract = round(cost0 + oh, 2)
        bd = round((contract + permit) * R["bond_pct"], 2) if job.get("bond") else 0.0
        check(f"{name} A4 contingency = 0 (Company)", e["contingency"] == 0)
        check(f"{name} A4 OH&P {R['ohp_pct']:.0%} on cost (Company)", close(oh, e["overhead"]) and e["profit"] == 0)
        check(f"{name} A4 bond", close(bd, e["bond"]))
        check(f"{name} A4 price_raw = cost+OH&P+permit+bond", close(contract + permit + bd, e["price_raw"], 0.03))
        check(f"{name} A10 permit = {R['permit_pct']:.0%} of contract amount (Company)",
              close(contract * R["permit_pct"], permit, 0.02))
    else:
        c = round(e["direct"] * R["contingency_pct"], 2)
        cost = round(e["direct"] + c, 2)
        oh = round(cost * R["overhead_pct"], 2)
        pr = round((cost + oh) * R["profit_pct"], 2)
        bd = round((cost + oh + pr) * R["bond_pct"], 2) if job.get("bond") else 0.0
        check(f"{name} A4 contingency", close(c, e["contingency"]))
        check(f"{name} A4 overhead on cost", close(oh, e["overhead"]))
        check(f"{name} A4 profit on cost+OH", close(pr, e["profit"]))
        check(f"{name} A4 bond", close(bd, e["bond"]))
        check(f"{name} A4 price_raw = cost+OH+P+bond", close(cost + oh + pr + bd, e["price_raw"], 0.03))
    # A5 rounding UP to round_to
    rnd = job.get("round_to", 500)
    check(f"{name} A5 price rounded up to ${rnd}",
          e["price"] % rnd == 0 and 0 <= e["price"] - e["price_raw"] < rnd, f"{e['price_raw']} -> {e['price']}")
    # A6 roof area = Σ plan SF × pitch factor
    sf = sum(s["plan_sf"] * math.sqrt(1 + (s.get("slope", 0.25) / 12) ** 2) for s in job["sections"])
    check(f"{name} A6 roof SF = Σ plan × pitch factor", close(sf, e["roof_sf"], 0.02))
    # A7 labor hours = Σ labor lines
    check(f"{name} A7 labor mh = Σ labor lines",
          close(sum(l[2] for l in L if l[0] == "Labor"), e["labor_mh"], 0.05 * len(L)))
    # A8 crew-days / working days
    cd = e["labor_mh"] / (R["crew_size"] * R["hours_per_day"])
    check(f"{name} A8 crew-days", close(cd, e["crew_days"], 0.02))
    if e.get("schedule"):   
        ok = all(v["days"] == math.ceil(round(v["labor_md"] / v["crew"] / max(1, job.get("crews", 1)), 6)) or
                 v["days"] == math.ceil(v["labor_md"] / v["crew"] / max(1, job.get("crews", 1)))
                 for v in e["schedule"].values())
        check(f"{name} A8 working days = Σ ceil(scope MD / Company crew)",
              ok and e["work_days"] == sum(v["days"] for v in e["schedule"].values())
              and close(sum(v["labor_md"] for v in e["schedule"].values()) * R["hours_per_day"], e["labor_mh"], 0.05),
              str(e["schedule"]))
    else:
        check(f"{name} A8 working days = ceil(crew-days / crews)",
              e["work_days"] == math.ceil(e["crew_days"] / max(1, job.get("crews", 1))) or
              e["work_days"] == math.ceil(cd / max(1, job.get("crews", 1))))
    # A9 sales tax = rate × material (pre-tax, incl. HVHZ premium)
    mat_pre = sum(l[5] for l in L if l[0] == "Material" and not l[1].startswith("Sales tax"))
    tax = [l[5] for l in L if l[1].startswith("Sales tax")][0]
    exp_rate = 0.0 if job.get("tax_exempt") else job.get("sales_tax_pct",
               {"Duval": .075, "Orange": .065, "Broward": .07, "Escambia": .075}.get(job.get("county", "Orange")))
    check(f"{name} A9 sales tax at {exp_rate:.1%}", close(mat_pre * exp_rate, tax, 0.02))
    if not pa:   # A10 permit = pct × direct before permit (seed model)
        permit = [l[5] for l in L if l[1].startswith("Permit")][0]
        check(f"{name} A10 permit allowance", close((e["direct"] - permit) * R["permit_pct"], permit, 0.02))
    # A11 waste applied on field membrane
    for s in job["sections"]:
        n = s.get("name", "Roof"); k = s["system"]
        w = "metal" if k.startswith("SSMR") else ("steep" if k in E.STEEP else "membrane")
        ssf = s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25))
        ln = [l for l in L if l[1] == f"{n}: {k} field"]
        check(f"{name} A11 {n} field waste {R['waste'][w]:.0%}", ln and close(ln[0][2], ssf * (1 + R["waste"][w]), 0.02))
    # A12 wind escalation present only when wind_zones given, and equals the formula
    for s in job["sections"]:
        n = s.get("name", "Roof"); wl = [l for l in L if l[1].startswith(f"{n}:") and "wind-zone" in l[1]]
        wz = s.get("wind_zones")
        if not wz:
            check(f"{name} A12 {n} no wind lines without wind_zones", not wl)
        else:
            W = R["wind_mult"]; ssf = s["plan_sf"] * E.pitch_factor(s.get("slope", 0.25))
            mf = wz.get("perim_pct", 0) * (W["mat_perim"] - 1) + wz.get("corner_pct", 0) * (W["mat_corner"] - 1)
            fp = [l for l in wl if "fasteners plates" in l[1]]
            check(f"{name} A12 {n} wind fastener add = SF × mult", fp and close(fp[0][2], ssf * mf, 0.02))
    # A13 SOV and per-section allocations sum exactly to price
    sov = E.to_sov(e)
    rows = [float(r[2].replace("$", "").replace(",", "")) for r in sov if len(r) < 4]
    tot = [float(r[2].replace("$", "").replace(",", "")) for r in sov if len(r) > 3]
    check(f"{name} A13 SOV rows sum = price", close(sum(rows), e["price"], 0.005) and close(tot[0], e["price"], 0.005))
    check(f"{name} A13 SOV rows all positive", all(r > 0 for r in rows), str(rows))
    bs = E.by_section(e, job)
    check(f"{name} A14 by_section sums to price", close(sum(x[2] for x in bs), e["price"], 0.005))
    # A15 $/SF, $/sq
    check(f"{name} A15 $/SF = price / roof SF", close(e["per_sf"], e["price"] / e["roof_sf"], 0.006))
    check(f"{name} A15 $/sq = price / squares", close(e["per_sq"], e["price"] / e["roof_sq"], 0.6))
    # A16 seed warning printed while seed
    rep = E.report_md(e)
    check(f"{name} A16 seed warning in estimate", (not e["seed_rates"]) or "CALIBRATION WARNING" in rep)
    # A17 regression
    reg = EST_REGRESSION if pa else REGRESSION
    if name in reg:
        check(f"{name} A17 regression price ${reg[name]:,.0f} ({'Company' if pa else 'seed'} rates)",
              e["price"] == reg[name], str(e["price"]))
    return e


# ---------------------------------------------------------------- B. RATES integrity
def test_rates(R=E.RATES):
    for k, (mem, prod, extras) in E.SYSTEMS.items():
        check(f"B1 system {k} keys exist", mem in R["mat_sf"] and prod in R["prod"] and all(x in R["mat_sf"] for x in extras))
    for k, (p, d) in E.TEAROFF.items():
        check(f"B2 tear-off {k} keys exist", (p is None or p in R["prod"]) and d in R["debris_sq_per_haul"])
    nums = []
    def walk(d, path=""):
        for k, v in d.items():
            if isinstance(v, dict):
                walk(v, path + str(k) + ".")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                nums.append((path + str(k), v))
    walk({k: v for k, v in R.items() if k != "meta"})
    check("B3 all rates are non-negative", all(v >= 0 for _, v in nums), str([n for n in nums if n[1] < 0]))
    pct = [(n, v) for n, v in nums if n.endswith("_pct") or n.startswith("waste.")]
    check("B4 all percentages between 0 and 1", all(0 <= v < 1 for _, v in pct), str(pct))
    check("B5 detail keys have both material and labor rates",
          set(R["detail_mh"]) == set(R["mat_unit"]), str(set(R["detail_mh"]) ^ set(R["mat_unit"])))
    check("B6 kit: SEED_RATES frozen with seed=True; no company calibration shipped (RATES = seed, CAL_SOURCES empty)",
          E.SEED_RATES["meta"]["seed"] is True and E.RATES["meta"]["seed"] is True and not E.CAL_SOURCES)
    check("B7 wind multipliers ≥ 1", all(v >= 1 for v in R["wind_mult"].values()))
    form = (HERE / "CALIBRATION-INTAKE.md").read_text()
    miss = [f"{k}.{kk}" if isinstance(v, dict) else k for k, v in R.items()
            if k not in ("meta", "service", "maintenance", "accounting")   # 1.26: module slots live on the calibration map
            for kk in (v if isinstance(v, dict) else [None]) if str(kk if kk is not None else k) not in form and kk != "none"]
    check("B9 every RATES key is on CALIBRATION-INTAKE.md", not miss, str(miss))
    check("B10 county surtax table: Duval 7.5%, Orange 6.5% total (DR-15DSS 2026)",
          close(E.FL_STATE_TAX + E.FL_SURTAX_2026["Duval"], 0.075, 1e-9) and close(E.sales_tax_rate({}), 0.065, 1e-9))
    check("B8 warranty fee rises with term", list(R["mfr_warranty_per_sq"].values()) ==
          sorted(R["mfr_warranty_per_sq"].values()))


# ---------------------------------------------------------------- M. material list (Master Prompt 1, v1.6)
def test_material(name, job):
    import material_list as M
    est = E.estimate(job)
    ml = M.material_list(est, job)
    indep = sum(l[5] for l in est["lines"] if l[0] == "Material")       # independent sum of estimator lines
    check(f"M1 {name}: material list total = estimate material line to the cent",
          abs(ml["total"] - indep) < 0.005 and abs(ml["total"] - est["by_category"]["Material"]) < 0.005,
          f"{ml['total']} vs {indep}")
    check(f"M2 {name}: every material row has a price source", all(r["source"] for r in ml["rows"]))
    import calibration_map as CM   
    wseed = not str(est.get("rates_version", "")).startswith("pa-")
    want = lambda r: ("SEED avg" if wseed else {CM.P_A: "the calibration job", CM.STARTER: "Starter public price",
                                                CM.AWAIT: "AWAITING Company DATA"}[CM.status(r["key"].split(" + ")[0])[0]])
    check(f"M3 {name}: every price row says where it came from - Company keys cite Company, starter / awaiting rows say so",
          all(want(r) in r["source"] or "quote" in r["source"].lower() for r in ml["rows"] if r["key"]))
    check(f"M4 {name}: row count = estimator material lines", len(ml["rows"]) == sum(1 for l in est["lines"] if l[0] == "Material"))
    ok = True
    for r in ml["rows"]:
        if r["key"] and r["waste"]:
            ok &= abs(r["net_qty"] * (1 + r["waste"]) - r["qty"]) <= 0.02 * max(1, r["qty"]) / 100 + 0.02
        base = r["key"].split(" + ")[0]
        if base in M.PACKS and "tapered_premium" not in r["key"]:   # 1.30: tapered = supplier layout; polyiso x layers
            pu, per, _ = M.PACKS[base]
            n = int(r["order"].split()[0].replace(",", ""))
            q = r["qty"] * (r.get("layers", 1) if base == "mat_sf.polyiso_per_inch" else 1)
            ok &= n * per >= q - 1e-6 and (n - 1) * per < q
        elif "tapered_premium" in r["key"]:
            ok &= "tapered layout" in r["order"]
    check(f"M5 {name}: net x (1+waste) = est. qty and packs round up correctly", ok)
    check(f"M6 {name}: group subtotals sum to material total", abs(sum(ml["groups"].values()) - ml["total"]) < 0.01)


# ---------------------------------------------------------------- R. supplier RFQ + quote intake (Master Prompt 2, v1.7)
def test_rfq():
    import copy, json, runpy, material_list as M, rfq as Q
    for name, job in jobs().items():
        est = E.estimate(job); ml = M.material_list(est, job); L = Q.rfq_lines(ml)
        a, b = {}, {}
        for r in ml["rows"]:
            if r["key"]:
                k = r["key"].split(" + ")[0]; a[k] = round(a.get(k, 0) + r["qty"], 2)
        for x in L:
            b[x["key"]] = round(b.get(x["key"], 0) + x["qty"], 2)
        check(f"R1 {name}: RFQ quantities = material list per item", a.keys() == b.keys() and all(abs(a[k] - b[k]) < 0.011 for k in a))
    check("R2 RFQ text QA catches a dollar amount", Q.rfq_text_qa("TPO $1.25 per sf"))
    check("R2b RFQ text QA catches SEED / unit cost", Q.rfq_text_qa("SEED avg unit cost") and not Q.rfq_text_qa("$ per roll [SUPPLIER TBD]"))
    proj = HERE / "projects" / "TEST-QUOTE" / "project.py"
    ns = runpy.run_path(str(proj)); est0 = E.estimate(ns["JOB"]); L = Q.rfq_lines(M.material_list(est0, ns["JOB"]))
    quotes = Q.load_quotes(proj)
    check("R3 TEST-QUOTE has 2 quotes, all marked TEST", len(quotes) == 2 and all(q["status"] == "TEST" for q in quotes))
    tmp = Path("/tmp/est-qa/qtest/project.py"); tmp.parent.mkdir(parents=True, exist_ok=True); Q.quotes_path(tmp).unlink(missing_ok=True)
    for bad in ({"supplier": "X", "date": "d", "lines": {"mat_sf.pvc_60": {"unit_price": 1}}},
                {"supplier": "X", "date": "d", "lines": {"mat_sf.tpo_60": {"unit_price": 1, "unit": "pail"}}},
                {"supplier": "X", "date": "d", "lines": {"mat_sf.tpo_60": {"unit_price": "cheap"}}}):
        try:
            Q.add_quote(tmp, bad, L); ok = False
        except ValueError:
            ok = True
        check(f"R4 add_quote rejects invalid quote {list(bad['lines'].values())[0]}", ok)
    tpo = next(x for x in L if x["key"] == "mat_sf.tpo_60")
    check("R5 pack price converts: $1,290/roll of 1,000 SF = $1.29/SF", close(Q.unit_price_est({"unit_price": 1290, "unit": "roll"}, tpo), 1.29))
    before = json.dumps(E.RATES, sort_keys=True, default=str)
    Rq, vq, cmp = Q.apply_quotes(E.RATES, quotes, L)
    check("R6 apply_quotes never changes RATES (per-job copy)", json.dumps(E.RATES, sort_keys=True, default=str) == before)
    check("R7 lowest complete supplier recommended; incomplete supplier's gaps listed",
          cmp["recommended"] == "TEST Supplier A" and len(cmp["missing"]["TEST Supplier B"]) == 7)
    # independent recompute: hand-apply Supplier A prices to a RATES copy, compare with the pipeline estimate
    A = next(q for q in quotes if q["supplier"] == "TEST Supplier A")
    R2 = copy.deepcopy(E.RATES)
    for k, ql in A["lines"].items():
        x = next(y for y in L if y["key"] == k)
        g, n = k.split(".")
        R2[g][n] = round(ql["unit_price"] / (x["pack_per"] if ql.get("unit") not in (None, x["unit"]) else 1), 4)
    e_hand = E.estimate(ns["JOB"], R2)
    e_pipe = E.estimate({**ns["JOB"], "vendor_quotes": vq}, Rq)
    check("R8 quoted prices flow into the estimate (independent recompute = pipeline)", e_hand["price"] == e_pipe["price"]
          and abs(e_hand["by_category"]["Material"] - e_pipe["by_category"]["Material"]) < 0.005, f"{e_hand['price']} vs {e_pipe['price']}")
    check("R9 quotes changed the price vs SEED (580,500 -> quoted)", e_pipe["price"] != est0["price"])
    mlq = M.material_list(e_pipe, {**ns["JOB"], "vendor_quotes": vq})
    check("R10 material list shows supplier as price source on every quoted line",
          all("TEST Supplier A" in r["source"] for r in mlq["rows"] if r["key"]))


# ---------------------------------------------------------------- C. knowledge & intake cross-checks
def test_docs():
    k = HERE / "knowledge"
    for f in ("01_csi_div07_specs.md", "02_manufacturer_systems.md", "03_florida_code_and_wind.md",
              "04_blueprint_reading_protocol.md", "05_bid_strategy_and_qa.md", "06_commercial_sales_and_lcca.md"):
        check(f"C1 knowledge/{f} present and indexed in CLAUDE.md",
              (k / f).exists() and f in (HERE / "CLAUDE.md").read_text())
    m5 = (k / "05_bid_strategy_and_qa.md").read_text()
    for key, v in E.RATES["waste"].items():
        check(f"C2 module 05 waste table matches RATES waste.{key}={v:.0%}", f"{int(round(v*100))}%" in m5)
    m3 = (k / "03_florida_code_and_wind.md").read_text()
    W = E.RATES["wind_mult"]
    check("C3 module 03 wind multipliers match RATES",
          all(str(x) in m3 for x in (W["mat_perim"], W["mat_corner"], W["labor_perim"], W["labor_corner"])))
    # v1.5 Phase 2 merge: required sections present, missing sources declared (never invented)
    m1, m2 = (k / "01_csi_div07_specs.md").read_text(), (k / "02_manufacturer_systems.md").read_text()
    m6 = (k / "06_commercial_sales_and_lcca.md").read_text(); cl = (HERE / "CLAUDE.md").read_text()
    check("C10 module 01 has UFGS 07 54 23 + CRCA submittal checklist", "UFGS 07 54 23" in m1 and "Appendix 1" in m1)
    check("C11 module 02 has PIMA TB #108 missing-tapered audit + Sarnafil AT = TPO correction",
          "Missing-tapered audit" in m2 and "hybrid TPO" in m2)
    check("C12 module 03 has ES-1 audit + safety factor 2", "ES-1 audit" in m3 and "safety factor" in m3)
    check("C13 module 05 has addendum log rule", "Addendum log" in m5)
    check("C14 missing sources declared, not invented (Soprema, UFGS 07 52 00, B2B guide)",
          "SOURCE NOT PROVIDED" in m2 and "07 52 00" in m1 and "SOURCE NOT PROVIDED" in m6)
    check("C15 CLAUDE.md maps all 5 bid-output parts", all(f"| {i} " in cl for i in range(1, 6)))
    import lcca
    a = lcca.npv_cost({"initial": 100000, "annual_maint": 1000, "service_life": 10}, 20, 0.03)
    ann = sum(1000 / 1.03 ** t for t in range(1, 21))
    check("C16 LCCA NPV = initial + replacement@10 + maintenance annuity (independent recompute)",
          close(a["npv"], 100000 + 100000 / 1.03 ** 10 + ann, 0.02))
    b = lcca.npv_cost({"initial": 100000, "service_life": 25, "residual": True}, 20, 0.0)
    check("C17 LCCA residual credit = 5/25 of initial at rate 0", close(b["npv"], 100000 - 20000))
    try:
        lcca.npv_cost({"initial": 1, "service_life": 0}, 10, 0.03); bad = False
    except ValueError:
        bad = True
    check("C18 LCCA refuses an unsourced/zero service life", bad)


# ---------------------------------------------------------------- E. plan intake regression
def test_intake():
    import subprocess, tempfile
    pdf = HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-synthetic-roof-plan.pdf"   # repo copy (was a project-folder path)
    if not pdf.exists():
        check("E0 TEST-SYNTH plan present", False, str(pdf)); return
    out = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, str(HERE / "plan_intake.py"), out, str(pdf), "--slug", "T", "--dpi", "60"],
                       capture_output=True, text=True)
    if r.returncode:
        check("E0 plan_intake runs", False, (r.stderr or r.stdout)[-600:]); return
    md = (Path(out) / "intake.md").read_text()
    check("E1 intake measures Roof A 46,379 SF from vectors", "46,379" in md)
    check("E2 intake measures Roof B 12,438 SF from vectors", "12,438" in md)
    check("E3 intake flags stated-vs-drawn conflict as RFI", md.count("conflict, RFI") >= 2)


def _drill(script, tag):
    import subprocess, os as _o
    r = subprocess.run([sys.executable, str(HERE / script)], capture_output=True, text=True, cwd=str(HERE),
                       env=dict(_o.environ, OMP_THREAD_LIMIT="1"))
    lines = [l for l in r.stdout.splitlines() if l.startswith(("PASS ", "FAIL "))]
    for l in lines:
        check(f"{tag} {l[6:]}", l.startswith("PASS"), r.stderr[-300:])
    check(f"{tag} {script} ran to the end ({len(lines)} checks)", r.returncode == 0 and lines, (r.stdout + r.stderr)[-500:])


def test_v24_unit():
    """2.4: multi-user rules (team_drill) + spec reader / addenda parsers on synthetic text."""
    _drill("team_drill.py", "R3")
    import spec_reader as SR
    L = SR._lines("A.\nSpecial Installer Warranty: Furnish ...\n1.\nWarranty Period: Two years from date")
    check("R4 spec reader joins list markers and reads word years ('Two years' = 2)",
          L[0].startswith("A. Special") and SR._years(L[1]) == 2 and SR._years("20 year labor") == 20)
    ck = SR.check({"sections": {"07 54 23": {"number": "07 54 23", "title": "TPO", "pages": [["s.pdf", 9]], "gauge": [],
                                             "warranty": [], "r_value": [], "basis": [], "makers": []}}},
                  {"Roof A": "SSMR-24GA"}, {"warranty": [], "r_value": []})
    check("R4 spec vs drawing: drawn metal with no 07 41 section -> RFI K1; TPO spec with no TPO roof drawn -> RFI K2",
          any(c["id"] == "K1" and not c["ok"] for c in ck) and any(c["id"] == "K2" and not c["ok"] for c in ck), ck)


def test_v25_unit():
    """2.5: wind-zone geometry, price band, roles, roof review, detail reader, spec picker, repeat diff, briefing."""
    import os as _o, json as _j, subprocess as _sp, tempfile as _tf
    from shapely.geometry import Polygon
    import wind_zones as WZ, price_band as PB, detail_reader as DR, spec_reader as SR, repeat_check as RC
    z = WZ.zones(Polygon([(0, 0), (200, 0), (200, 100), (0, 100)]), 25)
    z10 = WZ.zones(Polygon([(0, 0), (200, 0), (200, 100), (0, 100)]), 25, "7-10")
    check("W1 ASCE 7-22 zones on a 200x100 ft roof, h 25 ft: Zone 2 strip 15 ft (0.6h), Zone 3 = 4 L's of 15 x 5 ft "
          "(500 SF), field 11,900 SF; ASCE 7-10 a = 10 ft -> 4 corners 400 SF, Zone 2 5,200 SF",
          (z["w2"], z["z3_sf"], z["z2_sf"], z["field_sf"]) == (15.0, 500.0, 7600.0, 11900.0)
          and (z10["z3_sf"], z10["z2_sf"]) == (400.0, 5200.0), (z, z10))
    L = Polygon([(0, 0), (100, 0), (100, 40), (40, 40), (40, 100), (0, 100)])
    zl = WZ.zones(L, 20)
    check("W1b inside (re-entrant) corner of an L roof gets no Zone 3: 5 outside corners x (2 x 12 x 4 - 16) SF = 400 SF",
          zl["z3_sf"] == 400.0, zl)
    a = PB.band(750000, [])
    b = PB.band(100000, [0.02, -0.03, 0.05])
    check("W2 price band: no band (AWAITING) before 3 blind jobs; with gaps -3/+2/+5% -> Company $95,500-$103,500, centre $98,500",
          a["status"] == "AWAITING BLIND JOBS" and "low" not in a and (b["low"], b["high"], b["centre"]) == (95500, 103500, 98500), (a, b))
    comp = _tf.mkdtemp(prefix="est-qa-roles-")
    env = dict(_o.environ, EST_COMPANY_DIR=comp)
    run = lambda user, *args: _sp.run([sys.executable, *args], cwd=str(HERE), env=dict(env, EST_USER=user),
                                      capture_output=True, text=True)
    r0 = run("ana", "team.py", "roles", "--set", "bob", "chief")
    r1 = run("owner1", "team.py", "roles", "--set", "owner1", "chief")
    r2 = run("owner1", "team.py", "roles", "--set", "ana", "estimator")
    r3 = run("ana", "company_data.py", "undo")
    r4 = run("ana", "team.py", "roles", "--set", "ana", "chief")
    for n, x in (("20260101", "one"), ("20260102", "two")):   # history copies of two uploads
        h = Path(comp) / "history" / n; h.mkdir(parents=True); (h / "company_facts.json").write_text(_j.dumps({"v": x}))
    u = [run("owner1", "company_data.py", "undo").stdout for _ in range(2)]
    check("W3b undo twice goes two uploads back", "20260102" in u[0] and "20260101" in u[1] and "_undone" not in u[1].split("history/")[1], u)
    r5 = run("owner1", "team.py", "roles", "--set", "owner1", "estimator")
    check("W3 roles: first entry must make yourself chief; an estimator is refused (exit 6) loading Company data and changing "
          "roles; the last chief cannot demote himself; a chief can",
          r0.returncode == 6 and r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 6 and "NOT ALLOWED" in r3.stdout
          and r4.returncode == 6 and r5.returncode == 6 and '"ana": "estimator"' in r2.stdout,
          [x.returncode for x in (r0, r1, r2, r3, r4, r5)])
    jobs = Path(_tf.mkdtemp(prefix="est-qa-jobs-"))
    m = jobs / "RV" / "map"; m.mkdir(parents=True)
    auto = {"sections": [{"name": "R1 Metal roof (A1) - RENAME", "fields": {"plan_sf": {"shape": {"sheet": "A1", "ids": [1]}}}},
                         {"name": "R2 Membrane roof (A1) - RENAME", "fields": {"plan_sf": {"shape": {"sheet": "A1", "ids": [2]}}}}],
            "_rows": [{"name": "R1 Metal roof (A1) - RENAME", "sheet": "A1", "sf": 100},
                      {"name": "R2 Membrane roof (A1) - RENAME", "sheet": "A1", "sf": 50}], "_draft": True}
    (m / "takeoff_map.AUTO.json").write_text(_j.dumps(auto))
    (m / "HITS.json").write_text(_j.dumps({"A1": {"slope": ['SLOPE 1/4" PER FT MIN', "ARROWS SHOW SLOPE"]}}))
    rv = lambda *a: _sp.run([sys.executable, "roof_review.py", *a], cwd=str(HERE), env=dict(env, EST_JOBS_DIR=str(jobs), EST_USER="owner1"),
                            capture_output=True, text=True)
    sh = _j.loads(rv("show", "RV").stdout)
    dec = lambda d: ((jobs / "d.json").write_text(_j.dumps(d)), str(jobs / "d.json"))[1]
    bad1 = rv("apply", "RV", dec([{"auto": "R1 Metal roof (A1) - RENAME", "keep": True, "name": "R1 Admin", "slope": {"sheet": "A1", "find": "6/12"}}]))
    bad2 = rv("apply", "RV", dec([{"auto": "R1 Metal roof (A1) - RENAME", "keep": True, "name": "R1 Metal roof - RENAME"}]))
    good = rv("apply", "RV", dec([{"auto": "R1 Metal roof (A1) - RENAME", "keep": True, "name": "R1 Admin",
                                   "slope": {"sheet": "A1", "find": 'SLOPE 1/4" PER FT MIN'}},
                                  {"auto": "R2 Membrane roof (A1) - RENAME", "keep": False}]))
    M = _j.loads((jobs / "RV" / "takeoff_map.json").read_text()) if (jobs / "RV" / "takeoff_map.json").exists() else {}
    check("W4 roof review: slope choices = printed pitches only; a typed pitch and an un-renamed roof are refused; the saved "
          "map keeps the AUTO locator, the printed slope pointer, who/when, and drops the unkept roof",
          sh["slope_choices"] == {"A1": ['SLOPE 1/4" PER FT MIN']} and bad1.returncode == 2 and "no typed pitch" in bad1.stdout
          and bad2.returncode == 2 and good.returncode == 0 and [x["name"] for x in M.get("sections", [])] == ["R1 Admin"]
          and M["sections"][0]["fields"]["plan_sf"] == {"shape": {"sheet": "A1", "ids": [1]}}
          and M["sections"][0]["fields"]["slope"]["slope_text"]["find"] == 'SLOPE 1/4" PER FT MIN' and M["_review"]["who"] == "owner1",
          (sh.get("slope_choices"), bad1.stdout[-120:], good.stdout[-200:]))

    class _Pg:
        def __init__(self, blocks): self.b = blocks
        def get_text(self, kind="text"): return [(0, 0, 10, 10, t) for t in self.b]

    class _D:
        def __init__(self, blocks): self.p = _Pg(blocks)
        def ocr(self, rec): return None
        def pg(self, rec): return self.p
    D = _D(["CONT. ALUM COPING 20 GA. MIN., COUNTER FLASHING, DRIP EDGE (PROVIDE FACTORY WELDED CORNERS AND 6\" BUTT COVER PLATES)",
            "ROOFING MEMBRANE OVER LWIC ON VENTED G90 GALVANIZED MTL. DECK", "P.T. 2X WOOD BLOCKING",
            "CONT. ALUM GUTTER (STYLE J)", "OVERFLOW DRAIN"])
    det = DR.read(D, [{"cls": "roof_details", "sheet": "A521", "file": "x.pdf", "page": 1}])
    C = det["components"]
    ck = DR.check(det, {"sections": [{"coping_lf": {"value": 0}, "gutter_lf": {"value": 120}}]},
                  {"sections": {"07 62 00": {"gauge": [{"value": 24, "file": "s.pdf", "page": 3}]}}})
    check("W5 detail reader: coping = aluminum 20 ga + welded corners + cover plates (cited to the callout); a deck's G90 never "
          "becomes a metal; D1 coping drawn but no coping LF -> RFI; D2 gutter measured -> OK; D3 overflow not counted -> RFI; "
          "D4 20 ga details vs 24 ga sheet-metal spec -> RFI; RFQ line written",
          C["coping"]["materials"] == ["aluminum"] and C["coping"]["gauges"] == [20]
          and "factory-welded corners" in C["coping"]["notes"] and "galvanized steel" not in C["coping"]["materials"]
          and C["wood blocking / nailer"]["notes"] == ["pressure-treated wood"]
          and {c["id"]: c["ok"] for c in ck} == {"D1": False, "D2": True, "D3": False, "D4": False}
          and DR.rfq_line(det).startswith("Coping: aluminum, 20 ga"), (C.get("coping"), ck))
    S = {"07 54 23": {"number": "07 54 23", "title": "THERMOPLASTIC POLYOLEFIN (TPO) ROOFING", "head": {"value": "T", "file": "s", "page": 1, "text": "SECTION 075423 - TPO"}, "pages": [["s", 1]],
                      "mils": [{"value": 60, "file": "s", "page": 1}], "attach": [{"value": "FA", "file": "s", "page": 1}], "gauge": [], "warranty": [], "r_value": []},
         "07 41 13": {"number": "07 41 13", "title": "METAL ROOF PANELS", "head": {"value": "M", "file": "s", "page": 2, "text": "SECTION 074113"}, "pages": [["s", 2]],
                      "mils": [], "gauge": [{"value": 22, "file": "s", "page": 2}], "warranty": [], "r_value": []}}
    secs = [{"name": "Low", "plan_sf": {"value": 1000}, "slope": {"value": 0.25}},
            {"name": "Steep", "plan_sf": {"value": 500}, "slope": {"value": 6}},
            {"name": "Unknown", "plan_sf": {"value": 300}},
            {"name": "Drawn", "plan_sf": {"value": 300}, "system": {"value": "SBS-2PLY"}}]
    pk = {s["name"]: k for s, k, c, t in SR.pick_systems({"sections": S}, secs, lambda s: None if "slope" not in s else s["slope"]["value"] >= 3)}
    k6 = SR.check({"sections": S}, {"Low": "TPO-60-MF"}, {"warranty": [], "r_value": []})
    check("W6 specs pick the system: low-slope roof -> TPO-60-FA (the only membrane section, 60 mil, adhered); steep roof with "
          "a 22 ga spec -> no pick (no 22 ga assembly) RFI; unknown slope with 2 families -> RFI; a drawn system is never "
          "replaced; K6 drawn mech. fastened vs spec adhered -> RFI",
          pk == {"Low": "TPO-60-FA", "Steep": None, "Unknown": None}
          and any(c["id"] == "K6" and not c["ok"] for c in k6), (pk, k6))
    fa = {"price": 1.0, "sections": {"A": {"plan_sf": 100}}, "job": {}, "lines": [["Material", "x", 1.0, 2.0]]}
    fb = _j.loads(_j.dumps(fa)); fb["sections"]["A"]["plan_sf"] = 101; fb["lines"][0][3] = 2.01
    check("W7 repeat check: identical fingerprints -> no difference; one roof SF and one line amount -> both named",
          RC.diff(fa, _j.loads(_j.dumps(fa))) == [] and len(RC.diff(fa, fb)) == 2, RC.diff(fa, fb))
    import briefing as BR, open_jobs as OJ
    _o.environ["EST_JOBS_DIR"], keep = str(jobs), _o.environ.get("EST_JOBS_DIR")
    try:
        B, f = BR.build(out=Path(comp) / "br")
        ok_oj, res = OJ.run(repeat=False, out=Path(comp) / "aud", root=jobs)
    finally:
        _o.environ.pop("EST_JOBS_DIR") if keep is None else _o.environ.__setitem__("EST_JOBS_DIR", keep)
    txt = f.read_text()
    check("W8 daily briefing (5 sections, says what is missing instead of failing) + open-jobs audit with no released job "
          "(skips map-only folders, PASS 0/0)",
          all(h in txt for h in ("## 1. Bids due", "## 2. Runs", "## 3. Open RFIs", "## 4. Audit flags", "## 5. Data and pilot"))
          and ok_oj and res == [], txt[:300])


def test_v23_unit():
    import est_paths as PP, os as _o
    check("R0 QA runs on the engine baseline: EST_COMPANY_DIR is a fresh temp folder (Company data checked by company_data.py)",
          "est-qa-company-" in _o.environ.get("EST_COMPANY_DIR", "") and PP.company_dir() == Path(_o.environ["EST_COMPANY_DIR"]))
    check("R0 rate intake / facts / suppliers all read from the company folder",
          E.INTAKE_FILE.parent == PP.company_dir())
    _drill("data_drill.py", "R1 data")
    _drill("pilot_drill.py", "R2 pilot")


# ---------------------------------------------------------------- D. build + content QA (+ mutation tests)
def test_build():
    import build_project as B
    logo = HERE.parent / "brand" / "logo.png"
    for slug in ("SAMPLE", "SAMPLE-STEEP", "TEST-SYNTH", "TEST-QUOTE", "TEST-SYNTH-RUN"):
        ok = B.main(str(HERE / "projects" / slug / "project.py"), f"/tmp/est-qa/{slug}", str(logo))
        check(f"D1 build {slug} QA: PASS", ok)
    good = "<p>How to Accept This Quote. Pricing is valid for 90 days; escalation applies. LICENSE-NO-1 LICENSE-NO-2</p>"
    pm = "<p>Internal — not for client. Calibration warning. $100,000</p>"
    est = {"seed_rates": True}
    check("D2 content QA passes a clean sample", not B.content_qa("SAMPLE-X", good, pm, {"total": "$100,000"}, est))
    check("D3 content QA catches 'profit' on a bid", B.content_qa("SAMPLE-X", good + "profit", pm, {"total": "$100,000"}, est))
    check("D4 content QA catches missing acceptance section",
          B.content_qa("SAMPLE-X", good.replace("How to Accept This Quote", ""), pm, {"total": "$100,000"}, est))
    check("D5 content QA blocks seed rates on a real bid", B.content_qa("ACME-JOB", good, pm, {"total": "$100,000"}, est))
    check("D7 content QA blocks unconfirmed 'Fully Insured' (the owner 2026-12-09)",
          B.content_qa("SAMPLE-X", good + " Fully Insured ", pm, {"total": "$100,000"}, est))
    check("D6 content QA catches unverified 'GAF certified'",
          B.content_qa("SAMPLE-X", good + " GAF Certified ", pm, {"total": "$100,000"}, est))
    ph = " Insurance: [INSURANCE CARRIER &amp; LIMITS TBD]."
    pm_ph = pm + " [INSURANCE CARRIER & LIMITS TBD]"
    check("D8 template build allows a listed placeholder", not B.content_qa("SAMPLE-X", good + ph, pm_ph, {"total": "$100,000"}, est))
    check("D9 SEND_READY build blocks an open placeholder",
          B.content_qa("SAMPLE-X", good + ph, pm_ph, {"total": "$100,000"}, est, send_ready=True))
    check("D10 placeholder missing from PM summary is caught", B.content_qa("SAMPLE-X", good + ph, pm, {"total": "$100,000"}, est))
    texts = {"bid": "Roof Proposal Acme PA-1 $100,000", "PM summary": "Roof Proposal Acme PA-1 $100,000 $5.00",
             "material list": "Roof Proposal Acme PA-1 $5.00"}
    facts = [("title", "Roof Proposal", list(texts)), ("price", "$100,000", ["bid", "PM summary"]),
             ("material total", "$5.00", ["PM summary", "material list"])]
    check("D12 cross-doc check passes identical facts", not B.cross_doc_check(texts, facts))
    bad = dict(texts); bad["material list"] = "Roof Proposal Acme PA-1 $5.01"
    check("D13 cross-doc check catches a material total that differs between documents", B.cross_doc_check(bad, facts))
    bad2 = dict(texts); bad2["bid"] = "Roof Proposal Acme PA-1 $100,500"
    check("D14 cross-doc check catches a price that differs between bid and PM", B.cross_doc_check(bad2, facts))
    J_ = {"sections": [{"name": "Main roof", "drain": 8}]}
    ml_ = {"sections": {"Main roof": [{"item": "drain material", "net_qty": 8.0, "unit": "ea"}]}}
    qf, qe = B.quantity_facts(J_, ml_, [{"key": "drain", "qty": 8.0}])
    ok_txt = {"material list": "Roof drain 8.00 ea", "supplier RFQ": "drain 8.00"}
    bad_txt = {"material list": "Roof drain 9.00 ea", "supplier RFQ": "drain 8.00"}
    ml_bad = {"sections": {"Main roof": [{"item": "drain material", "net_qty": 9.0, "unit": "ea"}]}}
    check("D16 cross-doc quantity check: same takeoff qty passes; a qty that differs in the material list is caught",
          not qe and not B.cross_doc_check(ok_txt, qf) and B.cross_doc_check(bad_txt, qf) and
          B.quantity_facts(J_, ml_bad, [])[1])
    import openpyxl
    for slug, folder in (("SAMPLE", "SAMPLE-Logistics-Warehouse"),):
        x = Path(f"/tmp/est-qa/{slug}/EST-Material-List-{folder}.xlsx")
        ok = x.exists()
        if ok:
            ws = openpyxl.load_workbook(x).active
            vals = [ws.cell(r, 9).value for r in range(6, ws.max_row + 1) if isinstance(ws.cell(r, 9).value, (int, float))]
            ok = abs(vals[-1] - sum(vals[:-1])) < 0.01
        check(f"D15 {slug} material XLSX exists and its total = sum of its rows", ok)
    check("D11 bare 'TBD' (no brackets) on a bid is caught", B.content_qa("SAMPLE-X", good + " term TBD ", pm, {"total": "$100,000"}, est))


# ---------------------------------------------------------------- T. takeoff run (v1.8, Master Prompt 3)
def test_takeoff():
    import json, shutil, tempfile
    import pymupdf
    import takeoff_run as TR
    pdf = HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-synthetic-roof-plan.pdf"
    tmp = Path(tempfile.mkdtemp())
    T, out = TR.run([str(pdf)], "T", base=str(HERE / "projects" / "TEST-SYNTH" / "project.py"),
                    compare_path=str(HERE / "projects" / "TEST-SYNTH" / "project.py"), out_dir=str(tmp / "T"))
    sc = T["source_check"]
    check("T1 TEST-SYNTH takeoff: every number carries a source (sheet, page, bbox)", sc["pass"] and sc["values"] >= 20,
          str(sc))
    check("T2 TEST-SYNTH areas match the existing takeoff within 2%", T["comparison"]["areas_pass"])
    steps = [TR.ORDER_LABEL[c] for c in TR.ORDER]
    check("T3 fixed read order = roof plan, details, structural, MEP, Div 07, Div 01",
          steps == ["1 Roof plan", "2 Roof details", "3 Structural deck", "4 MEP roof items", "5 Div 07 specs",
                    "6 Div 01 specs"] and [r["step"] for r in T["read_order"]] == sorted(r["step"] for r in T["read_order"]))
    # independent re-check: every text source's evidence is really printed inside its bbox on that page
    doc = pymupdf.open(str(pdf)); bad = []
    for sec, f, v in TR.iter_values(T):
        if v["value"] is None:
            continue
        for s_ in v["sources"]:
            if not s_.get("bbox") or s_["evidence"].startswith(("vector shape", "drawing scale", "shared edge", "EXCLUDED")):
                continue
            needle = re.sub(r"\s*\[(?:high|medium|low)\]$", "", s_["evidence"])        # v1.9 confidence tag
            needle = re.sub(r" \((?:printed|hatch)[^)]*\)$", "", needle.split(" (hatch")[0])   # v1.9 annotation
            needle = re.sub(r"^(?:RD|OD) TYP\. \d+$", "TYP.", needle)
            hits = [r for r in doc[s_["page"] - 1].search_for(needle)
                    if pymupdf.Rect(r).intersects(pymupdf.Rect(s_["bbox"]) + (-2, -2, 2, 2))]
            if not hits:
                bad.append(f"{sec}.{f}:{needle}")
    check("T4 every text source re-found inside its bbox on the cited page (independent)", not bad, str(bad[:3]))
    pg = doc[0]; k = 16 / 72
    rects = sorted((r for d in pg.get_drawings() for it in d["items"] if it[0] == "re" for r in [it[1]]),
                   key=lambda r: -r.width * r.height)
    a = {sec["name"]: sec["plan_sf"]["value"] for sec in T["sections"]}
    check("T5 Roof A/B areas = independent rect width x height x scale^2",
          abs(a["Roof A"] - rects[0].width * rects[0].height * k * k) < 1 and
          abs(a["Roof B"] - rects[1].width * rects[1].height * k * k) < 1, str(a))
    rf = " ".join(T["rfis"])
    check("T6 items not found become RFIs (Roof B drains, missing sheet types)",
          "Roof B - confirm" in rf and "drain (not shown)" in rf and rf.count("sheets found in the set") == 5)
    check("T7 drawn-vs-printed area conflict raised as RFI", rf.count("vs printed tag") == 2)
    ns = runpy.run_path(str(HERE / "projects" / "TEST-SYNTH" / "project.py"))
    job = TR.job_from_takeoff(T, ns["JOB"])
    p_new, p_old = E.estimate(job, E.SEED_RATES)["price"], E.estimate(ns["JOB"], E.SEED_RATES)["price"]
    check("T8 JOB built from the takeoff prices the same as the hand takeoff ($1,094,500 on seed rates)",
          p_new == p_old == 1094500, f"{p_new} vs {p_old}")
    D = TR.Doc(TR.index([str(pdf)])[0])
    try:
        TR.resolve(D, {"value": 46379}); ok = False
    except TR.TakeoffError:
        ok = True
    check("T9 a map cannot type a number (locator with a bare value is rejected)", ok)
    try:
        TR.resolve(D, {"numbers": {"sheet": "R-101", "find": ["99,999"]}}); ok = False
    except TR.TakeoffError:
        ok = True
    check("T10 a locator pointing at text not on the sheet fails (no silent number)", ok)
    d2 = tmp / "rev"; d2.mkdir()
    shutil.copy(pdf, d2 / "R101_20260101.pdf"); shutil.copy(pdf, d2 / "R101_20260201.pdf")
    pages, order = TR.index([str(d2 / "R101_20260101.pdf"), str(d2 / "R101_20260201.pdf")])
    check("T11 duplicate sheet: newest file date is read, older listed as superseded",
          len(order) == 1 and order[0]["file"].endswith("20260201.pdf") and pages[0]["superseded_by"])
    import build_project as B
    gen = runpy.run_path(str(out / "project.py"))
    check("T12 generated project.py feeds build_project (JOB valid, BID/PM present)",
          not TR.validate_job(gen["JOB"]) and gen["BID"]["proposal_no"] and gen["PM"]["takeoff"])
    # ---- v1.9 Master Prompt 4: automatic counts, lengths, OCR ----
    import auto_measure as AM
    plans = HERE / "projects" / "TEST-SYNTH" / "plans"
    S, _ = TR.run([str(plans / "R-102-synthetic-symbols.pdf")], "S", compare_path=str(plans / "R-102-known.json"),
                  hold="test fixture", out_dir=str(tmp / "S"))
    cp = S["comparison"]
    check("T18 R-102 symbols: counts equal and lengths within 1% of the known values (drawn fixture)",
          cp.get("counts_lengths_pass") and cp["areas_pass"] and not cp["missing_sections"],
          str([r for r in cp["rows"] if r["pass"] is False]))
    CF = TR.COUNT_FIELDS | TR.LENGTH_FIELDS
    vals = [(s_["name"]["value"] if isinstance(s_["name"], dict) else s_["name"], k, v) for T_ in (S,)
            for s_ in T_["sections"] for k, v in s_.items() if k in CF and isinstance(v, dict) and v.get("basis") != "rfi"]
    nocf = [(n, k) for n, k, v in vals if v.get("conf") not in ("high", "medium")]
    check("T19 every counted quantity / length has a sheet, a position and high/medium confidence",
          vals and not nocf and all(v["sources"] and all(x.get("bbox") and x.get("sheet") for x in v["sources"]) for _, _, v in vals),
          str(nocf[:4]))
    pg = pymupdf.open(str(plans / "R-102-synthetic-symbols.pdf"))[0]
    leg = AM.legend(pg)
    hits, _ = AM.count_item(pg, "pipe", leg, exclude=AM.legend_regions(leg) + [AM.title_strip(pg)])
    check("T21 legend symbols matched as whole groups (OD inner ring is not a pipe): pipe = 7",
          len([h for h in hits if h.get("conf") in ("high", "medium")]) == 7, str(len(hits)))
    try:
        import pytesseract; pytesseract.get_tesseract_version(); have_ocr = True
    except Exception as e_:
        have_ocr = False
    if not have_ocr:
        check("T24 OCR engine present (apt install tesseract-ocr; pip install pytesseract)", False, "tesseract missing")
    else:
        R, _ = TR.run([str(plans / "R-101-scanned.pdf")], "R", hold="test fixture", out_dir=str(tmp / "R"))
        rs = {s_["name"]["value"] if isinstance(s_["name"], dict) else s_["name"]: s_ for s_ in R["sections"]}
        sc_ = [f["value"] for f in R["facts"].get("scale", [])]
        check("T24 scanned page read by OCR: sheet R-101, scale 1/16\"=1'-0\", tags 28,800 + 7,680 SF",
              R["read_order"][0]["sheet"] == "R-101" and any("1/16" in v for v in sc_) and
              [rs[n]["plan_sf"]["value"] for n in ("Roof A", "Roof B")] == [28800, 7680], str(sc_))
        rv = [s_["plan_sf"] for s_ in R["sections"]]
        check("T25 OCR values are capped at medium, carry ocr_conf > 0, and the scan raises an area RFI",
              all(v["conf"] == "medium" and all(x.get("raster") and x["ocr_conf"] > 0 for x in v["sources"]) for v in rv)
              and sum("is the printed tag (OCR)" in r for r in R["rfis"]) == 2, str(R["rfis"][:3]))
        import plan_intake as PI
        ana = PI.analyze([str(plans / "R-101-scanned.pdf")], str(tmp / "pi"), "SCAN", 40)
        p0 = ana["sheets"][0]
        check("T26 plan_intake flags the scanned page and reads it with OCR", bool(p0.get("ocr")) and p0["ocr"]["lines"] > 10,
              str(p0.get("ocr"))[:120])


def test_assemblies():
    """v1.10 Master Prompt 5: missing assemblies - SSMR + SA underlayment, LWIC, gutters/downspouts, walkway."""
    import runpy, tempfile
    R = E.RATES
    new = ["mat_sf.underlayment_sa_ht", "prod.underlayment_sa", "mat_unit.gutter_lf", "detail_mh.gutter_lf",
           "mat_unit.downspout_lf", "detail_mh.downspout_lf", "mat_unit.walkway_sf", "detail_mh.walkway_sf", "sub_sf.lwic"]
    form = (HERE / "CALIBRATION-INTAKE.md").read_text()
    check("P1 every new v1.10 rate has a SEED source note and a CALIBRATION-INTAKE row",
          all(k in E.SEED_SOURCES and f"| {k} |" in form for k in new), str([k for k in new if k not in E.SEED_SOURCES]))
    rows = [ln for ln in form.splitlines() if any(f"| {k} |" in ln for k in new)]
    check("P2 every v1.10 intake row is marked SEED v1.10 or names its Company source (v1.15 calibration)",
          all("SEED v1.10" in ln or "Company" in ln for ln in rows) and
          all(("Company" in ln) == any(f"| {k} |" in ln and k in E.CAL_SOURCES for k in new) for ln in rows))
    R = E.SEED_RATES
    base = {"name": "P", "sections": [{"name": "M", "plan_sf": 10000, "slope": 3.0, "system": "SSMR-24GA-SA",
                                        "insul_avg_in": 6, "gutter_lf": 200, "walkway_sf": 100}], "downspout_lf": 160}
    e = E.estimate(base, R); L = {l[1]: l for l in e["lines"]}
    sf = 10000 * E.pitch_factor(3.0)
    ok = (close(L["M: SA high-temp underlayment"][2], sf * 1.10, 0.02) and L["M: SA high-temp underlayment"][4] == 0.77 and
          "M: SA high-temp underlayment install" in L and "M: base sheet" not in L)
    check("P3 SSMR-24GA-SA: SA HT underlayment is its own material + labor line, no base sheet", ok)
    ok = (close(L["M: gutter material"][2], 200 * 1.08) and close(L["M: gutter labor"][2], 200 * 0.25) and
          close(L["M: walkway material"][2], 100) and close(L["Job-wide: downspout material"][2], 160 * 1.08) and
          close(L["Job-wide: downspout labor"][2], 160 * 0.12))
    check("P4 gutters (LF + metal waste), walkway pads (SF) and job-wide downspouts (LF) price from their quantities", ok)
    lw = E.estimate({"sections": [{"name": "L", "plan_sf": 5000, "slope": 0.25, "system": "SBS-2PLY", "lwic": True}]}, R)
    ln = [l for l in lw["lines"] if "LWIC" in l[1]]
    sov = E.to_sov(lw)
    check("P5 LWIC base = subcontract line (roof SF x sub_sf.lwic), shown under Insulation on the SOV",
          len(ln) == 1 and ln[0][0] == "Subcontract" and close(ln[0][5], 5000 * E.pitch_factor(0.25) * 3.0, 0.02)
          and any(r[0] == "Insulation & Cover Board" for r in sov))
    check("P6 metal roofs: no sourced sanity band (benchmark says so, nothing invented)",
          E.BAND_OF["SSMR-24GA-SA"] is None and any("no published band" in x for x in E.benchmark(e, base)))
    import build_project as B


def test_reverse():
    """v1.11 Master Prompt 6: reverse check - finished bid + PM PDFs vs a blind re-reading of the drawings."""
    import contextlib, io, json
    import verify_bid as VB
    plans = HERE / "projects" / "TEST-SYNTH" / "plans"
    r101 = [str(plans / "R-101-synthetic-roof-plan.pdf")]
    res = {}
    for slug in ("TEST-SYNTH", "TEST-SYNTH-RUN"):
        o = Path(f"/tmp/est-qa/{slug}")
        bid, pm = o / "EST-Bid-TEST-SYNTH-Warehouse.pdf", o / "EST-PM-Summary-TEST-SYNTH-Warehouse.pdf"
        res[slug] = VB.verify(bid, pm, r101)
        n = sum(r["result"] == "MATCH" for r in res[slug]["rows"])
        check(f"V1 {slug}: clean bid passes the reverse check ({n} claims MATCH, 0 failing) + Mismatch Report PDF built",
              res[slug]["pass"] and n >= 20 and (o / "EST-Mismatch-Report-TEST-SYNTH-Warehouse.pdf").exists(),
              str(res[slug]["fails"][:3]))
    src = (HERE / "verify_bid.py").read_text()
    check("V2 blind reading never opens the first takeoff (no takeoff.json / takeoff_run / estimator / project.py)",
          not re.search(r"takeoff\.json|takeoff_run|roofing_estimator|runpy|json\.load",
                        re.sub(r'"""[\s\S]*?"""|#[^\n]*', "", src)))
    o = Path("/tmp/est-qa/TEST-SYNTH-RUN")
    bid, pm = o / "EST-Bid-TEST-SYNTH-Warehouse.pdf", o / "EST-PM-Summary-TEST-SYNTH-Warehouse.pdf"
    bt, pt, pw = VB.pdf_text(bid), VB.pdf_text(pm), VB.pm_words_of(pm)
    sub = lambda words, a, b: [[w[:4] + (b if w[4] == a else w[4],) + w[5:] for w in pg] for pg in words]
    # planted error 1: wrong area on the PM (Roof A 46,379 -> 51,000)
    r = VB.verify(bid, pm, r101, bid_text=bt, pm_text=pt, pm_words=sub(pw, "46,379", "51,000"))
    check("V3 planted WRONG AREA (Roof A 51,000 SF vs 46,379 drawn) is caught as MISMATCH",
          any(x["result"] == "MISMATCH" and x["item"] == "plan_sf" and x["section"] == "Roof A" for x in r["fails"]))
    # planted error 2: drains dropped from the PM row and the bid scope
    pw2 = [[w for w in pg if w[4] not in ("12", "drains")] for pg in pw]
    bt2 = re.sub(r"\d+ roof drains \+ \d+ overflow drains, ", "", bt)
    r = VB.verify(bid, pm, r101, bid_text=bt2, pm_text=pt, pm_words=pw2)
    check("V4 planted MISSING DRAIN (no drain line in bid or PM) is caught as MISSING FROM BID",
          any(x["result"] == "MISSING FROM BID" and x["item"] == "drain" for x in r["fails"]), str(r["fails"][:3]))
    # planted error 3: wrong system (PVC mechanically fastened on bid + PM; drawings say 60-mil TPO fully adhered)
    r = VB.verify(bid, pm, r101, bid_text=bt.replace("60-mil TPO, fully adhered", "60-mil PVC, mechanically fastened"),
                  pm_text=pt, pm_words=sub(sub(pw, "TPO-60-", "PVC-60-"), "FA", "MF"))
    bad = [x for x in r["fails"] if x["result"] == "MISMATCH" and x["item"] == "system"]
    check("V5 planted WRONG SYSTEM (PVC-60-MF vs TPO-60-FA) is caught on the PM rows and the bid", len(bad) >= 3, str(bad))
    r = VB.verify(bid, pm, r101, bid_text=bt + " per Section 07 54 23 and sheet A999.", pm_text=pt, pm_words=pw)
    check("V6 a cited spec section / sheet that is not in the documents is NOT FOUND",
          {x["item"] for x in r["fails"] if x["result"] == "NOT FOUND"} >= {"spec_section", "sheet"})
    # blind reading of the legend sheet R-102 vs its known answers
    R = VB.blind_read([str(plans / "R-102-synthetic-symbols.pdf")])
    K = json.loads((plans / "R-102-known.json").read_text())
    tot = lambda f: sum(v.get(f, 0) for v in K["counts"].values())
    ltot = lambda f: sum(v.get(f + "_lf", 0) for v in K["lengths"].values())
    cn = {k: R["counts"].get(k, [0])[0] for k in ("drain", "overflow_drain", "curb", "pipe", "hatch")}
    ok = cn == {k: tot(k) for k in cn} and all(abs(R["lengths"].get(k, [0])[0] - ltot(k)) <= 0.03 * ltot(k)
                                               for k in ("coping", "gutter", "edge", "wall_flash"))
    check("V7 blind reading of R-102: legend counts and measured lengths equal the known answers", ok,
          f"{cn} {{k: v[0] for k, v in R['lengths'].items()}}")
    # build integration: a planted mismatch fails build_project QA like an open placeholder
    import build_project as B
    src_p = HERE / "projects" / "TEST-SYNTH" / "project.py"
    mut = src_p.with_name("_qa_mutant_project.py")
    mut.write_text(src_p.read_text().replace('"46,379", "463.8"', '"51,000", "510.0"'))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            ok = B.main(str(mut), "/tmp/est-qa/MUTANT", str(HERE.parent / "brand" / "logo.png"))
    finally:
        mut.unlink()
    check("V8 build_project QA FAILS on a planted area error (reverse check MISMATCH, like an open placeholder)",
          not ok and "reverse check MISMATCH" in buf.getvalue(), buf.getvalue()[-300:])


# ---------------------------------------------------------------- F. finance dashboard + job cost tracker (v1.12, MP8)
def _bva_independent(est, ml, tj):
    """Recompute the tracker from tracker.json + estimate with no dashboard code: budget by code, then every column."""
    bud = {f"01-MAT-{g.upper()}": v for g, v in ml["groups"].items()}
    for code, cat in (("02-LABOR", "Labor"), ("03-EQUIP", "Equipment"), ("04-GC", "General Cond."),
                      ("05-SUB", "Subcontract"), ("06-SOFT", "Soft Cost")):
        if est["by_category"].get(cat):
            bud[code] = est["by_category"][cat]
    if est["contingency"] or est.get("markup_model") != "ohp_on_cost":
        bud["07-CONT"] = est["contingency"]
    rp = tj.get("retainage_pct", 0.0); out = {}
    for code, b in bud.items():
        L = tj.get("lines", {}).get(code, {})
        a, pc, bi, cm = (L.get(k, 0.0) for k in ("actual", "pct", "billed", "committed"))
        out[code] = {"budget": b, "earned": b * pc, "cost_var": b * pc - a, "projected": a + b * (1 - pc),
                     "var_at_completion": b - (a + b * (1 - pc)), "retainage": bi * rp, "net_billed": bi * (1 - rp),
                     "uncommitted": b - cm, "actual": a, "billed": bi, "committed": cm}
    return out


def test_finance():
    import dashboard as DB
    from material_list import material_list
    meta = {"title": "T", "client_name": "C", "proposal_no": "P", "issue_date": "D"}
    for name, job in jobs().items():
        est = E.estimate(job); ml = material_list(est, job)
        D = DB.dashboard_data(est, job, ml, meta, references=[])
        br = dict(D["breakdown"])
        if est.get("markup_model") == "ohp_on_cost":   
            mk = close(br[f"OH & Profit {est['ohp_pct']:.0%}"], est["overhead"]) and "Contingency" not in br
        else:
            mk = close(br["Contingency"], est["contingency"]) and close(br["Overhead"], est["overhead"]) \
                and close(br["Profit"], est["profit"])
        ok = all(close(br[k], v, 0.005) for k, v in est["by_category"].items()) and mk and close(br.get("Bond", 0), est["bond"])
        check(f"F1 {name}: every dashboard cost bucket = estimate, and the buckets sum to the bid price",
              ok and close(sum(br.values()), est["price"], 0.01))
        check(f"F2 {name}: dashboard material = estimate material = material list",
              close(D["material"], ml["total"], 0.005) and close(D["ml_total"], est["by_category"]["Material"], 0.005))
        bs = E.by_section(est, job)
        check(f"F3 {name}: price per roof section = estimate by_section; $/SF = price / SF",
              [round(s["price"], 2) for s in D["sections"]] == [round(x[2], 2) for x in bs]
              and all(close(s["per_sf"] * s["sf"], s["price"], 0.05) for s in D["sections"]))
        check(f"F4 {name}: markup = (price-cost)/cost; margin = (price-cost)/price",
              close(D["markup_pct"], (est["price"] - est["cost"]) / est["cost"] * 100, 0.006)
              and close(D["margin_pct"], (est["price"] - est["cost"]) / est["price"] * 100, 0.06))
    ns = runpy.run_path(str(HERE / "projects" / "SAMPLE" / "project.py"))
    est = E.estimate(ns["JOB"]); ml = material_list(est, ns["JOB"])
    tj = DB.load_tracker(HERE / "projects" / "SAMPLE" / "project.py")
    check("F5 SAMPLE tracker.json exists and is marked TEST", tj and "TEST" in tj["status"])
    T = DB.tracker_rows(est, ml, tj); ind = _bva_independent(est, ml, tj)
    bad = [(r["code"], k) for r in T["rows"] for k in ind[r["code"]] if not close(r[k], ind[r["code"]][k], 0.011)]
    check("F6 budget-vs-actual math (earned, variances, projected, retainage, net billed, uncommitted) = independent recompute",
          set(ind) == {r["code"] for r in T["rows"]} and not bad, str(bad[:4]))
    check("F7 tracker totals = sum of independent rows; total budget = estimate cost",
          all(close(T["total"][k], sum(v[k] for v in ind.values()), 0.06) for k in ind["02-LABOR"])
          and close(T["total"]["budget"], est["cost"], 0.01))
    T0 = DB.tracker_rows(est, ml, {"lines": {}})
    check("F8 won bid with no actuals: budget = cost, actual 0, variance at completion 0",
          close(T0["total"]["budget"], est["cost"], 0.01) and T0["total"]["actual"] == 0 and close(T0["total"]["var_at_completion"], 0, 0.05))
    D = DB.dashboard_data(est, ns["JOB"], ml, meta, tracker=T, references=[])
    Dm = dict(D); Dm["breakdown"] = D["breakdown"][:-1]
    check("F9 dashboard_qa catches a breakdown that no longer sums to the price (mutation)", DB.dashboard_qa(Dm, est, ml)
          and not DB.dashboard_qa(D, est, ml, None, T))


def test_finance_build():
    """Build-level: files exist, INTERNAL on every page, numbers printed = estimate, XLSX formulas recalc = independent."""
    import dashboard as DB, subprocess, openpyxl, pymupdf
    import build_project as B
    from material_list import material_list
    o = Path("/tmp/est-qa/SAMPLE"); slug = "SAMPLE-Logistics-Warehouse"
    pdf = o / f"INTERNAL-Finance-Dashboard-{slug}.pdf"; x = o / f"INTERNAL-Job-Cost-Tracker-{slug}.xlsx"
    check("F10 SAMPLE build wrote the Finance Dashboard (PDF + HTML) and the Job Cost Tracker XLSX",
          pdf.exists() and pdf.with_suffix(".html").exists() and x.exists())
    with pymupdf.open(str(pdf)) as doc:
        pages = [pg.get_text() for pg in doc]
    check("F11 every dashboard page is marked INTERNAL; page 2 = budget vs actual",
          len(pages) == 2 and all("INTERNAL" in t.upper() for t in pages) and "budget vs actual" in pages[1].lower())
    ns = runpy.run_path(str(HERE / "projects" / "SAMPLE" / "project.py"))
    est = E.estimate(ns["JOB"]); ml = material_list(est, ns["JOB"])
    txt = re.sub(r"\s+", " ", " ".join(pages))
    mk = [est["overhead"]] if est.get("markup_model") == "ohp_on_cost" else [est["contingency"], est["overhead"], est["profit"]]
    need = [f"${v:,.2f}" for v in list(est["by_category"].values()) + mk + [est["price"]]]
    need += [f"${ml['total']:,.2f}", f"${est['price']:,.0f}", f"${est['cost']:,.0f}", f"${est['per_sf']:.2f}"]
    miss = [n for n in need if n not in txt]
    check("F12 every dashboard number printed = estimate / material list", not miss, str(miss))
    bid = B.pdf_text(o / f"EST-Bid-{slug}.pdf")
    check("F13 the client bid carries no dashboard / tracker content",
          not re.search(r"finance dashboard|cost tracker|not for client|budget vs actual|retainage %", bid, re.I))
    good = "<p>How to Accept This Quote. Pricing is valid for 90 days; escalation applies. LICENSE-NO-1 LICENSE-NO-2</p>"
    pm = "<p>Internal — not for client. Calibration warning. $100,000</p>"
    leak = B.content_qa("SAMPLE-X", good + pdf.with_suffix(".html").read_text(), pm, {"total": "$100,000"}, {"seed_rates": True})
    check("F14 content QA FAILS a bid that has the dashboard attached (mutation)",
          any("finance dashboard" in f or "not for client" in f for f in leak), str(leak[:3]))
    re_dir = Path("/tmp/est-qa/F-recalc"); re_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["soffice", "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(re_dir), str(x)],
                   capture_output=True, timeout=120)
    wb = openpyxl.load_workbook(re_dir / x.name, data_only=True); ws = wb.active
    wf = openpyxl.load_workbook(x).active
    ind = _bva_independent(est, ml, DB.load_tracker(HERE / "projects" / "SAMPLE" / "project.py"))
    cols = {"budget": 2, "committed": 3, "actual": 4, "earned": 6, "cost_var": 7, "projected": 8, "var_at_completion": 9,
            "billed": 10, "retainage": 11, "net_billed": 12, "uncommitted": 13}
    bad, nform, tot_ok = [], 0, False
    for row, frow in zip(ws.iter_rows(min_row=1, values_only=True), wf.iter_rows(min_row=1, values_only=True)):
        if row[0] in ind:
            nform += sum(isinstance(v, str) and v.startswith("=") for v in frow)
            bad += [(row[0], k) for k, c in cols.items() if not close(float(row[c] or 0), ind[row[0]][k], 0.011)]
        if row[0] == "TOTAL":
            bad += [("TOTAL", k) for k, c in cols.items() if not close(float(row[c]), sum(v[k] for v in ind.values()), 0.05)]
            tot_ok = True
    check("F15 tracker XLSX: derived columns are live formulas; recalculated values = independent recompute",
          nform == 7 * len(ind) and not bad and tot_ok and "INTERNAL" in str(ws["A1"].value) and "TEST" in str(ws["A3"].value), str(bad[:4]))
    check("F16 tracker XLSX has the budget-vs-actual chart", len(wf._charts) == 1)
    buf = io.StringIO()
    ns2 = {"SLUG": "ACME-REAL-JOB"}
    tdir = Path("/tmp/est-qa/F-real"); tdir.mkdir(parents=True, exist_ok=True)
    (tdir / "tracker.json").write_text(json.dumps({"status": "TEST", "lines": {}}))
    with contextlib.redirect_stdout(buf):
        r = B.build_finance(ns2, str(tdir / "project.py"), est, ns["JOB"], ml,
                            {"title": "T", "client_name": "C", "proposal_no": "P", "issue_date": "D"}, tdir,
                            str(HERE.parent / "brand" / "logo.png"))
    check("F17 TEST tracker actuals on a real (non-SAMPLE/TEST) project fail QA", "TEST tracker actuals on a real project" in r["fails"])


# ---------------------------------------------------------------- E. end-to-end from blueprints only (v1.13, MP7)
def test_e2e_unit():
    import build_project as B, verify_bid as VB
    good = "<p>How to Accept This Quote. Pricing is valid for 90 days; escalation applies. LICENSE-NO-1 LICENSE-NO-2</p>"
    pm = "<p>Internal — not for client. Calibration warning. $100,000 [OWNER TBD]</p>"
    est = {"seed_rates": True}
    ph = " Client: [OWNER TBD]."
    check("E1 TEMPLATE project with open placeholders may carry SEED pricing (internal end-to-end run)",
          not B.content_qa("ACME-JOB", good + ph, pm, {"total": "$100,000"}, est, False, True))
    check("E2 SEED pricing still blocked: TEMPLATE without placeholders, SEND_READY, or not a TEMPLATE (D5)",
          B.content_qa("ACME-JOB", good, pm, {"total": "$100,000"}, est, False, True)
          and B.content_qa("ACME-JOB", good + ph, pm, {"total": "$100,000"}, est, True, True)
          and B.content_qa("ACME-JOB", good + ph, pm, {"total": "$100,000"}, est))
    c = VB.claims("Roof A: 12 drains, 4 pipes, 801.2 LF coping. Roof B: 2 drains, 3 pipes, 128 LF coping, 96.4 LF edge metal.",
                  "", [])
    got = {(x["kind"], x["item"]): x["value"] for x in c if x["section"] == "Job"}
    check("E3 bid scope stated per roof is summed to job totals; decimals and plurals read right (pipes -> pipe)",
          got.get(("count", "drain")) == 14 and got.get(("count", "pipe")) == 7 and abs(got.get(("length", "coping"), 0) - 929.2) < 0.01
          and abs(got.get(("length", "edge"), 0) - 96.4) < 0.01, str(got))
    check("E4 sheet references are not read inside a slug (E2E-SYNTH-R101) but are on their own (R-101, A190)",
          VB.SHEET_RX.findall("E2E-SYNTH-R101 sheet R-101 and A190") == ["R-101", "A190"])
    check("E5 roof-plan sheet titles: ROOF PLAN / MECHANICAL ROOF yes; ROOF FRAMING PLAN / ROOF DETAILS no",
          VB.is_roof_plan("ROOF PLAN A190") and VB.is_roof_plan("MECHANICAL ROOF M104")
          and not VB.is_roof_plan("ROOF FRAMING PLAN S102") and not VB.is_roof_plan("ROOF DETAILS A501"))


def test_v114_unit():
    """v1.14: brand check, auto-fix classification / layout steps / research, PRACTICE + RFI wording (no browser)."""
    import pymupdf, tempfile, build_project as B, autofix as AF, autobid as AB, verify_bid as VB
    d = Path(tempfile.mkdtemp())
    logo = HERE.parent / "brand" / "logo.png"
    good, bad = d / "good.pdf", d / "bad.pdf"
    for f, foot in ((good, "Example Roofing Co. FL Lic. LICENSE-NO-1 / LICENSE-NO-2"), (bad, "Example Roofing")):
        doc = pymupdf.open(); pg = doc.new_page(); pg.insert_text((72, 700), foot)
        if f is good:
            pg.insert_image(pymupdf.Rect(40, 40, 140, 120), filename=str(logo))
        doc.save(str(f))
    check("V1 brand check: footer + both licenses + logo passes; a page without them (mutation) fails",
          not B.brand_check([good]) and len(B.brand_check([bad])) == 2, str(B.brand_check([bad])))
    row = {"result": "MISMATCH", "section": "Roof A", "item": "plan_sf", "bid": "51,017 SF", "drawings": "46,379 SF",
           "sheet": "R-101", "note": ""}
    last = {"vb_fails": [dict(row, key=VB.rfi_key(row))],
            "fails": ["reverse check MISMATCH: Roof A plan_sf - ...", "bid overflow 12", "cross-doc: bid price differs"]}
    fx, bad_ = AF.classify(last)
    check("V2 auto-fix sorts failures: disputed quantity -> RFI fix, bid overflow -> layout fix, any other failure is "
          "an engine bug (not patched at run time)", [f["kind"] for f in fx] == ["quantity", "bid_overflow"]
          and bad_ == ["cross-doc: bid price differs"], str((fx, bad_)))
    T = {}
    a1 = AF.apply(fx[0], T, None, None); a1b = AF.apply(fx[0], T, None, None)
    AF.apply(fx[1], T, None, None); c1 = (T["bid_rfi_cap"], T["bid_clar_chars"])
    AF.apply(fx[1], T, None, None); s3 = AF.apply(fx[1], T, None, None)
    check("V3 auto-fix steps: a quantity is named once (a repeat is refused), layout steps 3/92 -> 2/85 -> 0/70 then stop, "
          "a missing zip cannot be 'fixed'",
          a1 and a1b is None and T["autofix_rfis"][0]["label"] == "Roof A roof area" and c1 == (2, 85)
          and (T["bid_rfi_cap"], T["bid_clar_chars"]) == (0, 70) and s3 is None
          and AF.apply({"kind": "missing_drawings", "fail": "x"}, {}, "/nope.zip", "/tmp/x") is None)
    check("V4 research step finds backing lines in the knowledge files for each fix kind",
          all(AF.research(k) for k in ("quantity", "bid_overflow", "missing_drawings")), str(AF.research("bid_overflow")))
    bt = "Clarifications ... Quantity RFI \u2014 Roof A roof area: the drawing re-check does not confirm this quantity"
    check("V5 the RFI marker the bid prints is the one the Drawing Check looks for",
          VB.flat(VB.RFI_MARK + VB.rfi_key(row) + ":") in VB.flat(bt))
    lf = d / "lessons.md"; lf.write_text("| h |\n")
    AF.log_lessons("JOB", [{"kind": "quantity", "did": "MISMATCH on Roof A roof area -> RFI"}], lf)
    check("V6 every applied fix adds a lessons_learned row (append, never overwrite)",
          lf.read_text().count("\n") == 2 and "autofix JOB" in lf.read_text())


def test_autofix_build():
    """v1.14 end to end: blueprints -> auto-fix loop -> only confirmed documents released, all marked PRACTICE."""
    import autofix as AF, verify_bid as VB, pymupdf, tempfile, shutil, time
    logo = str(HERE.parent / "brand" / "logo.png")
    p = str(HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-synthetic-roof-plan.pdf")
    base = Path("/tmp/est-qa/autofix"); shutil.rmtree(base, ignore_errors=True)
    lf = Path(tempfile.mkdtemp()) / "lessons.md"; lf.write_text("")
    t0 = time.time()
    r = AF.run([p], "AF-CLEAN", base / "clean", logo, practice=True, lessons=lf)
    pdfs = sorted((base / "clean").glob("*.pdf"))
    txt = {x.name: " ".join(pg.get_text() for pg in pymupdf.open(str(x))) for x in pdfs}
    check(f"A1 clean set: PASS in 1 round, no fixes, released ({time.time() - t0:.0f} s)",
          r["pass"] and r["rounds"] == 1 and not r["fixes"] and len(pdfs) >= 6, r["log"][-300:])
    check("A2 PRACTICE run: every released document (bid, PM, material list, RFQ, dashboard, drawing check) says PRACTICE",
          pdfs and all("PRACTICE" in t for t in txt.values()), str([n for n, t in txt.items() if "PRACTICE" not in t]))

    import independent_audit as IA   # v2.2b second auditor (no engine imports)
    ia = IA.run(str(base / "clean"))
    check(f"V22-9 independent audit passes on the clean release ({len(ia['rows'])} checks)", ia["pass"],
          str([f["check"] for f in ia["fails"]])[:300])
    mut = Path(tempfile.mkdtemp()) / "mut"; shutil.copytree(base / "clean", mut)
    mdp = next(mut.glob("Internal-Estimate-*.md")); t = mdp.read_text()
    m = re.search(r"^(\| Labor \|.*\| )([\d,]+\.\d)(\d) \|$", t, re.M)
    t2 = t[:m.start()] + f"{m.group(1)}{m.group(2)}{(int(m.group(3)) + 1) % 10} |" + t[m.end():] if m else t
    mdp.write_text(t2)
    check("V22-10 independent audit catches a planted 1-cent line error", m and not IA.run(str(mut))["pass"])

    def plant(T):
        s = T["sections"][0]; s["plan_sf"]["value"] = round(s["plan_sf"]["value"] * 1.10)
    r = AF.run([p], "AF-PLANT", base / "plant", logo, practice=True, lessons=lf, mutate=plant)
    bid = next((base / "plant").glob("EST-Bid-*.pdf"), None)
    vb = next((base / "plant").glob("*Mismatch-Report*.pdf"), None)
    vbt = " ".join(pg.get_text() for pg in pymupdf.open(str(vb))) if vb else ""
    check("A3 planted 10% area error: flagged, fixed in round 2 as a named Quantity RFI (never passed silently)",
          r["pass"] and r["rounds"] == 2 and len(r["fixes"]) == 1 and r["fixes"][0]["kind"] == "quantity"
          and bid and "Quantity RFI" in " ".join(pg.get_text() for pg in pymupdf.open(str(bid))), r["log"][-400:])
    check("A4 the Drawing Check shows the RFI row with both values; the fix log cites knowledge lines; lessons row added",
          "RFI" in vbt and "was MISMATCH" in vbt and "backed by" in r["log"] and "autofix AF-PLANT" in lf.read_text(),
          r["log"][-300:])
    r = AF.run([p], "AF-HOLD", base / "held", logo, practice=True, lessons=lf, mutate=plant, rounds=1)
    check("A5 not confirmed = not released: a run that still fails leaves nothing in the output folder",
          not r["pass"] and not (base / "held").exists() and (base / "held.staging" / "AUTOFIX-LOG.md").exists())


def test_v116_unit():
    """v1.16: tomorrow-ready intake - perimeter allowance, off-plan reverse check, file order, no-section error."""
    import takeoff_run as TR, verify_bid as VB, new_job as NJ, tempfile, zipfile
    V = TR.V
    src = [{"file": "x.pdf", "sheet": "A1", "page": 1, "bbox": [0, 0, 1, 1], "evidence": "area"}]
    secs = [{"name": "Low", "plan_sf": V(7661, "sf", "geometry", src), "system": V("SBS-2PLY", None, "text", src),
             "drain": V(8, "ea", "count", src), "coping_lf": V(None, "lf", "rfi", [])},
            {"name": "Metal", "plan_sf": V(8000, "sf", "geometry", src), "system": V("SSMR-24GA", None, "text", src),
             "drain": V(0, "ea", "count", src)},
            {"name": "Edged", "plan_sf": V(5000, "sf", "geometry", src), "system": V("TPO", None, "text", src),
             "drain": V(4, "ea", "count", src), "edge_lf": V(300, "lf", "geometry", src)}]
    rf = []
    TR.perimeter_allowance(secs, rf)
    P = round(6 * (7661 / 2) ** 0.5, 1)
    check("N1 perimeter allowance: drained low-slope roof with no measured outline gets coping + base flashing = P, "
          "blocking = 2P, basis 'allowance', sourced from the area, + 1 RFI",
          secs[0]["coping_lf"]["value"] == P and secs[0]["wall_flash_lf"]["value"] == P
          and secs[0]["blocking_lf"]["value"] == round(2 * P, 1) and secs[0]["coping_lf"]["basis"] == "allowance"
          and secs[0]["coping_lf"]["sources"] == src and len(rf) == 1 and "ALLOWANCE" in rf[0])
    check("N2 perimeter allowance skips metal roofs and roofs whose outline was measured",
          "coping_lf" not in secs[1] and "coping_lf" not in secs[2])
    T = {"read_order": [{"step": "1 Roof plan", "sheet": "A190"}, {"step": "4 MEP roof items", "sheet": "P102"}],
         "sections": [{"coping_lf": V(371.3, "lf", "allowance", src), "wall_flash_lf": V(371.3, "lf", "allowance", src),
                       "pipe": V(2, "ea", "count", [{"sheet": "P102"}]), "drain": V(8, "ea", "count", [{"sheet": "A190"}])}]}
    O = VB.off_plan(T)
    check("N3 reverse check: allowance / other-sheet quantities are separated out, roof-plan counts are not",
          O.get("coping", (0,))[0] == 371.3 and O.get("pipe", (0,))[0] == 2 and "drain" not in O)
    R = {"counts": {"pipe": [0, []]}, "lengths": {"wall_flash": [240.9, "A190"]}}
    rows = [{"result": "MISMATCH", "kind": "length", "item": "wall_flash", "value": 612.2, "note": ""},
            {"result": "NOT FOUND", "kind": "count", "item": "pipe", "value": 2, "note": ""},
            {"result": "MISMATCH", "kind": "length", "item": "coping", "value": 500.0, "note": ""}]
    VB._settle_off_plan(rows, R, {"wall_flash": (371.3, "allowance"), "pipe": (2, "other sheet"),
                                  "coping": (371.3, "allowance")})
    check("N4 reverse check: drawn part still compared (612 - 371 allowance = 241 = measured -> MATCH), pure off-plan "
          "-> NOTED, a real excess still FAILS",
          [r["result"] for r in rows] == ["MATCH", "NOTED", "MISMATCH"])
    d = Path(tempfile.mkdtemp())
    z = d / "itb.zip"
    with zipfile.ZipFile(z, "w") as Z:
        for n in ("Plans/OLD DRAWINGS/A.pdf", "Plans/A.pdf", "Specs/PROJECT_SPEC.pdf", "../evil.pdf"):
            Z.writestr(n, b"%PDF-1.4\n")
    got = NJ.order_pdfs(NJ.gather([str(z)], d / "src"))
    names = [Path(g).relative_to(d / "src" / "itb").as_posix() for g in got]
    check("N5 new_job: zip unpacked safely (no ../ paths), order = current drawings -> OLD folder -> spec book",
          names == ["Plans/A.pdf", "Plans/OLD DRAWINGS/A.pdf", "Specs/PROJECT_SPEC.pdf"], names)
    import pymupdf as _pm
    blank = d / "blank.pdf"; doc = _pm.open(); doc.new_page(width=2448, height=1584).insert_text((100, 100), "ROOF PLAN")
    doc.save(str(blank)); doc.close()
    try:
        TR.run([str(blank)], "x", out_dir=str(d / "o"), auto=True)
        ok = False
    except Exception as e:
        ok = "takeoff map" in str(e)
    check("N6 takeoff_run: a set with no roof sections stops with 'write a takeoff map' (no divide-by-zero later)", ok)


def test_trace_unit():
    """v1.17 upgrade 3 (Gaizka): Please Trace list - what is listed, how $ riding is computed, ranking."""
    import trace_list as TL
    src = lambda: [{"file": "x.pdf", "sheet": "A1", "page": 2, "bbox": [0, 0, 1, 1], "evidence": "measured"}]
    V = lambda v, conf, unit="lf", basis="geometry": {"value": v, "unit": unit, "basis": basis, "sources": src(), "note": "", "conf": conf}
    JOB = {"name": "T", "sections": [
        {"name": "M", "plan_sf": 10000, "slope": 6.0, "system": "SSMR-24GA-SA", "insul_avg_in": 6, "gutter_lf": 300,
         "edge_lf": 100, "head_wall_lf": 250},
        {"name": "L", "plan_sf": 5000, "slope": 0.25, "system": "SBS-2PLY", "drain": 4, "curb": 3, "hatch": 1,
         "coping_lf": 280}]}
    TK = {"sections": [
        {"name": "M", "plan_sf": V(10000, "high", "sf", "geometry"), "slope": V(6.0, "high", None, "text"),
         "gutter_lf": V(300, "high"), "edge_lf": V(100, "medium"), "head_wall_lf": V(250, "medium")},
        {"name": "L", "plan_sf": V(5000, "high", "sf"), "drain": V(2, "high", "ea", "count"),
         "overflow_drain": V(2, "medium", "ea", "count"), "curb": V(2, "medium", "ea", "count"),
         "hatch": V(1, "high", "ea", "text"), "coping_lf": V(280, "medium", "lf", "allowance"),
         "equip_supports": V(3, "medium", "ea", "count")}], "job": {}}
    rows, base = TL.rows({"JOB": JOB, "TAKEOFF": TK})
    keys = [(r["roof"], r["key"]) for r in rows]
    check("T1 Please Trace lists only medium/low quantities (edge, head wall, overflow, curbs, coping allowance, "
          "equipment supports); printed / high-confidence ones are not listed",
          set(keys) == {("M", "edge_lf"), ("M", "head_wall_lf"), ("L", "overflow_drain"), ("L", "curb"), ("L", "coping_lf"),
                        ("L", "equip_supports")}, str(keys))
    J2 = {"name": "T", "sections": [dict(JOB["sections"][0]), dict(JOB["sections"][1])]}
    J2["sections"][0].pop("head_wall_lf")
    hw = base - E.estimate(J2)["price_raw"]
    J3 = {"name": "T", "sections": [dict(JOB["sections"][0]), dict(JOB["sections"][1], drain=2)]}
    od = base - E.estimate(J3)["price_raw"]
    J4 = {"name": "T", "sections": [dict(JOB["sections"][0]), dict(JOB["sections"][1], curb=1)]}
    cb = base - E.estimate(J4)["price_raw"]
    R = {k: r for (rf, k), r in zip(keys, rows)}
    check("T2 $ riding = engine price with vs without that one quantity (independent recompute, to the cent); "
          "overflow drains come off the drain line (4 -> 2), curbs by the takeoff count (3 incl. hatch -> 1)",
          close(R["head_wall_lf"]["usd"], hw, 0.005) and close(R["overflow_drain"]["usd"], od, 0.005)
          and close(R["curb"]["usd"], cb, 0.005) and (hw > 0 or "head_wall_lf" not in E.RATES["detail_mh"]) and od > 0 and cb > 0,
          {"hw": (R["head_wall_lf"]["usd"], hw), "od": (R["overflow_drain"]["usd"], od), "cb": (R["curb"]["usd"], cb)})
    usd = [r["usd"] for r in rows if r["usd"] is not None]
    check("T3 ranked by $ riding (high to low); an item the estimator does not price on its own (equipment supports) "
          "is still listed, as 'not priced', last; the allowance is labelled ALLOWANCE",
          usd == sorted(usd, reverse=True) and rows[-1]["key"] == "equip_supports" and rows[-1]["usd"] is None
          and R["coping_lf"]["why"].startswith("ALLOWANCE"))
    TK["sections"][0]["slope"] = {"value": None, "conf": None, "sources": []}
    rows2, _ = TL.rows({"JOB": JOB, "TAKEOFF": TK})
    p = next((r for r in rows2 if r["key"] == "slope"), None)
    J5 = {"name": "T", "sections": [dict(JOB["sections"][0], slope=7.0), JOB["sections"][1]]}
    check("T4 a sloped roof whose pitch is not printed is listed with the $ for +1/12 (engine-computed)",
          p is not None and p["roof"] == "M" and close(p["usd"], E.estimate(J5)["price_raw"] - base, 0.005))


def test_v117c_unit():
    """v1.17c (Gaizka stress test): bad inputs, unknown systems, HVHZ, county, client wording, supplier labels."""
    import tempfile, pymupdf, new_job as NJ, autobid as AB, material_list as ML
    d = Path(tempfile.mkdtemp())
    (d / "broken.pdf").write_bytes(b"not a pdf")
    doc = pymupdf.open(); [doc.new_page(width=612, height=792) for _ in range(3)]; doc.save(str(d / "specs.pdf"))
    ok, bad, dwg = NJ.check_pdfs([d / "broken.pdf", d / "specs.pdf"])
    check("R1 a corrupt PDF is skipped with its reason (never a crash); letter-size pages are not drawings",
          [Path(x).name for x in ok] == ["specs.pdf"] and bad and bad[0][0] == "broken.pdf" and dwg == 0, str(bad))
    import time as _t
    t0 = _t.time()
    R = NJ.run([str(d / "specs.pdf"), str(d / "broken.pdf")], "QA specs only", slug="QA-SPECS-ONLY")
    import shutil; shutil.rmtree(R["job_dir"], ignore_errors=True)
    check("R2 specs / contract only -> stops in seconds with 'NO DRAWINGS' and says what to send (was 9 min + map ask)",
          R["status"] == "NO DRAWINGS" and _t.time() - t0 < 30 and "drawing set" in R["next"] and R["skipped"], str(R))
    ok_alias = E.system_key("SBS-3PLY") == "SBS-2PLY" and E.system_key("SSMR-24GA (confirm - RFI 3)") == "SSMR-24GA"
    try:
        E.estimate({"name": "x", "sections": [{"name": "A", "plan_sf": 1000, "slope": 3, "system": "R-PANEL"}]}); unk = False
    except E.UnknownSystem:
        unk = True
    check("R3 roof-system names: true synonyms resolve (Company '3 ply' SBS = SBS-2PLY); an unknown system is refused "
          "with the list of known systems - never priced as something else", ok_alias and unk)
    j = lambda **k: {"name": "x", "sections": [{"name": "A", "plan_sf": 10000, "slope": 0.25, "system": "SBS-2PLY"}], **k}
    hv = lambda e: any("HVHZ" in l[1] for l in e["lines"])
    check("R4 HVHZ = Miami-Dade + Broward (FBC; knowledge/03): applied automatically from the county; an explicit "
          "hvhz False is honored; Orange is not HVHZ",
          hv(E.estimate(j(county="Broward"))) and hv(E.estimate(j(county="Miami-Dade County")))
          and not hv(E.estimate(j(county="Broward", hvhz=False))) and not hv(E.estimate(j(county="Orange"))))
    try:
        E.sales_tax_rate({"county": "Atlantis"}); bad_c = False
    except ValueError:
        bad_c = True
    check("R5 county: case / 'County' suffix tolerated (DOR 2026 table), a non-Florida county is refused",
          E.sales_tax_rate({"county": "duval county"}) == 0.075 and E.sales_tax_rate({"county": "Broward"}) == 0.07 and bad_c)
    import independent_audit as IA, bid_desk as BD
    check("R5b all 67 counties of the DOR form, typed twice and equal", len(E.FL_SURTAX_2026) == 67 and IA.SURTAX == E.FL_SURTAX_2026)
    ev = E.estimate(j()); ev = dict(ev, lines=[(l[0], l[1].split(": ", 1)[-1], *l[2:]) for l in ev["lines"]])
    en = dict(ev, lines=[(l[0], l[1] if l[1].startswith(("Sales tax", "HVHZ")) else "Event Center & Edge Shop: " + l[1], *l[2:]) for l in ev["lines"]])
    check("R5c a roof's own name never moves money between schedule-of-values rows", E.to_sov(ev) == E.to_sov(en))
    many = [{"slug": f"J{i}", "job": f"Job <{i}>", "gc": "GC", "due": "2026-12-30", "received": None, "bid_amount": None, "status": "open", "notes": ""}
            for i in range(60)]
    h = BD.build_html(many)
    check("R5d the bid tracker prints every bid (60 on several pages), names escaped", h.count('class="st open"') == 60
          and h.count('class="page"') == 3 and "Job &lt;7&gt;" in h)
    pt = AB.proj_type(["SBS-2PLY", "SSMR-24GA", "SSMR-24GA-SA", "TPO-60-MF"])
    check("R6 client cover names systems in plain language - no engine keys (SSMR-24GA-SA ...) on a client document",
          pt == "SBS Modified Bitumen &amp; Standing-Seam Metal &amp; TPO Single-Ply Roofing" and not re.search(r"[A-Z]{3,}-\d", pt), pt)
    miss = [k for g in ("mat_sf", "mat_unit") for k in E.RATES[g] if k not in ML.SPEC]
    check("R7 every priced material has a supplier-facing name on the Material List / RFQ (no raw engine keys)", not miss, str(miss))


def test_v118_unit():
    """v1.18 (Tuesday readiness): Bid vs Company Actual sheet + knowledge library."""
    import tempfile, os, runpy, actual_compare as AC, kb as KB
    check("A18-1 scopes parse (metal / roofing, Company synonyms SMR/SBS, $ and commas); unknown scope refused",
          AC.parse_scopes("SMR=$512,000, sbs=233500") == {"metal": 512000.0, "roofing": 233500.0})
    try:
        AC.parse_scopes("deck=1"); bad = False
    except ValueError:
        bad = True
    check("A18-2 an unknown scope name is refused, never guessed", bad)
    check("A18-3 verdict bands = AACE 18R-97 Class 1 (+/-3% match; -10%..+15% in range; else investigate)",
          AC.verdict(-2.9)[0] == "Match" and AC.verdict(-3.9)[0] == "Within bid-estimate range"
          and AC.verdict(14.9)[0] == "Within bid-estimate range" and AC.verdict(-10.1)[0] == "Investigate"
          and AC.verdict(15.1)[0] == "Investigate")
    ppy = HERE / "projects" / "TEST-SYNTH-RUN" / "project.py"
    ns = runpy.run_path(str(ppy))
    p = E.estimate(ns["JOB"])["price"]
    A = AC.analyse(ns, p * 1.05)
    check("A18-4 gap and % are engine-computed to the cent (engine price vs actual)",
          abs(A["gap"] - (p - p * 1.05)) < 0.01 and abs(A["pct"] - (p / (p * 1.05) - 1) * 100) < 1e-9, str(A["pct"]))
    lib = Path(tempfile.mkdtemp())
    import pymupdf
    doc = pymupdf.open(); pg = doc.new_page(); pg.insert_text((72, 72), "Tapered insulation crickets at 1/2 inch per foot slope.")
    pg = doc.new_page(); pg.insert_text((72, 72), "Coping shall be 24 gauge galvalume with cleats.")
    f = lib / "src.pdf"; doc.save(str(f))
    L = lib / "lib"
    r1 = KB.ingest(f, title="QA Manual", kind="manual", lib=L); r2 = KB.ingest(f, lib=L)
    hits = KB.search("coping cleats", lib=L)
    check("A18-5 knowledge library: ingest pages, refuse duplicates, search cites title + page",
          r1[0]["status"] == "added" and r2[0]["status"] == "already in library" and hits and hits[0]["p"] == 2
          and hits[0]["title"] == "QA Manual" and (L / "CATALOG.md").exists(), str(hits[:1]))


def test_v118_build():
    """v1.18: Bid vs Actual sheet renders in the house design without overflow."""
    import tempfile, subprocess, actual_compare as AC
    out = Path(tempfile.mkdtemp())
    ppy = HERE / "projects" / "TEST-SYNTH-RUN" / "project.py"
    r = AC.build(str(ppy), str(out), 1_100_000, {"roofing": 1_100_000})
    txt = subprocess.run(["pdftotext", str(r["pdf"]), "-"], capture_output=True, text=True).stdout
    check("A18-6 Bid vs Actual PDF: one page, INTERNAL, verdict + AACE source printed, no overflow",
          not r["overflow"] and "INTERNAL" in txt.upper() and "AACE" in txt and r["A"]["verdict"] in txt, str(r["overflow"]))


def test_v119_build():
    """v1.19: AI Justification report + unified bid package."""
    import tempfile, subprocess, shutil, justification as JU, package as PK, pymupdf
    ppy = HERE / "projects" / "TEST-SYNTH-RUN" / "project.py"
    out = Path(tempfile.mkdtemp())
    r = JU.build(str(ppy), str(out))
    A = r["A"]; est = A["est"]; m = A["markup"]
    txt = subprocess.run(["pdftotext", str(r["pdf"]), "-"], capture_output=True, text=True).stdout
    check("J1 AI Justification: every takeoff value of the job is listed (C) and every priced line (E), none dropped",
          len(A["q"]) == sum(1 for s_ in A["T"]["sections"] for v in s_.values() if isinstance(v, dict) and "basis" in v)
          and len(A["lines"]) == len(est["lines"]), f'{len(A["q"])} q, {len(A["lines"])} lines')
    check("J2 lines in E sum to the direct cost to the cent; the markup chain in G reconciles to the bid",
          abs(sum(x["amt"] for x in A["lines"]) - est["direct"]) < 0.02
          and (m["ohp"] is None or abs(m["selling"] + est["bond"] - est["price_raw"]) < 0.02) and "reconciles to the cent" in txt.lower())
    check("J3 every rate the job used is listed with a status (Company / starter / AWAITING Company DATA) and its source text",
          {x["key"] for x in A["rates"]} == set(est["rate_keys"]) and all(x["status"] and x["src"] for x in A["rates"]))
    check("J4 every allowance / assumed value appears in D with the rule that made it",
          all(any(d_["roof"] == q["roof"] and d_["field"] == q["field"] for d_ in A["dec"]) for q in A["q"]
              if q["basis"] in ("allowance", "assumed")))
    check("J5 justification PDF: paginated with page X of N, INTERNAL, no overflow",
          not r["overflow"] and "INTERNAL" in txt.upper() and f"1 of {r['pages']}" in txt, str(r["overflow"]))
    rel = Path(tempfile.mkdtemp())
    for f in out.glob("*.pdf"):
        shutil.copy(f, rel / f.name)
    shutil.copy(r["pdf"], rel / "EST-Bid-QA.pdf")   # stand-in client bid for the merge test
    pk = PK.build(str(rel), str(ppy))
    doc = pymupdf.open(str(pk["pdf"]))
    toc = doc.get_toc()
    check("PK1 bid package: cover + every sheet copied page for page, bookmarks match the contents",
          pk["pages"] == 1 + sum(n for _, _, _, n in pk["items"]) and len(toc) == 1 + len(pk["items"])
          and all(t[2] == it[2] for t, it in zip(toc[1:], pk["items"])) and not pk["overflow"], str(toc))
    import zipfile
    names = zipfile.ZipFile(PK.make_zip(str(rel), "QA")).namelist()
    check("PK2 job zip: client bid alone in '1 - SEND TO CLIENT', the one-PDF package, and every sheet numbered in '3 - SHEETS'",
          names[0].startswith("1 - SEND TO CLIENT/") and len([n for n in names if n.startswith("1 - ")]) == 1
          and any(n.startswith("2 - BID PACKAGE") for n in names)
          and len([n for n in names if n.startswith("3 - SHEETS/") and n.endswith(".pdf")]) == len(pk["items"]), str(names))


def test_v120_unit():
    """v1.20: bid page 3 roof overview - price by roof sums to the bid, design basis only from read values."""
    import autobid as AB, doctor
    miss = [n for n, ok, _, need in doctor.checks() if need and not ok]
    check("D1 doctor: every requirement a job needs is present (logo, fonts, Chrome, OCR, packages); engine version set",
          not miss and E.ENGINE_VERSION and E.ENGINE_VERSION in __import__("takeoff_run").VERSION, str(miss))
    ns = runpy.run_path(str(HERE / "projects" / "TEST-SYNTH-RUN" / "project.py"))
    est = E.estimate(ns["JOB"])
    o = AB.roof_overview(ns["TAKEOFF"], ns["JOB"], est)
    tot = sum(float(a[4].replace("$", "").replace(",", "")) for a in o["areas"])
    check("O1 price by roof area: one row per roof, adds up to the base bid exactly; subtotals (if any) add up too",
          len(o["areas"]) == len(ns["JOB"]["sections"]) and abs(tot - est["price"]) < 0.5
          and (not o["subtotals"] or abs(sum(float(b.replace("$", "").replace(",", "")) for _, b in o["subtotals"]) - est["price"]) < 1.5),
          f"{tot} vs {est['price']}")
    check("O2 design basis: every row names the sheet / spec it was read from (or says measured); no engine keys",
          all(c and ("sheet" in c or "spec" in c or "measured" in c) for _, _, c in o["basis"])
          and not any(re.search(r"[A-Z]{3,}-\d", a[1]) for a in o["areas"]), str(o["basis"]))


def test_v124_unit():
    """engine 1.24: sourced bid facts fill their [TBD]s (and only those); no double fastener line on LWIC; no unsourced rate."""
    import tempfile, json as _j, takeoff_run as TR, autobid as AB, justification as JU
    d = Path(tempfile.mkdtemp())
    (d / "takeoff_map.json").write_text("{}")
    (d / "bid_facts.json").write_text(_j.dumps({"client_name": {"value": "GC X"}}))
    try:
        TR.load_bid_facts(str(d / "takeoff_map.json")); bad = False
    except TR.TakeoffError:
        bad = True
    check("V1 bid fact without a source document is refused", bad)
    (d / "bid_facts.json").write_text(_j.dumps({"client_name": {"value": "GC X & Sons", "source": "ITB p.1"},
                                                "payment_terms": {"value": "net 30", "source": "ITB p.2"}}))
    F = TR.load_bid_facts(str(d / "takeoff_map.json"))
    T = {"name": "QA", "sections": [], "job": {}, "rfis": [], "files": [], "source_check": {"values": 0}, "bid_facts": F,
         "estimator_inputs": {}}
    J = {"sections": [{"name": "R1", "plan_sf": 1000, "system": "TPO-60-MF"}]}
    BID, PM = AB.auto_bid_pm(T, J, "QA")
    pay = AB.make_payments_fn(T)(1000)
    check("V2 sourced facts fill the bid; facts not given stay [TBD]",
          BID["client_name"] == "GC X &amp; Sons" and "[CLIENT ADDRESS TBD]" == BID["client_addr"]
          and "net 30" in BID["pay_summary"] and pay[0][1] == "Net 30" and "[SITE ADDRESS TBD]" in BID["site"],
          str((BID["client_name"], BID["pay_summary"], pay[0])))
    base = {"name": "L", "plan_sf": 5000, "system": "SBS-2PLY", "lwic": True}
    e1 = E.estimate({"sections": [base]}); e2 = E.estimate({"sections": [dict(base, lwic=False)]})
    f1 = [l for l in e1["lines"] if "fasteners plates" in l[1]]; f2 = [l for l in e2["lines"] if "fasteners plates" in l[1]]
    check("V3 LWIC roof: base sheet priced once (Zonotite fasteners), no second fastener line; non-LWIC keeps it",
          (not f1 and bool(f2) and any("into LWIC" in l[1] for l in e1["lines"]))
          if "lwic_base_fasteners" in E.RATES["mat_sf"] else bool(f2), f"{len(f1)} / {len(f2)}")
    ks = set()
    for k in list(E.RATES):
        v = E.RATES[k]
        ks |= {f"{k}.{x}" for x in v} if isinstance(v, dict) else {k}
    used = set(e1.get("rate_keys") or []) | set(e2.get("rate_keys") or [])
    check("V4 every rate the estimate uses has a recorded source (Company or starter, never none)",
          all(JU.rate_status(k)[0] != "NO SOURCE" for k in used), str([k for k in used if JU.rate_status(k)[0] == "NO SOURCE"]))


def test_v125_unit():
    """engine 1.25: calibration map (every slot, honest status, source doc), intake (refuses unsourced), blank-slot
    fail-safe, service / maintenance / accounting modules to the penny."""
    import copy, json as _j, math, tempfile, calibration_map as CM, service_estimator as SV, job_accounting as JA
    S = CM.slots(); RD = CM.readiness(S)
    check("W1 calibration map covers every roof system and every module; every slot has a status and the document that fills it",
          {r["key"] for r in RD} == set(E.SYSTEMS) | set(CM.MODULES) and all(r["slots"] for r in RD)
          and all(x["status"] in (CM.P_A, CM.STARTER, CM.AWAIT) and x["needs"] for x in S), str(len(S)))
    check("W2 statuses are honest: Company only with a Company source on record; blank slots are AWAITING",
          all((x["key"] in E.CALIBRATED or x["key"].rsplit(".", 1)[0] in E.CALIBRATED) for x in S if x["status"] == CM.P_A)
          and all(x["status"] == CM.AWAIT for x in S if x["value"] is None))
    bad = []
    for x in ({"key": "mat_sf.tpo_60", "value": 1.1}, {"key": "mat_sf.tpo_60", "value": 1.1, "source": "x"},
              {"key": "mat_sf.nope", "value": 1, "source": "Supplier quote 1/1/2027"},
              {"key": "wind_mult", "value": 1, "source": "Supplier quote 1/1/2027"},
              {"key": "mat_sf.tpo_60", "value": -1, "source": "Supplier quote 1/1/2027"}):
        try:
            E.check_intake_entry(x); bad.append(x)
        except E.IntakeError:
            pass
    check("W3 intake refuses: no source, a too-short source, an unknown slot, a structured slot, a negative value", not bad, str(bad))
    d = Path(tempfile.mkdtemp())
    CM.write_xlsx(d / "in.xlsx", S, RD)
    from openpyxl import load_workbook
    wb = load_workbook(d / "in.xlsx"); ws = wb["Slots"]
    hdr = [c.value for c in ws[1]]
    for row in ws.iter_rows(min_row=2):
        if row[0].value == "mat_sf.tpo_60":
            row[hdr.index("Company VALUE")].value = 1.234
            row[hdr.index("SOURCE DOCUMENT (name, date, page/line)")].value = "QA TEST supplier quote, 1/1/2027, line 4"
        if row[0].value == "prod.tpo_mf":
            row[hdr.index("Company VALUE")].value = 30   # no source -> refused
    wb.save(d / "in.xlsx")
    (d / "log.md").write_text("")
    ap, rf = CM.apply_xlsx(d / "in.xlsx", intake=d / "intake.json", log=d / "log.md")
    R2 = copy.deepcopy(E.RATES)
    before = dict(E.CAL_SOURCES), set(E.CALIBRATED)
    done = E.apply_intake(d / "intake.json", R2)
    ok4 = (ap and ap[0][0] == "mat_sf.tpo_60" and [k for k, _ in rf] == ["prod.tpo_mf"] and R2["mat_sf"]["tpo_60"] == 1.234
           and "QA TEST supplier quote" in E.CAL_SOURCES["mat_sf.tpo_60"] and "mat_sf.tpo_60" in (d / "log.md").read_text()
           and E.RATES["mat_sf"]["tpo_60"] != 1.234 and done == ["mat_sf.tpo_60"])
    E.CAL_SOURCES.clear(); E.CAL_SOURCES.update(before[0]); E.CALIBRATED.clear(); E.CALIBRATED.update(before[1])
    check("W4 workbook round trip: a filled row with a source becomes Company (value + source + log row); a row without one is refused",
          ok4, str((ap, rf)))
    call = {"name": "QA leak", "labor": [("Leak repair", 2, 1.5)], "materials": [("Sealant", 2, "tube", 9.5, "QA receipt 1/1")]}
    r0 = SV.price_service_call(call)
    check("W5 service call with blank Company slots: AWAITING Company DATA, no total, each blocking slot named with its document",
          r0["status"] == "AWAITING Company DATA" and r0["total"] is None and len(r0["awaiting"]) == 5
          and all(a["fill_from"] for a in r0["awaiting"]))
    RT = copy.deepcopy(E.RATES)
    RT["service"].update(labor_rate_hr=80.0, min_hours=4.0, trip_charge=95.0, material_markup_pct=0.25,
                         after_hours_mult=1.5, minimum_ticket=450.0)   # QA test values only (not Company numbers)
    r1 = SV.price_service_call(call, RT)
    exp = max(3 * 80 + 1 * 80 + 2 * round(9.5 * 1.25, 2) + 95, 450.0)   # $438.76 -> minimum invoice $450 applies
    check("W6 service call math to the penny: crew-hours, minimum-hour top-up, marked-up materials, trip, minimum invoice, round up to $100",
          r1["status"] == "PRICED" and abs(r1["subtotal"] - exp) < 0.005 and r1["total"] == math.ceil(exp / 100) * 100
          and abs(sum(l[5] for l in r1["lines"]) - r1["subtotal"]) < 0.005, str(r1.get("subtotal")))
    nos = SV.price_service_call({"labor": [("x", 1, 1)], "materials": [("Sealant", 1, "ea", 5, "")]}, RT)
    check("W7 a service material without its price source is refused", nos["status"] == "MATERIAL SOURCE MISSING")
    RT["maintenance"].update(labor_rate_hr=70.0, inspect_sf_per_hr=10000.0, min_hours_visit=2.0, drain_clean_mh=0.25,
                             report_fee=150.0, repair_allowance=200.0, visits_per_year=2, escalation_pct=0.03)
    m0 = SV.price_maintenance({"roof_sf": 40000, "drains": 8, "years": 3})
    m1 = SV.price_maintenance({"roof_sf": 40000, "drains": 8, "years": 3}, RT)
    v = (40000 / 10000 + 8 * 0.25) * 70 + 150 + 200
    check("W8 maintenance: blank -> AWAITING; priced -> per visit, x visits, escalation per year, each year rounded up to $100",
          m0["status"] == "AWAITING Company DATA" and m1["status"] == "PRICED" and abs(m1["per_visit"] - v) < 0.005
          and [y["price"] for y in m1["years"]] == [math.ceil(round(v * 2 * 1.03 ** i, 2) / 100) * 100 for i in range(3)],
          str(m1.get("years")))
    w = JA.wip_schedule([{"job": "A", "contract": 800000, "change_orders": 8500, "est_total_cost": 623515.07,
                          "cost_to_date": 311757.54, "billed_to_date": 450000},
                         {"job": "B", "contract": 100000, "est_total_cost": 105000, "cost_to_date": 52500, "billed_to_date": 40000}])
    a = w["rows"][0]
    check("W9 WIP cost-to-cost: % complete, earned, over/under billing, GP; totals = sum of rows; loss job flagged",
          abs(a["earned"] - round(808500 * 311757.54 / 623515.07, 2)) < 0.01 and abs(a["over_billing"] - (450000 - a["earned"])) < 0.01
          and w["rows"][1]["under_billing"] == 10000.0 and len(w["flags"]) == 1
          and abs(w["totals"]["net_over_under"] - (w["totals"]["billed"] - w["totals"]["earned"])) < 0.01, str(a))
    app = {"job": "A", "app_no": 3, "lines": [("Metal roofing", 537619.0, 0.5, 20000.0), ("SBS roofing", 270881.0, 0.25, 0.0)],
           "previous_certificates": 150000.0}
    p0 = JA.pay_app(app)
    p1 = JA.pay_app(dict(app, retainage_pct=0.10, retainage_on_stored_pct=0.10))
    done_ = round(537619 * 0.5, 2) + round(270881 * 0.25, 2)
    check("W10 pay app: blank retainage -> AWAITING, no amount due; with the contract's % -> G702 math to the cent",
          p0["status"] == "AWAITING Company DATA" and p0["current_due"] is None and p1["status"] == "PRICED"
          and abs(p1["retainage"] - E._r(done_ * 0.10 + 2000)) < 0.005
          and abs(p1["current_due"] - (done_ + 20000 - p1["retainage"] - 150000)) < 0.01, str(p1.get("current_due")))


def test_v123_build():
    """engine 1.23: a scanned plan set (raster only) goes through new_job and is released - the drawing check reads it by OCR."""
    import tempfile, shutil, subprocess, new_job as NJ
    out = Path(tempfile.mkdtemp())
    R = NJ.run([str(HERE / "projects" / "TEST-SYNTH" / "plans" / "R-101-scanned.pdf")], "QA scanned set", slug="QA-SCAN",
               out=str(out / "rel"))
    shutil.rmtree(R.get("job_dir", "/nonexistent"), ignore_errors=True)
    rep = next((out / "rel").glob("EST-Mismatch-Report-*.pdf"), None)
    txt = subprocess.run(["pdftotext", str(rep), "-"], capture_output=True, text=True).stdout if rep else ""
    check("S1 scanned plan set: released; drawing check confirms the areas from the printed tags read by OCR (not measured)",
          R["status"] == "RELEASED" and "printed tag read by OCR" in txt and R.get("engine") == E.ENGINE_VERSION, str(R.get("status")))


def test_v126_unit():
    """engine 1.26: every line knows every rate that priced it; non-Company dollars counted on material AND labor; one status
    vocabulary on every sheet; penny audit arithmetic."""
    import calibration_map as CM, actual_compare as AC, penny_audit as PA
    job = jobs()["SAMPLE"] if "SAMPLE" in jobs() else next(iter(jobs().values()))
    e = E.estimate(job)
    lk = e["line_keys"]
    lab = [i for i, l in enumerate(e["lines"]) if l[0] == "Labor"]
    check("Y1 every labor line records its labor rate AND the production / detail / scope key that sized it",
          lab and all(any(k.startswith(("prod.", "detail_mh", "scope_costs", "rake", "wind")) for k in lk[i]) for i in lab),
          [e["lines"][i][1] for i in lab if not any(k.startswith(("prod.", "detail_mh", "scope_costs")) for k in lk[i])][:3])
    sa = {"name": "SA", "plan_sf": 10000, "system": "SSMR-24GA-SA", "slope": 3}
    j2 = {**job, "sections": [sa]}
    e2 = E.estimate(j2)
    NP = CM.non_pa(e2)
    inst = [l for l in e2["lines"] if "underlayment install" in l[1]]
    check("Y2 a labor line sized by an awaiting production rate (prod.underlayment_sa) counts as not-Company - material and labor",
          inst and any(n == inst[0][1] for n, _ in NP[CM.AWAIT]["lines"]) and "prod.underlayment_sa" in NP[CM.AWAIT]["keys"],
          NP[CM.AWAIT]["keys"])
    tot, items = AC.seed_dollars(e2)
    check("Y3 Bid vs Actual non-Company dollars = sum of every flagged line (to the cent)",
          abs(tot - sum(o["total"] for o in NP.values())) < 0.005
          and abs(tot - sum(l[5] for i, l in enumerate(e2["lines"]) if CM.line_status(e2, i)[0] != CM.P_A)) < 0.005, tot)
    check("Y4 one vocabulary: disclosure names each class and its dollars; no 'SEED (public)' wording left on Company jobs",
          "awaiting Company data" in CM.disclosure(e2) and "SEED (public)" not in CM.disclosure(e2)
          and all("still SEED" not in (HERE / f).read_text() for f in ("dashboard.py", "build_project.py",
                                                                       "pm_summary_template.py")))
    check("Y5 penny audit integer-cent arithmetic: half-up cents, no float drift (0.005 -> 1, 2.675 -> 268, 1.005 -> 101)",
          PA._c(0.005) == 1 and PA._c(2.675) == 268 and PA._c(1.005) == 101 and PA._c(-0.0) == 0)
    import source_audit as SA
    rows = SA.audit()
    check("Y7 rate source audit: every Company rate recomputed from its document figures and found in the company's package (0 FAIL)",
          (rows or not E.CAL_SOURCES) and not [r for r in rows if r["status"] == "FAIL"]
          and {r["key"].split(".")[0] if r["key"].startswith("schedule_crew.") else r["key"] for r in rows} == set(E.CAL_SOURCES),
          [(r["key"], r["why"]) for r in rows if r["status"] == "FAIL"][:3])
    import autobid
    check("Y6 client bid wording: no 'markup' on the SOV note", "markup" not in (HERE / "autobid.py").read_text().split(
          '"pay_note"')[1].split("\n")[0])


def test_v129_unit():
    """engine 1.29 (surprise-job drill): reverse trace reads the takeoff's own annotations correctly, refuses a tampered
    release, and roofs never share a name."""
    import reverse_trace as RT, takeoff_run as TR, tempfile, shutil
    pp = [RT.printed_part(x) for x in ("RD TYP. 6 (printed count, symbols not drawn) [medium]",
                                        "symbol = legend 'RTU ON CURB' (1-part, 16x12 pt) [high]",
                                        "ROOF HATCH (hatch flashed as a curb) (printed tag) [medium]", "equipment tag EF-1",
                                        'OVER 6" POLYISO RIGID INSULATION (R-36) AND')]
    check("Z10 reverse trace looks for the words printed on the sheet, not the takeoff's notes about them",
          pp == ["RD TYP. 6", "RTU ON CURB", "ROOF HATCH", "EF-1", 'OVER 6" POLYISO RIGID INSULATION (R-36) AND'], pp)
    j = {"sections": [{"name": "Roof A", "plan_sf": 1000, "system": "TPO-60-FA"},
                      {"name": "Roof A", "plan_sf": 2000, "system": "TPO-60-FA"}]}
    er = TR.validate_job(j)
    check("Z11 two roofs with the same name are refused before pricing (lines are matched to roofs by name)",
          any("share a name" in x for x in er), er)


def test_v130_unit():
    """engine 1.30 audit pass 3: every priced item has an order unit; bad inputs (duplicate, empty, encrypted, corrupt
    PDF, no scale, no roof plan) are named, never priced twice or silently dropped."""
    import material_list as ML, new_job as NJ, takeoff_run as TR, tempfile, shutil, pymupdf
    ks = [f"mat_unit.{k}" for k in E.RATES["mat_unit"]] + [f"mat_sf.{k}" for k in E.RATES["mat_sf"] if k != "tapered_premium"]
    miss = [k for k in ks if k not in ML.PACKS and k not in ML.COVERAGE]
    check("Z19 every priced material key says how it is ordered (pack or coverage note)", not miss, miss)
    d = Path(tempfile.mkdtemp())
    src = HERE / "projects" / "TEST-SYNTH" / "plans" / "R-102-synthetic-symbols.pdf"
    shutil.copy(src, d / "a.pdf"); shutil.copy(src, d / "a (1).pdf")
    (d / "empty.pdf").write_bytes(b""); (d / "junk.pdf").write_bytes(b"%PDF-1.4 garbage")
    e = pymupdf.open(); e.new_page(); e.save(str(d / "enc.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    ok, bad, _ = NJ.check_pdfs([d / f for f in ("a.pdf", "a (1).pdf", "empty.pdf", "junk.pdf", "enc.pdf")])
    why = dict(bad)
    check("Z20 bad files are skipped and named: same file twice read once, empty / corrupt / password-protected PDFs",
          [Path(p).name for p in ok] == ["a.pdf"] and "duplicate of a.pdf" in why.get("a (1).pdf", "")
          and why.get("enc.pdf") == "password-protected" and "cannot be opened" in why.get("empty.pdf", "")
          and "cannot be opened" in why.get("junk.pdf", ""), bad)
    ns = pymupdf.open(str(src))
    for pg in ns:
        for r in pg.search_for("SCALE"):
            pg.add_redact_annot(pymupdf.Rect(r.x0, r.y0, r.x1 + 300, r.y1))
        pg.apply_redactions(images=0, graphics=0)
    ns.save(str(d / "noscale.pdf"))
    T, _ = TR.run([str(d / "noscale.pdf")], "QA no scale", slug="QA-NOSCALE", out_dir=str(d / "ns"), auto=True)
    cnt = {s["name"]: (s.get("drain") or {}).get("value") for s in T["sections"]}
    check("Z21 plan with no printed scale: symbols still counted per roof, lengths not measured, an RFI asks for the scale",
          all(cnt.values()) and len(cnt) == 2 and any("No drawing scale printed" in str(r) for r in T.get("rfis", []))
          and not any("edge_lf" in s and (s["edge_lf"] or {}).get("basis") == "geometry" for s in T["sections"]), cnt)
    dp = pymupdf.open(); pg = dp.new_page(width=2592, height=1728)
    pg.insert_text((100, 100), "ROOF DETAILS  SHEET A501   SCALE: 1\" = 1'-0\"", fontsize=24); dp.save(str(d / "details.pdf"))
    R = NJ.run([str(d / "details.pdf")], "QA no plan", slug="QA-NOPLAN", out=str(d / "out"))
    check("Z22 drawings with no roof plan stop with NO ROOF PLAN (ask for the plan), not a map request",
          R["status"] == "NO ROOF PLAN", R.get("status"))
    shutil.rmtree(Path(R.get("job_dir", "/nonexistent")), ignore_errors=True)
    shutil.rmtree(d, ignore_errors=True)


def test_v131_unit():
    """engine 1.31: placeholder logic that Company data drops into - blind tests, rates from several jobs, suppliers,
    company facts, map draft."""
    import blind_test as BT, calibration_map as CM, rfq as RQ, proposal_template as PT, map_assist as MA
    import tempfile, openpyxl
    d = Path(tempfile.mkdtemp())
    t = dict(BT.TEMPLATE)
    check("Z25 blind test refuses a job without the company's price and its source document (never guessed); the calibration job = NOT BLIND",
          any("actual" in w for w in BT.check(t)) and any("actual_source" in w for w in BT.check(t))
          and not BT.not_blind({"name": "Sample Warehouse", "slug": "OW-1"}))
    rows = [{"status": "RELEASED", "label": "BLIND", "pct": -4.0}, {"status": "RELEASED", "label": "BLIND", "pct": 2.0},
            {"status": "RELEASED", "label": "NOT BLIND", "pct": -2.6}, {"status": "RELEASED", "label": "TEST", "pct": 0.1}]
    S = BT.summary(rows)
    check("Z26 blind summary scores BLIND jobs only: mean -1.0%, mean |gap| 3.0%, 2 of 2 inside AACE",
          (S["scored"], S["mean_pct"], S["mean_abs_pct"], S["in_aace"]) == (2, -1.0, 3.0, 2), S)
    def fill(val, src):
        wb = openpyxl.load_workbook(str(HERE / "Calibration-Intake.xlsx")); ws = wb["Slots"]
        ix = {h: i for i, h in enumerate(c.value for c in ws[1])}
        for row in ws.iter_rows(min_row=2):
            if row[ix["Slot (engine key)"]].value == "mat_unit.drain":
                row[ix["Company VALUE"]].value = val; row[ix["SOURCE DOCUMENT (name, date, page/line)"]].value = src
        p = d / "x.xlsx"; wb.save(str(p)); return p
    CM.apply_xlsx(fill(100, "QA job A estimate p.3"), intake=d / "i.json", log=d / "l.md")
    a = json.loads((d / "i.json").read_text())[0]
    CM.apply_xlsx(fill(110, "QA job B estimate p.7"), intake=d / "i.json", log=d / "l.md")
    b = json.loads((d / "i.json").read_text())[0]
    CM.apply_xlsx(fill(104, "QA job B estimate p.7"), intake=d / "i.json", log=d / "l.md")
    c = json.loads((d / "i.json").read_text())[0]
    check("Z27 a rate from several jobs = median of every sourced job; a corrected row replaces its own job",
          (a["value"], len(a["obs"]), b["value"], len(b["obs"]), c["value"], len(c["obs"])) == (100.0, 1, 105.0, 2, 102.0, 2),
          (a["value"], b["value"], c["value"]))
    (d / "s.json").write_text(json.dumps(RQ.SUPPLIER_TEMPLATE + [{"name": "QA Supply Co", "contact": "Pat", "source": "QA - confirmed by Company purchasing 2026-12-11"},
                                                                  {"name": "No Source Inc", "source": ""}]))
    check("Z28 supplier list: only named, sourced suppliers address the RFQ (template + unsourced rows ignored)",
          [x["name"] for x in RQ.suppliers(d / "s.json")] == ["QA Supply Co"] and RQ.suppliers(d / "none.json") == [])
    (d / "f.json").write_text(json.dumps([{"token": "[YEARS IN BUSINESS TBD]", "value": "25", "source": "QA: Company company profile p.1"},
                                          {"token": "[REFERENCE PROJECTS TBD]", "value": "X", "source": ""},
                                          {"token": "[MADE UP TBD]", "value": "Y", "source": "some document 2026"}]))
    ok, bad = PT.company_facts(d / "f.json")
    cr = dict(PT.credentials(d / "f.json"))
    check("Z29 company facts: a sourced value fills its [TBD] on the bid; no source or unknown token refused; default bid unchanged",
          list(ok) == ["[YEARS IN BUSINESS TBD]"] and len(bad) == 2 and cr["Experience"].startswith("25 years")
          and "[REFERENCE PROJECTS TBD]" in cr["Experience"] and "[YEARS IN BUSINESS TBD]" in dict(PT.credentials())["Experience"])
    sk = {"sections": [{"name": "R1", "fields": {"plan_sf": {"shape": {"sheet": "A1", "ids": ["7"]}}, "system": {"rfi": "x"}, "deck": {"rfi": "x"}}},
                       {"name": "R2", "fields": {"plan_sf": {"shape": {"sheet": "A2", "ids": ["9"]}}, "system": {"rfi": "x"}, "deck": {"rfi": "x"}}}]}
    dm, n = MA.draft(sk, {"A1": {"system": ["NEW 60 MIL TPO FULLY ADHERED"], "deck": ["STEEL DECK"]},
                          "A2": {"system": ["STANDING SEAM 24 GA", "SBS MODIFIED BITUMEN"]}})
    sc = MA.score(dm, {"sections": [{"name": "A", "fields": {"plan_sf": {"shape": {"sheet": "A1", "ids": ["7"]}}, "system": {"label": "TPO-60-FA"}}},
                                    {"name": "B", "fields": {"plan_sf": {"shape": {"sheet": "A3", "ids": ["1"]}}}}]})
    check("Z30 map draft fills a system only where the sheet names one (pointer + evidence), lists the choices otherwise; scored vs a confirmed map",
          n == 2 and dm["_draft"] and dm["sections"][0]["fields"]["system"]["label"] == "TPO-60-FA"
          and "several systems" in dm["sections"][1]["fields"]["system"]["rfi"]
          and (sc["outline_found"], sc["system_agree"]) == (1, 1), (n, sc["outline_found"], sc["system_agree"]))


def test_v131_build():
    """1.31 front-door drills: no-scale plan releases in one round (drawing check counts symbols); blind-test harness."""
    import new_job as NJ, blind_test as BT, tempfile, shutil, pymupdf
    d = Path(tempfile.mkdtemp())
    src = HERE / "projects" / "TEST-SYNTH" / "plans" / "R-102-synthetic-symbols.pdf"
    ns = pymupdf.open(str(src))
    for pg in ns:
        for r in pg.search_for("SCALE"):
            pg.add_redact_annot(pymupdf.Rect(r.x0, r.y0, r.x1 + 300, r.y1))
        pg.apply_redactions(images=0, graphics=0)
    ns.save(str(d / "noscale.pdf"))
    R = NJ.run([str(d / "noscale.pdf")], "QA no scale", slug="QA-NOSCALE", out=str(d / "out"))
    check("Z31 plan with no printed scale: RELEASED in round 1 (drawing check counts the symbols itself, no quantity questions)",
          R["status"] == "RELEASED" and R.get("rounds") == 1, {k: R.get(k) for k in ("status", "rounds", "unfixable")})
    shutil.rmtree(Path(R.get("job_dir", "/nonexistent")), ignore_errors=True)
    bt = d / "bt"; (bt / "SYN").mkdir(parents=True)
    shutil.copy(src, bt / "SYN" / src.name)
    (bt / "SYN" / "job.json").write_text(json.dumps({"name": "QA synthetic", "slug": "QA-BT-SYN", "inputs": [src.name],
                                                    "actual": 900000, "actual_source": "TEST - synthetic price", "test": True}))
    BT.main(["--template", str(bt)])
    BT.main([str(bt)])
    J = json.loads((bt / "RESULTS" / "blind_test.json").read_text())
    r = {x["folder"]: x for x in J["rows"]}
    check("Z32 blind-test harness: synthetic job RELEASED + gap re-derived from the two prices to 0.01%; template refused; TEST not scored",
          r["SYN"]["status"] == "RELEASED" and r["SYN"].get("recheck") is True and r["TEMPLATE"]["status"] == "REFUSED"
          and J["summary"]["scored"] == 0, {k: (v.get("status"), v.get("recheck")) for k, v in r.items()})
    for x in J["rows"]:
        shutil.rmtree(projects_root() / str(x.get("slug")), ignore_errors=True)
    shutil.rmtree(d, ignore_errors=True)


def test_v129_build():
    """1.29: surprise-job drill through the front door - every other plan set releases with the reverse trace passing;
    a tampered release fails the trace."""
    import new_job as NJ, reverse_trace as RT, tempfile, shutil, json as _j
    P = HERE / "projects" / "TEST-SYNTH" / "plans"
    res = {}
    for slug, files in (("QA-DRILL-SCAN", ["R-101-scanned.pdf"]),
                        ("QA-DRILL-TWO", ["R-102-synthetic-symbols.pdf", "R-101-synthetic-roof-plan.pdf"])):
        tmp = Path(tempfile.mkdtemp())
        R = NJ.run([str(P / f) for f in files], f"QA drill {slug}", slug=slug, out=str(tmp / "BID"))
        res[slug] = (R, tmp)
        check(f"Z12 surprise drill {slug}: RELEASED with the reverse trace and the penny audit passing, trace sheet in the package",
              R["status"] == "RELEASED" and R.get("trace") and R["trace"].split("/")[0] == R["trace"].split("/")[1]
              and any(f.startswith("INTERNAL-Reverse-Trace-") for f in R.get("files", [])),
              {k: R.get(k) for k in ("status", "trace", "audit", "unfixable", "error")})
    import pymupdf as _pm   # 1.31a standing rule: every bid shows the roof plan pulled from the drawings
    for slug, want in (("QA-DRILL-SCAN", "printed area tag"), ("QA-DRILL-TWO", "sheets R-101, R-102")):
        R_, tmp_ = res[slug]
        b_ = next((tmp_ / "BID").glob("EST-Bid-*.pdf"), None)
        pg = next((p for p in _pm.open(str(b_)) if "PRICE BREAKDOWN" in p.get_text().upper()), None) if b_ else None
        check(f"Z34 {slug}: bid page 3 shows the roof plan pulled from the drawings ({want})",
              pg is not None and len(pg.get_images()) >= 2 and want in " ".join(pg.get_text().split()),
              pg is not None and " ".join(pg.get_text().split())[:160])
    R, tmp = res["QA-DRILL-TWO"]
    if R["status"] == "RELEASED":
        T = _j.loads((tmp / "BID" / "project" / "takeoff.json").read_text())
        names = [s["name"] for s in T["sections"]]
        check("Z13 two buildings that both print ROOF AREA A / B get their sheet number in the roof name (no double count)",
              sorted(names) == ["R-101 Roof A", "R-101 Roof B", "R-102 Roof A", "R-102 Roof B"], names)
        bad = Path(tempfile.mkdtemp()) / "BID"
        shutil.copytree(tmp / "BID", bad)
        tj = bad / "project" / "takeoff.json"
        T["sections"][0]["slope"]["sources"][0]["evidence"] = "9 IN 12 SLOPE AS DRAWN"
        tj.write_text(_j.dumps(T))
        rt = RT.trace(bad)
        check("Z14 reverse trace refuses a release whose takeoff cites text that is not on the drawing",
              any(r["layer"] == "L5" for r in rt["fails"]), [r["check"][:50] for r in rt["fails"]])
        shutil.rmtree(bad.parent, ignore_errors=True)
    for R, tmp in res.values():
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(Path(R.get("job_dir", "/nonexistent")), ignore_errors=True)


def test_v22_unit():
    """v2.2 overnight audit (Gaizka 2026-12-18): system stress, job-cost size rule, scope x category breakdown,
    client RFI wording, bid timeline, PM RFI log, confidential gate, release diff."""
    import system_stress as SS, confidential_gate as CG, autobid as AB, release_diff as RD, tempfile
    r = SS.run()
    check("V22-1 system stress: every roof system x 8 job shapes + mixed jobs priced to the cent (SOV, roll-up, lines, monotonic)",
          r["hard_fails"] == 0 and len(r["systems"]) == len(E.SYSTEMS), f"{r['hard_fails']} hard fails")
    import copy as _copy
    Rs = _copy.deepcopy(E.RATES)
    Rs["scope_cost_scaling"] = {"anchor_sq": {"metal": 300.0, "roofing": 100.0}, "band": (0.65, 1.50), "floor": 0.25,
                                "ceiling": 3.0, "fixed_items": ("Setup labor", "Engineering", "shop drawings")}
    f1, _ = E.scope_cost_factor("roofing", 100.0, Rs); f2, _ = E.scope_cost_factor("roofing", 15.0, Rs)
    f3, _ = E.scope_cost_factor("metal", 300.0 * 10, Rs)
    check("V22-2 job-cost size rule (synthetic config): 1.0 at the calibration size, floor 0.25 small, square root above the band (ceiling 3.0); judgment key flagged seed",
          f1 == 1.0 and f2 == 0.25 and f3 == round(min(3.0, (10 / 1.5) ** 0.5), 4) and "scope_cost_scaling" not in E.CALIBRATED
          and "scope_cost_scaling" in E.SEED_SOURCES, (f1, f2, f3))
    check("V22-3 kit: no company scope costs shipped -> the size rule is dormant (factor 1.0) until calibrated",
          E.scope_cost_factor("roofing", 15.0)[0] == 1.0 and "scope_costs" not in E.RATES)
    for nm, j in jobs().items():
        e_ = E.estimate(j)
        cm = E.cost_matrix(e_, j)
        cells = sum(round(r_[c] * 100) for r_ in cm["rows"] for c in cm["cols"])
        check(f"V22-4 {nm}: scope x category breakdown re-adds to the bid in cents, columns = categories",
              cells == round(e_["price"] * 100) and all(
                  round(sum(r_[c] for r_ in cm["rows"]) * 100) == round(e_["by_category"][c] * 100) for c in e_["by_category"]),
              (cells, e_["price"]))
    lng = ("R4 Low roof: 3 equipment supports counted - no support/pitch-pocket assembly in the estimator yet, "
           "NOT priced (confirm support type)")
    outs = [AB._short(lng, n) for n in (60, 85, 92)] + [AB._short("Roof pitch: priced at the printed pitches 6/12 stacks "
                                                                 "(A522 ridge at grid D.2) and 3/12 admin (S304); confirm", 70)]
    check("V22-5 client RFI lines: never an ellipsis or an open bracket, keep what is NOT priced, within the length cap",
          all("&hellip;" not in o and o.count("(") == o.count(")") for o in outs) and "NOT priced" in outs[2]
          and all(len(o) <= n for o, n in zip(outs, (60, 85, 92, 70))), outs)
    check("V22-6 confidential gate: positive control caught, neutral text passes; no amount stored in the code",
          CG.selftest() and not re.search(r"8[0-9]{2},?[0-9]00", Path(CG.__file__).read_text().split("FINGERPRINTS")[0]))
    d = tempfile.mkdtemp()
    check("V22-7 release diff: a release compared with itself = identical numbers",
          (not Path(EST_DATA + "/projects/CALJOB-LIVE/RELEASE-v2.1").exists())
          or RD.diff(RD.load(EST_DATA + "/projects/CALJOB-LIVE/RELEASE-v2.1"),
                     RD.load(EST_DATA + "/projects/CALJOB-LIVE/RELEASE-v2.1"))["numbers_identical"])
    import pm_summary_template as PMT, proposal_template as PT
    check("V22-8 bid timeline + PM RFI log renderers present (page 4 timeline, PM page 4 log)",
          hasattr(PT, "_timeline") and "rfi_log" in Path(PMT.__file__).read_text())



def _run(fn):
    """Kit: a crashing test group is recorded as one FAIL (with the error) instead of stopping the suite."""
    try:
        fn()
    except Exception as e:   # noqa: BLE001
        import traceback
        tb = traceback.extract_tb(e.__traceback__)
        check(f"{fn.__name__} ran without error", False, f"{type(e).__name__}: {e} @ line {tb[-1].lineno} {tb[-1].name}")


if __name__ == "__main__":
    for n, j in jobs().items():
        test_math(n, j)                       # seed model (frozen SEED_RATES, regression kept)
        test_math(n + " [Company]", j, E.RATES)   
        test_material(n, j)
    _run(test_rates)
    _run(test_docs)
    _run(test_rfq)
    _run(test_intake)
    _run(test_takeoff)
    _run(test_assemblies)
    _run(test_finance)
    _run(test_e2e_unit)
    _run(test_v114_unit)
    _run(test_v116_unit)
    _run(test_trace_unit)
    _run(test_v117c_unit)
    _run(test_v118_unit)
    _run(test_v120_unit)
    _run(test_v124_unit)
    _run(test_v125_unit)
    _run(test_v126_unit)
    _run(test_v129_unit)
    _run(test_v130_unit)
    _run(test_v131_unit)
    _run(test_v22_unit)
    _run(test_v23_unit)
    _run(test_v24_unit)
    _run(test_v25_unit)
    if "--build" in sys.argv:
        _run(test_build)
        _run(test_finance_build)
        _run(test_reverse)
        _run(test_autofix_build)
        _run(test_v118_build)
        _run(test_v119_build)
        _run(test_v123_build)
        _run(test_v129_build)
        _run(test_v131_build)
    fails = [r for r in RESULTS if not r[1]]
    for n, ok, d in RESULTS:
        if not ok or "-v" in sys.argv:
            print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if d and not ok else ""))
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
    print("QA SUITE:", "PASS" if not fails else "FAIL")
    sys.exit(1 if fails else 0)
