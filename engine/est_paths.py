"""est_paths.py - where the engine looks for data that is NOT in the repository.

EST_DATA_DIR (environment variable) = root of the private data / test fixtures, laid out as:
  est-engine/calibration-sources/ocr/*.txt            OCR of the company's calibration package (source audit)
  est-engine/knowledge-library/                       optional reference books (kb.py, or EST_KB)
Default = /mnt/project-files (the Claude project folder). Checks whose fixtures are missing skip with a QA note.
"""
import os

EST_DATA = os.environ.get("EST_DATA_DIR", "/mnt/project-files").rstrip("/")


def projects_root():
    """Folder that holds job folders (projects/<SLUG>/). EST_JOBS_DIR wins; else <EST_DATA_DIR>/projects when it exists;
    else the folder beside the install (shared install -> /mnt/project-files/projects); else engine/projects."""
    from pathlib import Path
    here = Path(__file__).resolve().parent
    if os.environ.get("EST_JOBS_DIR"):
        return Path(os.environ["EST_JOBS_DIR"])
    for p in (Path(EST_DATA) / "projects", here.parent.parent / "projects"):
        if p.exists():
            return p
    return here / "projects"


def company_dir():
    """Company company data: rates_intake.json (sourced rate updates), company_facts.json, suppliers.json.
    EST_COMPANY_DIR wins (multi-user: one reviewed folder/repo shared by every estimator); else engine/calibration."""
    from pathlib import Path
    d = os.environ.get("EST_COMPANY_DIR")
    return Path(d) if d else Path(__file__).resolve().parent / "calibration"
