# AI Estimating Engine: starter kit

A complete, working AI estimating system you can install on your own Claude and build on: the agents, the rules,
the pipeline, the QA loops and the audits. It ships with two domains:

| Domain | Folder | State |
|---|---|---|
| **Oil & gas** (piping, tanks, crews, equipment, HSE, permits) | `domains/oil_gas/` | New module on the kit core. Runs end to end on a training job. **Every rate is a labelled PLACEHOLDER** until the client's own numbers are loaded. |
| **Commercial roofing** (reference implementation) | `engine/` | The full production engine this kit was built from (about 70 modules): blueprint takeoff, OCR, pricing, bid PDFs, RFQs, the AI Justification, the penny audit, reverse trace, independent audit, nightly audit, job queue, team locks. All company data is removed and the rates are back to public starter values. Use it as the pattern library. |

> Nothing in this repository is a real price, a real client, or a real job. Sample jobs are made up for training.
> Rates are placeholders or public starter values, and every sheet says so.

## What you get

```
START-HERE.md            install on Claude (Claude Code, Claude.ai Projects, Codespaces) - read first
CLAUDE.md                the rules Claude follows in this repo (loaded automatically by Claude Code)
agents/                  Gaizka (general manager / auditor loop) + the agent roster and how each one is used
prompts/                 project-instructions and master-prompt TEMPLATES to fill for a new company or industry
kit/core.py              domain-neutral core: rates with status + source, money in cents, markup chain, release gates
domains/oil_gas/         oil & gas module: estimator, placeholder rate table, training job, one-command run
engine/                  reference roofing engine (complete pipeline, QA suite, audits, knowledge modules)
office-ui/               3D AI office: the agents at their desks, chat with Gaizka via Claude Code
skills/                  Claude Code skills (oil & gas estimate, roofing estimate)
training/                training course (6 modules, exercises, answer key, FAQ, roofing-engine guides)
docs/                    architecture, porting guide (how to add a new domain)
tools/                   confidential scan, kit self-check
tests/                   oil & gas tests (no third-party packages)
.github/workflows/       CI: confidential scan + kit tests on every push; roofing QA fast lane
```

## 2-minute check

```bash
git clone <this repo> && cd transfer-test
python3 tools/kit_check.py                     # kit tests + confidential scan + training job, must end with KIT: PASS
python3 -m domains.oil_gas.run domains/oil_gas/sample_job --out out/SAMPLE
```

The second command prints every release gate, writes the internal estimate, the AI Justification, the RFQ and a
DRAFT quote to `out/SAMPLE/`, and ends `RELEASED` (internal). Add `--client` and it is refused, on purpose: the
rates are placeholders, so it is not a client price yet. That refusal is the point of the system.

Full roofing engine (needs `bash setup.sh`, about 5 minutes): `cd engine && python3 qa_suite.py` (fast lane, ~4 min).

## How it is built (one paragraph)

One data source, many checked views. Quantities come only from documents, each with its source; unknowns become
RFIs, never guesses. Prices come only from a rate table where every value carries a status (COMPANY / PLACEHOLDER /
JUDGMENT) and a source. Every sheet is a view of one estimate. Independent gates then re-add everything in integer
cents, re-trace every number, re-price in a fresh process, and block anything confidential or unsourced. A job is
released only when every gate passes. Gaizka (the general-manager agent) runs that loop and fixes what fails.
See `docs/ARCHITECTURE.md`.

## Ownership

See `LICENSE-NOTICE.md`. Proprietary. Do not redistribute.
