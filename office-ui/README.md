# Company AI Office (3D)

A 3D office where the bid engine's 14 agent roles work, team up and pass a bid through QA, with Gaizka (general
manager) at the command desk. Chat with Gaizka runs Claude Code on your own login, inside this repository, with the
project's instructions and memory loaded, so you can run the engine, change it and push it from the office instead of
from a chat window. Everything lives in `office-ui/`, plus a guard hook in `.claude/` and a Codespace setup in
`.devcontainer/`. The engine itself is unchanged.

## Open it

| | Hosted demo (claude.ai link) | Live office (GitHub Codespace or your computer) |
|---|---|---|
| Install | nothing | nothing locally with a Codespace |
| 3D office, walk mode, Demo Mode, desk details | yes | yes |
| Chat with Gaizka and the active agents | no (shows where to go) | yes, Claude Code on your login |
| Edit the engine, run QA, commit, open a PR from the chat | no | yes, when you raise the permission level |

**Codespace**: GitHub → `estimating-engine` → **Code → Codespaces → Create codespace**. First start ≈ 5 minutes. The
office opens on port 3000 by itself (or **Ports** → 3000 → globe). For chat: in the Codespace terminal run `claude`
once and sign in, then reload the office tab.

**Your computer**: `cd office-ui && npm ci && npm start`, then http://localhost:3000 (Node 18+, Claude Code signed in).

## Move around
- **Arrows / WASD** move · **Q / E** turn · **+ / −** or scroll zoom · drag to look · right-drag to pan.
- **Double-click** the floor to fly there. **1–9** jump to a department, **G** Gaizka, **O** overview, **L** lounge.
- **M** walk mode: you walk your own avatar; walk up to a desk and press **Enter** to talk to that agent.
- **F** follow the selected person · **H** or **?** the key list · **Esc** closes panels.
- Graphics quality (Fast / Balanced / Best) is in the **?** panel; phones start on Fast.

## Engine work in the office

- A yellow **latest work** note floats over each desk: that desk's newest item on the latest released job, from
  `engine/office_feed.py` (click the desk for every item with its citation).
- Click anyone: they greet you with their latest work. **Daily briefing** has Gaizka read it in the dialogue box;
  *View full briefing* opens the whole text.
- **Job board** (the wall screen, or the button) lists bids, last runs and the open-jobs audit. **Roof review** confirms
  the auto roof map of a job that stopped at MAP NEEDED (live office only, it writes the job's map).
- Live office: refreshed every minute. Hosted page: a dated snapshot of a real run, labelled as such.

## Chat (live office)
- Click a person, or **Enter** at a desk in walk mode: the camera eases to them and an RPG dialogue box slides up,
  with their live 3D bust (breathes when idle, pulses with "…" while thinking, bounces while talking), a nameplate
  and a typewriter reply. Type and press **Enter** to send; **Esc** or **×** closes it and returns the camera.
  **View full reply** opens the Markdown answer, **Open in terminal** copies `claude --resume <id>`.
- **Full chat** opens the side panel: history, live tool steps, file attachments (paperclip or drop), **Stop**,
  **New chat**, and the permission level.
- Each chat is a real Claude Code session in this repo (`claude -p --output-format stream-json`), resumed turn by turn,
  with `office-ui/brain/` appended as the system prompt: `PROJECT-INSTRUCTIONS.md` and `memory/*.md` (committed,
  nothing confidential) plus `brain/private/*.md` (git-ignored, for notes that must not travel with the repo).
- **Permission levels** (per chat, asked to confirm when you raise it):
  - **Read only** (default): read, search, `git status/diff/log`. No edits, no web.
  - **Can edit**: edits files and runs the engine commands of that role (QA suite, new job, audits). No commit.
  - **Can push**: commits and pushes to a `claude/office-*` branch and opens a pull request. Never `main`, never
    force. `.claude/hooks/guard-office.sh` enforces this for every office session, whatever the model tries.
  - The server caps the level with `OFFICE_MAX_LEVEL=read|edit|push` (default push).
- Why not the claude.ai project chat itself: claude.ai has no API for project chats. The office uses the same brain
  (instructions + memory, as files) and the same repo, so answers match; keep `brain/` in step when the project
  instructions change.

## Rules built in
- **Numbers come from the engine**: version, Company-sourced rates (`CAL_SOURCES`), test jobs, the golden demo price; the QA
  count comes from the last full-lane CI run (`npm run stats`).
- **NEXT agents** (Accounting, Safety, Warranty, Scheduling) have no engine module yet: on standby, chat off.
- **Locked-down server**: 127.0.0.1 only, a per-start token on every POST, Host and Origin checked, uploads capped at
  12 MB into `.runtime/uploads/` (git-ignored).
- **Confidential filter**: every feed line, chat reply and file name passes the engine's confidential fingerprints; the
  hosted build refuses to write a page the filter would change.
- **Hook** (`.claude/hooks/notify-office.sh`): sends Claude Code activity in this repo to the office feed; a no-op when
  the office is off.

## For maintainers
- `npm run build` bundles `src/` (three.js r170 + the app) with esbuild into `public/build/app.js`; `npm start`
  rebuilds when `src/` is newer.
- `npm test`: 20 checks (server security, filter, stream-json bridge, permission levels, guard hook, uploads, hosted page).
- `node test/e2e.js [--static dist/office-demo.html] [--shots dir]`: browser run (needs Playwright): loads, arrows move,
  walk mode reaches a desk, no spinning bones over time, RPG box + live bust, chat streams, NEXT chat off, Esc closes,
  Demo Mode, phone layout, no page errors.
- `npm run build:static` writes `dist/office-demo.html`: one file, bundle + logo + characters inlined, works offline.
- `npm run snapshot` saves a read-only snapshot of the engine feed (each desk's latest work, the job board, Gaizka's
  briefing) to `dist/snapshot.json`, through the confidential filter. `build:static` bakes it into the hosted page
  (or pass `--snapshot <file>`), so the hosted demo shows a real engine run. Point `EST_JOBS_DIR` at the jobs folder and
  `EST_COMPANY_DIR` at a scratch folder to choose what it reads.
- Characters: see `ASSETS.md` (Quaternius CC0). CI: `.github/workflows/office-ui.yml`.
- Load size: bundle ≈ 0.8 MB, characters 5 × ≈ 0.9 MB; hosted single file ≈ 7 MB.
