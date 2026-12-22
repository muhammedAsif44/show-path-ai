# Roadmap

## Current phase: Phase 0 — Prepare

### Phase 0 — Prepare
- [ ] Written employer permission + Orvyn PMS demo approval (Asif, outside code)
- [x] Monorepo structure + tooling (uv, pnpm workspaces, ruff, mypy, eslint, prettier)
- [x] GitHub Actions CI: lint, typecheck, tests for Python & TS (first run on GitHub not yet checked)
- [x] infra/docker-compose.yml: Postgres+pgvector, Redis, MinIO
- [x] packages/protocol: JSON Schemas + generated Pydantic & Zod + round-trip tests
- [x] .env.example for all services
- [ ] evals/: format + first 30 Orvyn PMS screenshots & 30 questions (data by Asif)
Done when: CI green; protocol used in a Python and a TS test.

### Phase 1 — Meeting core
- [x] API: POST /meetings → LiveKit token + agent dispatch (tested with a fake LiveKit, and verified on 2026-12-10 against real LiveKit Cloud: 201, token, agent dispatch with metadata)
- [x] Meet: join page, room (mic, cam, chat, status) (live call with the agent verified 2026-12-14)
- [x] Agent: worker joins room; STT → LLM → TTS; turn detection (verified live 2026-12-14 with the free route: Groq Whisper, Groq gpt-oss-120b, ElevenLabs v4 turbo; interruptions not yet tested; Claude route untested)
- [x] Captions + status over data channel (verified live 2026-12-14: Thinking / Looking at your screen / Speaking / Listening, live captions)
- [ ] Per-stage latency + token logging (Langfuse) (console timing built; `pnpm run latency -- agent.log` gives median and p90 from a real meeting, BUILT 2026-12-22; Langfuse optional, untried; real numbers not measured yet)
Done when: voice conversation works; replies start in ~2 s.

### Phase 2 — Eyes & knowledge
- [x] DB schema + migrations + RLS (companies, products, page_cards, workflows, documents, chunks). RLS active on the knowledge tables; companies/products get it with login (see DECISIONS). Migration must run `CREATE EXTENSION IF NOT EXISTS vector` (see docs/AI_NOTES.md)
- [x] Document ingestion + hybrid search
- [x] Seed Orvyn PMS page cards & workflows (14 pages, 12 tasks, taken from the app source; check names against the running app)
- [x] Screen share + frame-on-change + privacy blur (verified in a live meeting 2026-12-14/15 with a test browser; a real human screen share not yet tried)
- [x] Vision page detection with candidate page cards (Gemini free tier behind an interface; 97% on the 31 screenshots)
- [x] Agent tools: get_current_page, read_screen, search_knowledge, get_workflow
- [x] Eval runner: page accuracy & groundedness (BUILT 2026-12-15 as `pnpm run eval`, see AI_NOTES 20; first full run done 2026-12-22 with Gemini: pages 31/31, task chosen 13/13, groundedness 96%, no invented names 100%, key facts 78% (below 85%), report evals/reports/2026-12-22.md (local, git-ignored); page accuracy earlier: `pnpm run eval:pages` gave 29 of 30 = 97% on 2026-12-15, 1 picture got a Google quota error; no-invented-names check BUILT 2026-12-22 as the `exact_labels` score, no AI)
Done when: page detection ≥ 90% on eval; no invented menu names.

### Phase 3 — Helper & arrows
- [x] Helper MV3 skeleton + runtime domain permission (BUILT 2026-12-15)
- [x] Meet ⇄ Helper connection + status (BUILT 2026-12-15)
- [x] Page snapshot, click & SPA navigation events (BUILT 2026-12-15)
- [x] Arrow overlay (Shadow DOM) (BUILT 2026-12-15)
- [x] GuideEngine state machine + element matcher + step alerts (BUILT 2026-12-16, not yet tried in a live meeting)
- [x] Video-arrow fallback (OCR) (BUILT 2026-12-16, not yet tried in a live meeting)
Done when: new user completes "Create invoice" following arrows only.

### Phase 4 — Admin Panel & Teach mode
- [x] Auth, companies, roles, products, presenter settings (BUILT 2026-12-16; Google sign-in not tried with a real Google id)
- [x] Document manager; page-card & workflow editors (BUILT 2026-12-16)
- [x] Teach mode recording + builder job + review UI (BUILT 2026-12-16)
- [x] Test-the-AI score + go-live gate (BUILT 2026-12-16)
### Phase 5 — Human feel
- [ ] Avatar interface + 2 providers tested; voice-only fallback (BUILT 2026-12-16; providers not tried with real keys)
- [ ] Malayalam + Hindi; label-exact rule; ₹/date normalisation (BUILT 2026-12-16; no real Malayalam/Hindi meeting yet)
- [x] Pre-meeting check; per-meeting usage (BUILT 2026-12-16; no money dashboard)
### Phase 6 — Learning experience
- [x] Roles & plans; continue next time (BUILT 2026-12-16; not tried in a spoken meeting)
- [x] Now-you-try + hints + stuck detection (BUILT 2026-12-16; not tried in a spoken meeting)
- [x] Recap email/PDF; booking page
### Phase 7 — Support & insights
- [x] Handoff triggers + alerts; live view; staff join
- [x] Transcripts; add-to-knowledge
- [x] Outdated step alerts; insights dashboards (BUILT 2026-12-22)
### Phase 8 — Production & launch
- [ ] Security & privacy review (threat model written: docs/SECURITY.md, 2026-12-22; outside review not done); Terraform AWS; CI/CD; monitoring; load test
- [ ] Chrome Web Store; product script; docker-compose self-host; docs; OSS release

## Progress log
- 2026-12-09: Phase 0 scaffolding done. Monorepo (pnpm workspaces + uv), hello-world in meet, admin, api, agent, docker-compose (Postgres+pgvector, Redis, MinIO), CI workflow, .env.example files. Host ports are 5434 (Postgres) and 6380 (Redis) to avoid clashes. MinIO image is cgr.dev/chainguard/minio because upstream no longer publishes images. TypeScript is pinned to 6.0.3 because typescript-eslint does not support TS 7. Still open in Phase 0: employer permission, packages/protocol, evals data.
- 2026-12-09: packages/protocol done. 11 messages + PageCard + Workflow as JSON Schema; Pydantic (datamodel-code-generator) and Zod 4 (json-schema-to-zod) generated by `pnpm protocol:gen`; 16 valid / 15 invalid examples tested in Python and TS; used by api, agent, meet, admin; CI checks generated code is up to date.
- 2026-12-09: P2 backend done. services/api has settings, JSON logs with request id, CORS from .env, async SQLAlchemy + Alembic (companies, products, meetings), POST /meetings (LiveKit token + dispatch "showpath-agent"), GET /meetings/{id}, seed command. 24 tests incl. real Postgres test DB; LiveKit faked. RLS deferred to the login module.
- 2026-12-09: Personal invite links added (closes the open product-slug hole). invites table + meetings.role/invite_id (migration 0002), POST /invites (admin key), POST /invites/lookup, POST /meetings now takes invite_code (API contract change, approved), rejoin reuses the room without a second agent, CLI `pnpm run invite:create`. 47 API tests; real LiveKit and the meet UI not yet tried.
- 2026-12-10: apps/meet built. Join page /join/:code (invite lookup, role, consent), room /m/:id (Maya stage + voice rings, captions, status chip, Chat/Plan tabs, reconnect banner, connection quality, Share screen placeholder for P6), useProtocol hook (only trusts the agent, checks with Zod), disconnect handling (left / ended / other tab / lost + rejoin), lazy-loaded room, dev preview /dev/room. 93 unit tests + 9 Playwright tests. Not done: real call with LiveKit keys, agent side of captions/status.
- 2026-12-10: P4 agent built (services/agent): LiveKit Agents 1.9.1 worker "showpath-agent" (AgentServer), Deepgram STT, Claude claude-sonnet-5-5 at effort low, Cartesia/ElevenLabs TTS via a provider factory, Silero VAD, LiveKit turn detector, BVC noise cancellation, live + final captions, status, typed chat, per-turn timing, optional Langfuse (allow_pii=False). 41 tests. Verified: worker registers and receives a real job from POST /meetings. Not yet: live voice (needs Anthropic, Deepgram and TTS keys).
- 2026-12-10: P5 knowledge built: migration 0003 (page_cards, workflows, workflow_steps, documents, chunks) with RLS + app role, upload to MinIO + ARQ ingestion (PDF/DOCX/HTML/MD, heading-aware chunking), free local embeddings (bge-small, 384), hybrid search with RRF, internal agent endpoints (search, workflow, page match), seed loader. 100 API tests incl. RLS proof. Verified with real files and the real model.
- 2026-12-11: P6 built. Meet: real Share screen button (prefers a browser tab), friendly message + Share again when sharing stops. Agent: FrameSampler (change-only), RapidOCR PrivacyBlur (fail closed), PageDetector (Helper snapshot or Gemini vision behind an interface), ScreenWatcher (settle, one check at a time, status looking, filler), four tools, prompt = answer only from tool results. API: GET /internal/pages/{product_id}. eval:pages runner. Tests: 100 meet, 92 agent. Real voice, real Gemini and screenshots not yet tried.
- 2026-12-14: First product switched from TecBooks to Orvyn PMS (hotel PMS). Seed data (14 pages, 12 tasks, a staff guide) written from its source code and loaded; free voice route added (Groq brain + ears behind the provider factory, unit-tested; real keys untried). API 101 tests, agent 96.
- 2026-12-14: Ran a local demo copy of Orvyn PMS (own database, not the cloud one), took 31 screenshots + labels.json, and corrected the page cards from the real screens. Seed loader now removes deleted items. Accuracy score not run yet (needs a Gemini key).
- 2026-12-14: Real vision test with a free Gemini key: gemini-3.5-flash-lite got 30 of 31 Orvyn PMS screenshots right (1 temporary Google error), about 2 s each. gemini-4-hydrogen hung, so it is not used.
- 2026-12-14: Groq free key tested: gpt-oss-120b calls Maya's tools and answers grounded Orvyn PMS questions (and says 'not sure' when the library has no answer). Markdown asterisks in answers and speech are still to fix; voice not yet tried.
- 2026-12-14: Free voice route tested piece by piece: ElevenLabs eleven_v4_turbo speaks (0.45 s to first audio, Hindi + Malayalam supported), Groq Whisper hears it back word for word. Captions now strip markdown. Agent tests ignore the real .env. Live meeting with all parts together still to try.
- 2026-12-14: First full live meeting test, run by Claude with a test browser (fake microphone playing spoken questions, a canvas 'screen share' of Orvyn PMS screenshots, real LiveKit Cloud room, real agent). Found and fixed 3 bugs: only 8 of 14 pages were offered to vision (now 30), task lookup needed the exact name (now forgiving), a failed vision check was never retried (now up to 3 retries). Also: picture-size change counts as a screen change. Final run: correct page (Rooms & Units, then Reservations), correct cancel-booking answer, voice replies 1.9 to 2.8 s.
- 2026-12-15: Finished P5/P6 gaps. Official eval run (found + fixed a pnpm `--` bug; runner now survives Google busy errors): 29/30 = 97%. Real document upload tested (guide became ready, search found the cancel section). Live test found 3 more issues, fixed: Maya reused an old screen answer (prompt now says check again every time), a screen change in the last second was missed (tool now waits for one fresh frame), the filler only worked if the check started after the question (now works either way). company_id added to agent logs. Offline test for labels.json. API 103, agent 113, meet 100 tests.
- 2026-12-15: Exam built (P7): `pnpm run eval` scores pages, questions (facts, workflow, groundedness via judge, not-sure) and exact workflow buttons; thresholds in evals/thresholds.yaml; CI job evals.yml. 142 agent tests pass. Real run blocked by Groq 100 requests/day limit; tune thresholds after first real run.
- 2026-12-15: Helper (P8) built: apps/helper MV3 extension (background, content script in all frames + open shadow DOM, Shadow DOM arrow overlay, popup, test-app), meet useHelper + status/Connect button, bridge schemas in packages/protocol/ts/bridge.ts. 28 helper unit + 11 Playwright (real Chromium) + 10 new meet tests. Not tried: real Chrome permission prompt (tests use a test build), real Orvyn PMS tab, agent sending arrow.show (GuideEngine). Product domain comes from VITE_PRODUCT_DOMAIN until the API sends it.
- 2026-12-16: GuideEngine (P9) built: services/agent guide_engine.py (state machine, no AI), guide_matcher.py (fuzzy ElementMatcher), 5 guide tools, reporter; API migration 0004 (step_alerts, guide_events, RLS) + POST /internal/step-alerts and /internal/guide-events. 29 new agent tests + 4 API tests pass. Not tried: a real live meeting with the Helper (see AI_NOTES 21).
- 2026-12-16: Video arrow (P10) built: agent video_arrow.py (OCR finds the button, box as 0-1 numbers), GuideEngine video mode (no click: screen-changed checks, auto switch to the Helper), meet ScreenShareView + VideoArrowOverlay + videoArrowMath. 23 agent + 32 meet unit tests + 5 real-browser tests (pixel check on a fake shared screen, letterbox, pillarbox, resize). Not tried: real meeting with real screen share and OCR (see AI_NOTES 22).
- 2026-12-16: P11 admin panel built: staff login and roles (migration 0005), apps/admin pages (products, presenter, documents, pages with drawn button boxes, workflows with drag and preview, share, meetings, team), agent reads presenter settings. Tests pass; not yet tried in a live meeting.
- 2026-12-16: P12 first half: teach sessions (quiet recorder), draft builder job, review and publish in admin; migration 0006. Test-the-AI score and go-live gate still to do.
- 2026-12-16: P12 finished: test questions in admin, test worker (pnpm run dev:evals), go-live gate; migration 0007.
- 2026-12-16: P13 built: Simli/Anam avatar with voice fallback, Sarvam for ml/hi with auto-detect, speakable numbers, /check page, usage per meeting (migration 0008), first-step arrow fix.
- 2026-12-16: menu paths on page cards (migration 0009): the arrow now leads through closed menus; Helper reads unconnected form labels.
- 2026-12-16: P14 built: roles, plans, customers and progress (migration 0010), admin Learning plans page with AI draft, Plan tab fed by the agent, "Now you try" practice with 3 hint levels, help offers after silence or wrong clicks.
- 2026-12-17: P15 built: meeting summary email + PDF after each meeting (jobs worker), public booking page with email code, .ics invite, 24 h and 15 min reminders, links that open only near the booked time, admin Booking page; migration 0011; Mailpit for local email.
- 2026-12-17: P16 built: human join-in. Rules + `call_team` tool call a person, alert by email/Slack with AI summary, Admin "Live meetings" + Join into the same room (meet `/staff`), Maya quiet while staff present, transcripts with retention, "Add to knowledge" with review; migration 0012.
- 2026-12-22: P17 built: Insights (nightly grouping of questions with embeddings, confusing pages, knowledge gaps, outdated steps, hours saved, cost estimate, ratings, weekly email); Admin Insights pages; migration 0013; Apache-2.0 LICENSE added.
- 2026-12-22: Exam gets a plain "no invented menu names" score (`exact_labels`: every quoted button name must be in the tool results). `pnpm run latency -- agent.log` prints median/p90 answer speed from Maya's timing lines and says if the 2 s goal is met. Threat model in docs/SECURITY.md, README rewritten as a landing page. Not yet: full exam run, real latency numbers, live Langfuse.
- 2026-12-22: First full exam run (Gemini). "Right task chosen" was 36%: Maya searched and retold steps instead of opening the stored task. Fix: search results now mark stored tasks as [task] with the exact name to pass to start_workflow, plus one prompt rule; score went to 100%. Exam fairness fixes: the exam's start_workflow stand-in now says the same "guide started" words as the real tool, and "&" matches a spoken "and". Still below minimum: key facts 78%.
- 2026-12-22: Key facts fix: prompt keeps exact terms ("OTA") and reasons from tool results; key facts 89% (pass), but task chosen dipped to 79% in that run, so the task rule was made stronger (not yet measured: free Gemini and Groq daily quotas used up). Fact check now accepts a non-breaking hyphen.
- 2026-12-22: Admin redesign: Radix UI + lucide icons (same as apps/meet), grouped sidebar with a product dropdown and phone drawer, a one-line description on every page, delete dialogs instead of browser popups, status badges, new sign-in page. Same labels, URLs and flows; admin tests 12 + 7 browser tests pass.
