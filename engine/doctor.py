#!/usr/bin/env python3
"""doctor.py - engine 1.23: is this machine ready to run a new job? (seconds, read-only except installing the fonts)

    python3 doctor.py        -> one line per check, exit 0 when everything a job needs is present
"""
import importlib, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def checks():
    out = []
    for m in ("pymupdf", "playwright", "shapely", "pytesseract", "openpyxl", "PIL", "pdfplumber", "pypdfium2"):
        try:
            importlib.import_module(m); out.append((f"python package {m}", True, "", True))
        except Exception as e:
            out.append((f"python package {m}", False, f"pip install -r requirements.txt ({type(e).__name__})", True))
    out.append(("tesseract-ocr (scanned sheets)", bool(shutil.which("tesseract")), "apt-get install -y tesseract-ocr", True))
    chrome = os.path.exists("/usr/bin/google-chrome")
    if not chrome:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b = p.chromium.launch(); b.close(); chrome = True
        except Exception:
            pass
    out.append(("Chrome for PDF rendering", chrome, "install Google Chrome or run: playwright install chromium", True))
    out.append(("pdftotext / pdftoppm (QA)", bool(shutil.which("pdftotext")), "apt-get install -y poppler-utils", False))
    out.append(("libreoffice (QA xlsx recalc only)", bool(shutil.which("soffice")), "apt-get install -y libreoffice-calc", False))
    logo = HERE.parent / "brand" / "logo.png"
    out.append(("Company logo ../brand/logo.png", logo.exists(), "copy brand/ next to engine/", True))
    import proposal_template as T
    out.append(("house fonts (Inter)", T.ensure_fonts(), "copy brand/fonts next to engine/ or apt-get install fonts-inter", True))
    import roofing_estimator as E
    out.append((f"engine {E.ENGINE_VERSION} / rates {E.RATES['meta']['version']}", True, "", True))
    return out


if __name__ == "__main__":
    bad = 0
    for name, ok, fix, need in checks():
        print(f"{'OK  ' if ok else ('FAIL' if need else 'WARN')}  {name}" + ("" if ok else f"  ->  {fix}"))
        bad += (not ok) and need
    print("READY" if not bad else f"NOT READY ({bad} required item(s) missing)")
    sys.exit(1 if bad else 0)
