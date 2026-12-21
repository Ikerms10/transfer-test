"""Life-cycle cost (NPV) helper — knowledge/06 §2 (ASTM E917 method per Kalinger/CRCA).
Constant dollars + real discount rate. Every input must be sourced: initial cost from roofing_estimator,
service life / maintenance from Company or the manufacturer warranty, study period + rate from the client.
"""
import math

def npv_cost(option, years, rate):
    """option: {"name", "initial", "annual_maint", "service_life", "replacement" (default = initial),
    "residual": True to credit straight-line remaining life at end of study period}.
    Returns dict with npv and the cash-flow schedule."""
    if years <= 0 or rate < 0:
        raise ValueError("years > 0 and rate >= 0 required")
    life = option["service_life"]
    if life <= 0:
        raise ValueError("service_life must be > 0 (sourced, never assumed)")
    repl = option.get("replacement", option["initial"])
    df = lambda t: 1.0 / (1.0 + rate) ** t
    flows = [(0, "initial", option["initial"])]
    t = life
    while t < years:                       # replacements inside the study period
        flows.append((t, "replacement", repl)); t += life
    for y in range(1, years + 1):
        if option.get("annual_maint"):
            flows.append((y, "maintenance", option["annual_maint"]))
    if option.get("residual"):
        last = max([0] + [f[0] for f in flows if f[1] in ("initial", "replacement")])
        remaining = max(0.0, (last + life - years) / life)
        if remaining > 0:
            flows.append((years, "residual credit", -remaining * (repl if last else option["initial"])))
    npv = sum(a * df(t) for t, _, a in flows)
    return {"name": option.get("name", "option"), "npv": round(npv, 2), "flows": flows,
            "annualized": round(npv * (rate / (1 - (1 + rate) ** -years)) if rate else npv / years, 2)}

def compare(options, years, rate):
    res = sorted((npv_cost(o, years, rate) for o in options), key=lambda r: r["npv"])
    return res

def sensitivity(option, years, rates):
    return {r: npv_cost(option, years, r)["npv"] for r in rates}
