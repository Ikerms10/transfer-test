#!/usr/bin/env python3
"""kb.py - v1.18 knowledge library: roofing courses, manuals, code books and plan sets the owner adds, made searchable with
page-level citations so engine decisions (assumptions, RFIs, policies) can name a source.

    python3 kb.py ingest <pdf | folder> [--title "Title"] [--kind course|manual|code|spec|plans|other] [--source "where from"] [--ocr]
    python3 kb.py search "tapered insulation cricket slope" [-n 8] [--kind code]
    python3 kb.py list

Library: $EST_KB or /mnt/project-files/est-engine/knowledge-library/ (outside the engine zip - books can be large).
  <doc-id>/meta.json   title, kind, source, file name, pages, sha1, ingested date
  <doc-id>/pages.jsonl one line per page: {"p": n, "text": ...}   (text layer; --ocr adds Tesseract for image-only pages)
  CATALOG.md           one row per document (rebuilt on every ingest)
Rules: a search hit is a pointer - read the page before quoting it; cite as "<title>, p.<n>". Nothing here changes RATES
by itself: a rate or rule change still goes through CALIBRATION-LOG.md. Only add material Company / the owner may use.
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import argparse, datetime, hashlib, json, math, os, re, sys
from pathlib import Path

LIB = Path(os.environ.get("EST_KB", EST_DATA + "/est-engine/knowledge-library"))
STOP = set("the a an and or of to in on for by with at from as is are be this that it its per not no all any each shall "
           "will may can see also than then into over under".split())


def _tok(t):
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-/\.]*[a-z0-9]|[a-z0-9]", t.lower()) if w not in STOP]


def _slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")[:60] or "doc"


def _pages(pdf, ocr=False):
    import fitz
    doc = fitz.open(pdf)
    out = []
    for i, pg in enumerate(doc, 1):
        t = pg.get_text("text") or ""
        if ocr and len(t.strip()) < 40:
            try:
                import pytesseract
                from PIL import Image
                pix = pg.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                t = pytesseract.image_to_string(img)
            except Exception as ex:   # OCR missing -> keep the empty page, say so in meta
                t = t or f"[OCR unavailable: {ex.__class__.__name__}]"
        out.append({"p": i, "text": re.sub(r"[ \t]+", " ", t).strip()})
    return out


def ingest(path, title=None, kind="other", source="", ocr=False, lib=LIB):
    path = Path(path)
    files = sorted(path.rglob("*.pdf")) + sorted(path.rglob("*.PDF")) if path.is_dir() else [path]
    lib.mkdir(parents=True, exist_ok=True)
    done = []
    for f in files:
        sha = hashlib.sha1(f.read_bytes()).hexdigest()
        dup = next((m for m in _metas(lib) if m.get("sha1") == sha), None)
        if dup:
            done.append({"id": dup["id"], "title": dup["title"], "status": "already in library"})
            continue
        try:
            pages = _pages(f, ocr)
        except Exception as ex:
            done.append({"file": f.name, "status": f"skipped: {ex.__class__.__name__}: {ex}"[:160]})
            continue
        t = title if (title and len(files) == 1) else f.stem.replace("_", " ")
        did = _slug(t)
        n = 2
        while (lib / did).exists():
            did = f"{_slug(t)}-{n}"; n += 1
        d = lib / did; d.mkdir()
        with open(d / "pages.jsonl", "w", encoding="utf-8") as fh:
            for p in pages:
                fh.write(json.dumps(p, ensure_ascii=False) + "\n")
        empty = sum(1 for p in pages if len(p["text"]) < 40)
        meta = {"id": did, "title": t, "kind": kind, "source": source, "file": f.name, "pages": len(pages),
                "empty_pages": empty, "sha1": sha, "ingested": datetime.date.today().isoformat()}
        (d / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        done.append({"id": did, "title": t, "pages": len(pages), "empty_pages": empty, "status": "added"})
    catalog(lib)
    return done


def _metas(lib=LIB):
    return [json.loads(m.read_text()) for m in sorted(lib.glob("*/meta.json"))] if lib.exists() else []


def catalog(lib=LIB):
    rows = ["# Knowledge library catalog", "", "Search: `python3 kb.py search \"words\"`. Cite as \"<title>, p.<n>\".", "",
            "| Id | Title | Kind | Pages | Pages without text | Source | Added |", "|---|---|---|---|---|---|---|"]
    for m in _metas(lib):
        rows.append(f"| {m['id']} | {m['title']} | {m['kind']} | {m['pages']} | {m['empty_pages']} | {m.get('source') or '-'} | {m['ingested']} |")
    (lib / "CATALOG.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def search(query, n=8, kind=None, lib=LIB):
    """TF-IDF over pages, phrase bonus. Returns [{title, id, p, score, snippet}]."""
    q = _tok(query)
    if not q:
        return []
    docs = []
    for m in _metas(lib):
        if kind and m["kind"] != kind:
            continue
        with open(lib / m["id"] / "pages.jsonl", encoding="utf-8") as fh:
            for line in fh:
                p = json.loads(line)
                docs.append((m, p["p"], p["text"]))
    if not docs:
        return []
    df = {w: 0 for w in q}
    toks = []
    for _, _, t in docs:
        tt = _tok(t); toks.append(tt); s = set(tt)
        for w in q:
            df[w] += w in s
    N = len(docs)
    out = []
    phrase = query.lower().strip()
    for (m, p, t), tt in zip(docs, toks):
        if not tt:
            continue
        sc = 0.0
        for w in q:
            tf = tt.count(w)
            if tf:
                sc += (1 + math.log(tf)) * math.log(1 + N / (1 + df[w]))
        if sc <= 0:
            continue
        if len(q) > 1 and phrase in t.lower():
            sc *= 1.5
        sc /= math.sqrt(1 + len(tt) / 400)
        out.append({"title": m["title"], "id": m["id"], "p": p, "score": round(sc, 3), "snippet": _snip(t, q)})
    out.sort(key=lambda r: -r["score"])
    return out[:n]


def _snip(t, q, width=220):
    low = t.lower()
    pos = min([i for i in (low.find(w) for w in q) if i >= 0] or [0])
    a = max(0, pos - width // 3)
    s = t[a:a + width].replace("\n", " ")
    return ("..." if a else "") + s + ("..." if a + width < len(t) else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Company knowledge library")
    sp = ap.add_subparsers(dest="cmd", required=True)
    a1 = sp.add_parser("ingest"); a1.add_argument("path"); a1.add_argument("--title"); a1.add_argument("--kind", default="other")
    a1.add_argument("--source", default=""); a1.add_argument("--ocr", action="store_true")
    a2 = sp.add_parser("search"); a2.add_argument("query"); a2.add_argument("-n", type=int, default=8); a2.add_argument("--kind")
    sp.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "ingest":
        for r in ingest(a.path, a.title, a.kind, a.source, a.ocr):
            print(json.dumps(r))
    elif a.cmd == "search":
        for r in search(a.query, a.n, a.kind):
            print(f"{r['score']:6.2f}  {r['title']}, p.{r['p']}\n        {r['snippet']}")
    else:
        for m in _metas():
            print(f"{m['id']:40} {m['kind']:8} {m['pages']:5} pp  {m['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
