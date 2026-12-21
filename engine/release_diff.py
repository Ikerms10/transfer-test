"""release_diff.py - v2.2: what changed between two releases of the same job (regression guard).

Compares, to the cent / to the SF:  price · every roof's plan SF, slope, system and priced quantities · every estimate
line (category + item -> amount) · RFIs added / removed · page counts of every PDF.
A cold re-run of an unchanged job on a new engine must show NO quantity or price change unless the change log says why.

Usage: python3 release_diff.py <old release dir> <new release dir> [--md OUT.md] [--json OUT.json]
Exit 0 = identical numbers (layout-only differences allowed), 1 = numbers differ (read the report), 2 = cannot compare.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

QTY_KEYS = ("plan_sf", "slope", "system", "edge_lf", "gutter_lf", "coping_lf", "wall_flash_lf", "drain", "scupper",
            "curb", "pipe", "rake_plan_lf", "insul_avg_in")


def _val(x):
    return x.get("value") if isinstance(x, dict) else x


def load(d):
    d = Path(d)
    T = json.loads((d / "project" / "takeoff.json").read_text())
    md = next(d.glob("Internal-Estimate-*.md"), None)
    lines, price = {}, None
    if md:
        for row in md.read_text().splitlines():
            m = re.match(r"\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*[\d,.]+\s*\|\s*\w+\s*\|\s*[\d,.]+\s*\|\s*([\d,.]+)\s*\|$", row)
            if m and m.group(1) not in ("Category",):
                k = f"{m.group(1)} | {m.group(2)}"
                lines[k] = lines.get(k, 0) + float(m.group(3).replace(",", ""))
            m2 = re.search(r"\*\*Bid \(rounded\)\*\*\s*\|\s*\*\*([\d,.]+)", row)
            if m2:
                price = float(m2.group(1).replace(",", ""))
    secs = {s["name"]: {k: _val(s.get(k)) for k in QTY_KEYS if k in s} for s in T.get("sections", [])}
    pages = {}
    for p in sorted(d.glob("*.pdf")):
        out = subprocess.run(["pdfinfo", str(p)], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", out)
        pages[re.sub(r"-(?:CALJOB|[A-Z0-9]+(?:-[A-Z0-9]+)*)\.pdf$", "", p.name)] = int(m.group(1)) if m else None
    return {"price": price, "sections": secs, "lines": lines, "rfis": list(T.get("rfis", [])), "pages": pages}


def diff(a, b):
    out = {"price": (a["price"], b["price"]), "sections": [], "lines": [], "rfis_added": [], "rfis_removed": [],
           "pages": []}
    for n in sorted(set(a["sections"]) | set(b["sections"])):
        x, y = a["sections"].get(n), b["sections"].get(n)
        if x is None or y is None:
            out["sections"].append((n, "roof only in " + ("new" if x is None else "old"), "", ""))
            continue
        for k in QTY_KEYS:
            if str(x.get(k)) != str(y.get(k)):
                out["sections"].append((n, k, x.get(k), y.get(k)))
    for k in sorted(set(a["lines"]) | set(b["lines"])):
        va, vb = round(a["lines"].get(k, 0), 2), round(b["lines"].get(k, 0), 2)
        if va != vb:
            out["lines"].append((k, va, vb))
    norm = lambda r: re.sub(r"\s+", " ", r).strip()
    ra, rb = {norm(r) for r in a["rfis"]}, {norm(r) for r in b["rfis"]}
    out["rfis_added"], out["rfis_removed"] = sorted(rb - ra), sorted(ra - rb)
    for k in sorted(set(a["pages"]) | set(b["pages"])):
        if a["pages"].get(k) != b["pages"].get(k):
            out["pages"].append((k, a["pages"].get(k), b["pages"].get(k)))
    out["numbers_identical"] = (a["price"] == b["price"] and not out["sections"] and not out["lines"])
    return out


def to_md(d, old, new):
    o = [f"# Release diff", f"old: `{old}`", f"new: `{new}`", "",
         f"**Price:** ${d['price'][0]:,.2f} -> ${d['price'][1]:,.2f}" if None not in d["price"] else f"**Price:** {d['price']}",
         f"**Numbers identical:** {'YES' if d['numbers_identical'] else 'NO'}", ""]
    if d["sections"]:
        o += ["## Roof quantities changed", "| Roof | Field | Old | New |", "|---|---|---|---|"]
        o += [f"| {a} | {b} | {c} | {e} |" for a, b, c, e in d["sections"]]
    if d["lines"]:
        o += ["", "## Estimate lines changed", "| Line | Old $ | New $ | Delta |", "|---|---:|---:|---:|"]
        o += [f"| {k} | {va:,.2f} | {vb:,.2f} | {vb - va:+,.2f} |" for k, va, vb in d["lines"]]
    if d["rfis_added"] or d["rfis_removed"]:
        o += ["", "## RFIs", *[f"- added: {r}" for r in d["rfis_added"]], *[f"- removed: {r}" for r in d["rfis_removed"]]]
    if d["pages"]:
        o += ["", "## Page counts changed", *[f"- {k}: {a} -> {b}" for k, a, b in d["pages"]]]
    return "\n".join(o) + "\n"


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(2)
    try:
        d = diff(load(a[0]), load(a[1]))
    except Exception as e:
        print(f"RELEASE DIFF: cannot compare - {type(e).__name__}: {e}"); sys.exit(2)
    if "--md" in a:
        Path(a[a.index("--md") + 1]).write_text(to_md(d, a[0], a[1]))
    if "--json" in a:
        Path(a[a.index("--json") + 1]).write_text(json.dumps(d, indent=1, default=str))
    print(f"RELEASE DIFF: {'IDENTICAL NUMBERS' if d['numbers_identical'] else 'NUMBERS CHANGED'} - price "
          f"{d['price'][0]} -> {d['price'][1]}, {len(d['sections'])} roof fields, {len(d['lines'])} lines, "
          f"+{len(d['rfis_added'])}/-{len(d['rfis_removed'])} RFIs, {len(d['pages'])} page-count changes")
    sys.exit(0 if d["numbers_identical"] else 1)
