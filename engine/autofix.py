"""autofix.py (v1.14) - blueprints in, only finished + confirmed documents out.

    python3 autofix.py <pdf ...> --name NAME --out DIR [--slug S] [--map takeoff_map.json] [--practice] [--zip SRC.zip]

Loop (max 3 rounds):
  1. takeoff_run --auto (blueprints only) into a STAGING folder, then build_project (all documents + every QA check,
     incl. the Drawing Check / reverse check, brand check, PRACTICE mark, cross-document facts).
  2. Every failure is classified and fixed the recommended way - from a source, never invented:
       - Drawing Check MISMATCH / NOT FOUND / MISSING FROM BID on a quantity -> the two readings disagree and no source
         says which is right: the item is named on the bid as a "Quantity RFI" (field-verify before ordering) and the
         Drawing Check shows it as RFI with both values. Never silently passed, never a typed number.
       - drawing files missing on this machine -> re-extract the source zip (same files, same bytes)
       - bid page overflow -> fewer / shorter general RFI lines on the bid (all RFIs stay on the PM Summary)
       - anything else (cross-document mismatch, SOV != total, brand / license missing, ...) is an ENGINE bug:
         not patched at run time -> FAIL with the reason; documents are NOT released.
     Each fix cites the matching lines found in knowledge/*.md + lessons_learned.md and is logged in lessons_learned.
  3. Re-run everything. Documents are copied to --out ONLY when the full QA prints PASS; AUTOFIX-LOG.md goes with them.
"""
import argparse
import contextlib
import datetime
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_project as B   # noqa: E402  (also installs the Chrome shim)
import takeoff_run as TR    # noqa: E402

LESSONS = HERE / "lessons_learned.md"
KNOW = sorted((HERE / "knowledge").glob("*.md"))
MAX_ROUNDS = 3
SEARCH = {  # failure kind -> words searched in the knowledge files + lessons (the "research" step)
    "quantity": ["field-verify", "RFI", "takeoff", "discrepanc"],
    "missing_drawings": ["re-extract", "missing drawing", "did not exist", "drawing"],
    "bid_overflow": ["qa_overflow", "40 px", "page 2", "footer"],
}


def research(kind, limit=3):
    """Lines in the knowledge modules / lessons that back the fix (file:line - text)."""
    words = [w.lower() for w in SEARCH.get(kind, [])]
    hits = []
    for f in KNOW + [LESSONS]:
        for i, ln in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            low = ln.lower()
            if sum(w in low for w in words) >= 2:
                hits.append(f"{f.name}:{i} - {re.sub(r'\s+', ' ', ln.strip())[:150]}")
                if len(hits) >= limit:
                    return hits
    return hits


def classify(last):
    """build_project.LAST -> (fixes, unfixable). A failure is fixable only by one of the three sourced fixes."""
    fixes, bad = [], []
    vb = last.get("vb_fails", [])
    for r in vb:
        fixes.append({"kind": "quantity", "key": r["key"], "row": r})
    for f in last.get("fails", []):
        if f.startswith("reverse check ") and not f.startswith("reverse check cannot run"):
            continue                                   # handled through vb_fails above
        if f.startswith("reverse check cannot run"):
            fixes.append({"kind": "missing_drawings", "fail": f})
        elif f.startswith("bid overflow"):
            fixes.append({"kind": "bid_overflow", "fail": f})
        else:
            bad.append(f)
    return fixes, bad


def apply(fix, T, zip_src, extract_to):
    """Apply one fix to the takeoff (T) or the machine. Returns a one-line description, or None if it cannot apply."""
    k = fix["kind"]
    if k == "quantity":
        r = fix["row"]
        if any(q["label"] == fix["key"] for q in T.setdefault("autofix_rfis", [])):
            return None                                 # already named and still failing -> not fixable this way
        T["autofix_rfis"].append({"label": fix["key"], "text": "the drawing re-check does not confirm this quantity; "
                                  "field-verify before ordering (see Drawing Check)",
                                  "result": r["result"], "bid": r["bid"], "drawings": r["drawings"], "sheet": r["sheet"]})
        return (f"{r['result']} on {fix['key']}: bid '{r['bid']}' vs drawings '{r['drawings']}' ({r['sheet'] or 'no sheet'})"
                " -> named on the bid as a Quantity RFI; Drawing Check shows it as RFI with both values")
    if k == "missing_drawings":
        if not zip_src or not Path(zip_src).exists() or not extract_to:
            return None
        Path(extract_to).mkdir(parents=True, exist_ok=True)
        zipfile.ZipFile(zip_src).extractall(extract_to)
        return f"drawing files missing -> re-extracted {Path(zip_src).name} into {extract_to}"
    if k == "bid_overflow":
        # v2.2: overflow on the investment / warranty page (page 4+) -> drop the optional Project Timeline strip first
        pages = [int(x) for x in re.findall(r"\((\d+),\s*-?\d+\)", fix["fail"])]
        if pages and min(pages) >= 4 and T.get("bid_timeline", True):
            T["bid_timeline"] = False
            return (f"{fix['fail']} -> optional Project Timeline strip left off the bid (schedule stays on the cover "
                    "and the PM Summary)")
        steps = [(2, 85), (0, 70)]
        cur = (T.get("bid_rfi_cap", 3), T.get("bid_clar_chars", 92))   # v1.15 default
        nxt = next((s for s in steps if s[0] < cur[0] or s[1] < cur[1]), None)
        if not nxt:
            return None
        T["bid_rfi_cap"], T["bid_clar_chars"] = nxt
        return (f"{fix['fail']} -> bid shows {nxt[0]} general RFI line(s) of <= {nxt[1]} characters "
                "(every RFI stays on the PM Summary)")
    return None


def log_lessons(job, fixes, path=LESSONS):
    """One lessons_learned row per applied fix kind (merge, never overwrite)."""
    if not fixes:
        return
    today = datetime.date.today().isoformat()
    by = {}
    for f in fixes:
        by.setdefault(f["kind"], []).append(f["did"])
    rows = []
    for k, did in by.items():
        rule = {"quantity": "Disputed quantity -> named Quantity RFI on the bid, RFI row on the Drawing Check; never a typed number",
                "missing_drawings": "Missing drawings -> re-extract the source zip, then re-check",
                "bid_overflow": "Bid page overflow -> fewer/shorter general RFI lines on the bid; all stay on the PM"}[k]
        rows.append(f"| {today} | autofix {job} | {len(did)} x {k}: {did[0][:140].replace('|', '/')} | {rule} | "
                    f"autofix.py (v1.14) |")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(rows) + "\n")


def run(pdfs, name, out, logo, slug=None, map_path=None, practice=False, zip_src=None, extract_to=None,
        lessons=LESSONS, rounds=MAX_ROUNDS, quiet=True, mutate=None):
    """Returns {"pass", "rounds", "fixes", "unfixable", "out", "log"}. mutate(T) (tests only) plants an error."""
    out = Path(out)
    stage = out.parent / (out.name + ".staging")
    if stage.exists():
        shutil.rmtree(stage)
    buf = io.StringIO()
    with (contextlib.redirect_stdout(buf) if quiet else contextlib.nullcontext()):
        T, pdir = TR.run(pdfs, name, slug=slug, map_path=map_path, out_dir=str(stage / "project"), auto=True,
                         practice=practice)
    tj = pdir / "takeoff.json"
    if mutate:
        T = json.loads(tj.read_text()); mutate(T); tj.write_text(json.dumps(T, indent=1))
    applied, unfix, ok, n = [], [], False, 0
    for n in range(1, rounds + 1):
        docs = stage / "docs"
        if docs.exists():
            shutil.rmtree(docs)
        with (contextlib.redirect_stdout(buf) if quiet else contextlib.nullcontext()):
            ok = B.main(str(pdir / "project.py"), str(docs), logo)
        if ok:
            break
        fixes, unfix = classify(B.LAST)
        if unfix:
            break                                       # engine bug: never patched at run time
        T = json.loads(tj.read_text())
        did = 0
        for f in fixes:
            d = apply(f, T, zip_src, extract_to)
            if d:
                f["did"], f["round"], f["sources"] = d, n, research(f["kind"])
                applied.append(f); did += 1
            else:
                unfix.append(f"no sourced fix for: {f.get('fail') or f.get('key')}")
        tj.write_text(json.dumps(T, indent=1))
        if unfix or not did:
            break
    log = log_md(name, ok, n, applied, unfix)
    if ok:
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(stage / "docs", out)
        shutil.copytree(pdir, out / "project")
        (out / "AUTOFIX-LOG.md").write_text(log, encoding="utf-8")
        shutil.rmtree(stage)
        log_lessons(name, applied, lessons)
    else:
        (stage / "AUTOFIX-LOG.md").write_text(log, encoding="utf-8")
    return {"pass": ok, "rounds": n, "fixes": applied, "unfixable": unfix, "out": str(out if ok else stage),
            "log": log, "stdout": buf.getvalue()}


def log_md(name, ok, n, applied, unfix):
    L = [f"# AUTOFIX LOG - {name}", "",
         f"Result: **{'PASS - documents released' if ok else 'FAIL - documents NOT released'}** after {n} build round(s).", ""]
    if applied:
        L += ["## Fixes applied (each from a source; nothing typed)", ""]
        for f in applied:
            L.append(f"- Round {f['round']}: {f['did']}")
            L += [f"  - backed by {s}" for s in f["sources"]] or ["  - (no matching knowledge line)"]
    else:
        L.append("No fixes needed: the first build passed every check.")
    if unfix:
        L += ["", "## Not fixable automatically (reported, not hidden)", ""] + [f"- {u}" for u in unfix]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Blueprints -> confirmed documents (auto-fix loop)")
    ap.add_argument("pdfs", nargs="+")
    ap.add_argument("--name", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--slug"); ap.add_argument("--map"); ap.add_argument("--practice", action="store_true")
    ap.add_argument("--zip"); ap.add_argument("--extract-to")
    ap.add_argument("--logo", default=str(HERE.parent / "brand" / "logo.png"))
    a = ap.parse_args(argv)
    r = run(a.pdfs, a.name, a.out, a.logo, a.slug, a.map, a.practice, a.zip, a.extract_to, quiet=False)
    print(r["log"])
    print("AUTOFIX:", "PASS" if r["pass"] else "FAIL", "->", r["out"])
    return r["pass"]


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
