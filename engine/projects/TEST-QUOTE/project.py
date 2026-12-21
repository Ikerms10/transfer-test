"""TEST-QUOTE — pipeline test for Master Prompt 2 (supplier RFQ + quote intake).
Same takeoff as SAMPLE; quotes.json next to this file holds two MADE-UP quotes marked TEST.
Proves: quoted prices replace SEED averages and the change flows identically into estimate, bid, PM summary
and Material List. Never a real bid.
"""
import sys, runpy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
_S = runpy.run_path(str(Path(__file__).resolve().parents[1] / "SAMPLE" / "project.py"))

SLUG = "TEST-QUOTE-Logistics-Warehouse"
JOB = dict(_S["JOB"], name="TEST-QUOTE — SAMPLE takeoff with TEST supplier quotes")
payments_fn = _S["payments_fn"]
BID = dict(_S["BID"], proposal_no="EST-2026-1209-Q1", title="Commercial Roof Replacement Proposal (Quote Test)")
BID["pay_note"] = "SOV values include all markup. TEST supplier quotes + SEED labor rates &mdash; not a real bid."
PM = dict(_S["PM"], status="Pipeline test &mdash; TEST supplier quotes", pages=3)
PM["risks"] = list(_S["PM"]["risks"]) + [("TEST supplier quotes", "Made-up prices for pipeline testing only", "risk")]
RFQ = {"quote_due": "[QUOTE DUE DATE TBD]", "delivery_window": "[DELIVERY WINDOW TBD]"}
CHOSEN_QUOTE = "lowest"
