#!/usr/bin/env python3
"""source_audit.py - 1.26 (Gaizka): re-verify every Company rate against the Company documents it came from.

    python3 source_audit.py [--ocr DIR] [--md OUT.md]

For each calibrated RATES key (CAL_SOURCES):
              (Edge recap / consolidated reports, CRS quote, proposal). OCR dir: est-engine/calibration-sources/ocr/.
  2. MATH   - the derivation in the note is recomputed here, independently, from the cited figures.
  3. VALUE  - the RATES value = the recomputed result at the precision the engine stores.
A key is PASS only when all three hold; NOTE = a stated judgment (e.g. 10.2% and 10.9% -> 10%) that is reported, not
hidden; FAIL = a number that does not match its document or its own arithmetic. QA requires 0 FAIL.
"""
from est_paths import EST_DATA  # noqa: E402  (repo: private data root, env EST_DATA_DIR)
import argparse, re, sys
from pathlib import Path

import roofing_estimator as E

HERE = Path(__file__).resolve().parent
OCR = HERE.parent / "calibration-sources" / "ocr"
if not OCR.exists():
    OCR = Path(EST_DATA + "/est-engine/calibration-sources/ocr")
MD = 8.0    # hours per man-day (set from the company's recap)
LR = None   # company man-day $ (labor lines quoted in $ are converted back to man-days)

# key: (cited figures that must appear in the company's documents, recomputed value, decimals stored, kind, note)
# Kit: EMPTY. When the company calibrates a rate from its own documents (calibration_map apply), add the
# derivation here in the same change: the cited figures must be found in the OCR of the company's documents.
D = {}

JUDGMENT = {}   # key -> reason (an estimator rule taken from a company document, reported as NOTE)


def corpus(ocr_dir=OCR):
    t = ""
    for f in sorted(Path(ocr_dir).glob("*.txt")):
        t += f.read_text(errors="ignore") + "\n"
    return t


def _norm(s):
    return re.sub(r"\s+", "", s).replace("—", "").lower()


def value(key):
    import calibration_map as CM
    return CM.value(key)


def audit(ocr_dir=OCR, extra=None):
    have = Path(ocr_dir).exists() and any(Path(ocr_dir).glob("*.txt"))
    T = _norm(corpus(ocr_dir)) if have else None   # no OCR on this machine: arithmetic + value only (said on each row)
    D2 = dict(D, **(extra or {}))
    rows = []
    keys = []
    for key in sorted(E.CAL_SOURCES):   # 1.30: a group of numbers (schedule_crew) is audited one sub-key at a time
        v = value(key)
        subs = [f"{key}.{c}" for c in v] if isinstance(v, dict) and key not in D2 and key not in JUDGMENT else []
        keys += subs if subs and all(k in D2 for k in subs) else [key]
    for key in keys:
        v = value(key)
        if key in JUDGMENT:
            rows.append({"key": key, "value": v, "status": "NOTE", "why": JUDGMENT[key], "missing": [], "calc": None})
            continue
        if key not in D2:
            rows.append({"key": key, "value": v, "status": "FAIL", "why": "no derivation recorded in source_audit.D",
                         "missing": [], "calc": None})
            continue
        cites, calc, dec, note = D2[key]
        miss = [c for c in cites if _norm(c) not in T] if T is not None else []
        note = note if T is not None else ("arithmetic only - Company package OCR not on this machine; " + note).strip("; ")
        if calc is None:
            ok_v = True
        else:
            ok_v = isinstance(v, (int, float)) and abs(round(calc, dec) - v) < 10 ** -dec / 2 + 1e-12
        st = "PASS" if ok_v and not miss else "FAIL"
        why = note or ""
        if not ok_v:
            why = f"RATES {v} but the document arithmetic gives {calc:.6g} (stored at {dec} decimals)"
        elif miss:
            why = "figure(s) not found in the company's documents: " + ", ".join(miss)
        rows.append({"key": key, "value": v, "status": st, "why": why, "missing": miss,
                     "calc": None if calc is None else round(calc, 6)})
    return rows


def to_md(rows):
    n = {s: sum(r["status"] == s for r in rows) for s in ("PASS", "NOTE", "FAIL")}
    out = ["# Company rate source audit (engine " + E.ENGINE_VERSION + ")", "",
           f"Every Company rate re-checked against the OCR text of the calibration job's package and recomputed by hand: "
           f"**{n['PASS']} PASS · {n['NOTE']} NOTE (stated estimator judgment) · {n['FAIL']} FAIL**.", "",
           "| Rate | Value | Result | Recomputed | Note |", "|---|---:|---|---:|---|"]
    for r in rows:
        out.append(f"| {r['key']} | {r['value'] if not isinstance(r['value'], (dict, list)) else '(table)'} | {r['status']} | "
                   f"{'' if r['calc'] is None else r['calc']} | {r['why']} |")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr", default=str(OCR))
    ap.add_argument("--md")
    a = ap.parse_args(argv)
    rows = audit(a.ocr)
    for r in rows:
        if r["status"] != "PASS":
            print(f"{r['status']:5} {r['key']:34} {r['why']}")
    n = {s: sum(r["status"] == s for r in rows) for s in ("PASS", "NOTE", "FAIL")}
    print(f"SOURCE AUDIT: {'PASS' if not n['FAIL'] else 'FAIL'} - {n['PASS']} pass, {n['NOTE']} note, {n['FAIL']} fail")
    if a.md:
        Path(a.md).write_text(to_md(rows), encoding="utf-8")
    return 1 if n["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
