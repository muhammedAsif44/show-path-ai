# Showpath — Architecture

## Components
| Component | Does | Never does |
|---|---|---|
| apps/meet | Joins LiveKit room; mic/cam/screen share; avatar tile; chat; captions; plan panel; video-arrow fallback; relays Helper messages | Hold provider keys |
| apps/helper | On the product tab: snapshot of visible clickable elements (text, role, aria-label, box), draws arrow overlay (Shadow DOM), reports clicks & page changes | Read input values; run on other sites; click for user |
| services/agent | One AI agent per meeting: STT → LLM(tools) → TTS → avatar; eyes (Helper snapshot or blurred changed frames → vision); GuideEngine; logs events | Click/type in customer app |
| services/api | Auth, LiveKit tokens, agent dispatch, products, knowledge, plans, meetings, handoffs, insights | Real-time media |
| jobs (in api) | Doc ingestion/embedding, Teach-mode builder, recaps, insights, alerts | Run inside live meetings |
| LiveKit | Rooms, audio, video, screen share, data channel, agent dispatch | — |
| Postgres+pgvector | All data, vectors, full-text | — |
| Redis | Job queue, cache, rate limits | — |
| S3/MinIO | Page screenshots, documents, opt-in recordings | — |

## Helper connection
Agent ⇄ LiveKit data channel ⇄ apps/meet page ⇄ Helper background (externally_connectable from
Showpath origin only) ⇄ Helper content script on the product domain (optional host permission granted
at runtime). No server connection and no secrets in the extension.

## Agent internals
- Ears: VAD + turn detection + streaming STT (language routing EN/ML/HI).
- Brain: LLM (Claude Sonnet; Haiku for small tasks) with tools + MeetingState.
- Mouth: streaming TTS → avatar provider (or voice-only).
- Eyes: Helper snapshot first; else latest *changed* frame → privacy blur (OCR mask) → vision with top-5 candidate page cards → {page_id, confidence, elements}.
- GuideEngine (deterministic): start workflow → expected page/target → arrow.show → wait click/page.changed → verify → next; wrong page handling; optional steps; completion; step_alert when target not found.
- MeetingState: customer, role, language, plan, active workflow+step, current page, recent turns, handoff state. Saved to DB on changes (resume after crash).

### Agent tools
get_current_page(), read_screen(), search_knowledge(q), get_workflow(task), start_workflow(name),
find_button(name), show_arrow(target,label), clear_arrow(), wait_for_click(target), explain_page(),
update_plan(item,status), call_human(reason).

## Data model (Postgres)
- Accounts: companies, users, memberships(role), api_keys, audit_logs
- Products: products(domains[], logo), presenters(avatar, voice, languages, greeting, tone, arrow_colour), releases
- Knowledge: page_cards(url_pattern, title, headings[], elements jsonb, description, screenshot_key, embedding), workflows, workflow_steps, documents, chunks(text, tsv, embedding)
- Learning: roles, plans, plan_items, customers, customer_progress
- Meetings: meetings, meeting_events(type, payload), transcripts, recaps, ratings, bookings
- Support/quality: handoffs, knowledge_suggestions, step_alerts, eval_cases, eval_runs
All company-owned tables: company_id + Row-Level Security.

## Main API
POST /meetings (create + LiveKit token + agent dispatch) · GET /meetings/{id} · POST /meetings/{id}/rating
POST /products · PATCH /products/{id}/presenter · POST /products/{id}/documents
GET/PUT /page-cards · GET/PUT /workflows · POST /teach-sessions · GET/PUT /plans
GET /meetings/live · POST /handoffs/{id}/join · GET /insights/{questions|pages|gaps|usage}
Internal (service token): /internal/knowledge/search, /internal/events

## Hosting (AWS ap-south-1)
CloudFront+S3 (apps) · ALB + ECS Fargate (api, jobs) · ECS agent workers (long-running, graceful drain,
scale on active jobs; never Lambda) · LiveKit Cloud first, self-host on EC2 later (UDP ports, TURN/TLS 443, Redis)
· RDS Postgres + pgvector · ElastiCache Redis · S3 · Secrets Manager · CloudWatch · AWS Budgets · Terraform · GitHub Actions.
