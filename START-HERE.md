# START HERE: install this system on your Claude

Three ways to run it. Pick one; most teams use **A** for building and **B** for estimators who only chat.

## A. Claude Code (full system: code, QA loops, agents) - recommended for the builder

1. Install Claude Code: https://code.claude.com (desktop app, terminal CLI or VS Code / JetBrains extension) and sign in.
2. Get the repo:
   ```bash
   git clone https://github.com/<owner>/transfer-test.git
   cd transfer-test
   bash setup.sh          # Python packages, OCR, Chromium, fonts; ends READY (Ubuntu/Debian/macOS with brew)
   python3 tools/kit_check.py   # must end: KIT: PASS
   ```
3. Open the folder in Claude Code (`claude` in the terminal, or open the folder in the desktop app).
   Claude reads `CLAUDE.md` automatically: the rules, the Gaizka loop and where everything is.
4. First prompt to try:
   > Read START-HERE.md, CLAUDE.md and agents/GAIZKA.md. Run the oil & gas training job, show me the release gates,
   > then explain the AI Justification sheet line by line.
5. Skills: Claude Code picks up `skills/` when you copy them to `.claude/skills/` (or your user skills folder):
   `mkdir -p .claude/skills && cp -r skills/* .claude/skills/`.

## B. Claude.ai Project (chat only, for estimators)

1. claude.ai -> Projects -> New project.
2. Project instructions: paste `prompts/PROJECT-INSTRUCTIONS.TEMPLATE.md` after filling the `[...]` fields.
3. Project knowledge: upload `prompts/MASTER-PROMPT.TEMPLATE.md` (filled), `agents/GAIZKA.md`, `agents/AGENTS.md`,
   `docs/ARCHITECTURE.md`, `domains/oil_gas/rates.placeholder.json` and the `training/` files.
4. Chat cannot run the code. For real numbers use A or C; chat is for reading documents, scoping and RFIs.

## C. Claude Code on the web / GitHub Codespace (nothing installed locally)

- **Claude Code on the web**: connect GitHub at claude.ai/code, pick this repo, and set the environment's setup script
  to `bash setup.sh`. Every session then starts ready.
- **Codespace**: GitHub -> Code -> Codespaces -> Create. `.devcontainer/` installs everything and starts the 3D office on
  port 3000. In the Codespace terminal run `claude` once to sign in; then chat with Gaizka from the office.

## Make it yours (first week)

| Day | Do | Read |
|---|---|---|
| 1 | Install (A), run `tools/kit_check.py`, run the training job, read every output | training/01, 02 |
| 2 | Fill `prompts/` templates with the client's name, services, standards, tone | prompts/, docs/PORTING-GUIDE.md |
| 3 | Replace placeholder rates with the client's own numbers + source documents | training/03-CALIBRATION.md |
| 4 | Add the client's assemblies (new items in `domains/oil_gas/estimator.py` + rates + a test) | docs/PORTING-GUIDE.md |
| 5 | Run a past job the client already priced, blind, and compare | training/05-BLIND-TEST.md |

Rules that never bend (also in CLAUDE.md): never invent a quantity, rate, code requirement or credential; unknown ->
RFI or `[ITEM TBD]`; a client quote is refused while any PLACEHOLDER rate is used; every change runs the tests.
