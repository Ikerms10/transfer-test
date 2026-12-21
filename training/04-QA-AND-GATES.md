# 04 · QA and release gates

Nothing is released unless every gate passes. A failed gate = NOT RELEASED (exit code 1) with the reason.

| Gate | What it proves |
|---|---|
| Penny audit | every line re-added in whole cents = direct cost; the chain re-adds to the price |
| Traceability | every line names its rate keys and its quantity source |
| Calibration | client quote: no PLACEHOLDER rate; internal: every non-company rate disclosed |
| No $0 work | no real quantity priced at $0 |
| Client words | the quote shows no margin, overhead, profit, contingency, placeholder or rate words |
| Repeatable | a fresh process prices the same job identically to the cent |

The roofing engine adds: reverse check (bid re-read against the drawings), reverse trace (sheets -> estimate ->
rates -> drawings), independent audit (second auditor with no engine code), confidential gate, penny audit of every
PDF, repeat check. Run its fast lane with `cd engine && OMP_THREAD_LIMIT=1 python3 qa_suite.py`.

## Loops
- **Auto-fix loop**: when a gate fails, Gaizka finds the cause, fixes it the sourced way (never a typed number), re-runs,
  max 3 rounds; anything it cannot source becomes an RFI.
- **Self-review**: before delivery, read every page: is anything empty, generic, or something a client would question?
- **Nightly**: `python3 tools/kit_check.py --roofing` (or the CI workflow) keeps the whole kit green.
