"""Calibration map + intake (engine 1.25 - Gaizka, the owner 2026-12-10: "have it all ready as a 10, but blank, then fill the
gaps with data").

Every number the engine can price with is a SLOT. This file lists them all, per roof system and per module, with:
  status   Company                      - a Company document is on record (CAL_SOURCES / calibration intake)
           STARTER (public)         - a recorded public reference price; usable only on TEMPLATE bids until Company replaces it
           AWAITING Company DATA        - placeholder value or blank; flagged on every sheet that uses it, never a real price
  needs    the Company document that fills it (Edge recap line, supplier quote, rate sheet, contract term ...)

    python3 calibration_map.py build  [--out DIR]   -> CALIBRATION-MAP.md + Calibration-Intake.xlsx (fill-in workbook)
    python3 calibration_map.py apply  FILLED.xlsx   -> checks every filled row (value + source document required),
                                                       merges it into calibration/rates_intake.json, logs each one in
                                                       CALIBRATION-LOG.md. Then run the QA suite.
"""
import argparse, datetime, json, sys
from pathlib import Path

import roofing_estimator as E
import service_estimator as SV
import job_accounting as JA

HERE = Path(__file__).resolve().parent
P_A, STARTER, AWAIT = "Company", "STARTER (public)", "AWAITING Company DATA"

FAMILY = {   # slot family -> (what it is, unit, Company document that fills it)
    "labor_rate_mh": ("Roofing labor rate", "$/man-hour", "Company Edge recap: labor $ per man-day / 8"),
    "labor_rate_mh_metal": ("Sheet-metal labor rate", "$/man-hour", "Company Edge recap: metal labor $ per man-day / 8"),
    "prod": ("Install production", "SQ per crew-day", "Company Edge recap for a job with this system: man-days / squares "
             "(or crew production log)"),
    "detail_mh": ("Labor per detail", "man-hours per unit", "Company Edge recap: man-days for the detail / count or LF"),
    "mat_sf": ("Material", "$/SF", "Supplier quote or Company Edge material line ($ per roll/box / coverage)"),
    "mat_unit": ("Material per unit", "$/LF, $/EA or $/SF", "Company Edge material line or supplier quote"),
    "sub_sf": ("Subcontract", "$/SF", "Subcontractor quote to Company"),
    "waste": ("Waste / overage", "fraction", "Company Edge: ordered qty vs net qty"),
    "debris_sq_per_haul": ("Debris per haul", "SQ per 30-yd haul", "Hauler tickets on a Company tear-off job"),
    "wind_mult": ("High-wind perimeter / corner factor", "x", "Company high-wind / HVHZ job recap (fastening + labor increase)"),
    "supervision": ("Supervision", "MD ratio / $ per MD", "Company Edge recap supervision lines"),
    "crane_day": ("Crane / hoist day", "$/day", "Crane rental invoice or quote to Company"),
    "dumpster_haul": ("30-yd debris haul", "$/haul", "Hauler invoice to Company (haul + dump fee)"),
    "safety_per_day": ("Safety (seed model)", "$/day", "Company job-cost history"),
    "super_per_day": ("Superintendent (seed model)", "$/day", "Company job-cost history"),
    "mobilization": ("Mobilization", "$/job", "Company Edge recap"),
    "hvhz_engineering": ("HVHZ engineering", "$/job", "Engineer invoice on a Company HVHZ job"),
    "noa_premium_pct": ("HVHZ NOA product premium", "fraction", "Supplier quote HVHZ vs non-HVHZ"),
    "mfr_warranty_per_sq": ("Manufacturer NDL fee", "$/SQ", "Manufacturer warranty fee schedule"),
    "permit_pct": ("Permit", "fraction of contract", "Company markup policy"), "ohp_pct": ("OH&P on cost", "fraction", "Company markup policy"),
    "bond_pct": ("Bond", "fraction", "Company bonding rate (surety)"), "contingency_pct": ("Contingency", "fraction", "Company markup policy"),
    "overhead_pct": ("Overhead (seed model)", "fraction", "Company markup policy"),
    "profit_pct": ("Profit (seed model)", "fraction", "Company markup policy"),
    "scope_costs": ("Per-scope job costs (setup, equipment, freight, warranty fee...)", "$", "Company Edge recap job-cost lines"),
}
MODULE_SLOTS = {**SV.SERVICE_SLOTS, **SV.MAINT_SLOTS, **JA.ACCT_SLOTS}
MODULES = {"Repair / service calls": list(SV.SERVICE_SLOTS), "Maintenance programs": list(SV.MAINT_SLOTS),
           "Project accounting (pay apps, retainage)": list(JA.ACCT_SLOTS)}

TEAROFF_OF = {"TPO": "singleply", "PVC": "singleply", "EPDM": "singleply", "SBS": "modbit", "BUR": "bur_gravel",
              "SHINGLE": "shingle", "TILE": "tile"}
SYSTEM_NAME = {"TPO-60-MF": "TPO 60-mil, mech. fastened", "TPO-60-FA": "TPO 60-mil, fully adhered",
               "TPO-80-FA": "TPO 80-mil, fully adhered", "PVC-60-MF": "PVC 60-mil, mech. fastened",
               "PVC-60-FA": "PVC 60-mil, fully adhered", "EPDM-60-FA": "EPDM 60-mil, fully adhered",
               "SBS-2PLY": "SBS modified bitumen (3-ply)", "BUR-4PLY": "Built-up roof, 4-ply", "SILICONE": "Silicone coating",
               "ACRYLIC": "Acrylic coating", "SSMR-24GA": "Standing seam metal 24 ga",
               "SSMR-24GA-SA": "Standing seam metal 24 ga over SA HT underlayment",
               "SHINGLE-ARCH": "Architectural shingles", "TILE-CONCRETE": "Concrete tile"}


def value(key, R=None):
    v = R or E.RATES
    for part in key.split("."):
        v = v.get(part) if isinstance(v, dict) else None
    return v


def status(key):
    if key in E.CALIBRATED:
        return P_A, E.CAL_SOURCES[key]
    src = E.SEED_SOURCES.get(key, "")
    if key not in E.CALIBRATED and key.rsplit(".", 1)[0] in E.CALIBRATED:   # nested slot under a Company-sourced group
        return P_A, E.CAL_SOURCES[key.rsplit(".", 1)[0]]
    if src and not src.upper().startswith(("NO PUBLIC SOURCE", "STARTER ALLOWANCE")):
        return STARTER, src
    if value(key) is None:
        return AWAIT, "blank - no value until Company sends it"
    return AWAIT, (src or "placeholder from the engine's seed table - no recorded source") + " (priced only on TEMPLATE bids, flagged)"


def describe(key):
    if key in MODULE_SLOTS:
        return MODULE_SLOTS[key]
    g, _, k = key.partition(".")
    what, unit, need = FAMILY.get(g, FAMILY.get(key, (key, "", "Company document")))
    if isinstance(value(key), (dict, list)):
        need += " (structured - send the document; Gaizka enters it, not the workbook)"
    return (f"{what}: {k.replace('_', ' ')}" if k else what), unit, need


RANK = {P_A: 0, STARTER: 1, AWAIT: 2}
SHORT = {P_A: "Company", STARTER: "starter (public price)", AWAIT: "awaiting Company data"}


def line_status(est, i):
    """Worst status among every RATES key that priced line i, and the keys that are not Company."""
    keys = (est.get("line_keys") or {}).get(i) or (est.get("line_keys") or {}).get(str(i)) or []
    worst, bad = P_A, []
    for k in keys:
        st = status(k)[0]
        if st != P_A:
            bad.append(k)
        if RANK[st] > RANK[worst]:
            worst = st
    return worst, bad


def non_pa(est):
    """Direct-cost dollars on lines that use any non-Company rate, by status and by key (a line counts once per status,
    under its worst key class). Returns {status: {"total", "keys": {key: $}, "lines": [(item, $)]}}."""
    out = {STARTER: {"total": 0.0, "keys": {}, "lines": []}, AWAIT: {"total": 0.0, "keys": {}, "lines": []}}
    for i, ln in enumerate(est["lines"]):
        st, bad = line_status(est, i)
        if st == P_A:
            continue
        o = out[st]
        o["total"] = E._r(o["total"] + ln[5])
        o["lines"].append((ln[1], ln[5]))
        for k in bad:
            o["keys"][k] = E._r(o["keys"].get(k, 0.0) + ln[5])
    return out


def plain(key):
    """Short plain-English name of a rate key for sheet text (e.g. 'curb flashing material')."""
    return describe(key)[0]


def disclosure(est):
    """One sentence for internal sheets: which rates are not Company yet and the direct cost riding on them."""
    NP = non_pa(est)
    parts = []
    for st in (AWAIT, STARTER):
        o = NP[st]
        if o["keys"]:
            names = ", ".join(f"{k} (${v:,.2f})" for k, v in sorted(o["keys"].items(), key=lambda x: -x[1]))
            parts.append(f"{SHORT[st]}: {names} - ${o['total']:,.2f} of direct cost on {len(o['lines'])} line(s)")
    return "; ".join(parts)


def probe(sys_key, features=True):
    """Every slot one roof of this system can touch: tear-off, insulation, cover board, tapered, all details, crane,
    HVHZ, bond - the widest job the engine can price for the system."""
    steep = sys_key in E.STEEP or sys_key.startswith("SSMR")
    t = next((v for k, v in TEAROFF_OF.items() if sys_key.startswith(k)), "none")
    sec = {"name": "P", "plan_sf": 10000, "system": sys_key, "slope": 6 if steep else 0.25, "tearoff": t}
    if features:
        sec.update(insul_avg_in=0 if sys_key in E.STEEP else 2.0, coverboard=sys_key not in E.STEEP,
                   tapered=not steep, drain=2, overflow_drain=1, pipe=4, curb=2, scupper=1, edge_lf=200, coping_lf=200,
                   wall_flash_lf=150, walkway_sf=100, gutter_lf=100, hatch=1, blocking_lf=100,
                   **({"ridge_lf": 80, "valley_lf": 40, "drip_lf": 200, "vent": 4} if sys_key in E.STEEP else {}),
                   wind_zones={"perim_pct": 0.2, "corner_pct": 0.05})
    keys = set()
    for job in ({"name": "probe", "sections": [sec], "county": "Orange", "crane_days": 2, "downspout_lf": 60},
                {"name": "probe", "sections": [sec], "county": "Miami-Dade", "hvhz": True, "bond": True}):
        keys |= set(E.estimate(job)["rate_keys"])
    return sorted(keys)


def slots():
    used = {}
    for sk in E.SYSTEMS:
        for k in probe(sk):
            used.setdefault(k, []).append(sk)
    for mod, ks in MODULES.items():
        for k in ks:
            used.setdefault(k, []).append(mod)
    for k in [k for k in used if isinstance(value(k), dict)]:   # nested numeric slots -> one row each (wind_mult.mat_perim)
        subs = {f"{k}.{c}": v for c, v in value(k).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        if subs and len(subs) == len(value(k)):
            by = used.pop(k)
            for sk in subs:
                used[sk] = by
    out = []
    for k, by in sorted(used.items()):
        st, src = status(k)
        what, unit, need = describe(k)
        v = value(k)
        out.append({"key": k, "what": what, "unit": unit, "value": v if not isinstance(v, (dict, list)) else json.dumps(v)[:80],
                    "status": st, "source": src, "needs": need, "used_by": by})
    return out


def readiness(S=None):
    S = S or slots()
    rows = []
    shared = {s["key"] for s in S if all(k in s["used_by"] for k in E.SYSTEMS)}   # labor rate, markup, details, job costs
    for name in list(E.SYSTEMS) + list(MODULES):
        mine = [s for s in S if name in s["used_by"]]
        n = {st: sum(s["status"] == st for s in mine) for st in (P_A, STARTER, AWAIT)}
        own = [s for s in mine if s["key"] not in shared]   # what makes this system itself (membrane, install, tear-off ...)
        rows.append({"name": SYSTEM_NAME.get(name, name), "key": name, "slots": len(mine), **n,
                     "ready_pct": round(100 * n[P_A] / len(mine)) if mine else 0,
                     "own": len(own), "own_pa": sum(s["status"] == P_A for s in own),
                     "open": [s for s in mine if s["status"] != P_A]})
    return rows


def write_md(path, S, RD):
    L = [f"# Calibration map - engine {E.ENGINE_VERSION} ({datetime.date.today():%Y-%m-%d})", "",
         "Every number the engine prices with, per roof system and module. **Company** = from a Company document on record. "
         "**STARTER (public)** = a recorded public price, allowed only on TEMPLATE bids. **AWAITING Company DATA** = placeholder "
         "or blank: any job that uses it is flagged on every sheet and can only be released as a TEMPLATE. Fill a slot by "
         "writing the Company number and its source document in Calibration-Intake.xlsx, then "
         "`python3 calibration_map.py apply <file>` (refused without a source; logged in CALIBRATION-LOG.md).", "",
         "## Readiness", "", "System-specific = the slots that make the system itself (membrane, install production, "
         "tear-off, its accessories). Shared = labor rates, markup, details and job costs every system uses.", "",
         "| System / module | Slots | Company | Starter (public) | Awaiting Company | System-specific on Company |",
         "|---|---:|---:|---:|---:|---:|"]
    L += [f"| {r['name']} | {r['slots']} | {r[P_A]} | {r[STARTER]} | {r[AWAIT]} | {r['own_pa']} of {r['own']} |" for r in RD]
    shared = {s["key"] for s in S if all(k in s["used_by"] for k in E.SYSTEMS)}
    def _docs(ss):
        by_doc = {}
        for s in ss:
            by_doc.setdefault(s["needs"], []).append(s)
        return [f"- **{doc}:** " + "; ".join(f"{s['what']} ({s['unit']}) `{s['key']}`" for s in g) for doc, g in by_doc.items()]
    L += ["", "## What to send", "", "### Shared by every roof system (one document fills it for all)"]
    L += _docs([s for s in S if s["key"] in shared and s["status"] != P_A]) + [""]
    for r in RD:
        own = [s for s in r["open"] if s["key"] not in shared]
        if not own:
            continue
        L.append(f"### {r['name']} - {len(own)} system-specific open")
        by_doc = {}
        for s in own:
            by_doc.setdefault(s["needs"], []).append(s)
        for doc, ss in by_doc.items():
            L.append(f"- **{doc}:** " + "; ".join(f"{s['what']} ({s['unit']}) `{s['key']}`" for s in ss))
        L.append("")
    L += ["## Every slot", "", "| Slot | What | Unit | Value now | Status | Source on record | Fill from | Used by |",
          "|---|---|---|---:|---|---|---|---|"]
    for s in S:
        L.append(f"| `{s['key']}` | {s['what']} | {s['unit']} | {s['value'] if s['value'] is not None else '(blank)'} | "
                 f"{s['status']} | {str(s['source'])[:110].replace('|', '/')} | {s['needs']} | {len(s['used_by'])} |")
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


def write_xlsx(path, S, RD):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    ws = wb.active; ws.title = "How to fill"
    for i, t in enumerate([
            "Company CALIBRATION INTAKE - one row per number the engine prices with.",
            "1. Go to the 'Slots' sheet. Rows with status AWAITING Company DATA or STARTER (public) are the gaps.",
            "2. Type the Company number in 'Company VALUE' (same unit as the 'Unit' column) and the document it came from in "
            "'SOURCE DOCUMENT' (name, date, page or line - e.g. 'Company Edge recap, Smith TPO job, 3/4/2026, labor line 12').",
            "3. A row without a source document is refused. A row for an unknown slot is refused.",
            "4. Save, then run: python3 calibration_map.py apply Calibration-Intake.xlsx  (then the QA suite).",
            "5. The number becomes Company on every sheet (AI Justification shows your source), and CALIBRATION-LOG.md gets a row."], 1):
        ws.cell(i, 1, t).font = Font(bold=(i == 1))
    ws.column_dimensions["A"].width = 140
    rs = wb.create_sheet("Readiness")
    rs.append(["System / module", "Engine key", "Slots", "Company", "Starter (public)", "Awaiting Company",
               "System-specific slots", "System-specific on Company"])
    for r in RD:
        rs.append([r["name"], r["key"], r["slots"], r[P_A], r[STARTER], r[AWAIT], r["own"], r["own_pa"]])
    sl = wb.create_sheet("Slots")
    head = ["Slot (engine key)", "What it is", "Unit", "Used by", "Value now", "Status", "Source on record",
            "Company document that fills it", "Company VALUE", "SOURCE DOCUMENT (name, date, page/line)", "Doc date", "Entered by"]
    sl.append(head)
    fill = {AWAIT: "FCE4D6", STARTER: "FFF2CC", P_A: "E2EFDA"}
    for s in S:
        sl.append([s["key"], s["what"], s["unit"], ", ".join(s["used_by"]) if len(s["used_by"]) < 6 else f"{len(s['used_by'])} systems",
                   s["value"], s["status"], str(s["source"])[:250], s["needs"], None, None, None, None])
        sl.cell(sl.max_row, 6).fill = PatternFill("solid", fgColor=fill[s["status"]])
    for c, w in zip("ABCDEFGHIJKL", (30, 38, 18, 28, 12, 20, 50, 50, 12, 50, 12, 14)):
        sl.column_dimensions[c].width = w
    for c in sl[1]:
        c.font = Font(bold=True); c.alignment = Alignment(wrap_text=True)
    for c in ("I1", "J1", "K1", "L1"):
        sl[c].fill = PatternFill("solid", fgColor="E0A526")
    sl.freeze_panes = "B2"
    wb.save(path)


def build(out_dir=None):
    out = Path(out_dir or HERE)
    S = slots(); RD = readiness(S)
    write_md(out / "CALIBRATION-MAP.md", S, RD)
    write_xlsx(out / "Calibration-Intake.xlsx", S, RD)
    return S, RD


def apply_xlsx(path, intake=None, log=None, who="calibration intake"):
    """Read filled rows -> validate -> merge into the intake json -> log. Returns (applied, refused)."""
    from openpyxl import load_workbook
    intake = Path(intake or E.INTAKE_FILE)
    log = Path(log or (E.INTAKE_FILE.parent / "CALIBRATION-LOG.md" if __import__("os").environ.get("EST_COMPANY_DIR")
                       else HERE / "CALIBRATION-LOG.md"))   # 2.3: company log beside the company rates
    ws = load_workbook(path, data_only=True)["Slots"]
    hdr = [c.value for c in ws[1]]
    ix = {h: i for i, h in enumerate(hdr)}
    cur = json.loads(intake.read_text()) if intake.exists() else []
    by = {x["key"]: x for x in cur}
    today = f"{datetime.date.today():%Y-%m-%d}"
    applied, refused = [], []
    for row in ws.iter_rows(min_row=2, values_only=True):
        v = row[ix["Company VALUE"]]
        if v is None or v == "":
            continue
        x = {"key": row[ix["Slot (engine key)"]], "value": v,
             "source": str(row[ix["SOURCE DOCUMENT (name, date, page/line)"]] or "").strip(),
             "doc_date": str(row[ix["Doc date"]] or ""), "entered": f"{today} {row[ix['Entered by']] or who}".strip()}
        try:
            E.check_intake_entry(x)
        except E.IntakeError as e:
            refused.append((x["key"], str(e)))
            continue
        old = value(x["key"])
        # 1.31 several jobs per rate: every (value, source) is kept as an observation; the rate = their median, and
        # one new job never silently overwrites the job the rate came from. Same source again = that row corrected.
        prev = by.get(x["key"]) or {}
        obs = list(prev.get("obs") or ([{"value": prev["value"], "source": prev["source"], "doc_date": prev.get("doc_date", "")}]
                                       if prev.get("value") is not None and prev.get("source") else []))
        if not obs and x["key"] in E.CALIBRATED and isinstance(old, (int, float)) and not isinstance(old, bool):
            obs = [{"value": old, "source": E.CAL_SOURCES[x["key"]], "doc_date": ""}]
        obs = [o for o in obs if o["source"] != x["source"]] + [{"value": v, "source": x["source"], "doc_date": x["doc_date"]}]
        if len(obs) > 1 and all(isinstance(o["value"], (int, float)) and not isinstance(o["value"], bool) for o in obs):
            import statistics as _st
            vals = [float(o["value"]) for o in obs]
            med = _st.median(vals)
            x = dict(x, value=round(med, 6), obs=obs, spread_pct=round((max(vals) - min(vals)) / med * 100, 2) if med else None,
                     source=f"median of {len(obs)} Company jobs: " + " | ".join(str(o["source"])[:80] for o in obs))
            v = x["value"]
        else:
            x = dict(x, obs=obs)
        by[x["key"]] = x
        applied.append((x["key"], old, v, x["source"]))
    if applied:
        intake.parent.mkdir(parents=True, exist_ok=True)
        intake.write_text(json.dumps(list(by.values()), indent=1), encoding="utf-8")
        with open(log, "a", encoding="utf-8") as f:
            for k, old, new, src in applied:
                f.write(f"| {today} | intake | {k} | {old} -> {new} | {src} | run QA; affected jobs re-price |\n")
    return applied, refused


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build"); b.add_argument("--out")
    a = sp.add_parser("apply"); a.add_argument("xlsx")
    x = ap.parse_args(argv)
    if x.cmd == "build":
        S, RD = build(x.out)
        for r in RD:
            print(f"{r['name']:<52} {r['slots']:>3} slots  Company {r[P_A]:>3}  starter {r[STARTER]:>2}  awaiting {r[AWAIT]:>2}"
                  f"  system-specific on Company {r['own_pa']}/{r['own']}")
        print(f"{len(S)} slots -> CALIBRATION-MAP.md, Calibration-Intake.xlsx")
        return 0
    applied, refused = apply_xlsx(x.xlsx)
    for k, old, new, src in applied:
        print(f"APPLIED {k}: {old} -> {new}  [{src}]")
    for k, why in refused:
        print(f"REFUSED {k}: {why}")
    print(f"{len(applied)} applied, {len(refused)} refused" + (" - now run: OMP_THREAD_LIMIT=1 python3 qa_suite.py --build"
                                                               if applied else ""))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
