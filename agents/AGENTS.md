# The agent roster

Each agent is a role Claude plays, grounded in specific code. A role is **ACTIVE** only when code backs it (chat is
enabled in the office); **NEXT** = planned, no code yet, chat off (it would only invent answers). The 3D office reads
`office-ui/agents.json` (roofing roster) and `agents/oil_gas.agents.json` (oil & gas roster).

## Oil & gas roster (what to build, and what already exists)

| Agent | Status | Grounded in | Does |
|---|---|---|---|
| **Gaizka** (GM) | ACTIVE | `agents/GAIZKA.md`, `domains/oil_gas/run.py`, `kit/core.py` | Assigns work, runs the gate loop, releases only on PASS |
| Estimating | ACTIVE | `domains/oil_gas/estimator.py` | MTO + tank list -> priced lines with rate keys |
| Takeoff | ACTIVE (MTO/CSV) · NEXT (P&ID/isometric PDF reading) | `estimator.read_takeoff`; pattern: `engine/takeoff_run.py`, `engine/auto_measure.py` | Quantities with sources; unknown -> RFI |
| QA / Audit | ACTIVE | `kit/core.gates`, `run.py` repeat check, `tools/confidential_scan.py` | Penny audit, traceability, calibration, client words, repeatability |
| Procurement | ACTIVE (RFQ) | `run.rfq_md`; pattern: `engine/rfq.py`, `engine/material_list.py` | Supplier RFQ (no prices), quote comparison next |
| HSE | ACTIVE (cost lines + RFIs) | `estimator.py` HSE block | HSE tech hours, PPE, monitors, orientation, HSE plan; H2S / confined-space RFIs |
| Permits / Regulatory | ACTIVE (checklist) | `estimator.py` regulatory checklist | Permit fees; applicability RFIs (PSM, pipeline jurisdiction, codes) - never asserted |
| Scheduling | ACTIVE (days) | `estimator.py` schedule block; pattern: `engine/roofing_estimator.py` schedule | Crew days from MH; drives equipment days |
| Proposal | ACTIVE (draft HTML) | `run.quote_html`; pattern: `engine/proposal_template.py` | Client quote, How to Accept, no margin |
| Data Tracking / Calibration | ACTIVE | `kit/core.Rates.overlay`; pattern: `engine/calibration_map.py` | Company rates in with a source, every change logged |
| Accounting | NEXT | pattern: `engine/job_accounting.py`, `engine/dashboard.py` | Job cost, WIP, over/under billing, pay apps |
| Project Mgmt | NEXT | pattern: `engine/pm_summary_template.py` | Handoff summary, RFI log, schedule |
| Bid Desk | NEXT | pattern: `engine/bid_desk.py`, `engine/job_queue` in `team.py` | Invitations to bid, queue, locks |

## Roofing roster (reference, all in `office-ui/agents.json`)
Gaizka (GM), Estimating, Bid Desk, Project Mgmt, Accounting, Procurement, Compliance, Admin, Data Tracking,
Improvement, Scheduling, QA (ACTIVE); Safety, Warranty (NEXT). Each lists the engine files it is grounded in.

## How to add an agent
1. Write the code it is grounded in (a module + tests). No code -> status NEXT.
2. Add it to the roster json (`id`, `name`, `status`, `role`, `files`).
3. Give it a short rule block in this file. 4. Run `python3 tools/kit_check.py` (and the office tests if you use it).
