#!/usr/bin/env python3
"""
==========================================================================================
INTERNAL document. Built ONLY from roofing_estimator.estimate() output (one data source — nothing retyped):

    from material_list import material_list, build_material_pdf, build_material_xlsx
    ml = material_list(est, job)                 # dict: rows by section, totals, reconciliation
    build_material_pdf(ml, meta, out_pdf, logo)  # branded PDF, shared house design (pm template)
    build_material_xlsx(ml, meta, out_xlsx)      # spreadsheet, same columns and brand colors

Rules
- Extended cost of every row = the estimator line amount, so the material total equals the estimator's
  Material category to the cent (asserted here, re-checked independently in qa_suite).
- Price source per row: "SEED avg (RATES <key>)" while RATES.meta.seed is True, "Company figure (RATES <key>)"
  once calibrated, "Supplier quote (<supplier>, <date>)" when the job carries vendor_quotes (Master Prompt 2).
- Order quantity = estimated quantity (waste included) rounded UP to full purchasable packs. Pack sizes below are
  standard industry packages marked "confirm with supplier"; the rounding is shown, not priced — the supplier
  quote prices the real packs.
"""
import math, re
from pathlib import Path

# Standard purchasable packs — NOT costs. (unit label, quantity per pack in the estimate's unit, description)
# Shingle 3 bundles/sq per RATES comment; others are common package sizes: confirm with supplier on each RFQ.
PACKS = {
    "mat_sf.tpo_60": ("roll", 1000, "10'x100' roll"), "mat_sf.tpo_80": ("roll", 1000, "10'x100' roll"),
    "mat_sf.pvc_60": ("roll", 1000, "10'x100' roll"), "mat_sf.epdm_60": ("roll", 1000, "10'x100' roll"),
    "mat_sf.modbit_2ply": ("sq", 100, "2-ply square"), "mat_sf.bur_4ply": ("sq", 100, "4-ply square"),
    "mat_sf.polyiso_per_inch": ("board", 32, "4'x8' board"),
    "mat_sf.coverboard_half_hd": ("board", 32, "4'x8' board"),
    "mat_sf.shingle_arch": ("bundle", 100 / 3, "3 bundles per square"),
    "mat_sf.tile_concrete": ("sq", 100, "square"), "mat_sf.base_sheet": ("sq", 100, "square"),
    "mat_sf.underlayment_sa": ("sq", 100, "square"), "mat_sf.underlayment_tile": ("sq", 100, "square"),
    "mat_sf.metal_standing_seam_24ga": ("sf", 1, "panels cut to length"),
    "mat_unit.edge_lf": ("stick", 10, "10' length"), "mat_unit.coping_lf": ("stick", 10, "10' length"),
    "mat_unit.wall_flash_lf": ("stick", 10, "10' length"), "mat_unit.drip_lf": ("stick", 10, "10' length"),
    "mat_unit.ridge_lf": ("stick", 10, "10' length"), "mat_unit.valley_lf": ("stick", 10, "10' length"),
    "mat_unit.pipe": ("ea", 1, "each"), "mat_unit.curb": ("ea", 1, "each"), "mat_unit.drain": ("ea", 1, "each"),
    "mat_unit.scupper": ("ea", 1, "each"), "mat_unit.vent": ("ea", 1, "each"),
    # v1.10 (Master Prompt 5)
    "mat_sf.underlayment_sa_ht": ("roll", 200, "2-square roll"),
    "mat_unit.gutter_lf": ("stick", 10, "10' length (or roll-formed on site)"),
    "mat_unit.downspout_lf": ("stick", 10, "10' length"),
    "mat_unit.walkway_sf": ("roll", 125, "30\" x 50' roll / pads"),
    "mat_unit.head_wall_lf": ("stick", 10, "10' length (+ zee closure)"),   # v1.17
    "mat_unit.high_wall_flash_lf": ("stick", 10, "10' length"),   # 1.30
    "mat_unit.overflow_drain": ("ea", 1, "each"), "mat_unit.hatch": ("ea", 1, "each"),
    "mat_unit.ladder_post": ("ea", 1, "each"), "mat_unit.coping_corner": ("ea", 1, "each"),
    "mat_unit.coping_end": ("ea", 1, "each"),
}
# coverage-based items (fasteners/plates, adhesive, coatings): supplier converts SF to boxes/pails per pattern
COVERAGE = {"mat_sf.fasteners_plates": "boxes per attachment pattern", "mat_sf.adhesive": "pails per coverage rate",
            "mat_sf.silicone_coating": "gallons per mil thickness", "mat_sf.acrylic_coating": "gallons per mil thickness",
            # 1.30: every priced key says how it is ordered
            "mat_sf.ssmr_insul_fasteners": "boxes per attachment pattern", "mat_sf.lwic_base_fasteners": "boxes per attachment pattern",
            "mat_sf.modbit_insul_fasteners": "boxes per attachment pattern",
            "mat_sf.modbit_accessories": "primer / mastic / granules per manufacturer coverage",
            "mat_unit.blocking_lf": "lumber lengths per supplier (treated wood)"}

SPEC = {  # plain-language specification per RATES key (what the line is), never a price
    "tpo_60": "60-mil TPO membrane", "tpo_80": "80-mil TPO membrane", "pvc_60": "60-mil PVC membrane",
    "epdm_60": "60-mil EPDM membrane", "modbit_2ply": "SBS modified bitumen interply + cap (base sheet listed separately)",
    "bur_4ply": "Built-up roof, 4-ply", "silicone_coating": "Silicone coating system",
    "metal_standing_seam_24ga": "24-ga standing-seam metal panels", "polyiso_per_inch": "Polyiso insulation",
    "coverboard_half_hd": "1/2\" high-density cover board", "fasteners_plates": "Fasteners & plates",
    "adhesive": "Membrane / insulation adhesive", "base_sheet": "Base sheet", "shingle_arch": "Architectural shingles",
    "tile_concrete": "Concrete roof tile", "underlayment_sa": "Self-adhered underlayment",
    "underlayment_tile": "Tile underlayment", "acrylic_coating": "Acrylic coating",
    "pipe": "Pipe flashing", "curb": "Curb flashing kit", "drain": "Roof drain / clamping ring", "scupper": "Scupper",
    "edge_lf": "Edge metal (ES-1 tested)", "coping_lf": "Coping", "wall_flash_lf": "Wall flashing / counterflashing",
    "vent": "Roof vent", "ridge_lf": "Ridge", "drip_lf": "Drip edge", "valley_lf": "Valley metal",
    "underlayment_sa_ht": "Self-adhered high-temp underlayment (under metal)", "gutter_lf": "Gutter (sheet metal)",
    "downspout_lf": "Downspout (sheet metal)", "walkway_sf": "Walkway pads",
    "head_wall_lf": "Head-wall / roof-step flashing + zee closure (sheet metal)",   # v1.17
    # v1.17c: supplier-facing names for every priced item (the RFQ never shows an engine key)
    "lwic_base_fasteners": "LWIC base-sheet fasteners", "modbit_accessories": "SBS accessories (primer, mastic, granules, torch fuel)",
    "ssmr_insul_fasteners": "Insulation fasteners & plates (under metal roof)", "tapered_premium": "Tapered polyiso (premium over flat stock)",
    "blocking_lf": "Wood blocking / nailers (treated)", "coping_corner": "Coping corner / miter (prefabricated)",
    "coping_end": "Coping end cap (prefabricated)", "hatch": "Roof hatch (Bilco S-20 or approved equal)",
    "ladder_post": "Ladder safety post (LadderUp LU-1 or approved equal)", "overflow_drain": "Overflow drain flashing (lead sheet)",
    # 1.28
    "modbit_insul_fasteners": "Insulation fasteners & plates (SBS over polyiso)",
    "high_wall_flash_lf": "High-wall flashing (stainless counterflashing + aluminum-faced flashing ply)",
}
GROUP = {  # summary groups for the PM summary
    "membrane": "Membrane / roof covering", "insulation": "Insulation & cover board",
    "attach": "Fasteners, adhesive & underlayments", "metal": "Flashings & sheet metal", "job": "Job-wide (tax, premiums)",
}


def _group(key):
    k = key.split(" + ")[0].split(".")[-1]
    if key.startswith("mat_unit."):
        return "metal"
    if k in ("polyiso_per_inch", "coverboard_half_hd"):
        return "insulation"
    if k in ("fasteners_plates", "adhesive", "base_sheet", "underlayment_sa", "underlayment_tile", "underlayment_sa_ht",
             "modbit_insul_fasteners", "ssmr_insul_fasteners", "lwic_base_fasteners"):
        return "attach"
    return "membrane"


def _source(key, job, seed):
    q = (job.get("vendor_quotes") or {}).get(key)
    if q:
        return f"Supplier quote ({q.get('supplier', '[SUPPLIER TBD]')}, {q.get('date', '')})".replace(", )", ")")
    import roofing_estimator as _E   
    if seed:   # whole job priced on the frozen SEED table (regression / practice runs)
        return f"SEED avg (RATES {key})"
    import calibration_map as _C     # 1.26: same three statuses as every other sheet
    k0 = key.split(" + ")[0].strip()
    st = _C.status(k0)[0]
    if st == _C.P_A:
        return f"the calibration job (RATES {key})"
    if st == _C.STARTER:
        return f"Starter public price (RATES {key})"
    return f"AWAITING Company DATA - placeholder (RATES {key})"


def material_list(est, job):
    """Material rows grouped by roof section + job-wide rows, from the estimate only."""
    seed = not str(est.get("rates_version", "")).startswith("pa-")   # 1.26: SEED label only for a whole-SEED-table job
    meta = est.get("mat_meta", {})
    names = [s.get("name", "Roof") for s in job["sections"]]
    sections = {n: [] for n in names}
    jobwide = []
    for i, l in enumerate(est["lines"]):
        cat, item, qty, unit, uc, amt = l
        if cat != "Material":
            continue
        m = meta.get(i)
        sec = next((n for n in names if item.startswith(n + ":")), None)
        if m:
            key, waste = m["key"], m["waste"]
            base = key.split(" + ")[0]
            k = base.split(".")[-1]
            spec = SPEC.get(k, k.replace("_", " "))
            if "polyiso" in key:
                spec = item.split(": ", 1)[1].replace("polyiso", "Polyiso")
            if base.startswith("mat_unit."):   # 1.24: same item twice on a roof -> say which (e.g. eave trim, rake on slope)
                desc = item.split(": ", 1)[-1]
                plain = desc[:-len(" material")] if desc.endswith(" material") else desc
                if plain.replace(" ", "_") not in (k, re.sub(r"_(lf|sf)$", "", k)):
                    spec += " \u2014 " + plain
            if "wind-zone add" in item:
                spec += " — wind-zone add (" + item.split("(")[-1]
            net = round(qty / (1 + waste), 2) if waste else qty
            if base in PACKS:
                pu, per, pdesc = PACKS[base]
                lay = m.get("layers", 1) if base == "mat_sf.polyiso_per_inch" else 1   # 1.30: boards per layer x layers
                if "tapered_premium" in key:
                    order = f"{qty:,.0f} sf \u2014 per supplier tapered layout"
                else:
                    order = f"{math.ceil(qty * lay / per - 1e-9):,} {pu}" + ("" if pu in ("ea", "sf") else f" ({pdesc})")
                    if lay > 1:
                        order += f" \u2014 {lay} layers"
            else:
                order = f"{qty:,.0f} {unit} — {COVERAGE.get(base, 'per supplier')}"
            row = {"section": sec or "Job-wide", "item": item.split(": ", 1)[-1], "spec": spec, "unit": unit,
                   "net_qty": net, "waste": round(waste, 4), "qty": qty, "order": order, "unit_cost": uc, "amount": amt,
                   "source": _source(base, job, seed), "group": _group(key), "key": key, "layers": m.get("layers", 1)}
        else:   # job-wide lines the estimator computes (sales tax, HVHZ premium)
            if item.startswith("Sales tax"):
                county = "tax-exempt" if job.get("tax_exempt") else job.get("county", "Orange (default)")
                src = ("Owner direct purchase — exempt" if job.get("tax_exempt") else
                       (f"Job sales_tax_pct" if job.get("sales_tax_pct") is not None else
                        f"FL DOR DR-15DSS 2026: 6% + {county} surtax"))
            elif "Misc. material" in item:   
                src = "the calibration job (RATES scope_costs)"
            else:
                src = "RATES noa_premium_pct" + (" (SEED)" if seed else "")
            row = {"section": "Job-wide", "item": item, "spec": item, "unit": unit, "net_qty": qty, "waste": 0.0,
                   "qty": qty, "order": "—", "unit_cost": uc, "amount": amt, "source": src, "group": "job", "key": ""}
        (sections[sec] if sec else jobwide).append(row)
    for n in names:   
        if not any(r["key"].startswith("mat_sf.base_sheet") for r in sections[n]):
            for r in sections[n]:
                if r["key"].split(" + ")[0] == "mat_sf.modbit_2ply":
                    r["spec"] = "SBS modified bitumen interply + cap (torched to cover board, no base sheet)"
    rows = [r for n in names for r in sections[n]] + jobwide
    total = round(sum(r["amount"] for r in rows), 2)
    est_mat = est["by_category"].get("Material", 0.0)
    assert abs(total - est_mat) < 0.005, f"material list {total} != estimate material {est_mat}"
    groups = {}
    for r in rows:
        groups[r["group"]] = round(groups.get(r["group"], 0) + r["amount"], 2)
    sec_tot = {n: round(sum(r["amount"] for r in sections[n]), 2) for n in names}
    return {"rows": rows, "sections": sections, "jobwide": jobwide, "names": names, "total": total,
            "estimate_material": est_mat, "groups": groups, "section_totals": sec_tot, "seed": seed,
            "tax_rate": est.get("tax_rate"), "roof_sf": est["roof_sf"], "roof_sq": est["roof_sq"]}


def pm_material_rows(ml, slug):
    """Rows for the PM summary 'Procurement & Logistics' card (Item, Qty, Budget) — the material-list summary."""
    rows = [(GROUP[g], "", f"${v:,.2f}") for g, v in ml["groups"].items()]
    rows.append(("<b>Material total</b>", f"{len(ml['rows'])} lines", f"<b>${ml['total']:,.2f}</b>"))
    return rows


# ---------------------------------------------------------------- PDF (shared house design)
def _money(x):
    return f"${x:,.2f}"


def build_html(ml, d):
    from pm_summary_template import house_css, band, footer
    np_rows = [r for r in ml["rows"] if r["source"].startswith(("Starter", "AWAITING"))]
    seed = ('<div class="seed"><b>Calibration warning:</b> prices marked SEED are starter averages, not Company or supplier '
            'costs. Replace through supplier quotes (RFQ) or Company figures before relying on this list.</div>') \
        if any(r["source"].startswith("SEED") for r in ml["rows"]) else (
        f'<div class="seed"><b>Rate status:</b> {len(np_rows)} of {len(ml["rows"])} rows are not on Company prices yet '
        f'({_money(sum(r["amount"] for r in np_rows))}): rows marked &ldquo;Starter public price&rdquo; use a published '
        'list price; rows marked &ldquo;AWAITING Company DATA&rdquo; use an engine placeholder. Every other row is a Company '
        'number. Replace them through supplier quotes (RFQ) or Company figures.</div>' if np_rows else "")
    kpis = [(_money(ml["total"]), "Material total"), (f"{len(ml['rows'])}", "Material lines"),
            (f"{ml['roof_sf']:,.0f} SF", f"On slope · {ml['roof_sq']:,.1f} sq"),
            (_money(ml["total"] / ml["roof_sf"]) if ml["roof_sf"] else "—", "Material per SF on slope"),
            ("Exempt" if not ml["tax_rate"] else f"{ml['tax_rate']:.1%}", "Sales tax")]
    kp = "".join(f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{l}</div></div>' for v, l in kpis)
    head = ('<tr><th>Item / specification</th><th class="r">Net qty</th><th class="r">Waste</th><th class="r">Est. qty</th>'
            '<th>Order (packs)</th><th class="r">Avg unit cost</th><th class="r">Extended</th><th>Price source</th></tr>')

    def row(r):
        return (f'<tr><td class="b">{r["spec"]}</td><td class="r">{r["net_qty"]:,.2f} {r["unit"]}</td>'
                f'<td class="r">{r["waste"]:.0%}</td><td class="r">{r["qty"]:,.2f}</td><td class="sm">{r["order"]}</td>'
                f'<td class="r">{__import__("roofing_estimator").fmt_uc(r["unit_cost"])}</td><td class="r">{_money(r["amount"])}</td>'
                f'<td class="sm">{r["source"]}</td></tr>')

    blocks = []
    for n in ml["names"]:
        rs = ml["sections"][n]
        blocks.append(f'<div class="card"><div class="ch"><span class="sq"></span>{n} &mdash; {_money(ml["section_totals"][n])}</div>'
                      f'<table class="t ml">{head}{"".join(row(r) for r in rs)}</table></div>')
    if ml["jobwide"]:
        blocks.append(f'<div class="card"><div class="ch"><span class="sq"></span>Job-wide</div>'
                      f'<table class="t ml">{head}{"".join(row(r) for r in ml["jobwide"])}</table></div>')
    summ = "".join(f'<tr><td>{GROUP[g]}</td><td class="r">{_money(v)}</td></tr>' for g, v in ml["groups"].items())
    summ += (f'<tr class="tot"><td>Material total (= estimate material line)</td><td class="r">{_money(ml["total"])}</td></tr>')
    total_card = (f'<div class="card"><div class="ch"><span class="sq"></span>Material summary</div>'
                  f'<table class="bud">{summ}</table><div class="note">Quantities estimated from the takeoff &mdash; field-verify '
                  f'before ordering. Order column rounds up to standard packs (confirm pack sizes with the supplier); the rounding '
                  f'is not priced here &mdash; the supplier quote prices real packs.</div></div>')
    # paginate: rough row budget per page to keep footer clearance (QA verifies)
    pages, cur, used = [], [], 0
    first_cap, cap = CAPS.get("first", 30), CAPS.get("rest", 40)
    for b in [total_card] + blocks:
        n_rows = b.count("<tr>") + 3
        if cur and used + n_rows > (first_cap if not pages else cap):
            pages.append(cur); cur, used = [], 0
        cur.append(b); used += n_rows
    pages.append(cur)
    out = []
    for i, p in enumerate(pages, 1):
        top = f'<div class="kpis">{kp}</div>{seed}' if i == 1 else ""
        out.append(f'<div class="page">{band(d, "Material List &amp; Average Cost")}<div class="body">{top}{"".join(p)}</div>'
                   f'{footer("Material List", i)}</div>')
    extra = (".ml td, .ml th { font-size:8.2px !important; padding:3.5px 5px !important; } "
             ".ml td.sm { font-size:7.6px !important; }")
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{house_css()}{extra}</style></head>'
            f'<body>{"".join(out)}</body></html>')


CAPS = {}


def build_material_pdf(ml, d, out_path, logo_path):
    from playwright.sync_api import sync_playwright
    from proposal_template import _logo_uri
    from pm_summary_template import qa_pm
    d = dict(d); d["_logo"] = _logo_uri(logo_path)
    tmp = Path(out_path).with_suffix(".html")
    # v1.16: the row budget is a first guess (long item names wrap); measure the real footer clearance and tighten
    # the budget until every page clears it
    for first, rest in ((30, 40), (27, 36), (24, 32), (21, 28), (18, 24)):
        CAPS.update(first=first, rest=rest)
        tmp.write_text(build_html(ml, d), encoding="utf-8")
        if not qa_pm(tmp)[1]:
            break
    CAPS.clear()
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(); pg.goto(tmp.resolve().as_uri())
        pg.pdf(path=str(out_path), width="8.5in", height="11in", print_background=True, prefer_css_page_size=True)
        b.close()
    return out_path


# ---------------------------------------------------------------- XLSX (same columns, brand colors)
def build_material_xlsx(ml, d, out_path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from proposal_template import C
    navy, sky, gold, card = (C["navy"].lstrip("#"), C["sky"].lstrip("#"), C["gold"].lstrip("#"), C["card"].lstrip("#"))
    wb = Workbook(); ws = wb.active; ws.title = "Material List"
    ws["A1"] = "Example Roofing Co. — Material List & Average Cost (INTERNAL — not for client)"
    ws["A1"].font = Font(bold=True, size=13, color="FFFFFF"); ws["A1"].fill = PatternFill("solid", fgColor=navy)
    ws.merge_cells("A1:J1")
    ws["A2"] = f'{d["title"]} • {d["client_name"]} • Proposal No. {d["proposal_no"]} • {d["issue_date"]}'
    ws["A2"].font = Font(italic=True, color=navy); ws.merge_cells("A2:J2")
    _np = [r for r in ml["rows"] if r["source"].startswith(("Starter", "AWAITING", "SEED"))]
    if _np:   
        ws["A3"] = ("CALIBRATION WARNING: SEED prices are starter averages, not Company or supplier costs."
                    if any(r["source"].startswith("SEED") for r in _np) else
                    f"RATE STATUS: {len(_np)} of {len(ml['rows'])} rows are not on Company prices yet (starter public price or "
                    "AWAITING Company DATA placeholder - see Price source); every other row is a Company number.")
        ws["A3"].font = Font(bold=True, color="A23B32"); ws.merge_cells("A3:J3")
    hdr = ["Section", "Item / specification", "Unit", "Net qty", "Waste %", "Est. qty", "Order (packs)",
           "Avg unit cost", "Extended", "Price source"]
    r0 = 5
    for c, h in enumerate(hdr, 1):
        x = ws.cell(r0, c, h); x.font = Font(bold=True, color="FFFFFF"); x.fill = PatternFill("solid", fgColor=sky)
        x.alignment = Alignment(wrap_text=True, vertical="center")
    thin = Border(bottom=Side(style="thin", color="E7EBEE"))
    r = r0 + 1
    for row in ml["rows"]:
        vals = [row["section"], row["spec"], row["unit"], row["net_qty"], row["waste"], row["qty"], row["order"],
                row["unit_cost"], row["amount"], row["source"]]
        for c, v in enumerate(vals, 1):
            x = ws.cell(r, c, v); x.border = thin
        ws.cell(r, 5).number_format = "0%"; ws.cell(r, 4).number_format = ws.cell(r, 6).number_format = "#,##0.00"
        ws.cell(r, 8).number_format = ws.cell(r, 9).number_format = '"$"#,##0.00'
        r += 1
    ws.cell(r, 8, "Material total").font = Font(bold=True, color="FFFFFF")
    t = ws.cell(r, 9, ml["total"]); t.number_format = '"$"#,##0.00'; t.font = Font(bold=True, color="FFFFFF")
    for c in range(1, 11):
        ws.cell(r, c).fill = PatternFill("solid", fgColor=navy)
    ws.cell(r + 1, 8, "Check (sum of rows)"); f = ws.cell(r + 1, 9, f"=SUM(I{r0+1}:I{r-1})"); f.number_format = '"$"#,##0.00'
    ws.cell(r + 2, 1, "Quantities estimated — field-verify before ordering. Pack sizes: confirm with supplier.").font = Font(italic=True, color="8A98A5")
    for col, w in zip("ABCDEFGHIJ", (16, 42, 6, 11, 8, 11, 30, 12, 14, 34)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    ws.row_dimensions[r0].height = 30
    s2 = wb.create_sheet("Summary")
    s2.append(["Group", "Amount"])
    for g, v in ml["groups"].items():
        s2.append([GROUP[g], v])
    s2.append(["Material total", ml["total"]])
    for c in s2[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor=sky)
    for row in s2.iter_rows(min_row=2, min_col=2, max_col=2):
        row[0].number_format = '"$"#,##0.00'
    s2.column_dimensions["A"].width = 38; s2.column_dimensions["B"].width = 16
    wb.save(out_path)
    return out_path
