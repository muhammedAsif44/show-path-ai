# Getting started with Claude Code on Showpath

## 1. Put these files in place
Copy everything from this starter pack into the root of your new `showpath` git repo:
CLAUDE.md, docs/, services/agent/CLAUDE.md, apps/helper/CLAUDE.md, .claude/commands/.
Commit them first: `git add . && git commit -m "Project docs and Claude Code setup"`.

## 2. How Claude Code uses them
- `CLAUDE.md` (root) is read automatically at the start of every session → project context + rules.
- `services/agent/CLAUDE.md`, `apps/helper/CLAUDE.md` add extra rules when working in those folders.
- `docs/*.md` hold the details; CLAUDE.md tells Claude to read the relevant one for each task.
- `.claude/commands/*.md` become slash commands: `/next-step`, `/review`, `/explain <file>`.

## 3. Daily workflow
1. `cd showpath && claude`
2. Type `/next-step` → Claude explains the next roadmap item and its plan.
3. Read the plan; ask questions; say "go".
4. Claude implements, runs tests, ticks docs/ROADMAP.md.
5. Type `/review` → fix anything important.
6. Read the code yourself (`/explain services/agent/guide_engine.py`).
7. Commit. Run `/clear` before the next module to keep context clean.

## 4. Good habits
- Use plan mode (Shift+Tab) for bigger tasks.
- One module per session; small commits.
- Keep CLAUDE.md short and true — update it when commands or decisions change.
- When Claude makes the same mistake twice, add a one-line rule to CLAUDE.md.
- Never paste API keys into chat; put them in `.env` (git-ignored).
- You stay the engineer: understand every file before committing.

## 5. Your first prompt
See docs/BUILD_PROMPTS.md → P0. Or simply type `/next-step`.

## 6. Run everything on your laptop (Windows, PowerShell)
Needs: Node 22+, pnpm, uv (`winget install astral-sh.uv`), Docker Desktop (running).
Open a new terminal after installing uv so it is on your PATH.

1. Install packages
   ```
   pnpm install
   cd services/api; uv sync; cd ../..
   cd services/agent; uv sync; cd ../..
   cd packages/protocol/python; uv sync; cd ../../..
   ```
2. (Optional) copy settings templates. Defaults work without them.
   ```
   copy infra\.env.example infra\.env
   copy services\api\.env.example services\api\.env
   copy services\agent\.env.example services\agent\.env
   copy apps\meet\.env.example apps\meet\.env
   copy apps\admin\.env.example apps\admin\.env
   ```
3. Start Postgres, Redis, MinIO
   ```
   pnpm run infra:up
   docker compose -f infra/docker-compose.yml ps
   ```
   All three should show "healthy". MinIO console: http://localhost:9001 (login showpath / showpath-secret).
4. Run each program in its own terminal
   ```
   pnpm run dev:api      # http://localhost:8000/health and http://localhost:8000/docs
   pnpm run dev:agent    # prints a hello message
   pnpm run dev:meet     # http://localhost:5173
   pnpm run dev:admin    # http://localhost:5174
   ```
5. Check the code (lint, types, tests for everything)
   ```
   pnpm run check
   ```
6. Stop the database stack: `pnpm run infra:down` (add `-v` inside the compose command to delete data).
