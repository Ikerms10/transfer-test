"""Repair / service calls and roof maintenance programs (engine 1.25 skeleton - Gaizka, the owner 2026-12-10).

All the logic is here and checked to the penny; every Company rate is a BLANK slot until Company sends its service rate sheet /
maintenance program. A blank slot never prices silently: the result is status "AWAITING Company DATA", total None, and the
list of slots that block it (each with the document that fills it). Fill slots through calibration intake
(apply_intake.py) - never by typing a number into this file.

    price_service_call(call)      -> repair / service ticket (labor by crew-hours, materials, trip, minimum, after-hours)
    price_maintenance(program)    -> inspection / maintenance agreement, per visit, per year, multi-year with escalation
"""
import math

import roofing_estimator as E

# slot key -> (what it is, unit, Company document that fills it)
SERVICE_SLOTS = {
    "service.labor_rate_hr": ("Service technician billable rate", "$/tech-hour", "Company service rate sheet"),
    "service.min_hours": ("Minimum billable hours per call", "hours", "Company service policy / rate sheet"),
    "service.trip_charge": ("Trip / truck charge per call", "$/call", "Company service rate sheet"),
    "service.material_markup_pct": ("Markup on service materials", "fraction (0.25 = 25%)", "Company service policy"),
    "service.after_hours_mult": ("After-hours / emergency labor multiplier", "x (1.5 = time and a half)", "Company service rate sheet"),
    "service.minimum_ticket": ("Minimum invoice per call", "$/call", "Company service rate sheet"),
}
MAINT_SLOTS = {
    "maintenance.labor_rate_hr": ("Maintenance technician rate", "$/tech-hour", "Company maintenance program price sheet"),
    "maintenance.inspect_sf_per_hr": ("Inspection speed", "SF per tech-hour", "Company maintenance crew log (SF inspected / hours)"),
    "maintenance.min_hours_visit": ("Minimum hours per visit", "hours", "Company maintenance program terms"),
    "maintenance.drain_clean_mh": ("Drain / scupper / gutter outlet cleaning", "man-hours each", "Company maintenance crew log"),
    "maintenance.report_fee": ("Inspection report with photos", "$/visit", "Company maintenance program price sheet"),
    "maintenance.repair_allowance": ("Minor repairs included per visit", "$/visit", "Company maintenance program terms"),
    "maintenance.visits_per_year": ("Visits per year in the standard program", "visits", "Company maintenance program terms"),
    "maintenance.escalation_pct": ("Annual escalation in multi-year agreements", "fraction (0.03 = 3%)", "Company maintenance agreement"),
}
E.RATES.setdefault("service", {})
E.RATES.setdefault("maintenance", {})
for _k in list(SERVICE_SLOTS) + list(MAINT_SLOTS):
    _g, _, _s = _k.partition(".")
    E.RATES[_g].setdefault(_s, None)
E.apply_intake()   # intake values for these slots (loaded before the slots existed) land now


def _get(key, R=None):
    g, _, s = key.partition(".")
    return ((R or E.RATES).get(g) or {}).get(s)


def _awaiting(keys, slots, R=None):
    return [{"slot": k, "what": slots[k][0], "unit": slots[k][1], "fill_from": slots[k][2]}
            for k in keys if _get(k, R) is None]


def _round_up(x, step=100.0):   # project rule: service pricing rounds UP to the next $100
    return math.ceil(round(x, 2) / step - 1e-9) * step


def price_service_call(call, R=None):
    """call = {"name", "labor": [(desc, crew, hours)], "materials": [(desc, qty, unit, unit_cost, source)],
               "after_hours": bool}. Material unit costs come with their own source (quote / receipt / Company list)."""
    need = ["service.labor_rate_hr", "service.min_hours", "service.trip_charge", "service.material_markup_pct",
            "service.minimum_ticket"] + (["service.after_hours_mult"] if call.get("after_hours") else [])
    miss = _awaiting(need, SERVICE_SLOTS, R)
    bad_mat = [m[0] for m in call.get("materials", []) if len(m) < 5 or not str(m[4] or "").strip()]
    if miss or bad_mat:
        return {"status": "AWAITING Company DATA" if miss else "MATERIAL SOURCE MISSING", "total": None, "awaiting": miss,
                "materials_without_source": bad_mat, "lines": []}
    g = lambda k: float(_get(k, R))
    rate = g("service.labor_rate_hr") * (g("service.after_hours_mult") if call.get("after_hours") else 1.0)
    lines = []
    hrs = sum(c * h for _, c, h in call.get("labor", []))
    bill = max(hrs, g("service.min_hours"))
    for d, c, h in call.get("labor", []):
        lines.append(("Labor", f"{d} ({c} tech x {h} h)", E._r(c * h), "tech-h", rate, E._r(E._r(c * h) * rate)))
    if bill > hrs:
        lines.append(("Labor", "Minimum billable hours (top-up)", E._r(bill - hrs), "tech-h", rate,
                      E._r(E._r(bill - hrs) * rate)))
    mk = g("service.material_markup_pct")
    for d, q, u, uc, src in call.get("materials", []):
        lines.append(("Material", f"{d} [{src}]", E._r(q), u, E._r(uc * (1 + mk)), E._r(E._r(q) * E._r(uc * (1 + mk)))))
    lines.append(("Trip", "Trip / truck charge", 1, "call", g("service.trip_charge"), E._r(g("service.trip_charge"))))
    sub = E._r(sum(l[5] for l in lines))
    floor = g("service.minimum_ticket")
    if sub < floor:
        lines.append(("Minimum", "Minimum invoice top-up", 1, "call", E._r(floor - sub), E._r(floor - sub)))
        sub = E._r(sum(l[5] for l in lines))
    total = _round_up(sub)
    assert abs(sum(l[5] for l in lines) - sub) < 0.005
    return {"status": "PRICED", "lines": lines, "subtotal": sub, "total": total, "rounding": E._r(total - sub),
            "awaiting": [], "billable_hours": E._r(max(hrs, g("service.min_hours")))}


def price_maintenance(program, R=None):
    """program = {"name", "roof_sf", "drains" (drains + scuppers + outlets), "years"}. Returns per visit / per year."""
    need = list(MAINT_SLOTS)
    if int(program.get("years", 1)) <= 1:
        need.remove("maintenance.escalation_pct")
    miss = _awaiting(need, MAINT_SLOTS, R)
    if miss:
        return {"status": "AWAITING Company DATA", "total": None, "awaiting": miss, "years": []}
    g = lambda k: float(_get(k, R))
    hrs = program["roof_sf"] / g("maintenance.inspect_sf_per_hr") + program.get("drains", 0) * g("maintenance.drain_clean_mh")
    hrs = E._r(max(hrs, g("maintenance.min_hours_visit")))
    visit_lines = [("Labor", "Inspection + drain cleaning", hrs, "tech-h", g("maintenance.labor_rate_hr"),
                    E._r(hrs * g("maintenance.labor_rate_hr"))),
                   ("Report", "Inspection report with photos", 1, "visit", g("maintenance.report_fee"), E._r(g("maintenance.report_fee"))),
                   ("Allowance", "Minor repairs included", 1, "visit", g("maintenance.repair_allowance"),
                    E._r(g("maintenance.repair_allowance")))]
    visit = E._r(sum(l[5] for l in visit_lines))
    vpy = int(g("maintenance.visits_per_year"))
    years, esc = [], (g("maintenance.escalation_pct") if int(program.get("years", 1)) > 1 else 0.0)
    for n in range(1, int(program.get("years", 1)) + 1):
        raw = E._r(visit * vpy * (1 + esc) ** (n - 1))
        years.append({"year": n, "raw": raw, "price": _round_up(raw)})
    return {"status": "PRICED", "visit_lines": visit_lines, "per_visit": visit, "visits_per_year": vpy,
            "years": years, "total": sum(y["price"] for y in years), "awaiting": []}
