"""confidential_gate.py - v2.2 release gate: no confidential benchmark price on any released document.

fingerprints of the amounts in cents are kept. Every dollar amount on every PDF / HTML / MD / CSV / JSON / XLSX in a
release folder is fingerprinted and compared; also "NNNk" short forms (e.g. "...k") and "vs Company final" wording.

Usage: python3 confidential_gate.py <release dir> [--allow-actual] [--json OUT.json]     exit 0 = CONFIDENTIAL GATE: PASS
--allow-actual: a run the user explicitly started with --actual (Bid vs Actual) is an internal comparison run: hits are
listed as "noted" and do not block. Never show such a run to Company.
Add a fingerprint: python3 confidential_gate.py --fingerprint 123456.78
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SALT = "est-conf:"
# Kit: the shipped set holds ONE synthetic test amount ($123,456.78) so the self-test has something to catch. Add the
# company's confidential amounts as fingerprints only (python3 confidential_gate.py --fingerprint 123456.78) in the
# git-ignored file calibration/private/fingerprints.json  ["<24 hex>", ...]  - never the amounts themselves.
FINGERPRINTS = {"8168ee564ddd9c4eee340e04"}
_PRIV = Path(__file__).resolve().parent / "calibration" / "private" / "fingerprints.json"
if _PRIV.exists():
    FINGERPRINTS |= set(json.loads(_PRIV.read_text()))
WORDING = re.compile(r"vs\.?\s+(?:the\s+)?company(?:'s)?\s+(?:final|actual|winning|real)\s+(?:price|bid)", re.I)
AMOUNT = re.compile(r"\$?\s?(\d{1,3}(?:,\d{3})+|\d{4,})(\.\d{2})?(?!\d)")
SHORT_K = re.compile(r"\$\s?(\d{3}(?:\.\d)?)\s?[kK]\b")


def fp(amount):
    return hashlib.sha256((SALT + f"{float(amount):.2f}").encode()).hexdigest()[:24]


def text_of(p):
    s = p.suffix.lower()
    try:
        if s == ".pdf":
            return subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True, timeout=120).stdout
        if s in (".html", ".htm", ".md", ".csv", ".json", ".txt"):
            return p.read_text(errors="ignore")
        if s == ".xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(p, data_only=False, read_only=True)
            return "\n".join(" ".join(str(c) for c in row if c is not None)
                             for ws in wb.worksheets for row in ws.iter_rows(values_only=True))
    except Exception as e:   # unreadable = cannot be cleared
        return f"__UNREADABLE__ {e}"
    return ""


def scan(folder, allow_actual=False):
    hits, files = [], 0
    for p in sorted(Path(folder).rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".pdf", ".html", ".htm", ".md", ".csv", ".json", ".txt", ".xlsx"):
            continue
        if "/source/" in str(p) or "/inputs/" in str(p):
            continue   # the client's / the company's own input documents are not outputs
        files += 1
        t = text_of(p)
        if t.startswith("__UNREADABLE__"):
            hits.append((p.name, "unreadable - cannot be cleared"))
            continue
        exempt = False
        for m in AMOUNT.finditer(t):
            v = m.group(1).replace(",", "") + (m.group(2) or "")
            if fp(v) in FINGERPRINTS and not exempt:
                hits.append((p.name, "confidential amount (fingerprint match)"))
                break
        for m in SHORT_K.finditer(t):
            if fp(float(m.group(1)) * 1000) in FINGERPRINTS and not exempt:
                hits.append((p.name, "confidential amount in short 'k' form"))
                break
        if WORDING.search(t) and not exempt:
            hits.append((p.name, f"comparison wording: {WORDING.search(t).group(0)!r}"))
    if allow_actual:   # the user ran --actual on purpose: internal comparison run, hits are reported, not blocking
        return {"files": files, "hits": [], "noted": hits, "pass": True}
    return {"files": files, "hits": hits, "pass": not hits}


def selftest():
    """Positive control: a planted amount must be caught, a neutral one must not."""
    import tempfile
    d = Path(tempfile.mkdtemp())
    neutral = d / "a.md"; neutral.write_text("Total $654,321.00 and $12,345")
    r1 = scan(d)
    # plant a fingerprinted amount reconstructed from nothing printable: search the 6-digit space for one known print
    planted = None
    for k in range(100000, 1000000, 500):
        if fp(k) in FINGERPRINTS:
            planted = k
            break
    (d / "b.md").write_text(f"compare ${planted:,}.00")
    r2 = scan(d)
    ok = r1["pass"] and not r2["pass"] and planted is not None
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--fingerprint":
        print(fp(a[1])); sys.exit(0)
    if a and a[0] == "--selftest":
        ok = selftest(); print("CONFIDENTIAL GATE SELFTEST:", "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
    r = scan(a[0], allow_actual="--allow-actual" in a)
    if "--json" in a:   # read-only by default: never add files to a release folder
        Path(a[a.index("--json") + 1]).write_text(json.dumps(r, indent=1))
    for f, why in r["hits"]:
        print(f"  HIT {f}: {why}")
    print(f"CONFIDENTIAL GATE: {'PASS' if r['pass'] else 'FAIL'} - {r['files']} files scanned, {len(r['hits'])} hits")
    sys.exit(0 if r["pass"] else 1)
