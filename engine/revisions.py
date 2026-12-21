#!/usr/bin/env python3
"""revisions.py - 2.4 addenda / revision log: what changed between drawing issues and what the bid-phase documents
(addenda, pre-bid RFI responses, bulletins) say about the roof. Internal; never changes a quantity or the price.

  sheets     every sheet issued twice (takeoff_run.index marks the older copy superseded): old file/date -> new file/date,
             words added / removed on the sheet, change in the count of drawn items; ROOF-RELEVANT when the sheet is a
             roof plan / roof detail / structural / MEP roof sheet or the changed words name a roof item
  documents  files named or titled ADDENDUM / PRE-BID / RFI RESPONSE / BULLETIN / CLARIFICATION: number + date when
             printed, and every paragraph that names a roof item, cited to its page
The estimator acknowledges each addendum by number on the bid (knowledge/05 §7); this log is the checklist for that.

CLI: python3 revisions.py <pdfs...> --out DIR
"""
import argparse, json, re
from collections import Counter
from pathlib import Path

import pymupdf

ROOF_WORDS = re.compile(r"\b(ROOF\w*|SSMR|STANDING[- ]SEAM|METAL PANEL|SBS|MOD(?:IFIED)? BIT\w*|MEMBRANE|TPO|PVC|EPDM|"
                        r"INSULATION|POLYISO|COVER ?BOARD|TAPERED|CRICKET|COPING|GUTTER|DOWNSPOUT|SCUPPER|DRAIN|"
                        r"FLASHING|PARAPET|CURB|HATCH|WARRANT\w*|UNDERLAYMENT|DECK|LWIC|LIGHTWEIGHT|UPLIFT|FM ?1-\d+)\b", re.I)
STRONG = re.compile(r"\bROOF|SSMR|STANDING[- ]SEAM|COPING|GUTTER|DOWNSPOUT|SCUPPER|PARAPET|\bTPO\b|EPDM|\bSBS\b|"
                    r"MOD(?:IFIED)? BIT|POLYISO|CRICKET|07 ?[4-7]\d ?\d\d", re.I)   # a roof paragraph names a roof thing
DOC_RX = re.compile(r"ADDEND|PRE-?BID|RFI[ _-]?RESP|BULLETIN|CLARIFICATION|QUESTIONS? (?:AND|&) ANSWERS", re.I)
ROOF_CLS = {"roof_plan", "roof_details", "structural"}


def _tokens(text):
    ws = (w.rstrip(".,;:'\"") for w in re.findall(r"[A-Z0-9][A-Z0-9'\"/.\-]{2,}", text.upper()))
    return Counter(w for w in ws if len(w) > 2 and not re.fullmatch(r"[\d.\-/]+", w))


_CACHE = {}   # (old file, page, new file, page) -> record: autofix re-runs the takeoff in one process


def sheet_changes(pages):
    """Superseded sheet pairs -> list of change records (text diff + drawn-item count)."""
    by_key = {(p["file"], p["page"]): p for p in pages}
    docs, out = {}, []
    page = lambda f, n: (docs.setdefault(f, pymupdf.open(f)))[n - 1]
    for old in [p for p in pages if p.get("superseded_by")]:
        m = re.match(r"(.+) p\.(\d+)$", old["superseded_by"])
        new = next((p for p in pages if Path(p["file"]).name == m.group(1) and p["page"] == int(m.group(2))), None) if m else None
        if not new:
            continue
        ck = (old["file"], old["page"], new["file"], new["page"])
        if ck in _CACHE:
            out.append(_CACHE[ck]); continue
        try:
            po, pn = page(old["file"], old["page"]), page(new["file"], new["page"])
            to, tn = _tokens(po.get_text()), _tokens(pn.get_text())
            do, dn = len(po.get_cdrawings()), len(pn.get_cdrawings())
        except Exception as e:
            out.append({"sheet": old["sheet"], "error": f"{type(e).__name__}: {e}"[:120]}); continue
        added = sorted((tn - to).keys()); removed = sorted((to - tn).keys())
        roof_terms = sorted({w for w in added + removed if ROOF_WORDS.search(w)})
        relevant = new["cls"] in ROOF_CLS or (new["cls"] == "mep" and "ROOF" in pn.get_text().upper()) \
            or any(w.startswith("ROOF") for w in roof_terms)   # civil 'curb' / 'gutter' are site work, not roofing
        out.append({"sheet": old["sheet"], "class": new["cls"], "old": f"{Path(old['file']).name} p.{old['page']}",
                    "old_date": old.get("date"), "new": f"{Path(new['file']).name} p.{new['page']}",
                    "new_date": new.get("date"), "words_added": len(added), "words_removed": len(removed),
                    "drawn_items": [do, dn], "roof_terms": roof_terms[:12], "roof_relevant": relevant,
                    "changed": bool(added or removed or do != dn),
                    "sample_added": added[:10], "sample_removed": removed[:10]})
        _CACHE[ck] = out[-1]
    for d in docs.values():
        d.close()
    return sorted(out, key=lambda r: (not r.get("roof_relevant"), r["sheet"] or ""))


def documents(paths):
    """Addenda / pre-bid response files -> number, date and the roof paragraphs (cited)."""
    out = []
    for f in paths:
        f = Path(f)
        try:
            doc = pymupdf.open(str(f))
        except Exception:
            continue
        first = doc[0].get_text() if len(doc) else ""
        if not (DOC_RX.search(f.name) or DOC_RX.search(first[:600]) or DOC_RX.search(str(f.parent.name))):
            doc.close(); continue
        num = re.search(r"ADDENDUM\s*(?:NO\.?|NUMBER|#)?\s*(\d{1,2})", first, re.I)
        date = re.search(r"\b(\d{1,2}/\d{1,2}/\d{2,4}|(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\.? \d{1,2},? \d{4})\b",
                         first, re.I)
        items = []
        for i, pg in enumerate(doc):
            paras = [re.sub(r"\s+", " ", b[4]).strip() for b in pg.get_text("blocks") if b[4].strip()]
            for t in paras:
                if ROOF_WORDS.search(t) and STRONG.search(t) and len(t) > 25 and len(re.findall(r"\bSection\s+\d{6}", t, re.I)) < 3:
                    items.append({"page": i + 1, "text": t[:300], "terms": sorted({m.group(0).upper() for m in ROOF_WORDS.finditer(t)})[:6]})
        out.append({"file": f.name, "pages": len(doc), "kind": "addendum" if num or re.search("ADDEND", f.name + first[:300], re.I)
                    else "pre-bid response / clarification", "number": num.group(1) if num else None,
                    "date": date.group(1) if date else None, "roof_items": items[:40], "roof_item_count": len(items)})
        doc.close()
    return out


def to_md(L):
    md = ["# INTERNAL - ADDENDA & REVISION LOG (acknowledge every addendum by number on the bid)", ""]
    md += ["## Bid-phase documents", ""]
    if not L["documents"]:
        md.append("No addendum / pre-bid response file found in the bid documents - confirm with the GC that none was issued.")
    for d in L["documents"]:
        md += [f"### {d['file']} - {d['kind']}" + (f" No. {d['number']}" if d["number"] else "") + (f", {d['date']}" if d["date"] else ""),
               f"{d['pages']} page(s); {d['roof_item_count']} paragraph(s) name a roof item:"]
        md += [f"- p.{x['page']} [{', '.join(x['terms'])}]: {x['text']}" for x in d["roof_items"][:25]]
        md.append("")
    rel = [s for s in L["sheets"] if s.get("roof_relevant")]
    md += ["## Re-issued sheets", "",
           f"{len(L['sheets'])} sheet(s) issued twice; the newer issue is the one read. {len(rel)} touch the roof.", "",
           "| Sheet | Class | Old issue | New issue | Words +/- | Drawn items old -> new | Roof terms changed |",
           "|---|---|---|---|---|---|---|"]
    for s in L["sheets"]:
        if "error" in s:
            md.append(f"| {s['sheet']} | ? | | | | | read error: {s['error']} |"); continue
        md.append(f"| {s['sheet']}{' **ROOF**' if s['roof_relevant'] else ''} | {s['class']} | {s['old']} | {s['new']} | "
                  f"+{s['words_added']} / -{s['words_removed']} | {s['drawn_items'][0]:,} -> {s['drawn_items'][1]:,} | "
                  f"{', '.join(s['roof_terms']) or '-'} |")
    return "\n".join(md) + "\n"


def run(pages, paths, out_dir, slug="JOB"):
    L = {"sheets": sheet_changes(pages), "documents": documents(paths)}
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "ADDENDA-LOG.json").write_text(json.dumps(L, indent=1), encoding="utf-8")
    (out / f"INTERNAL-Addenda-Log-{slug}.md").write_text(to_md(L), encoding="utf-8")
    return {"reissued_sheets": len(L["sheets"]), "roof_sheets_changed": sum(1 for s in L["sheets"] if s.get("roof_relevant") and s.get("changed")),
            "documents": [f"{d['file']} ({d['kind']}{' No. ' + d['number'] if d['number'] else ''}, {d['roof_item_count']} roof items)"
                          for d in L["documents"]]}


if __name__ == "__main__":
    import takeoff_run as TR
    ap = argparse.ArgumentParser(description="addenda / revision log")
    ap.add_argument("pdfs", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--slug", default="JOB")
    a = ap.parse_args()
    pages, _ = TR.index(a.pdfs)
    print(json.dumps(run(pages, a.pdfs, a.out, a.slug), indent=1))
