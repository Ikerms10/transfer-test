#!/usr/bin/env python3
"""detail_reader.py - 2.5 roof DETAIL sheet reader: what each roof detail calls for, cited to its sheet and position.

Reads only the pages takeoff_run.index classifies as roof details (title block "ROOF DETAILS"). Each text callout is
one block on the sheet; a block that names a roof component (coping, gutter, drip edge, counterflashing, fascia,
blocking / nailer, cant, reglet, termination bar, drains, scuppers, curbs, vent stacks, expansion joints, ridge,
closures, walkways, self-adhered underlayment) is recorded with the attributes printed IN THE SAME CALLOUT:
  material   aluminum / galvanized steel / Galvalume / stainless / copper / prefinished (Kynar, PVDF)
  gauge      "20 GA." / "24 GAUGE";   thickness  ".040" / "0.050 in"
  notes      factory-welded corners, butt / cover plates, pressure-treated, continuous cleat, full bed of sealant
A deck call-out ("G90 galvanized mtl. deck") never sets a component material. Nothing is typed or guessed.

Detail-vs-takeoff / detail-vs-spec checks (internal; each failure is a PM RFI row, never a price change):
  D1 details show a coping but no roof measures coping LF on the plan
  D2 details show a gutter but no roof measures gutter LF
  D3 details show an overflow drain / overflow scupper but none is counted
  D4 a sheet-metal gauge on the details differs from the gauge in the Div 07 sheet-metal section (07 62 / 07 71)

Outputs: DETAIL-SCHEDULE.json + INTERNAL-Detail-Schedule-<slug>.md; summary["rfq"] = one short line of the
sheet-metal call-outs for the supplier RFQ ("Coping: aluminum, 20 ga ... (A521)").
CLI: python3 detail_reader.py <pdfs...> --out DIR [--takeoff takeoff.json] [--slug S]
"""
import argparse, json, re
from pathlib import Path

COMPONENTS = [   # (component, regex on the callout, upper case) - order = priority when a callout names several
    ("coping", r"\bCOPING\b"),
    ("gutter", r"\bGUTTERS?\b"),
    ("downspout", r"\bDOWNSPOUTS?\b|\bLEADERS?\b|\bCONDUCTOR HEAD"),
    ("overflow drain", r"\bOVERFLOW\s+(?:ROOF\s+)?(?:DRAIN|SCUPPER)"),
    ("roof drain", r"\bDRAIN\s+(?:STRAINER|CLAMP|RECEIVER|BODY|BOWL)|\bROOF\s+DRAIN"),
    ("scupper", r"\bSCUPPER"),
    ("drip edge", r"\bDRIP\s*EDGE|\bGRAVEL\s*STOP|\bEDGE\s+METAL"),
    ("counterflashing", r"\bCOUNTER\s*-?\s*FLASHING"),
    ("fascia", r"\bFASCIA\b"),
    ("ridge", r"\bRIDGE\s+(?:CAP|FLASHING|VENT)"),
    ("closure", r"\bCLOSURES?\b"),
    ("expansion joint", r"\bEXPANSION\s+JOINT"),
    ("curb", r"\bCURB\b"),
    ("vent stack / pipe", r"\bVENT\s+STACK|\bPIPE\s+(?:BOOT|FLASHING)|\bPITCH\s+POCKET|\bSTACK\s+FLASHING"),
    ("reglet", r"\bREGLET\b"),
    ("termination bar", r"\bTERMINATION\s+BAR"),
    ("cant strip", r"\bCANT\b"),
    ("wood blocking / nailer", r"\bBLOCKING\b|\bNAILERS?\b"),
    ("walkway", r"\bWALKWAY|\bWALK\s*PADS?\b"),
    ("SA underlayment", r"\bSELF[\s-]*ADHERED\s+(?:MEMBRANE|UNDERLAYMENT|POLYMER)"),
]
SHEET_METAL = ("coping", "gutter", "downspout", "drip edge", "counterflashing", "fascia", "ridge", "scupper")
MATERIALS = [
    ("aluminum", r"\bALUM(?:INUM|\.)?\b"),
    ("Galvalume", r"\bGALVALUME\b"),
    ("galvanized steel", r"\bGALV(?:ANIZED|\.)?\b(?![^.;]{0,25}\bDECK)"),
    ("stainless steel", r"\bSTAINLESS\b|\bS\.S\.\b"),
    ("copper", r"\bCOPPER\b"),
    ("prefinished (Kynar/PVDF)", r"\bKYNAR\b|\bPVDF\b|\bPRE-?FINISHED\b"),
]
NOTES = [
    ("factory-welded corners", r"FACTORY\s+WELDED\s+CORNERS|WELDED\s+CORNERS"),
    ("butt / cover plates", r"\bBUTT\s+(?:COVER\s+)?PLATES?|\bCOVER\s*PLATES?"),
    ("pressure-treated wood", r"\bP\.?\s?T\.?\s+(?:2X\s+)?WOOD|PRESSURE[\s-]+TREATED"),
    ("continuous cleat", r"\bCONT(?:INUOUS|\.)?\s+CLEAT"),
    ("set in full bed of sealant", r"FULL\s+BED\s+OF\s+SEALANT"),
    ("seam welded", r"SEAM\s+WELDED"),
]


def _cite(rec, bbox, text):
    return {"file": Path(rec["file"]).name, "page": rec["page"], "sheet": rec["sheet"],
            "bbox": [round(float(x), 1) for x in bbox], "text": re.sub(r"\s+", " ", text).strip()[:200]}


def blocks_of(D, rec):
    """Callout blocks of a detail sheet: [(bbox, text)] - vector text, else the OCR lines takeoff_run read."""
    if D.ocr(rec) is not None:
        return [(l[0], l[1]) for l in D.ocr(rec)]
    return [(b[:4], b[4].replace("\xa0", " ")) for b in D.pg(rec).get_text("blocks") if b[4].strip()]


def read(D, order):
    """-> {"sheets": [...], "components": {name: {"materials", "gauges", "thickness", "notes", "cites"}}}"""
    comps, sheets = {}, []
    for rec in [p for p in order if p["cls"] == "roof_details"]:
        sheets.append({"sheet": rec["sheet"], "file": Path(rec["file"]).name, "page": rec["page"]})
        for bb, t in blocks_of(D, rec):
            U = re.sub(r"\s+", " ", t.upper())
            hit = [c for c, rx in COMPONENTS if re.search(rx, U)]
            if not hit:
                continue
            first = min(hit, key=lambda c: re.search(dict(COMPONENTS)[c], U).start())   # the callout's subject
            mats = [m for m, rx in MATERIALS if re.search(rx, U)]
            gauges = sorted({int(g) for g in re.findall(r"\b(\d{2})\s*(?:GA\b\.?|GAUGE\b|GAGE\b)", U) if 10 <= int(g) <= 30})
            thick = sorted({"0." + x for x in re.findall(r"(?<![\d])0?\.(0\d{2})\b", U)})
            notes = [n for n, rx in NOTES if re.search(rx, U)]
            for c in hit:
                C = comps.setdefault(c, {"materials": [], "gauges": [], "thickness": [], "notes": [], "cites": []})
                if c == first or c in SHEET_METAL and first in SHEET_METAL:   # attributes belong to the callout subject
                    for k, vs in (("materials", mats), ("gauges", gauges), ("thickness", thick), ("notes", notes)):
                        C[k] += [v for v in vs if v not in C[k]]
                if len(C["cites"]) < 6:
                    C["cites"].append(_cite(rec, bb, t))
    return {"sheets": sheets, "components": comps}


def _sum(T, key):
    tot = 0.0
    for s in T.get("sections", []):
        v = s.get(key)
        v = v.get("value") if isinstance(v, dict) else v
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            tot += v
    return tot


def check(det, T=None, sched=None):
    """-> [{"id", "ok", "text", "cites"}]; ok False = internal RFI row."""
    C, res = det["components"], []
    if T:
        for cid, comp, key, what in (("D1", "coping", "coping_lf", "coping LF"), ("D2", "gutter", "gutter_lf", "gutter LF"),
                                     ("D3", "overflow drain", "overflow_drain", "overflow drains")):
            if comp in C:
                n = _sum(T, key)
                sh = sorted({c["sheet"] for c in C[comp]["cites"]})
                res.append({"id": cid, "ok": n > 0, "cites": [[c["file"], c["page"]] for c in C[comp]["cites"][:1]],
                            "text": f"details {'/'.join(sh)} show {comp}; plan takeoff carries {n:,.0f} {what}"
                                    + ("" if n > 0 else f" - confirm where the {comp} runs (not measured on the roof plan)")})
    if sched:
        sg = {}
        for n, s in sched.get("sections", {}).items():
            if re.match(r"07 (?:62|71)", n):
                for x in s.get("gauge", []):
                    sg.setdefault(x["value"], x)
        for comp in SHEET_METAL:
            dg = (C.get(comp) or {}).get("gauges") or []
            if dg and sg:
                ok = bool(set(dg) & set(sg))
                res.append({"id": "D4", "ok": ok, "cites": [[C[comp]["cites"][0]["file"], C[comp]["cites"][0]["page"]]] +
                            [[x["file"], x["page"]] for x in list(sg.values())[:1]],
                            "text": f"{comp}: details call {'/'.join(map(str, dg))} ga, sheet-metal spec "
                                    f"{'/'.join(map(str, sorted(sg)))} ga" + ("" if ok else " - confirm which governs")})
    return res


def rfq_line(det, limit=260):
    """Short supplier line of the sheet-metal call-outs: 'Coping: aluminum, 20 ga, factory-welded corners (A521)'."""
    parts = []
    for comp in SHEET_METAL:
        c = det["components"].get(comp)
        if not c or not (c["materials"] or c["gauges"] or c["thickness"]):
            continue
        a = c["materials"][:2] + [f"{g} ga" for g in c["gauges"][:2]] + [f'{t} in' for t in c["thickness"][:1]] + \
            [n for n in c["notes"] if n in ("factory-welded corners", "butt / cover plates")]
        parts.append(f"{comp.capitalize()}: {', '.join(a)} ({c['cites'][0]['sheet']})")
    out = ""
    for p in parts:
        if len(out) + len(p) + 2 > limit:
            break
        out = f"{out}; {p}" if out else p
    return out


def to_md(det, checks, title="ROOF DETAIL SCHEDULE"):
    L = [f"# {title}", "", "Internal. Every row is a callout printed on a roof detail sheet (sheet, page, position). "
         "Nothing here changes a quantity or the price; failed checks are PM RFI rows.", "",
         "Sheets read: " + (", ".join(f"{s['sheet']} ({s['file']} p.{s['page']})" for s in det["sheets"]) or "none"), "",
         "| Component | Material | Gauge / thickness | Notes | Where |", "|---|---|---|---|---|"]
    for c, v in sorted(det["components"].items()):
        L.append(f"| {c} | {', '.join(v['materials']) or '-'} | {', '.join([f'{g} ga' for g in v['gauges']] + v['thickness']) or '-'}"
                 f" | {', '.join(v['notes']) or '-'} | {', '.join(sorted({x['sheet'] for x in v['cites']}))} |")
    L += ["", "## Checks", ""] + [f"- {'OK ' if c['ok'] else 'RFI'} {c['id']}: {c['text']}" for c in checks]
    if not checks:
        L.append("- none applicable")
    return "\n".join(L) + "\n"


def run(D, order, out_dir, slug="JOB", T=None, sched=None):
    det = read(D, order)
    ck = check(det, T, sched)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "DETAIL-SCHEDULE.json").write_text(json.dumps({"details": det, "checks": ck}, indent=1), encoding="utf-8")
    (out / f"INTERNAL-Detail-Schedule-{slug}.md").write_text(to_md(det, ck), encoding="utf-8")
    return {"sheets": [s["sheet"] for s in det["sheets"]], "components": sorted(det["components"]),
            "checks": len(ck), "rfis": [c["text"] for c in ck if not c["ok"]], "rfq": rfq_line(det)}


if __name__ == "__main__":
    import takeoff_run as TR
    ap = argparse.ArgumentParser(description="roof detail sheet reader")
    ap.add_argument("pdfs", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--takeoff")
    ap.add_argument("--slug", default="JOB")
    a = ap.parse_args()
    pages, order = TR.index(a.pdfs)
    T = json.loads(Path(a.takeoff).read_text()) if a.takeoff else None
    print(json.dumps(run(TR.Doc(pages), order, a.out, a.slug, T), indent=1))
