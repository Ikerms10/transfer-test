# 01 · Quick start (30 minutes)

Goal: install the kit, run the training job, read what it produced.

1. Get the repo: `git clone https://github.com/<owner>/transfer-test.git && cd transfer-test`
   (or open it in a GitHub Codespace: the dev container installs everything).
2. Install: `bash setup.sh` (Ubuntu/Debian/Codespace; on a Mac use `brew install tesseract poppler` then
   `pip install -r engine/requirements.txt && python3 -m playwright install chromium`).
3. Check: `python3 tools/kit_check.py` must print `KIT: PASS`.
4. Open Claude Code in the repo folder (`claude`). It reads `CLAUDE.md` and works as **Gaizka** (agents/GAIZKA.md).
5. Ask Claude: *"Run the training job and walk me through the estimate."* Or run it yourself:
   `python3 -m domains.oil_gas.run domains/oil_gas/sample_job --out out/SAMPLE`

What you get in `out/SAMPLE/`:

| File | Who sees it | What it is |
|---|---|---|
| INTERNAL-ESTIMATE-*.md | estimators | every line: qty x unit cost = amount, markup chain to the cent |
| INTERNAL-JUSTIFICATION-*.md | estimators, reviewers | where every number came from, every rate's status, every gate |
| RFQ-*.md | suppliers | quantities only, never a price |
| QUOTE-*-DRAFT.html | nobody yet | the client quote layout; DRAFT until rates are the company's own |
| RELEASE.json | the system | gates, price in cents, file hashes |

The training job prices at **$671,500** on starter placeholder rates. That number means nothing commercially:
it proves the machine works. Your company's rates make it real (03-CALIBRATION.md).
