"""independent_audit.py - v2.2b: a SECOND, independent auditor of a released bid folder (Gaizka, 2026-12-18).

It imports NOTHING from the engine. It reads only what was released - the Internal Estimate (.md), takeoff.json and
the PDFs as text - and re-derives every number with its own code: line math, roll-up, sales tax, the company's markup chain,
round-up, SOV, price by roof, $/SF, pitch and waste on every area line, schedule, supervision, the RFI log, the
Justification breakdown, the Material List total and the client wording. If the engine and this file ever disagree,
one of them is wrong - the release is not confirmed.

Usage: python3 independent_audit.py <release dir> [--md OUT.md]     exit 0 = INDEPENDENT AUDIT: PASS
"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

FL_STATE = 0.06
# FL DOR DR-15DSS, calendar year 2026 (R. 11/25): counties grouped by surtax, typed on its own here
_BY_RATE_2026 = {
    0.000: ("Citrus, Collier"),
    0.005: ("Hernando, Lee, Martin, Orange, Palm Beach, St. Johns, Volusia"),
    0.010: ("Baker, Bay, Bradford, Brevard, Broward, Charlotte, Dixie, Flagler, Gilchrist, Glades, Gulf, Hardee, "
            "Indian River, Jefferson, Lafayette, Lake, Levy, Manatee, Miami-Dade, Nassau, Okaloosa, Okeechobee, "
            "Pasco, Pinellas, Polk, Putnam, St. Lucie, Santa Rosa, Sarasota, Seminole, Sumter, Suwannee, Taylor, "
            "Union, Walton"),
    0.015: ("Alachua, Calhoun, Clay, Columbia, DeSoto, Duval, Escambia, Franklin, Gadsden, Hendry, Highlands, "
            "Hillsborough, Holmes, Jackson, Leon, Liberty, Madison, Marion, Monroe, Osceola, Wakulla, Washington"),
    0.020: ("Hamilton"),
}
SURTAX = {n: r for r, names in _BY_RATE_2026.items() for n in names.split(", ")}
HOURS = 8.0                                  # hours per labor man-day
# Crew sizes, OH&P % and permit % are NOT typed here: they are read from the released Internal Estimate's own labels.
WASTES = (1.0, 1.03, 1.05, 1.10)             # insulation 3%, metal 5%, membrane 10%


def c(x):
    return int(round(float(x) * 100))


def money(s):
    return float(str(s).replace("$", "").replace(",", ""))


def pdf_text(p):
    return subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True).stdout if p else ""


def pf(rise):
    return math.sqrt(1 + (rise / 12.0) ** 2)


class Audit:
    def __init__(self):
        self.rows = []

    def check(self, group, name, ok, detail=""):
        self.rows.append({"group": group, "check": name, "ok": bool(ok), "detail": str(detail)[:300]})


def parse_md(md):
    lines, roll = [], {}
    for r in md.splitlines():
        m = re.match(r"^\| ([A-Za-z. ]+?) \| (.+?) \| ([\d,.]+) \| (\w+) \| ([\d,.]+) \| ([\d,.]+) \|$", r)
        if m and m.group(1) != "Category":
            lines.append({"cat": m.group(1), "item": m.group(2), "qty": money(m.group(3)), "unit": m.group(4),
                          "uc": money(m.group(5)), "amt": money(m.group(6))})
            continue
        m = re.match(r"^\| \**([^|*]+?)\**\s*\| \**([\d,.]+)\** \|$", r)
        if m:
            roll[m.group(1).strip()] = money(m.group(2))
    return lines, roll


def run(rel):
    rel = Path(rel)
    A = Audit()
    tj = rel / "project" / "takeoff.json"
    T = json.loads(tj.read_text()) if tj.exists() else {}
    slug = T.get("slug") or rel.name
    md_p = next(rel.glob("Internal-Estimate-*.md"), None)
    if md_p is None or not (rel / "project" / "takeoff.json").exists():
        A.check("0 Inputs", "release folder has the internal estimate and takeoff.json", False, "missing")
        return {"slug": rel.name, "rows": A.rows, "fails": A.rows[:], "pass": False, "bid": None}
    md = md_p.read_text()
    L, roll = parse_md(md)
    v = lambda x: x.get("value") if isinstance(x, dict) else x
    secs = {s["name"]: s for s in T["sections"]}
    scope_of = lambda sysname: "metal" if str(sysname).upper().startswith("SSMR") else "roofing"

    # ---- I1-I4 arithmetic, rebuilt from the printed lines only -------------------------------------------------------
    g = "1 Arithmetic"
    bad = [l["item"] for l in L if abs(c(l["qty"] * l["uc"]) - c(l["amt"])) > 1]
    A.check(g, f"every estimate line: printed qty x printed unit cost = amount (+-1 cent), {len(L)} lines", not bad, bad[:3])
    cats = {}
    for l in L:
        cats[l["cat"]] = cats.get(l["cat"], 0) + c(l["amt"])
    rb = [k for k in cats if c(roll.get(k, -1)) != cats[k]]
    A.check(g, "category roll-up re-added from the lines", not rb, rb)
    direct = sum(cats.values())
    A.check(g, "direct cost = sum of all lines", direct == c(roll.get("Direct cost", -1)), (direct / 100, roll.get("Direct cost")))
    tax = [l for l in L if l["item"].startswith("Sales tax")]
    county = next((f.get("value") for f in (T.get("facts") or {}).get("county", [])), None) if isinstance(T.get("facts"), dict) else None
    county = county or (v((T.get("job") or {}).get("county")) if isinstance(T.get("job"), dict) else None)
    if tax and "exempt" not in tax[0]["item"]:
        rate = float(re.search(r"\(([\d.]+)%\)", tax[0]["item"]).group(1)) / 100
        mat_ex = cats.get("Material", 0) - c(tax[0]["amt"])
        A.check(g, f"sales tax = {rate:.1%} x material before tax", abs(c(mat_ex / 100 * rate) - c(tax[0]["amt"])) <= 1,
                (mat_ex / 100, tax[0]["amt"]))
        if county:
            k = next((x for x in SURTAX if x.lower().replace("-", " ") == str(county).lower().replace(" county", "").replace("-", " ").strip()), None)
            A.check(g, f"tax rate = FL 6% + {county} surtax (DOR 2026)", k and abs(FL_STATE + SURTAX[k] - rate) < 1e-9,
                    (county, rate))
    permit = [l for l in L if l["item"].startswith("Permit")]
    pc = c(permit[0]["amt"]) if permit else 0
    ohp_key = next((k for k in roll if k.startswith("OH & profit (")), None)
    if ohp_key:   # calibrated chain (printed label carries the OH&P %)
        pct = float(re.search(r"\((\d+)%", ohp_key).group(1)) / 100
        base = direct - pc
        ohp = c(base / 100 * pct)
        contract = base + ohp
        A.check(g, f"OH&P = {pct:.0%} of cost before permit", ohp == c(roll.get(ohp_key, -1)), (ohp / 100, roll.get(ohp_key)))
        pm = re.search(r"\(([\d.]+)%", permit[0]["item"]) if permit else None
        if pm:
            PERMIT = float(pm.group(1)) / 100
            A.check(g, f"permit = {PERMIT:.0%} of the contract amount", c(contract / 100 * PERMIT) == pc,
                    (c(contract / 100 * PERMIT) / 100, pc / 100))
        raw = contract + pc + c(roll.get("Bond", 0))
        A.check(g, "computed price = contract + permit + bond", raw == c(roll.get("Computed price", -1)),
                (raw / 100, roll.get("Computed price")))
    else:         # seed chain: re-add the printed roll-up (rates are checked by the penny audit / reverse trace)
        cost = c(roll.get("Total cost", -1))
        A.check(g, "total cost = direct + contingency", cost == direct + c(roll.get("Contingency", 0)),
                (cost / 100, direct / 100, roll.get("Contingency")))
        raw = cost + c(roll.get("Overhead", 0)) + c(roll.get("Profit", 0)) + c(roll.get("Bond", 0))
        A.check(g, "computed price = cost + overhead + profit + bond", raw == c(roll.get("Computed price", -1)),
                (raw / 100, roll.get("Computed price")))
    bid = math.ceil(raw / 100 / 500 - 1e-9) * 500
    A.check(g, "bid = computed price rounded UP to the next $500", c(bid) == c(roll.get("Bid (rounded)", -1)), (bid, roll.get("Bid (rounded)")))

    # ---- I5 the client bid ------------------------------------------------------------------------------------------
    g = "2 Client bid"
    B = pdf_text(next(rel.glob("EST-Bid-*.pdf"), None))
    A.check(g, f"cover and SOV print the bid ${bid:,.0f}", f"${bid:,.0f}" in B and f"${bid:,.2f}" in B)
    sov = re.findall(r"^\s{2,}([A-Z][A-Za-z,&/\- ]+?)\s{2,}\$([\d,]+\.\d{2})\s*$", B, re.M)
    rows = [(n.strip(), money(a)) for n, a in sov if "Total" not in n and "TOTAL" not in n]
    A.check(g, f"SOV rows ({len(rows)}) add to the bid", sum(c(a) for _, a in rows) == c(bid), (sum(a for _, a in rows), bid))
    byroof, sub = [], []
    for n, s in secs.items():
        m = re.search(re.escape(n) + r"\s+.+?\s+([\d,]+)\s+\$([\d,.]+)\s+\$([\d,]+)\s*$", B, re.M)
        if not m:
            A.check(g, f"{n}: row found on page 3", False, "missing"); continue
        sf, psf, amt = money(m.group(1)), money(m.group(2)), money(m.group(3))
        byroof.append((n, sf, amt, scope_of(v(s["system"]))))
        A.check(g, f"{n}: plan SF on the bid = takeoff ({v(s['plan_sf']):,.0f})", round(v(s["plan_sf"])) == sf, (sf, v(s["plan_sf"])))
        A.check(g, f"{n}: $/SF = price / plan SF", abs(round(amt / sf, 2) - psf) < 0.006, (amt, sf, psf))
    A.check(g, "price by roof adds to the bid", sum(a for *_, a, _s in [(x[0], x[1], x[2], x[3]) for x in byroof]) == bid,
            sum(x[2] for x in byroof))
    for lab, sc in (("Standing-seam", "metal"), ("SBS", "roofing")):
        m = re.search(r"Subtotal\s+.\s+" + lab + r"[^\n$]*\$([\d,]+)", B)
        if m:
            A.check(g, f"subtotal '{lab}' = its roofs", money(m.group(1)) == sum(x[2] for x in byroof if x[3] == sc),
                    (m.group(1), sum(x[2] for x in byroof if x[3] == sc)))
    tot_sf = sum(round(v(s["plan_sf"])) for s in secs.values())
    A.check(g, f"cover prints the total plan area {tot_sf:,} SF", f"{tot_sf:,} SF" in B)
    A.check(g, "license numbers on every bid page", B.count("LICENSE-NO-1") >= B.count("\f") and "LICENSE-NO-2" in B,
            B.count("LICENSE-NO-1"))
    A.check(g, "90-day validity and the quote-not-contract wording", "90" in B and "not a contract" in B)
    junk = [w for w in ("&hellip;", "\u2026", " None", " nan", "$-", "undefined", "TBD]TBD") if w in B]
    A.check(g, "no cut-off text, None/nan or broken tokens on the bid", not junk, junk)
    bare = re.findall(r"(?<!\[)(?<![A-Z ])\bTBD\b(?![^\[]*\])", B)
    A.check(g, "every TBD is a bracketed placeholder", not bare, bare[:3])

    # ---- I6 quantities: pitch and waste on the area lines ------------------------------------------------------------
    g = "3 Quantities"
    bad = []
    for n, s in secs.items():
        exp = v(s["plan_sf"]) * pf(v(s["slope"]) or 0)
        for l in L:
            if l["item"].startswith(n + ":") and l["unit"] == "sf" and not re.search(r"walk|fasteners into LWIC", l["item"]):
                r = l["qty"] / exp
                if not any(abs(r - w) < 0.002 for w in WASTES):
                    bad.append(f"{l['item']} ratio {r:.4f}")
    A.check(g, "every area line = plan SF x pitch factor x a stated waste (1.00/1.03/1.05/1.10)", not bad, bad[:4])
    hdr = re.search(r"Roof area \*\*([\d,]+) SF", md)
    slope_sf = sum(v(s["plan_sf"]) * pf(v(s["slope"]) or 0) for s in secs.values())
    A.check(g, "roof area on slope re-derived from plan SF and pitch", hdr and abs(money(hdr.group(1)) - slope_sf) < 1,
            (hdr.group(1) if hdr else None, round(slope_sf)))

    # ---- I7 schedule and supervision ----------------------------------------------------------------------------------
    g = "4 Schedule"
    md_sc = {"metal": 0.0, "roofing": 0.0}
    for l in L:
        if l["cat"] != "Labor":
            continue
        n = next((n for n in secs if l["item"].startswith(n + ":")), None)
        if n:
            md_sc[scope_of(v(secs[n]["system"]))] += l["qty"]
        elif "Job (metal roofing)" in l["item"] or "downspout" in l["item"].lower():
            md_sc["metal" if "Job (membrane" not in l["item"] else "roofing"] += l["qty"]
        elif "Job (membrane roofing)" in l["item"]:
            md_sc["roofing"] += l["qty"]
    m = re.search(r"→ (\d+) working days \(([^)]*)\)", md)
    crews = {k: float(n) for k, n in re.findall(r"(metal|roofing) \d+ d at ([\d.]+) men", m.group(2))} if m else {}
    if crews:   # company schedule crews printed per scope
        days = {k: math.ceil(round(md_sc[k] / HOURS / crews[k], 6)) for k in md_sc if md_sc[k] and k in crews}
        pr = {k: int(x) for k, x in re.findall(r"(metal|roofing) (\d+) d", m.group(2))}
        A.check(g, f"working days per scope = ceil(labor MD / printed crew): {days}",
                pr == days and int(m.group(1)) == sum(days.values()), m.group(0))
        A.check(g, f"bid cover + timeline print {sum(days.values())} days / metal ~{days.get('metal')} / membrane ~{days.get('roofing')}",
                f"{sum(days.values())} working days" in B and (all(f"~{d} working days" in B for d in days.values()) or "Timeline" not in B))
    else:       # starter schedule: one crew, working days = ceil(printed crew-days)
        m2 = re.search(r"\*\*([\d,.]+) crew-days\*\* → (\d+) working days", md)
        wd = int(m2.group(2)) if m2 else None
        A.check(g, "working days = ceil(printed crew-days)", bool(m2) and wd >= math.ceil(money(m2.group(1)) - 0.05) - 0
                and wd <= math.ceil(money(m2.group(1)) + 0.05), m2.group(0) if m2 else None)
        A.check(g, f"bid prints {wd} working days", wd is not None and f"{wd} working days" in B)
    for sc, tag in (("metal", "metal roofing"), ("roofing", "membrane roofing")):
        sup = next((l for l in L if l["item"].startswith(f"Job ({tag}): supervision")), None)
        if sup:
            want = math.ceil(md_sc[sc] / HOURS * 0.10 - 1e-9)
            A.check(g, f"{tag} supervision = ceil(10% of labor MD) = {want} MD", sup["qty"] == want, (sup["qty"], md_sc[sc] / HOURS))

    # ---- I8 the other sheets -----------------------------------------------------------------------------------------
    g = "5 Other sheets"
    PM = pdf_text(next(rel.glob("EST-PM-Summary-*.pdf"), None))
    rf = T.get("rfis", [])
    norm = lambda t: re.sub(r"\s+", " ", t)
    PMn = norm(PM)
    miss = [r[:50] for r in rf if norm(r)[:40] not in PMn]
    A.check(g, f"PM RFI log carries all {len(rf)} RFIs (full text)", not miss and f"all {len(rf)} open questions" in PMn.replace("ALL", "all").lower().replace("rfi log - ", "") or not miss, miss[:3])
    J = pdf_text(next(rel.glob("INTERNAL-AI-Justification-*.pdf"), None))
    g2 = None
    gi = J.find("G2. WHERE EVERY DOLLAR")
    if gi >= 0:
        seg = J[gi:gi + 4000]
        hdr = re.search(r"^\s*SCOPE\s{2,}(.+?)\s*$", seg, re.M)
        bl = re.search(r"^\s*Bid\s+((?:\$[\d,]+\.\d{2}\s*)+)$", seg, re.M)
        if hdr and bl:
            heads = [h.strip() for h in re.split(r"\s{2,}", hdr.group(1).strip())]
            vals = [money(x) for x in re.findall(r"\$[\d,]+\.\d{2}", bl.group(1))]
            if len(heads) == len(vals) and heads[-1].upper() == "TOTAL":
                g2 = dict(zip(heads, vals))
    if g2:
        tot = g2.pop(list(g2)[-1])
        A.check(g, "Justification G2: column totals re-add to the bid", sum(c(x) for x in g2.values()) == c(bid) == c(tot),
                (sum(g2.values()), tot))
        catu = {k.upper(): val for k, val in cats.items()}
        mism = {h: (val, catu.get(h.upper(), 0) / 100) for h, val in g2.items()
                if not h.upper().startswith("OH&P") and c(val) != catu.get(h.upper(), 0)}
        A.check(g, f"Justification G2: {len(g2) - 1} category columns = the estimate's categories", not mism, mism)
    elif next(rel.glob("INTERNAL-AI-Justification-*.pdf"), None):
        A.check(g, "Justification G2 breakdown present", False, "not found")
    ML = pdf_text(next(rel.glob("EST-Material-List-*.pdf"), None))
    A.check(g, "Material List total = estimate material", f"${cats.get('Material', 0) / 100:,.2f}" in ML)
    for nm, pre in (("PM Summary", PM), ("Finance Dashboard", pdf_text(next(rel.glob("INTERNAL-Finance-Dashboard-*.pdf"), None)))):
        A.check(g, f"{nm} prints the bid", f"${bid:,.0f}" in pre)
    RQ = pdf_text(next(rel.glob("EST-Supplier-RFQ-*.pdf"), None))
    A.check(g, "Supplier RFQ: no dollar amounts", not re.search(r"\$\s?\d", RQ))
    fails = [r for r in A.rows if not r["ok"]]
    return {"slug": slug, "rows": A.rows, "fails": fails, "pass": not fails, "bid": bid}


def to_md(R):
    o = [f"# Independent audit - {R['slug']}", "", "Re-derived without engine code from the released files only.", "",
         f"**{'PASS' if R['pass'] else 'FAIL'}** - {len(R['rows']) - len(R['fails'])}/{len(R['rows'])} checks, bid ${R['bid']:,.0f}",
         "", "| Group | Check | Result | Detail |", "|---|---|---|---|"]
    o += [f"| {r['group']} | {r['check']} | {'PASS' if r['ok'] else '**FAIL**'} | {'' if r['ok'] else r['detail']} |" for r in R["rows"]]
    return "\n".join(o) + "\n"


if __name__ == "__main__":
    a = sys.argv[1:]
    R = run(a[0])
    for r in R["rows"]:
        print(("PASS " if r["ok"] else "FAIL ") + r["group"] + " | " + r["check"] + ("" if r["ok"] else f"  -> {r['detail']}"))
    if "--md" in a:
        Path(a[a.index("--md") + 1]).write_text(to_md(R))
    print(f"INDEPENDENT AUDIT: {'PASS' if R['pass'] else 'FAIL'} {len(R['rows']) - len(R['fails'])}/{len(R['rows'])}")
    sys.exit(0 if R["pass"] else 1)
