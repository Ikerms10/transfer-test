"""kit.core - the domain-neutral estimating core every domain module plugs into.

The same rules that run the reference roofing engine (engine/), reduced to the parts any trade needs:

  * Rate table with a STATUS and a SOURCE on every value:
        COMPANY      - the company's own number, with the document it came from (only these may go to a client)
        PLACEHOLDER  - illustrative starter value shipped with the kit; NEVER market data, NEVER on a client quote
        JUDGMENT     - an estimator rule (not a number from a document); disclosed on the Justification sheet
  * Money in integer cents, one markup chain, round UP to a step.
  * Every estimate line records the rate keys and the quantity source that produced it (traceability).
  * Release gates: nothing is "released" unless every gate passes.

No third-party packages: this file must import on a bare Python 3.10+.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("COMPANY", "PLACEHOLDER", "JUDGMENT")


class RateError(ValueError):
    pass


def cents(x: float) -> int:
    """Dollars -> integer cents, half away from zero (no float drift in totals)."""
    return int(math.floor(abs(x) * 100 + 0.5)) * (1 if x >= 0 else -1)


def dollars(c: int) -> float:
    return c / 100.0


def fmt(c: int) -> str:
    return f"${c / 100:,.2f}"


def round_up(c: int, step_dollars: int) -> int:
    step = step_dollars * 100
    return int(math.ceil(c / step) * step) if step > 0 else c


# ---------------------------------------------------------------------------------------------- rates
class Rates:
    """A flat table of rates: key -> {value, unit, status, source}.

    Loaded from a domain's rates file, then (optionally) overlaid with the company's calibration file.
    A COMPANY value without a source document is refused. Unknown keys in an overlay are refused.
    """

    def __init__(self, table: dict, name: str = "rates"):
        self.name = name
        self.t = {}
        for k, v in table.items():
            if k.startswith("_"):
                continue
            self._put(k, v, base=True)
        self.used: set[str] = set()

    def _put(self, k, v, base=False):
        if not isinstance(v, dict) or "value" not in v:
            raise RateError(f"{k}: every rate is an object with value / unit / status / source")
        st = v.get("status", "PLACEHOLDER")
        if st not in STATUSES:
            raise RateError(f"{k}: status must be one of {STATUSES}")
        if st == "COMPANY" and not str(v.get("source", "")).strip():
            raise RateError(f"{k}: a COMPANY value needs its source document (name, date, page) - refused")
        if v["value"] is not None and (not isinstance(v["value"], (int, float)) or v["value"] < 0):
            raise RateError(f"{k}: value must be a number >= 0 (or null = not yet provided)")
        if not base and k not in self.t:
            raise RateError(f"{k}: unknown rate key - add it to the domain rates file first")
        self.t[k] = {"value": v["value"], "unit": v.get("unit", ""), "status": st, "source": v.get("source", "")}

    def overlay(self, path: str | Path) -> int:
        """Apply the company's calibration file (only COMPANY values with a source). Returns the count applied."""
        data = json.loads(Path(path).read_text())
        n = 0
        for k, v in data.items():
            if k.startswith("_"):
                continue
            v = dict(v)
            v["status"] = "COMPANY"
            self._put(k, v)
            n += 1
        return n

    def get(self, key: str) -> float:
        if key not in self.t:
            raise RateError(f"unknown rate key '{key}'")
        v = self.t[key]["value"]
        if v is None:
            raise RateError(f"rate '{key}' has no value yet (AWAITING COMPANY DATA) - price it as an RFI / unit price")
        self.used.add(key)
        return float(v)

    def status(self, key: str) -> str:
        return self.t[key]["status"]

    def non_company_used(self) -> list[str]:
        return sorted(k for k in self.used if self.t[k]["status"] != "COMPANY")

    def placeholders_used(self) -> list[str]:
        return sorted(k for k in self.used if self.t[k]["status"] == "PLACEHOLDER")

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(self.t, sort_keys=True).encode()).hexdigest()[:12]


# ---------------------------------------------------------------------------------------------- estimate
@dataclass
class Line:
    category: str          # Material / Labor / Equipment / Subcontract / HSE / Permits / General Conditions
    item: str
    qty: float
    unit: str
    unit_cost: float
    rate_keys: list
    qty_source: str
    note: str = ""

    @property
    def amount_c(self) -> int:
        return cents(round(self.qty, 2) * self.unit_cost)


@dataclass
class Estimate:
    job: dict
    lines: list = field(default_factory=list)
    rfis: list = field(default_factory=list)
    assumptions: list = field(default_factory=list)
    chain: dict = field(default_factory=dict)

    def add(self, *a, **kw):
        ln = Line(*a, **kw)
        if ln.qty < 0:
            raise ValueError(f"negative quantity on {ln.item}")
        self.lines.append(ln)
        return ln

    def by_category(self) -> dict:
        out = {}
        for ln in self.lines:
            out[ln.category] = out.get(ln.category, 0) + ln.amount_c
        return out

    def direct_c(self) -> int:
        return sum(ln.amount_c for ln in self.lines)


def markup_chain(direct_c: int, rates: Rates, bond: bool, round_step: int) -> dict:
    """direct -> + contingency -> + overhead (on cost) -> + profit (on cost + OH) -> + bond -> round UP."""
    cont = cents(dollars(direct_c) * rates.get("markup.contingency_pct"))
    cost = direct_c + cont
    oh = cents(dollars(cost) * rates.get("markup.overhead_pct"))
    profit = cents(dollars(cost + oh) * rates.get("markup.profit_pct"))
    sub = cost + oh + profit
    bond_c = cents(dollars(sub) * rates.get("markup.bond_pct")) if bond else 0
    raw = sub + bond_c
    price = round_up(raw, round_step)
    return {"direct": direct_c, "contingency": cont, "cost": cost, "overhead": oh, "profit": profit,
            "bond": bond_c, "raw": raw, "rounding": price - raw, "price": price}


# ---------------------------------------------------------------------------------------------- gates
@dataclass
class Gate:
    name: str
    ok: bool
    detail: str


def gates(est: Estimate, rates: Rates, client_quote: bool) -> list:
    g = []
    # 1 penny: lines re-added in cents == chain direct; chain re-adds to price
    re_direct = sum(cents(round(ln.qty, 2) * ln.unit_cost) for ln in est.lines)
    c = est.chain
    ok = re_direct == c["direct"] and (c["direct"] + c["contingency"] + c["overhead"] + c["profit"] + c["bond"]
                                       + c["rounding"]) == c["price"]
    g.append(Gate("Penny audit", ok, f"lines {fmt(re_direct)} / chain {fmt(c['direct'])} -> price {fmt(c['price'])}"))
    # 2 every line traceable
    bad = [ln.item for ln in est.lines if not ln.rate_keys or not ln.qty_source]
    g.append(Gate("Traceability", not bad, "every line has rate keys + a quantity source" if not bad else f"missing: {bad}"))
    # 3 placeholder rates never on a client quote
    ph, nc = rates.placeholders_used(), rates.non_company_used()
    if client_quote:
        g.append(Gate("Calibration", not ph, f"no placeholder rates; {len(nc)} judgment rule(s) disclosed" if not ph
                      else f"{len(ph)} PLACEHOLDER rate(s) - not a client price: {ph[:6]}"))
    else:
        g.append(Gate("Calibration (internal)", True, f"{len(nc)} non-company rate(s) disclosed on the Justification"))
    # 4 no zero-quantity / zero-price lines silently priced
    zero = [ln.item for ln in est.lines if ln.unit_cost == 0 and ln.qty > 0]
    g.append(Gate("No $0 work", not zero, "ok" if not zero else f"$0 unit cost on real work: {zero}"))
    return g


def load_json(p):
    return json.loads(Path(p).read_text())


def deep(x):
    return copy.deepcopy(x)
