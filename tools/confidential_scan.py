"""confidential_scan.py - refuse a commit that carries another client's data.

Usage:  python3 tools/confidential_scan.py [repo dir] [--deny FILE] [--fingerprints FILE]
Exit 0 = CONFIDENTIAL SCAN: PASS.

What it checks (text files, PDF text, xlsx/docx xml):
  1. Built-in rules: private keys, tokens, .env files, client folders that must stay outside the repo.
  2. A DENY LIST you keep OUTSIDE the repo (one word or regex per line): other clients' names, people, addresses,
     license numbers, phone numbers, benchmark prices. Default: ~/.config/est-kit/deny.txt or $EST_DENY_FILE.
     Keeping the list outside the repo means the repo never contains the words it protects.
  3. Optional fingerprints: sha256 of normalised money amounts ("250000.00") you must never publish, in a json list
     (default ~/.config/est-kit/fingerprints.json). Amounts are hashed, so the file itself leaks nothing.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", "out", ".venv", "venv"}
TEXT_EXT = {".py", ".md", ".txt", ".json", ".csv", ".html", ".js", ".mjs", ".css", ".yml", ".yaml", ".sh", ".toml", ".cfg", ".ini"}
BUILTIN = [
    (r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", "private key"),
    (r"\bghp_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b", "GitHub token"),
    (r"\bsk-ant-[A-Za-z0-9_-]{20,}\b|\bsk-[A-Za-z0-9]{32,}\b", "API key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS key"),
]
BAD_PATHS = [r"(^|/)\.env$", r"(^|/)calibration/private/", r"(^|/)company_rates\.json$"]
MONEY = re.compile(r"\$?\b(\d{1,3}(?:,\d{3})+|\d{4,})(?:\.(\d{2}))?\b")


def text_of(p: Path) -> str:
    ext = p.suffix.lower()
    try:
        if ext in TEXT_EXT or p.name in ("Dockerfile", "LICENSE"):
            return p.read_text(errors="ignore")
        if ext == ".pdf":
            return subprocess.run(["pdftotext", "-q", str(p), "-"], capture_output=True, text=True).stdout
        if ext in (".xlsx", ".docx", ".pptx"):
            with zipfile.ZipFile(p) as z:
                return " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
    except Exception as e:   # unreadable file = reported, never silently passed
        return f"__UNREADABLE__ {e}"
    return ""


def load_deny(path):
    p = Path(path or os.environ.get("EST_DENY_FILE") or Path.home() / ".config/est-kit/deny.txt")
    if not p.exists():
        return [], None
    pats = [ln.strip() for ln in p.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    return [re.compile(x, re.I) for x in pats], p


def load_fp(path):
    p = Path(path or os.environ.get("EST_FP_FILE") or Path.home() / ".config/est-kit/fingerprints.json")
    return (set(json.loads(p.read_text())), p) if p.exists() else (set(), None)


def fp(amount: str) -> str:
    return hashlib.sha256(amount.encode()).hexdigest()


def scan(root: Path, deny, fps):
    hits = []
    for p in sorted(root.rglob("*")):
        if p.is_dir() or any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith("tools/confidential_scan.py"):
            continue
        for bp in BAD_PATHS:
            if re.search(bp, rel):
                hits.append((rel, "file must stay outside the repo", bp))
        t = text_of(p)
        if not t:
            continue
        if t.startswith("__UNREADABLE__"):
            hits.append((rel, "unreadable - check by hand", t[:80]))
            continue
        for rx, what in BUILTIN:
            if re.search(rx, t):
                hits.append((rel, what, rx))
        for rx in deny:
            m = rx.search(t)
            if m:
                hits.append((rel, "deny list", m.group(0)[:40]))
        if fps:
            for m in MONEY.finditer(t):
                norm = f"{m.group(1).replace(',', '')}.{m.group(2) or '00'}"
                if fp(norm) in fps:
                    hits.append((rel, "fingerprinted amount", "(hidden)"))
    return hits


def main(argv):
    args = [a for a in argv]
    deny_f = args[args.index("--deny") + 1] if "--deny" in args else None
    fp_f = args[args.index("--fingerprints") + 1] if "--fingerprints" in args else None
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--deny", "--fingerprints"))]
    root = Path(pos[0] if pos else ".").resolve()
    deny, dp = load_deny(deny_f)
    fps, fpp = load_fp(fp_f)
    hits = scan(root, deny, fps)
    for h in hits:
        print(f"HIT  {h[0]}: {h[1]} -> {h[2]}")
    print(f"deny list: {dp or 'none (add ~/.config/est-kit/deny.txt)'} ({len(deny)} rules); fingerprints: {len(fps)}")
    print(f"CONFIDENTIAL SCAN: {'PASS' if not hits else 'FAIL'} ({len(hits)} hits)")
    return 0 if not hits else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
