#!/usr/bin/env python3
"""
=====================================================================
The engine behind Master Prompt §7. Deterministic takeoff -> cost -> price, with every
number traceable to an input or to the RATES table below.

    from roofing_estimator import estimate, report_md, to_sov
    est = estimate(job)            # dict with full breakdown
    print(report_md(est))          # internal estimate sheet (markdown)
    sov = to_sov(est)              # rows ready for proposal_template data["sov"]

!!! RATES ARE SEED VALUES, NOT the company's COSTS !!!
They are placeholders inside public 2026 industry ranges so the model runs end-to-end on day
one. Before any number goes to a client, every rate tagged CALIBRATE must be replaced with the company's
own supplier pricing, crew production logs, and burdened labor cost (see CALIBRATION-LOG.md).
The estimator prints a CALIBRATION WARNING while any seed value is still in use.
"""
import json
import copy
import math
import re

SQ = 100.0  # one roofing square = 100 SF

# ---------------------------------------------------------------------------------------------
# RATES — single source of truth. "seed": True = not yet calibrated to Company data.
# ---------------------------------------------------------------------------------------------
SEED_RATES = {
    "meta": {"seed": True, "version": "seed-2026-12c", "region": "Central FL (non-HVHZ)"},
    # ---- labor ----
    "labor_rate_mh": 38.00,        # CALIBRATE burdened $/man-hour (wage + taxes + roofing WC + GL + benefits)
    "crew_size": 5,                # CALIBRATE typical commercial crew
    "hours_per_day": 8,
    # production in SQUARES per CREW-DAY (crew_size men)
    "prod": {                      # CALIBRATE from Company job-cost history
        "tearoff_singleply": 30, "tearoff_bur_gravel": 14, "tearoff_modbit": 20,
        "insulation_per_layer": 40, "coverboard": 45,
        "tpo_mf": 22, "tpo_adhered": 15, "pvc_mf": 20, "pvc_adhered": 14,
        "epdm_adhered": 15, "modbit_2ply": 11, "bur_4ply": 9,
        "coating_silicone": 45, "metal_standing_seam": 6,
        # v1.1 steep-slope + coatings (SEED - CALIBRATE)
        "tearoff_shingle": 30, "tearoff_tile": 12,
        "shingle_install": 20, "tile_install": 6, "coating_acrylic": 50,
        # v1.10 (Master Prompt 5) SEED - no public production source found: placeholder, CALIBRATE FIRST
        "underlayment_sa": 40,
    },
    # flashing / detail labor in MAN-HOURS per unit
    "detail_mh": {"pipe": 1.0, "curb": 3.5, "drain": 3.0, "scupper": 4.0,
                  "edge_lf": 0.08, "coping_lf": 0.15, "wall_flash_lf": 0.20,
                  # v1.1 steep-slope details (SEED - CALIBRATE)
                  "vent": 0.75, "ridge_lf": 0.05, "drip_lf": 0.03, "valley_lf": 0.10,
                  # v1.10 SEED (Master Prompt 5) - see SEED_SOURCES
                  "gutter_lf": 0.25, "downspout_lf": 0.12, "walkway_sf": 0.02},
    # ---- materials ($ per SF of FIELD area, before waste) ----
    "mat_sf": {                    # CALIBRATE with supplier quotes (ABC Supply, Beacon/QXO, SRS, Gulfside, etc.)
        "tpo_60": 1.25, "tpo_80": 1.65, "pvc_60": 1.80, "epdm_60": 1.15,
        "modbit_2ply": 2.10, "bur_4ply": 2.40, "silicone_coating": 0.95,
        "metal_standing_seam_24ga": 6.50,
        "polyiso_per_inch": 0.62,  # flat stock, per inch thickness
        "tapered_premium": 0.35,   # $/SF added over flat stock for tapered package design
        "coverboard_half_hd": 0.80,
        "fasteners_plates": 0.30, "adhesive": 0.55, "base_sheet": 0.45,
        # v1.1 steep-slope + coatings (SEED - CALIBRATE with distributor quotes)
        "shingle_arch": 1.30,          # architectural shingle incl. starter + nails (~3 bundles/sq)
        "tile_concrete": 2.25,         # concrete tile field incl. foam/fasteners
        "underlayment_sa": 0.55,       # self-adhered granulated/smooth underlayment
        "underlayment_tile": 0.85,     # tile underlayment (SA cap sheet / 2-ply)
        "acrylic_coating": 0.55,
        # v1.10 SEED (Master Prompt 5) - see SEED_SOURCES
        "underlayment_sa_ht": 0.77,    # high-temp self-adhered underlayment under metal panels
    },
    "waste": {"membrane": 0.10, "insulation": 0.05, "metal": 0.08, "steep": 0.12},   # steep = shingle/tile cut waste
    # ---- sheet metal & accessories ($ per unit, material only) ----
    "mat_unit": {"pipe": 45, "curb": 180, "drain": 325, "scupper": 220,
                 "edge_lf": 6.50, "coping_lf": 14.00, "wall_flash_lf": 4.50,
                 "vent": 35, "ridge_lf": 2.50, "drip_lf": 1.20, "valley_lf": 3.00,    # v1.1 SEED
                 "gutter_lf": 9.00, "downspout_lf": 5.00, "walkway_sf": 7.54},   # v1.10 SEED - see SEED_SOURCES
    # ---- v1.10 subcontract scopes ($ per SF of roof area, installed by a specialty applicator) ----
    "sub_sf": {"lwic": 3.00},      # SEED - derived, see SEED_SOURCES; replace with the LWIC applicator's quote
    # ---- equipment / GC / soft costs ----
    "crane_day": 1950,             # CALIBRATE
    "dumpster_haul": 685,          # CALIBRATE 30-yd haul incl. tipping fee
    "debris_sq_per_haul": {"singleply": 28, "bur_gravel": 12, "modbit": 18, "shingle": 25, "tile": 8, "none": 1e9},
    "safety_per_day": 85,          # fall-protection / warning line / monitor consumables
    "super_per_day": 420,          # CALIBRATE project superintendent / foreman premium
    "mobilization": 1500,
    "permit_pct": 0.012,           # CALIBRATE by AHJ (Orange, Osceola, Seminole, Broward, Escambia ...)
    "hvhz_engineering": 1800,      # RAS 127 / ASCE 7 wind calcs + NOA package (HVHZ only)
    "noa_premium_pct": 0.06,       # HVHZ-approved assemblies typically cost more; CALIBRATE
    "mfr_warranty_per_sq": {10: 0, 15: 8, 20: 12, 25: 18, 30: 25},   # NDL fee $/sq; CALIBRATE per mfr
    # ---- markup ----
    "contingency_pct": 0.03,
    "overhead_pct": 0.12,          # CALIBRATE from Company P&L (indirect cost / revenue)
    "profit_pct": 0.10,
    "bond_pct": 0.015,             # only if bond required
    # ---- v1.3 wind-zone escalation (SEED, knowledge/03 §5-6: Carlisle bead 12/6/4 in, Elevate 4->8 fasteners/board) ----
    # Applied only when a section carries "wind_zones": {"perim_pct": x, "corner_pct": y} read from the wind plan.
    "wind_mult": {"mat_perim": 2.0, "mat_corner": 3.0,      # x field rate for fasteners/plates + adhesive
                  "labor_perim": 1.15, "labor_corner": 1.30},  # x field install labor; CALIBRATE
}

# ============================================================================ CALIBRATION OVERLAY (empty in the kit)
# SEED_RATES above are STARTER values from public industry ranges. A company's own numbers are NEVER typed here: they
# arrive through `calibration_map.py apply <workbook>` (value + source document per slot) -> calibration/rates_intake.json,
# loaded on top of RATES at import with status COMPANY and listed in CAL_SOURCES. Until then every job is "seed" and
# prints the calibration warning. The calibrated code paths (scope_costs per scope family, ohp_on_cost markup chain,
# supervision, schedule_crew, scope_cost_scaling) stay dormant until those slots are filled.
CAL_SOURCES = {}
RATES = copy.deepcopy(SEED_RATES)
ENGINE_VERSION = "2.5-kit"
ENGINE_DATE = "2026-12-20"


def _scales(item, R=None):
    R = R or RATES
    fx = (R.get("scope_cost_scaling") or {}).get("fixed_items", ())
    return not any(item.lower().startswith(x.lower()) or x.lower() in item.lower() for x in fx)


def scope_cost_factor(scope, sq, R=None):
    """v2.2: (factor, reason) for the company's per-scope job costs at this scope size. 1.0 inside the calibration band."""
    R = R or RATES
    cfg = R.get("scope_cost_scaling")
    if not cfg or scope not in cfg.get("anchor_sq", {}) or sq <= 0:
        return 1.0, ""
    a = cfg["anchor_sq"][scope]
    lo, hi = cfg["band"]
    x = sq / a
    if lo <= x <= hi:
        return 1.0, ""
    # smaller jobs: linear (a 2-day job does not rent a forklift for 30 days); larger jobs: square root (equipment,
    # freight and misc. grow with the job but crews, rentals and loads are shared - economies of scale)
    f = x / lo if x < lo else math.sqrt(x / hi)
    f = round(min(cfg["ceiling"], max(cfg["floor"], f)), 4)
    return f, (f"{sq:,.1f} SQ = {x:.2f}x the Company calibration scope ({a:g} SQ); outside {lo:g}-{hi:g}x -> "
               f"size-driven job costs x{f:.2f} ({'linear below' if x < lo else 'square root above'} the band; "
               f"floor {cfg['floor']:g}, ceiling {cfg['ceiling']:g})")


CALIBRATED = set(CAL_SOURCES)

# ============================================================================ 1.25 CALIBRATION INTAKE (Gaizka)
# New Company numbers are never typed into this file. They go into calibration/rates_intake.json (via apply_intake.py
# from the filled Calibration-Intake.xlsx), one entry per slot: {"key", "value", "source", "doc_date", "entered"}.
# Each one is loaded on top of RATES, marked Company (CAL_SOURCES = its source) and logged in CALIBRATION-LOG.md.
# An entry without a source document, or for a slot the engine does not have, is refused.
INTAKE_FILE = __import__("est_paths").company_dir() / "rates_intake.json"   # 2.3: EST_COMPANY_DIR or engine/calibration


class IntakeError(ValueError):
    pass


def check_intake_entry(x, R=None):
    R = RATES if R is None else R
    k, v, src = x.get("key"), x.get("value"), str(x.get("source") or "").strip()
    if not k or v is None or v == "":
        raise IntakeError(f"intake entry needs a key and a value: {x}")
    if len(src) < 8:
        raise IntakeError(f"'{k}': a Company number needs its source document (name, date, page/line) - refused")
    par, leaf = R, k
    parts = k.split(".")
    for part in parts[:-1]:
        par = par.get(part) if isinstance(par, dict) else None
        if not isinstance(par, dict):
            raise IntakeError(f"unknown slot '{k}' - see CALIBRATION-MAP.md for the slot names")
    leaf = parts[-1]
    if leaf not in par:
        raise IntakeError(f"unknown slot '{k}' - see CALIBRATION-MAP.md for the slot names")
    if isinstance(par[leaf], (dict, list)):
        raise IntakeError(f"'{k}' is a structured slot - fill its parts (see CALIBRATION-MAP.md) or send the document")
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
        raise IntakeError(f"'{k}': value must be a number >= 0 (got {v!r})")
    return par, leaf


def apply_intake(path=None, R=None):
    """Load every intake entry onto RATES (safe to call again: modules that add slots call it after adding them)."""
    R = RATES if R is None else R
    f = __import__("pathlib").Path(path or INTAKE_FILE)
    if not f.exists():
        return []
    done = []
    for x in json.loads(f.read_text() or "[]"):
        try:
            par, leaf = check_intake_entry(x, R)
        except IntakeError as e:
            if "unknown slot" in str(e):
                continue   # a module slot whose module is not imported yet - applied when the module loads
            raise
        par[leaf] = x["value"]
        CAL_SOURCES[x["key"]] = f'{x["source"]} (calibration intake {x.get("entered", "")})'.strip()
        CALIBRATED.add(x["key"])
        done.append(x["key"])
    if done and "+intake" not in R["meta"]["version"]:
        R["meta"]["version"] += "+intake"
    return done


apply_intake()


# v1.17c (Gaizka stress test): names an estimator / takeoff map may use for a system the engine prices under another key.
SYSTEM_ALIASES = {"SBS-3PLY": "SBS-2PLY", "SBS": "SBS-2PLY", "MODBIT": "SBS-2PLY", "MOD-BIT": "SBS-2PLY",
                  "TPO": "TPO-60-MF", "TPO-60": "TPO-60-MF", "PVC": "PVC-60-MF", "PVC-60": "PVC-60-MF",
                  "EPDM": "EPDM-60-FA", "SSMR": "SSMR-24GA", "STANDING-SEAM": "SSMR-24GA", "SHINGLE": "SHINGLE-ARCH",
                  "TILE": "TILE-CONCRETE"}


HVHZ_COUNTIES = {"miami-dade", "miami dade", "dade", "broward"}   # FBC ch.2 / 1512-1525 (knowledge/03_florida_code_and_wind.md)


class UnknownSystem(ValueError):
    pass


def system_key(system):
    """Engine system key for a section's system text (exact key, a listed synonym, or the key at the start of a label
    such as 'SSMR-24GA (confirm - RFI 3)'). Anything else raises UnknownSystem - never priced as something it is not."""
    t = str(system or "").strip().upper()
    if t in SYSTEMS:
        return t
    if t in SYSTEM_ALIASES:
        return SYSTEM_ALIASES[t]
    for k in sorted(SYSTEMS, key=len, reverse=True):
        if t.startswith(k + " ") or t.startswith(k + "("):
            return k
    raise UnknownSystem(f"roof system {system!r} has no engine assembly - known: {', '.join(sorted(SYSTEMS))}; "
                        "map it to one of these only if it IS that system, else price it as an RFI / Company unit price")


SBS_SM_RATE = {"coping_lf": "labor_rate_mh_sm_sbs", "wall_flash_lf": "labor_rate_mh_wall_flash_sbs",
               "gutter_lf": "labor_rate_mh_gutter_sbs"}


def sbs_no_base(s, R=None):
    """1.28: Company builds SBS over polyiso + cover board as interply + cap torched to the board (base sheet only on LWIC)."""
    R = R or RATES
    return bool(system_key(s["system"]).startswith("SBS") and s.get("insul_avg_in") and s.get("coverboard")
                and not s.get("lwic") and "modbit_2ply_no_base" in R["prod"] and not R["meta"].get("seed"))


def scope_of(system):
    """Company estimates metal roofing and membrane roofing as separate scopes (two Edge files on the calibration job)."""
    return "metal" if system.startswith("SSMR") else "roofing"


# FL sales tax = 6% state + county discretionary surtax. Source: FL DOR form DR-15DSS "Discretionary Sales Surtax
# Information for Calendar Year 2026" (R. 11/25). Sourced data, not a seed; all 67 counties.
# The next year's form comes out every November (2027: R. 11/26 changes Broward, Gadsden, Gilchrist and Gulf): load it here AND in
# independent_audit.SURTAX before pricing work bought in the new year.
FL_STATE_TAX = 0.06
FL_SURTAX_2026 = {"Alachua": .015, "Baker": .01, "Bay": .01, "Bradford": .01, "Brevard": .01, "Broward": .01, "Calhoun": .015,
     "Charlotte": .01, "Citrus": 0.0, "Clay": .015, "Collier": 0.0, "Columbia": .015, "DeSoto": .015, "Dixie": .01,
     "Duval": .015, "Escambia": .015, "Flagler": .01, "Franklin": .015, "Gadsden": .015, "Gilchrist": .01,
     "Glades": .01, "Gulf": .01, "Hamilton": .02, "Hardee": .01, "Hendry": .015, "Hernando": .005,
     "Highlands": .015, "Hillsborough": .015, "Holmes": .015, "Indian River": .01, "Jackson": .015,
     "Jefferson": .01, "Lafayette": .01, "Lake": .01, "Lee": .005, "Leon": .015, "Levy": .01, "Liberty": .015,
     "Madison": .015, "Manatee": .01, "Marion": .015, "Martin": .005, "Miami-Dade": .01, "Monroe": .015,
     "Nassau": .01, "Okaloosa": .01, "Okeechobee": .01, "Orange": .005, "Osceola": .015, "Palm Beach": .005,
     "Pasco": .01, "Pinellas": .01, "Polk": .01, "Putnam": .01, "St. Johns": .005, "St. Lucie": .01,
     "Santa Rosa": .01, "Sarasota": .01, "Seminole": .01, "Sumter": .01, "Suwannee": .01, "Taylor": .01,
     "Union": .01, "Volusia": .005, "Wakulla": .015, "Walton": .01, "Washington": .015}


def sales_tax_rate(job):
    """job['tax_exempt'] (e.g. owner Direct Material Purchase) -> 0; job['sales_tax_pct'] wins if given;
    else 6% + county surtax from job['county']; else legacy default 6.5%."""
    if job.get("tax_exempt"):
        return 0.0
    if "sales_tax_pct" in job:
        return job["sales_tax_pct"]
    if job.get("county"):
        c = str(job["county"]).strip()
        c = c[:-7].strip() if c.lower().endswith(" county") else c
        k = next((x for x in FL_SURTAX_2026 if x.lower().replace("-", " ") == c.lower().replace("-", " ")), None)
        if k is None:
            raise ValueError(f"county {job['county']!r} is not a Florida county in the DOR 2026 surtax table")
        return round(FL_STATE_TAX + FL_SURTAX_2026[k], 4)
    return FL_STATE_TAX + FL_SURTAX_2026["Orange"]


# Seed sanity bands, $/SF of roof area (addendum §H, public 2026). Used by benchmark(); not prices.
SANITY_BANDS = {"low-slope": (5.0, 15.0), "coating": (1.5, 4.0), "shingle": (4.5, 8.0), "tile": (10.0, 16.0)}
BAND_OF = {"SILICONE": "coating", "ACRYLIC": "coating", "SHINGLE-ARCH": "shingle", "TILE-CONCRETE": "tile",
           "SSMR-24GA": None, "SSMR-24GA-SA": None}   # metal: no sourced band yet (v1.10: still none - see CLAUDE.md)

# v1.10 (Master Prompt 5): where every new SEED value comes from. Public 2026 data, retrieved 2026-12-09.
SEED_SOURCES = {
    "scope_cost_scaling": "JUDGMENT RULE (v2.2, Gaizka) - no Company source: the calibration job's job-cost lump sums are used "
                          "as carried for scopes 0.65-1.5x the calibration size (set by calibration); "
                          "outside that band the size-driven items scale with squares (linear below, square root above; floor 0.25x, ceiling 3x). "
                          "Replace with the company's small-job / large-job job-cost practice.",
    # v1.24 audit (Gaizka): the two seed rates that had no recorded source - labelled honestly as starter allowances
    "mat_sf.tapered_premium": "STARTER ALLOWANCE - engine seed table, no published or Company reference: $0.35/SF added over flat polyiso stock for a tapered package (design + cut boards). the calibration job's SBS recap cites a CRS 'Tapered ISO Quote - ATTACHED' that is not in the package. Replace with that quote or the job's tapered supplier quote.",
    "mat_sf.fasteners_plates": "STARTER ALLOWANCE - engine seed table, no published or Company reference: insulation / base-sheet "
                               "fasteners + plates at $0.30/SF. Not used on LWIC roofs (Company Zonotite fasteners price those). "
                               "Replace with a Company figure or supplier quote.",
    "mat_unit.curb": "STARTER ALLOWANCE - engine seed table, no published or Company reference: curb flashing materials (membrane "
                     "wrap + counterflashing) at $180/ea; the curb itself is excluded (Company practice). Replace with a Company figure.",
    "mat_sf.underlayment_sa_ht": "Polyglass Polystick MTS Plus HT, $154.00 per 2-square roll (superarbor.io) = $0.77/SF",
    "prod.underlayment_sa": "NO PUBLIC SOURCE - placeholder 40 sq/crew-day; replace with Company production log",
    "mat_unit.gutter_lf": "inchcalculator.com 2026: steel gutters $18-27/LF installed; seed = $9.00 material + 0.25 mh/LF "
                          "labor (= ~$18.50/LF at labor_rate_mh, low end of the band)",
    "detail_mh.gutter_lf": "see mat_unit.gutter_lf (split of the public installed band)",
    "mat_unit.downspout_lf": "homeguide.com: galvanized steel downspouts $2-8/LF material, $5-11/LF installed; seed $5.00 "
                             "material + 0.12 mh/LF (= ~$9.56/LF installed, inside the band)",
    "detail_mh.downspout_lf": "see mat_unit.downspout_lf",
    "mat_unit.walkway_sf": "Johns Manville TPO walkway pad 30 in x 50 ft roll (125 SF), $942.84 (superarbor.io) = $7.54/SF",
    "detail_mh.walkway_sf": "NO PUBLIC SOURCE - placeholder 0.02 mh/SF; replace with Company production log",
    "sub_sf.lwic": "No public installed $/SF found. Derived: engine tapered-polyiso R-38 equivalent (~6.7 in at "
                   "mat_sf.polyiso_per_inch + tapered_premium + insulation labor, ~$6.0/SF) minus the $2-4/SF LWIC "
                   "saving vs tapered polyiso (Nettles, LWIC Buyer's Guide, 2024) = $3.00/SF. Replace with applicator quote.",
}

SYSTEMS = {
    # key: (membrane material key, install production key, attachment extra material keys)
    "TPO-60-MF":  ("tpo_60", "tpo_mf", ["fasteners_plates"]),
    "TPO-60-FA":  ("tpo_60", "tpo_adhered", ["fasteners_plates", "adhesive"]),
    "TPO-80-FA":  ("tpo_80", "tpo_adhered", ["fasteners_plates", "adhesive"]),
    "PVC-60-MF":  ("pvc_60", "pvc_mf", ["fasteners_plates"]),
    "PVC-60-FA":  ("pvc_60", "pvc_adhered", ["fasteners_plates", "adhesive"]),
    "EPDM-60-FA": ("epdm_60", "epdm_adhered", ["fasteners_plates", "adhesive"]),
    "SBS-2PLY":   ("modbit_2ply", "modbit_2ply", ["base_sheet", "fasteners_plates"]),
    "BUR-4PLY":   ("bur_4ply", "bur_4ply", ["base_sheet"]),
    "SILICONE":   ("silicone_coating", "coating_silicone", []),
    # section names no underlayment, the job's metal underlayment is assumed (SA high-temp, see UNDERLAYMENT_DEFAULT)
    "SSMR-24GA":  ("metal_standing_seam_24ga", "metal_standing_seam", []),
    # v1.1 steep-slope + coatings (SEED)
    "SHINGLE-ARCH": ("shingle_arch", "shingle_install", ["underlayment_sa"]),
    "TILE-CONCRETE": ("tile_concrete", "tile_install", ["underlayment_tile"]),
    "ACRYLIC":    ("acrylic_coating", "coating_acrylic", []),
    # v1.10 (Master Prompt 5): standing seam over polyiso on a self-adhered HT underlayment (no base sheet);
    # the underlayment is priced as its own material + labor line (section key "underlayment").
    "SSMR-24GA-SA": ("metal_standing_seam_24ga", "metal_standing_seam", []),
}
UNDERLAYMENT_DEFAULT = {"SSMR-24GA-SA": "sa_ht", "SSMR-24GA": "sa_ht"}   # system -> underlayment when the section names none
UNDERLAYMENT_ASSUMED = {"SSMR-24GA"}   # 1.26: default is an assumption here (named on the line), a spec on -SA
UNDERLAYMENTS = {"sa_ht": ("underlayment_sa_ht", "underlayment_sa", "SA high-temp underlayment"),
                 "sa": ("underlayment_sa", "underlayment_sa", "SA underlayment")}
STEEP = {"SHINGLE-ARCH", "TILE-CONCRETE"}   # systems priced with steep-slope waste

TEAROFF = {"none": (None, "none"), "singleply": ("tearoff_singleply", "singleply"),
           "bur_gravel": ("tearoff_bur_gravel", "bur_gravel"), "modbit": ("tearoff_modbit", "modbit"),
           "shingle": ("tearoff_shingle", "shingle"), "tile": ("tearoff_tile", "tile")}


def pitch_factor(rise_per_12):
    return math.sqrt(1 + (rise_per_12 / 12.0) ** 2)


def _r(x):
    return round(x + 1e-9, 2)


def fmt_uc(x, sign="$"):
    """1.24: a unit cost printed with every decimal it has (2 to 4), so printed qty x printed unit cost = amount."""
    t = f"{x:,.4f}".rstrip("0")
    whole, _, dec = t.partition(".")
    return f"{sign}{whole}.{dec.ljust(2, '0')}"


def company_markup(subtotal, R=RATES):
    """the company's Edge recap chain (the calibration job, both scopes): SubTotal -> + OH & Profit (ohp_pct on cost) = Contract Amount
    -> + Permit (permit_pct of contract) = Selling Price. Returns (ohp, contract, permit, selling)."""
    ohp = _r(subtotal * R["ohp_pct"])
    contract = _r(subtotal + ohp)
    permit = _r(contract * R["permit_pct"])
    return ohp, contract, permit, _r(contract + permit)


def estimate(job, rates=RATES):
    """Price a job. Two markup models:
    - seed (SEED_RATES): direct -> contingency -> overhead on cost -> profit on cost+OH -> bond; permit inside direct.
      warranty, engineering, supervision = 10% of labor man-days), no contingency, OH&P 30% on cost, permit 1% of the
      contract amount (after OH&P), bond at the calibrated rate if required. Labor at the trade rate (roofing / metal)."""
    R = rates
    pa = R.get("markup_model") == "ohp_on_cost"
    crew_mh_day = R["crew_size"] * R["hours_per_day"]
    lines = []   # (category, item, qty, unit, unit_cost, amount)
    lkeys = {}   # 1.26: line index -> every RATES key that priced it (material key + production/labor/detail keys)
    meta = {}    # v1.6: line index -> {"key": RATES path, "waste": waste fraction} for material_list.py (lines unchanged)
    used = set()   # v1.15: every RATES key this job used (-> est["seed_keys"])
    labor_mh = 0.0
    scope_mh = {}   # v1.15: labor man-hours per scope family (supervision = % of labor MD)
    rate_metal = R.get("labor_rate_mh_metal", R["labor_rate_mh"])

    def add(cat, item, qty, unit, uc, key=None, waste=0.0, uses=()):
        q = _r(qty)          # 1.24: amount = the quantity as printed x the unit cost, so every line checks by hand
        amt = _r(q * uc)
        lines.append((cat, item, q, unit, uc, amt))
        lkeys[len(lines) - 1] = sorted({k.strip() for k in (key or "").split(" + ") if k.strip()} | set(uses))   # 1.26
        if key:
            meta[len(lines) - 1] = {"key": key, "waste": waste}
            used.update(k.strip() for k in key.split(" + "))
        used.update(uses)
        return amt

    def labor(item, mh, scope, metal=False, uses=(), rate_key=None):
        nonlocal labor_mh
        labor_mh += mh
        scope_mh[scope] = scope_mh.get(scope, 0.0) + mh
        metal = metal or scope == "metal"   
        if rate_key and pa and rate_key in R:   
            add("Labor", item, mh, "mh", R[rate_key], uses=tuple(uses) + (rate_key,))
            return
        rk = "labor_rate_mh_metal" if (metal and pa) else "labor_rate_mh"
        add("Labor", item, mh, "mh", rate_metal if (metal and pa) else R["labor_rate_mh"], uses=tuple(uses) + (rk,))

    tot_sf = 0.0
    scope_sq = {}
    for s in job["sections"]:
        sf = s["plan_sf"] * pitch_factor(s.get("slope", 0.25))
        tot_sf += sf
        sq = sf / SQ
        sys_key = system_key(s["system"])
        scope = scope_of(sys_key)
        scope_sq[scope] = scope_sq.get(scope, 0.0) + sq   # v2.2 job-cost size rule
        is_metal = sys_key.startswith("SSMR")
        mem, prod_key, extras = SYSTEMS[sys_key]
        name = s.get("name", "Roof")

        # tear-off
        t_prod, t_debris = TEAROFF[s.get("tearoff", "none")]
        layers = s.get("tearoff_layers", 1 if t_prod else 0)
        if t_prod:
            days = sq * layers / R["prod"][t_prod]
            labor(f"{name}: tear-off ({layers} layer)", days * crew_mh_day, scope, uses=(f"prod.{t_prod}",))
            hauls = math.ceil(sq * layers / R["debris_sq_per_haul"][t_debris])
            add("Equipment", f"{name}: debris haul 30-yd", hauls, "ea", R["dumpster_haul"], uses=("dumpster_haul",))

        # insulation
        ins_in = s.get("insul_avg_in", 0)
        if ins_in:
            board = R.get("insul_board_in", 2.0)   
            ins_layers = s.get("insul_layers", max(1, math.ceil(round(ins_in / board, 6))))
            mat = R["mat_sf"]["polyiso_per_inch"] * ins_in + (R["mat_sf"]["tapered_premium"] if s.get("tapered") else 0)
            add("Material", f"{name}: polyiso {ins_in}\" avg{' tapered' if s.get('tapered') else ''}",
                sf * (1 + R["waste"]["insulation"]), "sf", _r(mat),
                "mat_sf.polyiso_per_inch" + (" + mat_sf.tapered_premium" if s.get("tapered") else ""), R["waste"]["insulation"],
                uses=("waste.insulation",))
            meta[len(lines) - 1]["layers"] = ins_layers   # 1.30: order packs = SF x layers / 32 (Material List, RFQ)
            days = sq * ins_layers / R["prod"]["insulation_per_layer"]
            labor(f"{name}: insulation ({ins_layers} layers)", days * crew_mh_day, scope,
                  uses=("prod.insulation_per_layer",) + (("insul_board_in",) if "insul_board_in" in R else ()))
            if pa and is_metal:   
                add("Material", f"{name}: insulation fasteners + plates (through to deck)", sf, "sf",
                    R["mat_sf"]["ssmr_insul_fasteners"], "mat_sf.ssmr_insul_fasteners")
            elif pa:              
                if sys_key.startswith("SBS"):   
                    add("Material", f"{name}: insulation fasteners + plates (through to deck)", sf, "sf",
                        R["mat_sf"]["modbit_insul_fasteners"], "mat_sf.modbit_insul_fasteners")
                fdays = sq / R["prod"]["insulation_fasten"]
                labor(f"{name}: insulation fastening", fdays * crew_mh_day, scope, uses=("prod.insulation_fasten",))
        if s.get("coverboard"):
            add("Material", f"{name}: 1/2\" HD cover board", sf * (1 + R["waste"]["insulation"]), "sf",
                R["mat_sf"]["coverboard_half_hd"], "mat_sf.coverboard_half_hd", R["waste"]["insulation"])
            days = sq / R["prod"]["coverboard"]
            labor(f"{name}: cover board", days * crew_mh_day, scope, uses=("prod.coverboard",))

        # v1.10 LWIC base (specialty subcontract, priced per SF of roof area) - base sheet comes with the SBS system
        if s.get("lwic"):
            add("Subcontract", f"{name}: LWIC insulating concrete + EPS base (subcontract)", sf, "sf", R["sub_sf"]["lwic"],
                uses=("sub_sf.lwic",))
            if pa:   # v1.15: base sheet fastened into LWIC (Zonotite base sheet fasteners)
                add("Material", f"{name}: base sheet fasteners into LWIC", sf, "sf", R["mat_sf"]["lwic_base_fasteners"],
                    "mat_sf.lwic_base_fasteners")
        # v1.10 self-adhered underlayment as its own line (material + labor)
        ul = s.get("underlayment") or UNDERLAYMENT_DEFAULT.get(sys_key)
        if ul == "none":   
            ul = None
        if ul:
            ukey, uprod, ulabel = UNDERLAYMENTS[ul]
            if not s.get("underlayment") and sys_key in UNDERLAYMENT_ASSUMED:
                ulabel += " (assumed - none named)"
            add("Material", f"{name}: {ulabel}", sf * (1 + R["waste"]["membrane"]), "sf", R["mat_sf"][ukey],
                f"mat_sf.{ukey}", R["waste"]["membrane"])
            udays = sq / R["prod"][uprod]
            labor(f"{name}: {ulabel} install", udays * crew_mh_day, scope, uses=(f"prod.{uprod}",))

        # membrane / system
        wkey = "metal" if is_metal else ("steep" if sys_key in STEEP else "membrane")
        add("Material", f"{name}: {sys_key} field", sf * (1 + R["waste"][wkey]), "sf", R["mat_sf"][mem],
            f"mat_sf.{mem}", R["waste"][wkey], uses=(f"waste.{wkey}",))
        no_base = bool(pa and sbs_no_base(s, R))
        for e in extras:
            if pa and e == "fasteners_plates" and s.get("lwic"):   # v1.24 audit: the base sheet on LWIC is fastened with
                continue                                         # the Zonotite fasteners above - no second fastener line
            if pa and e == "base_sheet" and no_base:   
                continue                               # (Parabase FS 77.16 SQ = the LWIC area only; no base sheet on ISO)
            if pa and e == "fasteners_plates" and s.get("insul_avg_in") and sys_key.startswith("SBS"):   
                continue   # over ISO has ONE fastener set (8in UltraFast + 3in plates, priced above); base sheet not fastened
            add("Material", f"{name}: {e.replace('_', ' ')}", sf, "sf", R["mat_sf"][e], f"mat_sf.{e}")
        if pa and sys_key.startswith("SBS"):   
            add("Material", f"{name}: torch / primer / cement / granules", sf, "sf", R["mat_sf"]["modbit_accessories"],
                "mat_sf.modbit_accessories")
        if no_base:   
            prod_key = "modbit_2ply_no_base"
        days = sq / R["prod"][prod_key]
        labor(f"{name}: {sys_key} install", days * crew_mh_day, scope, metal=is_metal, uses=(f"prod.{prod_key}",))

        # wind-zone escalation (only if the wind plan gave zone shares) — knowledge/03
        wz = s.get("wind_zones")
        if wz:
            W = R["wind_mult"]
            pp, cp = wz.get("perim_pct", 0), wz.get("corner_pct", 0)
            mf = pp * (W["mat_perim"] - 1) + cp * (W["mat_corner"] - 1)
            for e in extras:
                if e in ("fasteners_plates", "adhesive") and mf:
                    add("Material", f"{name}: {e.replace('_', ' ')} wind-zone add (Z2 {pp:.0%} / Z3 {cp:.0%})",
                        sf * mf, "sf", R["mat_sf"][e], f"mat_sf.{e}", uses=("wind_mult",))
            lf = pp * (W["labor_perim"] - 1) + cp * (W["labor_corner"] - 1)
            if lf:
                labor(f"{name}: wind-zone attachment labor add", days * crew_mh_day * lf, scope, metal=is_metal,
                      uses=("wind_mult",))

        # details & sheet metal (v1.15: sheet metal at the metal labor rate; hatch / ladder post / blocking added)
        METAL = ("edge_lf", "coping_lf", "gutter_lf", "downspout_lf", "drip_lf", "ridge_lf", "valley_lf", "head_wall_lf")
        for k, unit in (("pipe", "ea"), ("curb", "ea"), ("drain", "ea"), ("scupper", "ea"),
                        ("edge_lf", "lf"), ("coping_lf", "lf"), ("wall_flash_lf", "lf"),
                        ("vent", "ea"), ("ridge_lf", "lf"), ("drip_lf", "lf"), ("valley_lf", "lf"),
                        ("gutter_lf", "lf"), ("downspout_lf", "lf"), ("walkway_sf", "sf"),   # v1.10 last three
                        ("hatch", "ea"), ("ladder_post", "ea"), ("blocking_lf", "lf"),       # v1.15
                        ("head_wall_lf", "lf"), ("coping_corner", "ea"), ("coping_end", "ea"),   # v1.17 / v1.17b
                        ("high_wall_flash_lf", "lf")):                                           # 1.28
            q = s.get(k, 0)
            if k == "drain" and s.get("overflow_drain"):   # 1.28 reverse audit: a hand-written job's overflow drains were
                q = q + s["overflow_drain"]                 # silently dropped; priced on the drain line (as takeoff_run does)
            if q and k in R["mat_unit"]:
                mf = 1 + (R["waste"]["metal"] if unit == "lf" else 0)
                add("Material", f"{name}: {k.replace('_lf', '').replace('_sf', '')} material", q * mf, unit,
                    R["mat_unit"][k], f"mat_unit.{k}", mf - 1)
                mh_key = f"detail_mh.{k}"
                rate_key = None
                if pa and scope != "metal":   
                    rate_key = SBS_SM_RATE.get(k)
                    if k in R.get("detail_mh_sbs", {}):
                        mh_key = f"detail_mh_sbs.{k}"
                mh = q * R[mh_key.split(".")[0]][k]
                if mh:
                    labor(f"{name}: {k.replace('_lf', '').replace('_sf', '')} labor", mh, scope, metal=k in METAL,
                          uses=(mh_key,), rate_key=rate_key)

        # v1.17 rakes run up the slope: takeoff edge_lf is the plan length; add the sloped excess at edge rates
        if s.get("rake_plan_lf") and R.get("rake_slope", True) and s.get("slope", 0) >= 2:
            q = s["rake_plan_lf"] * (pitch_factor(s["slope"]) - 1); mf = 1 + R["waste"]["metal"]
            if q > 0 and "edge_lf" in R["mat_unit"]:
                add("Material", f"{name}: rake length on slope add ({s['rake_plan_lf']:,.1f} LF plan x "
                    f"{pitch_factor(s['slope']) - 1:.4f})", q * mf, "lf", R["mat_unit"]["edge_lf"], "mat_unit.edge_lf", mf - 1)
                labor(f"{name}: rake length on slope add labor", q * R["detail_mh"]["edge_lf"], scope, metal=True,
                      uses=("detail_mh.edge_lf",))
                if pa:
                    used.add("rake_slope")

        # 947.59 LF vs gutter 954.78 LF). Priced at the edge-metal rates; quantity = the section's gutter LF.
        if pa and R.get("eave_trim_at_gutter") and scope == "metal" and s.get("gutter_lf"):
            q = s["gutter_lf"]; mf = 1 + R["waste"]["metal"]
            add("Material", f"{name}: eave trim at gutter material", q * mf, "lf", R["mat_unit"]["edge_lf"],
                "mat_unit.edge_lf", mf - 1)
            used.add("eave_trim_at_gutter")
            labor(f"{name}: eave trim at gutter labor", q * R["detail_mh"]["edge_lf"], scope, metal=True,
                  uses=("detail_mh.edge_lf",))

    # v1.10 job-level downspouts (count x eave height when the plan does not tie each downspout to a roof)
    if job.get("downspout_lf"):
        q = job["downspout_lf"]; mf = 1 + R["waste"]["metal"]
        add("Material", "Job-wide: downspout material", q * mf, "lf", R["mat_unit"]["downspout_lf"],
            "mat_unit.downspout_lf", mf - 1)
        ds_scope = "metal" if any(scope_of(s["system"]) == "metal" for s in job["sections"]) else "roofing"
        if pa and ds_scope != "metal" and "downspout_lf" in R.get("detail_mh_sbs", {}):   
            labor("Job-wide: downspout labor", q * R["detail_mh_sbs"]["downspout_lf"], ds_scope,
                  uses=("detail_mh_sbs.downspout_lf",), rate_key="labor_rate_mh_downspout_sbs")
        else:
            labor("Job-wide: downspout labor", q * R["detail_mh"]["downspout_lf"], ds_scope, metal=True,
                  uses=("detail_mh.downspout_lf",))

    tot_sq = tot_sf / SQ
    scaled_scopes = {}
    scopes = sorted({scope_of(s["system"]) for s in job["sections"]})
    if pa:   
        for sc in scopes:
            C = R["scope_costs"][sc]
            tag = "metal roofing" if sc == "metal" else "membrane roofing"
            f, why = scope_cost_factor(sc, scope_sq.get(sc, 0.0), R)
            if f != 1.0:
                scaled_scopes[sc] = {"factor": f, "scope_sq": _r(scope_sq.get(sc, 0.0)), "why": why}
            sk = ("scope_costs", "scope_cost_scaling") if f != 1.0 else ("scope_costs",)
            ftag = f" (x{f:.2f} size rule)" if f != 1.0 else ""
            for item, md in C["labor"]:
                fx = f if _scales(item, R) else 1.0
                labor(f"Job ({tag}): {item}" + (ftag if fx != 1.0 else ""), md * fx * R["hours_per_day"], sc,
                      metal=(sc == "metal"), uses=sk if fx != 1.0 else ("scope_costs",))
            for item, n, unit, uc in C["equipment"]:
                fx = f if (_scales(item, R) and unit == "day") else 1.0
                nn = max(1, math.ceil(n * fx - 1e-9)) if fx != 1.0 else n
                add("Equipment", f"Job ({tag}): {item}" + (ftag if fx != 1.0 else ""), nn, unit, uc,
                    uses=sk if fx != 1.0 else ("scope_costs",))
            for cat_, item, amt in C["other"]:
                fx = f if _scales(item, R) else 1.0
                add(cat_, f"Job ({tag}): {item}" + (ftag if fx != 1.0 else ""), 1, "ls", _r(amt * fx),
                    uses=sk if fx != 1.0 else ("scope_costs",))
            sup_md = math.ceil(scope_mh.get(sc, 0.0) / R["hours_per_day"] * R["supervision"]["md_per_labor_md"] - 1e-9)
            add("General Cond.", f"Job ({tag}): supervision ({sup_md} MD = 10% of labor man-days)", sup_md, "md",
                R["supervision"]["rate_md"][sc], uses=("supervision",))
    crew_days = labor_mh / crew_mh_day
    work_days = math.ceil(crew_days / max(1, job.get("crews", 1)))
    schedule = {}
    if pa and R.get("schedule_crew"):   
        for sc, mh in scope_mh.items():
            crew = R["schedule_crew"].get(sc)
            if crew and mh:
                md = mh / R["hours_per_day"]
                schedule[sc] = {"labor_md": _r(md), "crew": crew,
                                "days": math.ceil(round(md / crew / max(1, job.get("crews", 1)), 6))}
        if schedule:
            work_days = sum(v["days"] for v in schedule.values())
            used.update(("schedule_crew", "hours_per_day"))

    # general conditions / equipment
    if job.get("crane_days") or not pa:
        add("Equipment", "Crane / hoisting", job.get("crane_days", 0), "day", R["crane_day"],
            uses=("crane_day",) if job.get("crane_days") else ())
    if not pa:
        add("General Cond.", "Superintendent / foreman", work_days, "day", R["super_per_day"], uses=("super_per_day",))
        add("General Cond.", "Fall protection & safety", work_days, "day", R["safety_per_day"], uses=("safety_per_day",))
        add("General Cond.", "Mobilization / demobilization", 1, "ls", R["mobilization"], uses=("mobilization",))
    for extra in job.get("extras", []):   # e.g. ("Subcontract", "Deck replacement allowance", 1, "ls", 5000)
        add(*extra)

    # v1.17c: FBC defines the High-Velocity Hurricane Zone as Miami-Dade + Broward counties (knowledge/03): a job in
    # those counties is HVHZ unless the job says otherwise (hvhz: False) - HVHZ-county work must never price non-HVHZ.
    hv = job.get("hvhz")
    if hv is None:
        hv = str(job.get("county") or "").strip().lower().replace(" county", "") in HVHZ_COUNTIES
    warr = job.get("warranty_years", 20)
    if not pa:
        add("Soft Cost", f"Manufacturer {warr}-yr NDL warranty fee", tot_sq, "sq", R["mfr_warranty_per_sq"].get(warr, 0),
            uses=("mfr_warranty_per_sq",))
    if hv:
        add("Soft Cost", "HVHZ wind design (RAS 127 / ASCE 7) + NOA package", 1, "ls", R["hvhz_engineering"],
            uses=("hvhz_engineering",))

    def cat(c):
        return _r(sum(l[5] for l in lines if l[0] == c))

    mat = cat("Material")
    if hv:
        prem = _r(mat * R["noa_premium_pct"])
        lines.append(("Material", "HVHZ / NOA-approved assembly premium", 1, "ls", prem, prem))
        used.add("noa_premium_pct")
        mat = _r(mat + prem)
    trate = sales_tax_rate(job)
    tax = _r(mat * trate)
    lines.append(("Material", f"Sales tax on materials ({trate:.1%})" if trate else
                  "Sales tax on materials (exempt - owner direct purchase)", 1, "ls", tax, tax))
    mat = _r(mat + tax)

    direct_wo_permit = _r(sum(l[5] for l in lines))
    rnd = job.get("round_to", 500)
    if pa:
        contingency = 0.0
        cost_wo_permit = direct_wo_permit
        overhead, contract, permit, _sell = company_markup(cost_wo_permit, R)   # Company Edge recap chain
        profit = 0.0                                             # (Company carries OH and profit as one markup)
        lines.append(("Soft Cost", "Permit (1% of contract amount)", 1, "ls", permit, permit))
        used.update(("ohp_pct", "permit_pct", "contingency_pct"))
        direct = _r(direct_wo_permit + permit)
        cost = direct
        bond = _r((contract + permit) * R["bond_pct"]) if job.get("bond") else 0.0
        price_raw = _r(contract + permit + bond)
    else:
        permit = _r(direct_wo_permit * R["permit_pct"])
        lines.append(("Soft Cost", "Permit & inspections (allowance)", 1, "ls", permit, permit))
        direct = _r(direct_wo_permit + permit)
        contingency = _r(direct * R["contingency_pct"])
        cost = _r(direct + contingency)
        overhead = _r(cost * R["overhead_pct"])
        profit = _r((cost + overhead) * R["profit_pct"])
        bond = _r((cost + overhead + profit) * R["bond_pct"]) if job.get("bond") else 0.0
        price_raw = _r(cost + overhead + profit + bond)
        used.update(("permit_pct", "contingency_pct", "overhead_pct", "profit_pct"))
    if job.get("bond"):
        used.add("bond_pct")
    price = float(math.ceil(price_raw / rnd) * rnd)

    by_cat = {}
    for c in ("Material", "Labor", "Equipment", "General Cond.", "Subcontract", "Soft Cost"):
        v = cat(c)
        if v:
            by_cat[c] = v
    assert abs(sum(by_cat.values()) - direct) < 0.05, "category roll-up does not reconcile to direct cost"
    seed_keys = sorted(u for u in used if u not in CALIBRATED) if not R["meta"]["seed"] else sorted(used)
    return {
        "job": job.get("name", "Untitled"),
        "seed_rates": bool(R["meta"]["seed"] or seed_keys),          # v1.15: seed only if the job used a seed rate
        "seed_keys": seed_keys, "rates_version": R["meta"]["version"],
        "rate_keys": sorted(used),                                     # v1.18b: every RATES key priced (AI Justification)
        "markup_model": "ohp_on_cost" if pa else "seed", "ohp_pct": R.get("ohp_pct") if pa else None,
        "steep": any(s["system"] in STEEP for s in job["sections"]),
        "roof_sf": _r(tot_sf), "roof_sq": _r(tot_sq),
        "labor_mh": _r(labor_mh), "crew_days": _r(crew_days), "work_days": work_days, "schedule": schedule,
        "scope_cost_scaling": scaled_scopes,                           
        "lines": lines, "by_category": by_cat, "mat_meta": meta, "line_keys": lkeys, "tax_rate": trate,
        "direct": direct, "contingency": contingency, "cost": cost,
        "overhead": overhead, "profit": profit, "bond": bond,
        "price_raw": price_raw, "price": price,
        "per_sf": _r(price / tot_sf), "per_sq": _r(price / tot_sq),
        "margin_on_price": _r((price - cost) / price * 100),
    }


def to_sov(est):
    """Collapse the estimate into client-facing SOV rows (markup spread pro-rata, last row absorbs rounding)."""
    groups = [("Mobilization & General Conditions", ["General Cond."]),
              ("Tear-Off & Disposal", None),
              ("Insulation & Cover Board", None),
              ("Roof Membrane System" if not est.get("steep") and not any(
                  re.search(r": (SSMR|METAL)", l[1]) for l in est["lines"]) else "Roof System", None),   # 1.27: metal panels
              ("Flashings, Sheet Metal & Accessories", None),
              ("Equipment & Hoisting", ["Equipment"]),
              ("Permits, Engineering & Manufacturer Warranty", ["Soft Cost"])]

    def bucket(l):
        # the words of the ITEM pick the row, never the roof's name ("Event Center: TPO field" is not a vent)
        c, item = l[0], l[1].split(": ", 1)[-1].lower()
        if c == "Subcontract" and "insulating concrete" in item:   # v1.10 LWIC base = insulation scope
            return 2
        if c in ("General Cond.", "Subcontract"):
            return 0
        if c == "Soft Cost":
            return 6
        if c == "Equipment":
            return 1 if "debris" in item else 5
        if "tear-off" in item:
            return 1
        if "polyiso" in item or "insulation" in item or "cover board" in item:
            return 2
        if any(k in item for k in ("pipe", "curb", "drain", "scupper", "edge", "coping", "wall_flash", "wall flash",
                                   "vent", "ridge", "drip", "valley", "gutter", "downspout", "walkway",
                                   # 1.27 reverse audit: sheet metal / accessories that were landing in the roof-system row
                                   "head_wall", "head wall", "rake", "hatch", "ladder_post", "ladder", "blocking",
                                   "splash block")):
            return 4
        return 3

    raw = [0.0] * len(groups)
    tax = 0.0
    for l in est["lines"]:
        if l[1].startswith("Sales tax") or l[1].startswith("HVHZ / NOA"):
            tax += l[5]          # spread pro-rata across material-bearing buckets below
            continue
        raw[bucket(l)] += l[5]
    mat_b = [1, 2, 3, 4]
    base = sum(raw[i] for i in mat_b)
    for i in mat_b:
        raw[i] += tax * raw[i] / base if base else 0
    factor = est["price"] / est["direct"]
    rows, running = [], 0.0
    nz = [i for i, v in enumerate(raw) if v]
    for i in nz:
        amt = round(raw[i] * factor, 0) if i != nz[-1] else est["price"] - running
        running += amt
        rows.append((groups[i][0], "", f"${amt:,.2f}"))
    rows.append(("Base Bid Total", "", f"${est['price']:,.2f}", "total"))
    assert abs(running - est["price"]) < 0.01
    return rows


def cost_matrix(est, job):
    """v2.2 breakdown (Gaizka): the bid split by scope x cost category, in integer cents, summing EXACTLY to the bid.
    Lines go to the scope of their roof / 'Job (<scope> roofing)' tag (same rule as scope_split); sales tax by scope
    material; other shared lines and the markup (OH&P, permit, bond, rounding = price - direct) pro-rata to each scope's
    direct cost. Largest-remainder rounding keeps every row and column consistent to the cent."""
    sec_scope = {s.get("name", "Roof"): scope_of(system_key(s["system"])) for s in job["sections"]}
    scopes = sorted(set(sec_scope.values())) or ["roofing"]
    cats = list(est["by_category"].keys())
    cell = {(sc, c): 0.0 for sc in scopes for c in cats}
    shared = {c: 0.0 for c in cats}; tax = 0.0
    for l in est["lines"]:
        n = next((n for n in sec_scope if l[1].startswith(n + ":")), None)
        m = re.match(r"Job \((\w+) roofing\):", l[1])
        sc = sec_scope[n] if n else ({"metal": "metal", "membrane": "roofing"}.get(m.group(1)) if m else None)
        if sc is None and l[1].startswith("Job-wide: downspout"):
            sc = "metal" if "metal" in scopes else scopes[0]
        if sc in scopes:
            cell[(sc, l[0])] = cell.get((sc, l[0]), 0.0) + l[5]
        elif l[1].startswith("Sales tax"):
            tax += l[5]
        else:
            shared[l[0]] = shared.get(l[0], 0.0) + l[5]
    mat = {sc: cell.get((sc, "Material"), 0.0) for sc in scopes}
    tm = sum(mat.values())
    for sc in scopes:
        cell[(sc, "Material")] += tax * (mat[sc] / tm if tm else 1 / len(scopes))
    d = {sc: sum(cell[(sc, c)] for c in cats) for sc in scopes}
    base = sum(d.values()) or 1.0
    for c, v in shared.items():
        for sc in scopes:
            cell[(sc, c)] += v * d[sc] / base
    d = {sc: sum(cell[(sc, c)] for c in cats) for sc in scopes}
    base = sum(d.values()) or 1.0
    markup = est["price"] - est["direct"]
    cols = cats + ["OH&P, bond & rounding"]
    for sc in scopes:
        cell[(sc, cols[-1])] = markup * d[sc] / base
    # inside a scope the rounding difference rides on the markup column; cents by largest remainder
    target = scope_split(est, job)
    flo = {}
    for sc in scopes:
        cell[(sc, cols[-1])] += target[sc] - sum(cell.get((sc, c), 0.0) for c in cols)
        keys = [(sc, c) for c in cols]
        raw = {k: cell.get(k, 0.0) * 100 for k in keys}
        f_ = {k: math.floor(raw[k] + 1e-6) for k in keys}
        short = int(round(target[sc] * 100)) - sum(f_.values())
        for k in sorted(keys, key=lambda k: raw[k] - f_[k], reverse=True)[:max(0, short)]:
            f_[k] += 1
        flo.update(f_)
    rows = [{"scope": sc, **{c: flo[(sc, c)] / 100 for c in cols}, "total": sum(flo[(sc, c)] for c in cols) / 100}
            for sc in scopes]
    return {"cols": cols, "rows": rows, "total": sum(flo.values()) / 100}


def scope_split(est, job):
    """1.27 reverse audit: the bid price split by scope (metal / roofing), from the ONE combined estimate, so the bid's
    price-by-roof subtotals, the PM and the Bid vs Actual all show the same scope numbers. Lines go to the scope of their
    roof; 'Job (<scope> roofing)' lines to that scope; downspouts ride with metal (the calibration job's SMR recap carries
    them); sales tax by each scope's taxable material; anything else shared (permit, crane, ...) pro-rata to the scope's
    largest scope absorbs the difference so the scopes add up to est['price'] exactly."""
    sec_scope = {s.get("name", "Roof"): scope_of(s["system"]) for s in job["sections"]}
    scopes = sorted(set(sec_scope.values()))
    if len(scopes) < 2:
        return {scopes[0] if scopes else "roofing": est["price"]}
    d = {sc: 0.0 for sc in scopes}; mat = {sc: 0.0 for sc in scopes}; tax = rest = 0.0
    for l in est["lines"]:
        n = next((n for n in sec_scope if l[1].startswith(n + ":")), None)
        m = re.match(r"Job \((\w+) roofing\):", l[1])
        sc = sec_scope[n] if n else ({"metal": "metal", "membrane": "roofing"}.get(m.group(1)) if m else None)
        if sc is None and l[1].startswith("Job-wide: downspout"):
            sc = "metal" if "metal" in d else scopes[0]
        if sc in d:
            d[sc] += l[5]
            if l[0] == "Material":
                mat[sc] += l[5]
        elif l[1].startswith("Sales tax"):
            tax += l[5]
        else:
            rest += l[5]
    tm = sum(mat.values())
    for sc in scopes:
        d[sc] += tax * (mat[sc] / tm if tm else 1 / len(scopes))
    base = sum(d.values())
    alloc = {sc: d[sc] + rest * d[sc] / base for sc in scopes}
    raw = {sc: est["price_raw"] * alloc[sc] / est["direct"] for sc in scopes}
    out = {sc: math.ceil(round(raw[sc], 6) / 500.0) * 500.0 for sc in scopes}
    big = max(scopes, key=lambda sc: raw[sc])
    out[big] += est["price"] - sum(out.values())
    return out


def by_section(est, job):
    """Allocate the bid price to roof sections / buildings (for owner bid forms that ask per building).
    Section-specific lines go to their section; shared lines (GC, crane, permit, tax, warranty) are spread
    pro-rata to section direct cost. Last section absorbs rounding so the total equals est['price'] exactly."""
    names = [s.get("name", "Roof") for s in job["sections"]]
    own = {n: 0.0 for n in names}
    shared = 0.0
    for l in est["lines"]:
        n = next((n for n in names if l[1].startswith(n + ":")), None)
        if n:
            own[n] += l[5]
        else:
            shared += l[5]
    base = sum(own.values())
    factor = est["price"] / est["direct"]
    out, running = [], 0.0
    sq = {s.get("name", "Roof"): s["plan_sf"] * pitch_factor(s.get("slope", 0.25)) / SQ for s in job["sections"]}
    sc_of = {s.get("name", "Roof"): scope_of(s["system"]) for s in job["sections"]}
    split = scope_split(est, job)   # 1.27 reverse audit: roofs share their OWN scope's price (bid subtotals = BvA scopes)
    if len(split) > 1:
        amt_of = {}
        for sc, p in split.items():
            ns_ = [n for n in names if sc_of[n] == sc]
            ob = sum(own[n] for n in ns_)
            run = 0.0
            for i, n in enumerate(ns_):
                a = round(p * own[n] / ob, 0) if (i < len(ns_) - 1 and ob) else p - run
                run += a; amt_of[n] = a
        for n in names:
            running += amt_of[n]; out.append((n, round(sq[n], 1), amt_of[n]))
        assert abs(running - est["price"]) < 0.01
        return out
    for i, n in enumerate(names):
        raw = (own[n] + shared * own[n] / base) * factor if base else 0
        amt = round(raw, 0) if i < len(names) - 1 else est["price"] - running
        running += amt
        out.append((n, round(sq[n], 1), amt))
    assert abs(running - est["price"]) < 0.01
    return out


def benchmark(est, job, references=()):
    """Deliverable 2 margin/benchmark check. Returns list of plain-language flag strings.
    system family, flag variance > 10%. references: [{"name","system","per_sf"}] (see references.py)."""
    out = []
    secs = {s.get("name", "Roof"): s for s in job["sections"]}
    for n, sq, amt in by_section(est, job):
        s = secs[n]
        ssf = s["plan_sf"] * pitch_factor(s.get("slope", 0.25))   # exact SF (by_section rounds squares for display)
        psf = amt / ssf if ssf else 0
        fam = BAND_OF.get(s["system"], "low-slope")
        band = SANITY_BANDS.get(fam) if fam else None
        # 1.24: $/SF on slope (the PM's basis; bid page 3 shows $/SF of plan area) + the largest cost lines named
        top = sorted((l for l in est["lines"] if l[1].startswith(n + ":")), key=lambda l: -l[5])[:3]
        why = "; ".join(f"{l[1].split(': ', 1)[1]} ${l[5]:,.0f}" for l in top)
        if band is None:
            out.append(f"{n}: ${psf:.2f}/SF on slope — no published band for {s['system']}; largest costs: {why}.")
        elif psf < band[0] or psf > band[1]:
            out.append(f"{n}: ${psf:.2f}/SF on slope is {'above' if psf > band[1] else 'below'} the public {fam} band "
                       f"${band[0]:.2f}–{band[1]:.2f}/SF; driven by {why}.")
        else:
            out.append(f"{n}: ${psf:.2f}/SF on slope is inside the public {fam} band ${band[0]:.2f}–{band[1]:.2f}/SF.")
        refs = [r for r in references if BAND_OF.get(r["system"], "low-slope") == fam]
        if refs:
            avg = sum(r["per_sf"] for r in refs) / len(refs)
            var = (psf - avg) / avg
            tag = "FLAG >10%" if abs(var) > 0.10 else "ok"
            out.append(f"{n}: {var:+.1%} vs Company reference avg ${avg:.2f}/SF ({len(refs)} job{'s' if len(refs) > 1 else ''}) — {tag}.")
    if not references:
        out.append("No Company reference projects loaded yet — benchmark is against public price bands only.")
    return out


def report_md(est):
    o = []
    if est["seed_rates"] and est.get("rates_version", "").startswith("pa-"):
        import calibration_map as _CM   # 1.27 reverse audit: same status vocabulary as every other sheet (not "seed")
        o.append(f"> **CALIBRATION WARNING — {len(est.get('seed_keys') or [])} rate(s) on this job are not on Company data "
                 "yet; every other rate is the company's own.** " + _CM.disclosure(est) + "\n")
    elif est["seed_rates"]:
        o.append("> **CALIBRATION WARNING — seed rates in use. Not a client number until RATES are calibrated to Company data.**\n")
    elif est.get("rates_version", "").startswith("pa-"):
        o.append(f"> Rates: **Company-calibrated ({est['rates_version']})** - every rate this job used comes from the company's own "
                 "the calibration job estimate or supplier quote (CAL_SOURCES / CALIBRATION-LOG.md).\n")
    o.append(f"# Internal Estimate — {est['job']}\n")
    o.append(f"Roof area **{est['roof_sf']:,.0f} SF ({est['roof_sq']:,.1f} sq)** · labor **{est['labor_mh']:,.0f} mh** "
             + (f"· **{est['labor_mh'] / RATES['hours_per_day']:,.1f} labor man-days** → {est['work_days']} working days ("
                + " + ".join(f"{sc} {v['days']} d at {v['crew']} men" for sc, v in est["schedule"].items()) + ", Company crews)\n"
                if est.get("schedule") else f"· **{est['crew_days']:.1f} crew-days** → {est['work_days']} working days\n"))
    o.append("| Category | Item | Qty | Unit | Unit $ | Amount |\n|---|---|---:|---|---:|---:|")
    for c, i, q, u, uc, a in est["lines"]:
        if a or "exempt" in i.lower():   # v2.2: a $0 tax-exempt line is a decision - show it
            o.append(f"| {c} | {i} | {q:,.2f} | {u} | {fmt_uc(uc, '')} | {a:,.2f} |")
    for sc, v in (est.get("scope_cost_scaling") or {}).items():   # v2.2 job-cost size rule, named
        o.append(f"\n> **Job-cost size rule ({sc}):** {v['why']}. Judgment rule, not Company data - confirm with Company.")
    o.append("\n## Roll-up (reconciled)\n| Line | Amount |\n|---|---:|")
    for k, v in est["by_category"].items():
        o.append(f"| {k} | {v:,.2f} |")
    o += [f"| **Direct cost** | **{est['direct']:,.2f}** |",
          f"| Contingency | {est['contingency']:,.2f} |",
          f"| **Total cost** | **{est['cost']:,.2f}** |",
          (f"| OH & profit ({est['ohp_pct']:.0%} on cost, Company) | {est['overhead']:,.2f} |" if est.get("ohp_pct") is not None
           else f"| Overhead | {est['overhead']:,.2f} |"),
          (f"| (profit carried in OH & profit) | 0.00 |" if est.get("ohp_pct") is not None else f"| Profit | {est['profit']:,.2f} |"),
          f"| Bond | {est['bond']:,.2f} |",
          f"| Computed price | {est['price_raw']:,.2f} |",
          f"| **Bid (rounded)** | **{est['price']:,.2f}** |",
          f"\n**${est['per_sf']:.2f}/SF · ${est['per_sq']:,.0f}/sq · OH+profit+bond = {est['margin_on_price']:.1f}% of price**"]
    return "\n".join(o)


EXAMPLE_JOB = {
    "name": "SAMPLE — 42,000 SF warehouse re-roof, Sample City (non-HVHZ)",
    "crews": 2, "crane_days": 4, "warranty_years": 20, "hvhz": False, "bond": False,
    "sections": [{
        "name": "Main roof", "plan_sf": 42000, "slope": 0.25,
        "tearoff": "bur_gravel", "tearoff_layers": 1,
        "insul_avg_in": 2.5, "tapered": True, "coverboard": True,
        "system": "TPO-60-FA",
        "pipe": 18, "curb": 9, "drain": 8, "scupper": 4,
        "edge_lf": 420, "coping_lf": 410, "wall_flash_lf": 380,
    }],
}

if __name__ == "__main__":
    e = estimate(EXAMPLE_JOB)
    print(report_md(e))
    print("\nSOV:", json.dumps(to_sov(e), indent=1))
