"""Project accounting (engine 1.25 skeleton - Gaizka, the owner 2026-12-10): WIP, over/under billing, pay applications,
retainage. Formulas are the industry-standard ones; the only Company inputs are contract terms, held as BLANK slots.

    wip_row(job)        percent complete by cost-to-cost (ASC 606 input method): % = cost to date / estimated total cost;
                        earned revenue = % x (contract + approved change orders); over/(under) billing = billed - earned;
                        estimated gross profit and profit earned to date. Every row reconciles to the cent.
    wip_schedule(jobs)  rows + totals (sum of rows, checked)
    pay_app(app)        AIA G702/G703-style: per SOV line scheduled value, work completed (previous + this period),
                        materials stored, total to date, % complete, balance to finish, retainage; certificate math
                        (earned less retainage, less previous certificates = current payment due).

Retainage % is a contract term: slot accounting.retainage_pct (or app["retainage_pct"] from the subcontract). Blank ->
status "AWAITING Company DATA", no payment amount. Lien waivers / release language are counsel's job: flagged, never drafted.
"""
import roofing_estimator as E

ACCT_SLOTS = {
    "accounting.retainage_pct": ("Retainage withheld on progress payments (default when the subcontract is silent)",
                                 "fraction (0.10 = 10%)", "Company standard subcontract terms / the job's subcontract"),
    "accounting.retainage_on_stored_pct": ("Retainage on materials stored", "fraction",
                                           "Company standard subcontract terms / the job's subcontract"),
}
E.RATES.setdefault("accounting", {})
for _k in ACCT_SLOTS:
    E.RATES["accounting"].setdefault(_k.split(".", 1)[1], None)
E.apply_intake()

r2 = E._r


def wip_row(j):
    """j = {"job", "contract", "change_orders" (approved), "est_total_cost", "cost_to_date", "billed_to_date"}"""
    rev = r2(j["contract"] + j.get("change_orders", 0.0))
    etc_ = j["est_total_cost"]
    pct = min(j["cost_to_date"] / etc_, 1.0) if etc_ else 0.0
    earned = r2(rev * pct)
    ob = r2(j["billed_to_date"] - earned)
    gp = r2(rev - etc_)
    row = {"job": j["job"], "revenue": rev, "est_total_cost": r2(etc_), "cost_to_date": r2(j["cost_to_date"]),
           "pct_complete": round(pct * 100, 2), "earned": earned, "billed": r2(j["billed_to_date"]),
           "over_billing": ob if ob > 0 else 0.0, "under_billing": -ob if ob < 0 else 0.0,
           "est_gross_profit": gp, "gp_pct": round(gp / rev * 100, 2) if rev else 0.0,
           "gp_earned": r2(earned - j["cost_to_date"]), "cost_to_complete": r2(etc_ - j["cost_to_date"]),
           "loss_job": gp < 0}
    assert abs(row["over_billing"] - row["under_billing"] - (row["billed"] - row["earned"])) < 0.005
    return row


def wip_schedule(jobs):
    rows = [wip_row(j) for j in jobs]
    keys = ("revenue", "est_total_cost", "cost_to_date", "earned", "billed", "over_billing", "under_billing",
            "est_gross_profit", "gp_earned", "cost_to_complete")
    tot = {k: r2(sum(r[k] for r in rows)) for k in keys}
    tot["net_over_under"] = r2(tot["over_billing"] - tot["under_billing"])
    assert abs(tot["net_over_under"] - (tot["billed"] - tot["earned"])) < 0.01
    return {"rows": rows, "totals": tot, "flags": [r["job"] + ": projected loss - recognise the full loss now (ASC 606)"
                                                 for r in rows if r["loss_job"]]}


def pay_app(app, R=None):
    """app = {"job", "app_no", "lines": [(item, scheduled_value, pct_complete_to_date, stored_materials)],
              "previous_certificates", "retainage_pct" (optional, from the subcontract)}"""
    R = R or E.RATES
    ret = app.get("retainage_pct", (R.get("accounting") or {}).get("retainage_pct"))
    ret_st = app.get("retainage_on_stored_pct", (R.get("accounting") or {}).get("retainage_on_stored_pct"))
    miss = [{"slot": k, "what": ACCT_SLOTS[k][0], "fill_from": ACCT_SLOTS[k][2]}
            for k, v in (("accounting.retainage_pct", ret), ("accounting.retainage_on_stored_pct", ret_st)) if v is None]
    rows = []
    for item, sv, pct, stored in app["lines"]:
        done = r2(sv * pct)
        rows.append({"item": item, "scheduled": r2(sv), "completed": done, "stored": r2(stored),
                     "to_date": r2(done + stored), "pct": round((done + stored) / sv * 100, 2) if sv else 0.0,
                     "balance": r2(sv - done - stored)})
    T = {k: r2(sum(r[k] for r in rows)) for k in ("scheduled", "completed", "stored", "to_date", "balance")}
    assert abs(T["to_date"] + T["balance"] - T["scheduled"]) < 0.01
    out = {"job": app["job"], "app_no": app.get("app_no"), "rows": rows, "totals": T,
           "legal": "Lien waivers / releases: use the company's counsel-approved forms (Fla. Stat. 713.20) - not drafted here."}
    if miss:
        out.update(status="AWAITING Company DATA", awaiting=miss, current_due=None)
        return out
    retain = r2(T["completed"] * ret + T["stored"] * ret_st)
    earned_less = r2(T["to_date"] - retain)
    due = r2(earned_less - app.get("previous_certificates", 0.0))
    out.update(status="PRICED", awaiting=[], retainage=retain, earned_less_retainage=earned_less,
               previous_certificates=r2(app.get("previous_certificates", 0.0)), current_due=due,
               balance_plus_retainage=r2(T["balance"] + retain))
    assert abs(out["earned_less_retainage"] + retain - T["to_date"]) < 0.005
    return out
