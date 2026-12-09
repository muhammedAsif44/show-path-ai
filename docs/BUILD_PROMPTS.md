# Build prompts (use in Claude Code)

CLAUDE.md gives Claude the project context automatically, so these prompts are short.
Use plan mode (Shift+Tab) for each, review the plan, then let it build. One prompt per session; /clear between modules.

## P0 — Scaffold the monorepo (Phase 0)
Read CLAUDE.md, docs/ARCHITECTURE.md and docs/ROADMAP.md. Set up the monorepo exactly as in CLAUDE.md:
pnpm workspaces for apps/* and packages/*, uv projects for services/api and services/agent, ruff + mypy,
eslint + prettier + TS strict, a root Makefile or scripts (dev, test, lint, typecheck),
infra/docker-compose.yml with Postgres 16 + pgvector, Redis and MinIO, .env.example files,
and GitHub Actions CI running lint, typecheck and tests for Python and TS.
Create minimal hello-world apps/services so CI passes. Update the Commands section of CLAUDE.md.

## P1 — Protocol package (Phase 0)
Implement packages/protocol from docs/PROTOCOL.md: JSON Schemas as source of truth, generate Pydantic models
(installable by both Python services) and Zod schemas (importable by apps). Include page card and workflow
schemas. Add round-trip tests in Python and TS and a script to regenerate.

## P2 — Meeting API + LiveKit token (Phase 1)
In services/api: FastAPI app with settings, async SQLAlchemy, Alembic, tables companies/products/meetings,
POST /meetings that creates a meeting, returns a short-lived LiveKit token for the customer and dispatches
the agent with metadata {meeting_id, product_id, language}. Check current LiveKit server SDK docs. Tests.

## P3 — Meet app room (Phase 1)
In apps/meet: join page and meeting room with livekit-client + LiveKit React components: agent tile, user camera,
mic toggle, chat panel, captions area, status chip, leave button. Typed data-channel send/receive with the
protocol Zod schemas. Poppins + colour tokens from CLAUDE.md. Component tests.

## P4 — Agent voice core (Phase 1)
In services/agent: LiveKit Agents worker that joins on dispatch, AgentSession with VAD, turn detection,
noise cancellation, streaming STT, Claude, streaming TTS, interruptions. Providers via factory/config.
MeetingState object. Captions + status on the data channel. Langfuse traces with per-stage timings.
Temporary system prompt with basic TecBooks info. Tests for non-media logic.

## P5 — Knowledge DB & search (Phase 2)
Migrations + RLS for page_cards, workflows, workflow_steps, documents, chunks. Document upload to MinIO/S3,
background ingestion (parse, heading-based chunks, embeddings via interface), hybrid search endpoint.
Internal endpoints for agent: search, get_workflow, match_page. Seed script loading evals/seed/tecbooks/*.json.

## P6 — Eyes: screen understanding (Phase 2)
Agent subscribes to the screen-share track: changed-frame sampler, OCR privacy blur, page detector
(Helper snapshot first, else vision with top-5 candidate page cards). Tools get_current_page, read_screen,
search_knowledge, get_workflow with grounded-answer rules. Unit tests with evals/ screenshots.

## P7 — Eval runner (Phase 2)
evals/ runner: page accuracy on screenshots, answer groundedness (LLM judge), workflow match. CLI + CI job.

## P8 — Helper extension (Phase 3)
Follow apps/helper/CLAUDE.md. MV3 extension with background, content script, popup; Meet⇄Helper connection;
runtime domain permission; page.snapshot, page.changed, click events; Shadow-DOM arrow overlay; test-app + Playwright tests.

## P9 — GuideEngine + arrows (Phase 3)
Deterministic workflow state machine in services/agent, element matcher (role + fuzzy text + aria-label),
wrong-page handling, optional steps, completion, step_alerts. Tools start_workflow, show_arrow, clear_arrow,
wait_for_click, explain_page. Tests with recorded event sequences.

## P10 — Video-arrow fallback (Phase 3)
OCR target box (normalised) in agent; arrow.show mode "video"; Meet draws over the screen-share video with letterbox-aware scaling.

## P11 — Admin Panel (Phase 4)
apps/admin: auth, company switcher, team roles, products, presenter settings, document manager,
page-card editor, workflow editor with arrow preview on screenshots. API endpoints as needed with tests.

## P12 — Teach mode (Phase 4)
Teach session type; record Helper events + transcript + screenshots; builder job drafts page cards & workflows
with the LLM; review UI (accept/edit/discard/publish). Test-the-AI score and go-live gate.

## P13 — Avatar & languages (Phase 5)
AvatarProvider interface using LiveKit avatar plugins; automatic voice-only fallback; language detection and
EN/ML/HI STT/TTS routing; label-exact rule; ₹/date normalisation; pre-meeting check page.

## P14 — Plans & Now-you-try (Phase 6)
Roles, plans, progress; role question at start; continue next time; Now-you-try mode with hint levels and
stuck detection in GuideEngine; plan.update messages and checklist UI.

## P15 — Recap & booking (Phase 6)
Recap job (HTML email + PDF, page-card screenshots only); booking page with slots, email verification, .ics, reminders.

## P16 — Human join-in (Phase 7)
Handoff triggers, LLM summary, HandoffChannel interface (Slack, email), live meetings view, staff token join,
agent goes quiet while staff speaks, transcripts, add-to-knowledge suggestions.

## P17 — Insights & alerts (Phase 7)
Clustered top questions, confusing pages, gaps, plan progress, time saved, cost per meeting, outdated step alerts, weekly digest.

## P18 — Production (Phase 8)
Terraform (AWS ap-south-1) per docs/ARCHITECTURE.md, GitHub Actions deploy with staging + approval,
monitoring & budgets, full self-host docker-compose including LiveKit, security & privacy review checklist.
