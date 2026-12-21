# Architecture

**One data source, many checked views.** Every number is computed once; every document is a view of that one
estimate; independent gates re-check the views before anything is released.

```
 job folder / ITB
      |
 [1 INTAKE]   job.json + documents; reading order; setup check
      v
 [2 TAKEOFF]  quantities, each with a source (file + row / sheet + evidence + confidence); unknown -> RFI
      v
 [3 PRICE]    rate table (value + unit + STATUS + SOURCE) -> estimate lines (each with rate keys + qty source)
              -> markup chain in integer cents -> round up
      v
 [4 WRITE]    client quote · internal estimate · AI Justification · supplier RFQ · RELEASE.json
      v
 [5 PROVE]    gates: penny audit · traceability · calibration · no $0 work · client words · repeatability
              (roofing adds: drawing coverage · reverse check · reverse trace · independent audit · confidential)
      v
 [6 SHIP]     released only when every gate passes; otherwise NOT RELEASED with the reasons
```

## Rate status
| Status | Meaning | On a client quote? |
|---|---|---|
| COMPANY | the company's own number, with its source document | yes |
| JUDGMENT | an estimator rule (e.g. joint length, NDE share default); disclosed on the Justification | yes, disclosed |
| PLACEHOLDER | kit starter value so the pipeline runs; not market data | **never** (gate refuses) |

## Where each piece lives
- `kit/core.py`: Rates, Estimate/Line, cents, markup chain, gates. No dependencies.
- `domains/oil_gas/`: estimator, rate table, training job, `run.py` (CLI, documents, repeat check, release record).
- `engine/`: the complete reference implementation (roofing). Read `engine/ARCHITECTURE.md` for its gate table, exit
  codes and nightly process; `engine/CLAUDE.md` for every rule it learned.
- `office-ui/`: 3D office (Node + three.js) that shows the agents and lets you chat with Gaizka via Claude Code.

## Security and confidentiality
- Company data (rates, past jobs, client documents) never goes in the code repo: keep it in a separate private
  data folder / repo and point the engine at it (`EST_DATA_DIR`, `EST_COMPANY_DIR` in the roofing engine;
  `--calibration` for oil & gas).
- `tools/confidential_scan.py` runs in CI and before every commit (fingerprinted denylist, no plain-text secrets).
