# Roadmap

## Current phase: Phase 0 — Prepare

### Phase 0 — Prepare
- [ ] Written employer permission + TecBooks demo approval (Asif, outside code)
- [ ] Monorepo structure + tooling (uv, pnpm workspaces, ruff, mypy, eslint, prettier)
- [ ] GitHub Actions CI: lint, typecheck, tests for Python & TS
- [ ] infra/docker-compose.yml: Postgres+pgvector, Redis, MinIO
- [ ] packages/protocol: JSON Schemas + generated Pydantic & Zod + round-trip tests
- [ ] .env.example for all services
- [ ] evals/: format + first 30 TecBooks screenshots & 30 questions (data by Asif)
Done when: CI green; protocol used in a Python and a TS test.

### Phase 1 — Meeting core
- [ ] API: POST /meetings → LiveKit token + agent dispatch
- [ ] Meet: join page, room (mic, cam, chat, status)
- [ ] Agent: worker joins room; STT → Claude → TTS; turn detection; interruptions
- [ ] Captions + status over data channel
- [ ] Per-stage latency + token logging (Langfuse)
Done when: voice conversation works; replies start in ~2 s.

### Phase 2 — Eyes & knowledge
- [ ] DB schema + migrations + RLS (companies, products, page_cards, workflows, documents, chunks)
- [ ] Document ingestion + hybrid search
- [ ] Seed TecBooks page cards & 10 workflows
- [ ] Screen share + frame-on-change + privacy blur
- [ ] Vision page detection with candidate page cards
- [ ] Agent tools: get_current_page, read_screen, search_knowledge, get_workflow
- [ ] Eval runner: page accuracy & groundedness
Done when: page detection ≥ 90% on eval; no invented menu names.

### Phase 3 — Helper & arrows
- [ ] Helper MV3 skeleton + runtime domain permission
- [ ] Meet ⇄ Helper connection + status
- [ ] Page snapshot, click & SPA navigation events
- [ ] Arrow overlay (Shadow DOM)
- [ ] GuideEngine state machine + element matcher + step alerts
- [ ] Video-arrow fallback (OCR)
Done when: new user completes "Create invoice" following arrows only.

### Phase 4 — Admin Panel & Teach mode
- [ ] Auth, companies, roles, products, presenter settings
- [ ] Document manager; page-card & workflow editors
- [ ] Teach mode recording + builder job + review UI
- [ ] Test-the-AI score + go-live gate
### Phase 5 — Human feel
- [ ] Avatar interface + 2 providers tested; voice-only fallback
- [ ] Malayalam + Hindi; label-exact rule; ₹/date normalisation
- [ ] Pre-meeting check; cost-per-minute dashboard
### Phase 6 — Learning experience
- [ ] Roles & plans; continue next time
- [ ] Now-you-try + hints + stuck detection
- [ ] Recap email/PDF; booking page
### Phase 7 — Support & insights
- [ ] Handoff triggers + alerts; live view; staff join
- [ ] Transcripts; add-to-knowledge
- [ ] Outdated step alerts; insights dashboards
### Phase 8 — Production & launch
- [ ] Security & privacy review; Terraform AWS; CI/CD; monitoring; load test
- [ ] Chrome Web Store; product script; docker-compose self-host; docs; OSS release

## Progress log
- (date) — note
