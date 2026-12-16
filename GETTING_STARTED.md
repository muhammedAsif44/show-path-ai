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

## 7. Try the meetings API (P2)
Needs section 6 done (packages installed, `pnpm run infra:up` running).

1. Create the tables, then add the demo company and Orvyn PMS product:
   ```
   pnpm run db:migrate
   pnpm run db:seed
   ```
2. Copy the API settings: `copy services\api\.env.example services\api\.env`
3. Start the API: `pnpm run dev:api`, then open http://localhost:8000/docs
4. Make a personal join link for a customer (prints it once):
   ```
   pnpm run invite:create --product orvynpms --name "Ravi Kumar" --email ravi@example.com --role accountant --language en
   ```
   Copy the code at the end of the link (the part after `/join/`).
5. In the /docs page ("Try it out"):
   - `POST /invites/lookup` with `{"code":"<your code>"}` shows what the join form would prefill (no email).
   - `POST /meetings` with `{"invite_code":"<your code>"}` gives 502 (expected: LiveKit is not configured yet).
   - Change one letter of the code: you get 404 "Invite not found or expired".
6. Run the tests: `cd services/api; uv run pytest -v` (Postgres must be running; LiveKit is faked).

### What is LiveKit, and what do I need?
LiveKit is the engine for live video and voice calls. Our meeting room is a LiveKit "room". The customer's
browser and our AI agent both join it. You do not run LiveKit yourself: LiveKit Cloud runs it for you (free tier).
To try POST /meetings for real:
1. Make a free project at https://cloud.livekit.io
2. In the project settings, create an API key. You get 3 things: a URL (`wss://...livekit.cloud`), an API key and an API secret.
3. Put them in `services/api/.env` (never in chat, never in git):
   ```
   SHOWPATH_API_LIVEKIT_URL=wss://your-project.livekit.cloud
   SHOWPATH_API_LIVEKIT_API_KEY=your key
   SHOWPATH_API_LIVEKIT_API_SECRET=your secret
   ```
4. Restart the API and call `POST /meetings` again. You should get 201 with `meeting_id`, `livekit_url` and `token`.
   In the LiveKit Cloud dashboard you can then see the room and the dispatch request for "showpath-agent".
   The agent itself does not join yet, because no agent worker is running (that is a later module).

## 8. See the meeting UI (P3)
1. Pretend room (no keys needed): `pnpm run dev:meet`, then open http://localhost:5173/dev/room.
   Use the buttons at the top to switch Maya between listening, thinking, looking, speaking and waiting for a click.
2. The real join page:
   ```
   pnpm run infra:up
   pnpm run db:migrate
   pnpm run db:seed
   pnpm run invite:create --product orvynpms --name "Ravi Kumar" --email ravi@example.com
   ```
   Copy the link it prints (`http://localhost:5173/join/...`). Then, in two terminals: `pnpm run dev:api` and `pnpm run dev:meet`.
   Open the link, tick the box and click **Join meeting**.
3. Without LiveKit keys you will see "We could not start the meeting" (the API answers 502). That is expected.
4. With LiveKit keys in `services/api/.env` (section 7) you enter the room. Maya shows "Maya is joining" because the AI agent does not exist yet.
5. Browser tests: `pnpm --filter @showpath/meet exec playwright install chromium` once, then `pnpm run test:e2e`.

## 9. Talk to Maya (P4)
1. Get keys and put them only in `services/agent/.env` (it already has your LiveKit values):
   `ANTHROPIC_API_KEY` (Claude Console), `DEEPGRAM_API_KEY` (deepgram.com), and `CARTESIA_API_KEY` (cartesia.ai)
   or `ELEVEN_API_KEY` (elevenlabs.io, then set `SHOWPATH_AGENT_TTS_PROVIDER=elevenlabs`).
2. Optional: write real facts in `services/agent/src/showpath_agent/prompts/product_facts.md` (replace the EDIT ME lines).
3. Four terminals: `pnpm run infra:up` (once), `pnpm run dev:api`, `pnpm run dev:meet`, `pnpm run dev:agent`.
   The agent terminal should show `registered worker {"agent_name": "showpath-agent" ...}`.
4. `pnpm run invite:create --product orvynpms --name "Ravi Kumar" --email ravi@example.com`, open the link, tick the box, Join.
5. Maya greets you. Say "Hi, what is Orvyn PMS?". Talk while she speaks: she stops. Watch the captions and the status chip.
   Type in the chat: she answers by voice.
6. The agent terminal prints one line per answer, for example
   `turn 2 | end of turn 0.40s | Claude first word 0.70s | first audio 0.30s | total 1.50s | tokens 812+24`.

## 10. Product knowledge and search (P5)
1. Edit the Orvyn PMS notes: `evals/seed/orvynpms/page_cards.json` (5 pages) and `workflows.json` (3 tasks). Replace all EXAMPLE text.
2. `pnpm run infra:up`, `pnpm run db:migrate`, `pnpm run db:seed`, then `pnpm run seed:knowledge`
   (first time downloads the free embedding model, about 67 MB).
3. In `services/api/.env` set `SHOWPATH_API_ADMIN_KEY` and `SHOWPATH_API_INTERNAL_TOKEN` (long random values).
4. Two terminals: `pnpm run dev:api` and `pnpm run dev:jobs`.
5. Open http://localhost:8000/docs:
   - `POST /products/{product_id}/documents`: click "Try it out", fill the `x-admin-key` field, choose a PDF/DOCX/HTML/MD file.
     (Product id: `docker exec showpath-postgres-1 psql -U showpath -t -c "select id from products where slug='orvynpms'"`.)
   - `GET /products/{product_id}/documents/{document_id}`: status becomes `ready` after a few seconds.
   - `POST /internal/knowledge/search` with header `Authorization: Bearer <internal token>` and
     `{"product_id": "...", "question": "a question from your file"}`: the right text comes back with its source.
   - `POST /internal/pages/match` with `{"product_id": "...", "url": "https://localhost:3000/invoices"}`.

## 11. Screen sharing and Maya's eyes (P6)
1. Get a free Gemini key from aistudio.google.com. Put it in `services/agent/.env` as `GEMINI_API_KEY`. Choose an image-capable model from
   https://ai.google.dev/gemini-api/docs/pricing and set `SHOWPATH_AGENT_VISION_MODEL`. Never paste keys in chat.
2. Make sure `SHOWPATH_AGENT_INTERNAL_TOKEN` in `services/agent/.env` equals `SHOWPATH_API_INTERNAL_TOKEN` in `services/api/.env`.
3. Replace the EXAMPLE notes in `evals/seed/orvynpms/` with your real Orvyn PMS pages, then `pnpm run seed:knowledge`.
4. Terminals: `pnpm run infra:up`, `pnpm run dev:api`, `pnpm run dev:agent`, `pnpm run dev:meet`. Create an invite (`pnpm run invite:create ...`), join.
5. Press **Share screen**, choose the Orvyn PMS browser tab. Ask "Which page am I on?". In the agent terminal you should see
   "vision call #1" once, and no more while the screen does not change. Close the share with the browser's own bar: the room shows a
   message and a **Share again** button.
6. Accuracy: save ~30 screenshots + labels.json in `evals/screens/` (see its README), then `pnpm run eval:pages -- <product_id>`.
7. Without a Gemini key everything still starts; Maya says she is not sure which page it is.
Not tested by me: a real voice meeting, the real Gemini call, a real screen share in a browser (only unit tests, a fake-OCR blur test and a real-OCR smoke test).

## 12. Free voice route and Orvyn PMS data
1. Orvyn PMS notes are in `evals/seed/orvynpms/`. Load them: `pnpm run infra:up`, `pnpm run db:migrate`, `pnpm run db:seed`, `pnpm run seed:knowledge`.
2. Free voice: create free accounts at console.groq.com and elevenlabs.io. In `services/agent/.env` set `GROQ_API_KEY`, `ELEVEN_API_KEY`,
   `SHOWPATH_AGENT_LLM_PROVIDER=groq`, `SHOWPATH_AGENT_STT_PROVIDER=groq`, `SHOWPATH_AGENT_TTS_PROVIDER=elevenlabs`,
   and `SHOWPATH_AGENT_GROQ_LLM_MODEL` (a model with tool calling, from console.groq.com/docs/models). Never paste keys in chat.
3. Run `pnpm run dev:api`, `pnpm run dev:agent`, `pnpm run dev:meet`; create an invite and join.
Not tested by me: a live meeting with real keys.

## 13. Showpath Helper extension (P8)
See apps/helper/README.md: build with `pnpm run build:helper`, load `apps/helper/dist` in chrome://extensions (Developer mode, Load unpacked), set `VITE_HELPER_EXTENSION_ID` and `VITE_PRODUCT_DOMAIN` in apps/meet/.env.
