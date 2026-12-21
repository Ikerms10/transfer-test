"""repo_confidential_scan.py - the confidential gate applied to the SOURCE TREE (code, docs, data files).

Private benchmark amounts must never be committed. confidential_gate.py checks released documents;
this checks every text file of the repository with the same salted fingerprints, plus the other GCs' names.
Usage: python3 -I engine/repo_confidential_scan.py <repo root>      exit 0 = REPO CONFIDENTIAL SCAN: PASS
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import confidential_gate as G  # noqa: E402

EXT = (".py", ".md", ".json", ".txt", ".csv", ".html", ".yml", ".yaml", ".toml", ".cfg")
NAME_FP = {"b5d49a0250549551bc1eca84"}   # canary test word (kit); salted fingerprints of names that must never appear (other clients / GCs); add in
_NPRIV = Path(__file__).resolve().parent / "calibration" / "private" / "name_fingerprints.json"   # git-ignored
if _NPRIV.exists():
    import json as _json
    NAME_FP |= set(_json.loads(_NPRIV.read_text()))
WORD = re.compile(r"[A-Za-z]{5,}")


def _name_hit(line):
    import hashlib
    return any(hashlib.sha256((G.SALT + w.lower()).encode()).hexdigest()[:24] in NAME_FP for w in WORD.findall(line))


def files(root):
    """In a Git checkout: exactly what is or would be committed (tracked + untracked not ignored), so private data
    unpacked inside the checkout (git-ignored) is never scanned or reported. Outside Git: every file under root."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, check=True).stdout.decode()
        return sorted(Path(root) / f for f in out.split("\0") if f)
    except (OSError, subprocess.CalledProcessError):
        return sorted(Path(root).rglob("*"))


def scan(root):
    hits = []
    for p in files(root):
        if not p.is_file() or p.suffix.lower() not in EXT or ".git" in p.parts:
            continue
        for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            bad = []
            for m in G.AMOUNT.finditer(line):
                try:
                    if G.fp(float(m.group(1).replace(",", "") + (m.group(2) or ""))) in G.FINGERPRINTS:
                        bad.append("amount")
                except ValueError:
                    pass
            for m in G.SHORT_K.finditer(line):
                if G.fp(float(m.group(1)) * 1000) in G.FINGERPRINTS:
                    bad.append("amount (k)")
            if G.WORDING.search(line):
                bad.append("comparison wording")
            if _name_hit(line):
                bad.append("other GC name")
            if bad:
                hits.append((str(p.relative_to(root)), i, sorted(set(bad))))
    return hits


if __name__ == "__main__":
    h = scan(sys.argv[1] if len(sys.argv) > 1 else ".")
    for f, i, b in h:
        print(f"  HIT {f}:{i}: {', '.join(b)}")   # never prints the matched text
    print(f"REPO CONFIDENTIAL SCAN: {'PASS' if not h else 'FAIL - ' + str(len(h)) + ' hits'}")
    sys.exit(1 if h else 0)
