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
