# FAQ

**Are the prices real?** No. Every starter rate is a PLACEHOLDER. The machine, rules, gates and loops are real;
the numbers become real only when the company's own rates (with sources) are loaded.

**Can Claude change a rate on its own?** No. Rates change only through a calibration file with a source document,
logged in the calibration log.

**What if a quantity is missing?** It becomes an RFI, a named allowance or a unit price, never a guess.

**Where does company data live?** Outside the repo (or in git-ignored `calibration/private/`). The confidential scan
blocks commits that carry it.

**How do I add a new domain (e.g. pipelines, electrical)?** Copy `domains/oil_gas/`, change the rates file and the
estimator functions, keep kit/core.py gates. See docs/PORTING-GUIDE.md.

**Why does the roofing engine stay in the kit?** It is the complete reference: drawings reading, map, takeoff,
reverse checks, PDF sheets, office UI. Port its patterns into new domains.
