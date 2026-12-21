"""Oil & gas domain module: piping, tanks, crews, equipment, HSE, permits -> one traceable estimate.

Plugs into kit.core exactly the way roofing_estimator.py plugs into the reference engine:
  takeoff (MTO + tank list, every quantity with its source) -> estimate lines (each with rate keys) -> markup chain
  -> release gates. Unknowns become RFIs, never guesses.

Every rate comes from rates.placeholder.json (PLACEHOLDER / JUDGMENT) until the company overlays its own
numbers (status COMPANY + source document) with --calibration.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

from kit.core import Estimate, Rates, cents, markup_chain, load_json

HERE = Path(__file__).resolve().parent
RATES_FILE = HERE / "rates.placeholder.json"

# ASME B36.10 outside diameters (inches) - standard dimensions, used for coating surface area.
OD_IN = {"2": 2.375, "3": 3.5, "4": 4.5, "6": 6.625, "8": 8.625, "10": 10.75, "12": 12.75}
# butt welds and flanged (bolted) joints each fitting brings into the line
FITTING_JOINTS = {"elbow": (2, 0), "tee": (3, 0), "reducer": (2, 0), "cap": (1, 0), "flange": (1, 1),
                  "valve_gate": (0, 2), "valve_ball": (0, 2), "valve_check": (0, 2)}
CREWS = {"piping": {"foreman": 1, "welder": 2, "fitter": 2, "helper": 2},
         "tank": {"foreman": 1, "welder": 3, "fitter": 2, "helper": 2}}
VALID_ITEMS = {"pipe", *FITTING_JOINTS}


class TakeoffError(ValueError):
    pass


def load_rates(calibration: str | None = None) -> Rates:
    R = Rates(load_json(RATES_FILE), "oil_gas")
    if calibration:
        R.overlay(calibration)
    return R


# ---------------------------------------------------------------------------------------------- takeoff
def read_takeoff(job_dir: Path) -> dict:
    """MTO csv + tank list -> validated quantities, each row keeps its source (file + row + drawing ref)."""
    job = load_json(job_dir / "job.json")
    rows, rfis = [], []
    mto = job_dir / job["files"]["mto"]
    with open(mto, newline="") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            src = f"{mto.name} row {i}: {r.get('source') or 'no drawing ref'}"
            item, nps = r["item"].strip(), r["nps"].strip()
            if item not in VALID_ITEMS:
                rfis.append(f"MTO row {i}: item '{item}' has no assembly yet - NOT priced (add it to the domain module).")
                continue
            if nps not in OD_IN:
                rfis.append(f"MTO row {i}: NPS {nps} outside the size table - NOT priced.")
                continue
            try:
                qty = float(r["qty"])
            except ValueError:
                raise TakeoffError(f"MTO row {i}: quantity '{r['qty']}' is not a number")
            if qty < 0:
                raise TakeoffError(f"MTO row {i}: negative quantity")
            if not r.get("source"):
                rfis.append(f"MTO row {i}: no drawing reference - quantity is FIELD-VERIFY.")
            rows.append({"line": r["line_no"], "item": item, "nps": nps, "sch": r["schedule"].strip() or "STD",
                         "mat": r["material"].strip() or "CS", "qty": qty, "unit": r["unit"], "src": src,
                         "service": (r.get("service") or job.get("service_class") or "normal").strip(),
                         "coat": (r.get("coat") or "").lower() == "yes",
                         "insulate": (r.get("insulate") or "").lower() == "yes"})
    tanks = []
    if job["files"].get("tanks"):
        tf = job_dir / job["files"]["tanks"]
        for t in load_json(tf)["tanks"]:
            t = dict(t)
            t["src"] = f"{tf.name}: {t.get('source') or 'no document ref'}"
            if t["type"] == "field" and not all(t.get(k) for k in ("diameter_ft", "height_ft", "shell_in")):
                rfis.append(f"Tank {t['tag']}: diameter / height / shell thickness missing - NOT priced.")
                continue
            tanks.append(t)
    return {"job": job, "rows": rows, "tanks": tanks, "rfis": rfis}


# ---------------------------------------------------------------------------------------------- estimate
def crew_rate(R: Rates, crew: str) -> tuple[float, list]:
    comp = CREWS[crew]
    keys = [f"labor.{c}" for c in comp]
    men = sum(comp.values())
    return sum(R.get(f"labor.{c}") * n for c, n in comp.items()) / men, keys


def estimate(job_dir: str | Path, calibration: str | None = None) -> tuple[Estimate, Rates, dict]:
    job_dir = Path(job_dir)
    T = read_takeoff(job_dir)
    R = load_rates(calibration)
    job = T["job"]
    E = Estimate(job=job, rfis=list(T["rfis"]))
    pipe_rate, pipe_keys = crew_rate(R, "piping")
    mh = {"piping": 0.0, "tank": 0.0}

    # ---- piping: material, erect, welds, bolt-ups, valves, coating, insulation, hydrotest, NDE
    welds_total = {"normal": 0.0, "severe": 0.0}
    lf_total = 0.0
    for r in T["rows"]:
        n, s, m = r["nps"], r["sch"], r["mat"]
        mf, sf = R.get(f"factor.material_mat.{m}"), R.get(f"factor.schedule_mat.{s}")
        lf_ = R.get(f"factor.material_labor.{m}")
        tag = f"{r['line']} {n}in {s} {m}"
        if r["item"] == "pipe":
            lf_total += r["qty"]
            uc = R.get(f"mat.pipe_cs_std_lf.{n}") * mf * sf
            E.add("Material", f"Pipe {tag}", r["qty"], "LF", round(uc, 4),
                  [f"mat.pipe_cs_std_lf.{n}", f"factor.material_mat.{m}", f"factor.schedule_mat.{s}"], r["src"])
            h = r["qty"] * R.get(f"prod.pipe_erect_mh_lf.{n}") * lf_
            mh["piping"] += h
            E.add("Labor", f"Handle + erect pipe {tag}", round(h, 2), "MH", round(pipe_rate, 4),
                  [f"prod.pipe_erect_mh_lf.{n}", f"factor.material_labor.{m}", *pipe_keys], r["src"])
            # field welds between pipe lengths (MTO gives no weld count -> judgment rule, disclosed)
            joints = max(math.ceil(r["qty"] / R.get("rule.pipe_joint_ft")) - 1, 0)
            if joints:
                di = joints * float(n)
                h = di * R.get(f"prod.weld_mh_per_di.{s}") * lf_
                mh["piping"] += h
                welds_total[r["service"] if r["service"] in welds_total else "normal"] += joints
                E.add("Labor", f"Field butt welds {tag} ({joints} x {n} = {di:g} dia-in)", round(h, 2), "MH",
                      round(pipe_rate, 4), [f"prod.weld_mh_per_di.{s}", "rule.pipe_joint_ft",
                                            f"factor.material_labor.{m}", *pipe_keys], r["src"] + " (welds from rule.pipe_joint_ft)")
                E.assumptions.append(f"{tag}: {joints} pipe-to-pipe welds assumed at {R.get('rule.pipe_joint_ft'):g} ft "
                                     "lengths (no weld count on the MTO) - RFI: confirm from the isometrics.")
            od_ft = OD_IN[n] / 12.0
            if r["coat"]:
                sfa = math.pi * od_ft * r["qty"]
                E.add("Material", f"Coating {tag} ({sfa:,.1f} SF = pi x OD x LF)", round(sfa, 2), "SF",
                      R.get("mat.coating_per_sf"), ["mat.coating_per_sf"], r["src"])
                h = sfa * R.get("prod.coat_mh_per_sf")
                mh["piping"] += h
                E.add("Labor", f"Apply coating {tag}", round(h, 2), "MH", R.get("labor.painter"),
                      ["prod.coat_mh_per_sf", "labor.painter"], r["src"])
            if r["insulate"]:
                E.add("Material", f"Insulation + jacket {tag}", r["qty"], "LF", R.get("mat.insulation_per_lf"),
                      ["mat.insulation_per_lf"], r["src"])
                h = r["qty"] * R.get("prod.insul_mh_per_lf")
                E.add("Labor", f"Install insulation {tag}", round(h, 2), "MH", R.get("labor.insulator"),
                      ["prod.insul_mh_per_lf", "labor.insulator"], r["src"])
            h = r["qty"] * R.get("prod.hydrotest_mh_per_lf")
            mh["piping"] += h
            E.add("Labor", f"Hydrotest {tag}", round(h, 2), "MH", round(pipe_rate, 4),
                  ["prod.hydrotest_mh_per_lf", *pipe_keys], r["src"])
        else:
            welds, bolts = FITTING_JOINTS[r["item"]]
            key = "valve_" if r["item"].startswith("valve") else ""
            uc = R.get(f"mat.fitting_per_nps.{r['item']}") * float(n) * mf * (1.0 if key else sf)
            E.add("Material", f"{r['item'].replace('_', ' ').title()} {tag}", r["qty"], "EA", round(uc, 4),
                  [f"mat.fitting_per_nps.{r['item']}", f"factor.material_mat.{m}"] + ([] if key else [f"factor.schedule_mat.{s}"]),
                  r["src"])
            if welds:
                nw = welds * r["qty"]
                welds_total[r["service"] if r["service"] in welds_total else "normal"] += nw
                di = nw * float(n)
                h = di * R.get(f"prod.weld_mh_per_di.{s}") * lf_
                mh["piping"] += h
                E.add("Labor", f"Butt welds at {r['item']} {tag} ({nw:g} x {n} = {di:g} dia-in)", round(h, 2), "MH",
                      round(pipe_rate, 4), [f"prod.weld_mh_per_di.{s}", f"factor.material_labor.{m}", *pipe_keys], r["src"])
            if bolts:
                nb = bolts * r["qty"]
                per = max(R.get("prod.boltup_mh_per_nps") * float(n), R.get("prod.boltup_mh_min"))
                h = nb * per
                mh["piping"] += h
                E.add("Labor", f"Bolt-ups at {r['item']} {tag} ({nb:g} joints)", round(h, 2), "MH", round(pipe_rate, 4),
                      ["prod.boltup_mh_per_nps", "prod.boltup_mh_min", *pipe_keys], r["src"])
                E.add("Material", f"Gasket + stud bolt sets {tag} ({nb:g})", nb, "EA",
                      round(R.get("mat.gasket_bolt_set_per_nps") * float(n), 4), ["mat.gasket_bolt_set_per_nps"], r["src"])
            if key:
                h = r["qty"] * R.get("prod.valve_set_mh_per_nps") * float(n)
                mh["piping"] += h
                E.add("Labor", f"Set valves {tag}", round(h, 2), "MH", round(pipe_rate, 4),
                      ["prod.valve_set_mh_per_nps", *pipe_keys], r["src"])

    # ---- NDE (share of welds by service class) + hydrotest packages (one per line)
    for svc, nw in welds_total.items():
        if nw:
            n_rt = math.ceil(nw * R.get(f"nde.pct.{svc}"))
            E.add("Subcontract", f"Radiography {svc} service ({n_rt} of {nw:g} welds)", n_rt, "EA", R.get("nde.rt_per_weld"),
                  ["nde.rt_per_weld", f"nde.pct.{svc}"], "computed from the weld counts above")
    lines = sorted({r["line"] for r in T["rows"] if r["item"] == "pipe"})
    if lines:
        E.add("Subcontract", f"Hydrotest packages (one per line: {', '.join(lines)})", len(lines), "EA",
              R.get("test.hydro_setup_per_pkg"), ["test.hydro_setup_per_pkg"], "one test package per MTO line (JUDGMENT)")

    # ---- tanks
    tank_rate, tank_keys = crew_rate(R, "tank")
    lb_sf_in = R.get("rule.steel_lb_per_sf_per_in") if any(t["type"] == "field" for t in T["tanks"]) else None
    for t in T["tanks"]:
        q = t.get("qty", 1)
        if t["type"] == "shop":
            E.add("Material", f"Shop-built tank {t['tag']} {t['bbl']:,} bbl x {q}", q * t["bbl"], "bbl",
                  R.get("mat.tank_shop_per_bbl"), ["mat.tank_shop_per_bbl"], t["src"])
            h = q * R.get("prod.tank_set_shop_mh_each")
            mh["tank"] += h
            E.add("Labor", f"Set + connect {t['tag']} x {q}", round(h, 2), "MH", round(tank_rate, 4),
                  ["prod.tank_set_shop_mh_each", *tank_keys], t["src"])
            continue
        D, H = t["diameter_ft"], t["height_ft"]
        shell, plate = math.pi * D * H, math.pi * D * D / 4
        tons = q * (shell * t["shell_in"] + plate * t.get("bottom_in", 0) + plate * t.get("roof_in", 0)) * lb_sf_in / 2000
        bbl = math.pi * D * D / 4 * H / 5.6146
        E.assumptions.append(f"Tank {t['tag']}: D {D} ft x H {H} ft = {bbl:,.0f} bbl nominal; steel {tons:,.2f} tons from "
                             "shell + bottom + roof plate (no stiffeners, nozzles, stairs - RFI for the fabricator's weight).")
        E.add("Material", f"Tank steel {t['tag']} ({tons:,.2f} t)", round(tons, 2), "ton", R.get("mat.tank_steel_per_ton"),
              ["mat.tank_steel_per_ton", "rule.steel_lb_per_sf_per_in"], t["src"])
        h = tons * R.get("prod.tank_erect_mh_per_ton")
        mh["tank"] += h
        E.add("Labor", f"Erect + weld tank {t['tag']}", round(h, 2), "MH", round(tank_rate, 4),
              ["prod.tank_erect_mh_per_ton", *tank_keys], t["src"])
        E.add("Subcontract", f"Ring-wall foundation {t['tag']} ({math.pi * D:,.1f} LF)", round(q * math.pi * D, 2), "LF",
              R.get("sub.tank_foundation_per_lf"), ["sub.tank_foundation_per_lf"], t["src"])
        coat = (shell if t.get("coat_external") else 0) + (plate if t.get("coat_internal_bottom") else 0)
        if coat:
            E.add("Material", f"Tank coating {t['tag']} ({coat * q:,.1f} SF)", round(coat * q, 2), "SF",
                  R.get("mat.coating_per_sf"), ["mat.coating_per_sf"], t["src"])
            h = coat * q * R.get("prod.coat_mh_per_sf")
            E.add("Labor", f"Apply tank coating {t['tag']}", round(h, 2), "MH", R.get("labor.painter"),
                  ["prod.coat_mh_per_sf", "labor.painter"], t["src"])

    # ---- schedule -> equipment, consumables, HSE, general conditions
    hpd = R.get("labor.hours_per_day")
    days = {k: math.ceil(v / (R.get(f"crew.{k}") * hpd)) if v else 0 for k, v in mh.items()}
    work_days = days["piping"] + days["tank"]
    labor_c = sum(ln.amount_c for ln in E.lines if ln.category == "Labor")
    E.add("Material", "Welding consumables (share of labor $)", round(labor_c / 100, 2), "$ labor",
          R.get("mat.consumables_pct_of_labor"), ["mat.consumables_pct_of_labor"], "computed from the labor lines")
    eq = [("welding_rig", 2 * days["piping"] + 3 * days["tank"]), ("pickup", work_days * 2), ("forklift", work_days),
          ("crane_50t", days["tank"]), ("light_tower", 0)]
    for e, d in eq:
        d = job.get("equipment_days_override", {}).get(e, d)
        if d:
            E.add("Equipment", f"{e.replace('_', ' ')} ({d} d)", d, "day", R.get(f"equip.{e}"), [f"equip.{e}"],
                  "days from the schedule (crew MH / crew / hours per day)")
    craft_mh = sum(mh.values())
    mandays = math.ceil(craft_mh / hpd)
    E.add("HSE", "HSE technician", round(craft_mh * R.get("hse.tech_share_of_labor_mh"), 2), "MH", R.get("labor.hse_tech"),
          ["hse.tech_share_of_labor_mh", "labor.hse_tech"], "share of craft MH")
    E.add("HSE", "PPE + consumables", mandays, "man-day", R.get("hse.ppe_per_manday"), ["hse.ppe_per_manday"],
          "man-days from craft MH")
    if job.get("regulatory_flags", {}).get("h2s_area"):
        E.add("HSE", "Gas / H2S monitors", work_days, "day", R.get("hse.gas_monitor_per_day"), ["hse.gas_monitor_per_day"],
              "job.json regulatory_flags.h2s_area")
    E.add("HSE", "Orientation + drug / alcohol test", job["workers_on_site"], "worker", R.get("hse.orientation_per_worker"),
          ["hse.orientation_per_worker"], "job.json workers_on_site")
    E.add("HSE", "Job HSE plan + JSAs", 1, "LS", R.get("hse.plan_lump"), ["hse.plan_lump"], "one per job")
    for p in job.get("permits", []):
        E.add("Permits", f"Permit: {p.replace('_', ' ')}", 1, "EA", R.get("permit.default_fee"), ["permit.default_fee"],
              "job.json permits")
    E.add("General Conditions", "Mobilization / demobilization", job.get("mobilizations", 1), "EA",
          R.get("gc.mobilization_lump"), ["gc.mobilization_lump"], "job.json mobilizations")
    E.add("General Conditions", "Per diem", mandays, "man-day", R.get("gc.per_diem_per_manday"), ["gc.per_diem_per_manday"],
          "man-days from craft MH")

    # ---- regulatory checklist (never priced, never asserted: each is an RFI to confirm applicability)
    flags = job.get("regulatory_flags", {})
    checks = [("process_safety_mgmt", "Process safety management applicability (e.g. OSHA 29 CFR 1910.119) - confirm with the owner."),
              ("pipeline_jurisdiction", "Pipeline jurisdiction (federal / state regulator, e.g. 49 CFR 192 / 195) - confirm with the owner."),
              ("confined_space", "Confined-space entry program (e.g. OSHA 29 CFR 1910.146) for tank entry - confirm permit-required spaces."),
              ("h2s_area", "H2S area - confirm the owner's H2S program, monitor and escape-pack requirements.")]
    for k, txt in checks:
        if flags.get(k) in (True, "unknown"):
            E.rfis.append(txt)
    E.rfis.append("Governing code / spec editions (e.g. ASME B31.3 / B31.4 / B31.8, API 650 / 653, API 1104) - confirm from the owner's specs.")

    E.chain = markup_chain(E.direct_c(), R, job.get("bond_required", False), int(R.get("markup.round_up_step")))
    meta = {"craft_mh": round(craft_mh, 2), "mh": {k: round(v, 2) for k, v in mh.items()}, "work_days": work_days,
            "crew_days": days, "mandays": mandays, "pipe_lf": lf_total, "welds": welds_total,
            "rates_fingerprint": R.fingerprint()}
    return E, R, meta
