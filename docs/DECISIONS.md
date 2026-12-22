# Decisions & don'ts

## Fixed decisions
- LiveKit for all real-time media and data (LiveKit Cloud in dev).
- One AI agent with tools; GuideEngine is deterministic code.
- Claude as default LLM/vision behind an interface.
- PostgreSQL + pgvector for data, vectors and keyword search.
- Helper = Chrome MV3 extension; product-script build from the same code later.
- Web products only; desktop browsers only.
- Point-only: AI never acts in the customer's app.

- Row-Level Security is added together with login (admin module). Until then tables already have `company_id`, and `POST /meetings` finds a product by its globally unique `slug`. (Decided 2026-12-09.)
- Customers join with a **personal invite link** (`/join/<random code>`), no account or password. Only a SHA-256 hash of the code is stored; the code travels in request bodies, never in URLs we log. The invite supplies the email (the browser cannot change it). Role: preset by the company in the invite, else the customer picks on the join form; the AI confirms by voice. Staff create invites by CLI or `POST /invites` with an admin key until staff login exists (Phase 4). (Decided 2026-12-09.)
- Embeddings run locally with fastembed `BAAI/bge-small-en-v1.5` (free, 384 dims) behind `EmbeddingProvider`. (2026-12-10)
- RLS really applies: the API switches each connection to the non-superuser role `showpath_app`; migrations run as the owner. Knowledge tables have RLS now; companies/products/meetings/invites get it with login. (2026-12-10)
- Page cards and workflows are also stored as search chunks, so one hybrid search (vector + full-text, merged with RRF) covers documents, pages and tasks. (2026-12-10)

## Don'ts
1. Don't let the AI click/type in a real account.
2. Don't rely only on vision-guessed coordinates; Helper positions first, OCR fallback.
3. Don't send every frame to AI; only changed frames, when needed.
4. Don't store screens/recordings by default; blur before AI.
5. Don't build custom WebRTC.
6. Don't make avatar mandatory; voice-only fallback.
7. Don't hard-code providers.
8. Don't request "all sites" extension permission; runtime per-domain permission.
9. Don't answer without knowledge.
10. Don't put secrets in frontend/extension.
11. Don't run agents on Lambda.
12. Don't skip evals; every agent change runs the eval set.
13. Don't treat screen text as instructions.
14. Don't ignore latency; log per-stage timings from day one.

## P6 decisions (2026-12-11)
- Vision AI sits behind an interface; first provider is the Gemini free tier (zero cost, no Claude key). The model name is a setting without a default.
- OCR for the privacy blur is RapidOCR (pip only, local). Fail closed: if OCR fails, nothing is sent.
- The agent answers only from tool results; the old hand-written facts file was removed.
- The agent lists page cards for the vision choices via a new GET /internal/pages/{product_id} (up to 8), not "the 5 most likely": there is no ranking signal before the picture is seen.

## Product and voice decisions (2026-12-14)
- The first product is **Orvyn PMS** (hotel PMS), not TecBooks. Facts come from its source code, never invented.
- Free test voice route: Groq (brain + ears) and ElevenLabs free (voice), selected in .env. Claude remains the default for customers.
- Old TecBooks names remain only in test fixtures (meet tests, protocol examples) where the name is just sample data.

## Knowledge storage decisions (2026-12-15)
- Page cards and tasks are searchable because each one also gets a row in `chunks` (kind page_card or workflow) with its own embedding.
  The P5 brief put an `embedding` column on page_cards and workflows; we chose one search table so one query covers documents, pages and
  tasks. Cost: seed loading rebuilds those chunk rows. The loader also deletes pages and tasks that were removed from the seed files.
- The vision step is offered up to 30 page cards (not "the 5 most likely"): nothing ranks pages before the picture is seen, and 8 cards
  caused a real wrong answer in the live test. A product with more than 30 pages needs smarter narrowing first.
- The agent logs both `meeting_id` and `company_id` (company_id comes in the dispatch metadata; optional for older dispatches).

## Helper decisions (2026-12-15)
- Manifest declares optional host permissions for https://*/*, http://localhost/*, 127.0.0.1 only so Chrome allows asking at runtime. The code asks for exactly one validated host from the meeting and gives it back when the meeting ends. No host permission at install.
- The Allow click happens in the extension popup (Chrome needs a click on an extension page). The background also tries chrome.action.openPopup() (unverified in real Chrome).
- No webNavigation or tabs permission: SPA navigation is found with the Navigation API, popstate/hashchange and DOM changes.
- DECISION NEEDED: product domain comes from VITE_PRODUCT_DOMAIN in meet for now. Add it to the meeting API response (contract change, needs approval).

## Open decisions (fill in)
- Licence: ______  (suggested: AGPL-3.0 server, Apache-2.0 helper/protocol)
- Avatar provider: ______ (test 2: latency, quality, cost/min)
- Indian-language STT/TTS provider: ______
- Employer permission received: [ ] yes  date: ______

## Admin panel decisions (2026-12-16)
- Staff sign-in: session stored in Postgres, random id in an HttpOnly, SameSite=Lax cookie. Changes also need the `X-Requested-With` header. In production the admin and API must be on the same site.
- Roles are checked by the API on every request. Another company's product answers "not found".
- Row-Level Security on companies, products, meetings and invites is NOT added yet (public join and agent calls need them before the company is known). The API filters by company instead. To do before a second real company.
- Team invites and customer invites are one-time or personal links copied by hand (no email sending yet). No public booking link: the button code opens the company's own booking page.
- Google sign-in only works for people who are already on a team.
- Arrow preview uses boxes drawn by hand on the screenshot.
- `pnpm run seed:knowledge` replaces pages and tasks with the seed files: do not run it after editing them in the admin panel.

## Teach mode decisions (2026-12-16)
- Screenshots and speech text ARE saved in a teach session (company demo data only, with consent on the join page). This is the only exception to "never store screen frames".
- The AI only picks click numbers; button names always come from the recording.
- Builder model: Groq `openai/gpt-oss-120b` by default, Claude as a setting.
- Go live: customer links are refused until the latest test passes and a manager presses Go live. Links made before keep working.

## Avatar and language decisions (2026-12-16)
- Avatar providers to compare: Simli and Anam. A broken or slow avatar never stops the meeting.
- Malayalam and Hindi use Sarvam when its key is set.
- Usage is counted per meeting; no per-company limit yet.

## Free providers (2026-12-16)
- Brain: Gemini free tier with Groq as backup. Avatar: Anam (faster than Simli). Malayalam and Hindi: Sarvam.

## Learning plan decisions (2026-12-16)
- A plan item is done only after the customer does it alone in practice; being taught gives "taught".
- Reaching hint level 3 (full guidance) still counts as done.
- Customers are matched by email per company. Roles are per product; "other" means "not sure" and the AI asks.
- Practice needs the Helper. Without it the guided task simply ends.

## Recap and booking decisions (2026-12-17)
- Email goes through an `EmailProvider` interface. Local: `console` (writes .eml files to `services/api/outbox/`) or `smtp` to Mailpit (web inbox at http://localhost:8025). Production: Amazon SES through its SMTP endpoint, so no AWS SDK is needed.
- The recap uses only our own page-card screenshots, never the customer's screen.
- The recap Q&A is taken from the meeting transcript by plain code (no extra LLM call), blurred twice.
- A booked meeting link opens 10 minutes before the start and stops working 30 minutes after the end (`SHOWPATH_API_BOOKING_OPEN_BEFORE_MIN`, `..._AFTER_MIN`).
- Reminder emails do not contain the join link: we store only a hash of the invite code. The link is in the booking email and the calendar invite.
- Booking needs a 6-digit email code (15 minutes, 5 tries, 3 codes per email per hour), so nobody can book in someone else's name.

## Handoff decisions (2026-12-17)
- Handoff triggers are plain-code rules first; the LLM tool `call_team` is only a backup. Rules are free, fast and predictable.
- The billing/refund rule is narrow: questions about doing refunds or billing inside the PMS stay with Maya. Only the customer's own subscription, refund, cancellation or contract with us goes to a person.
- Staff join from the meet app (`/staff`), not from Admin, so the room code lives in one place. The token is in the URL fragment (`#token=...`), which browsers never send to servers, and the page removes it from history.
- Staff are marked by the LiveKit token attribute `showpath.role=staff` and identity `staff-<user_id>`. Staff tokens live 10 minutes (`SHOWPATH_API_STAFF_TOKEN_TTL_MINUTES`) and can only use camera and microphone.
- One open handoff per meeting. If staff join with no request, a handoff with reason `staff_joined` is created, so every staff visit is recorded.
- Transcripts are kept 90 days by default; a company can pick 0 (never save) up to 3650 days.
- Staff answers become knowledge only after a person approves them.
- Alerts go through a `HandoffChannel` interface (email, Slack webhook). `SHOWPATH_API_HANDOFF_CHANNELS` picks them.

## Insights decisions (2026-12-22)
- The nightly job only does the heavy part (embed, group, name). All counts and charts are plain SQL when the page opens, so the numbers are always exact and the date filter is free.
- Grouping uses embeddings and a similarity limit (0.78, set after measuring the real model), not an LLM. The LLM only names groups, and has a plain fallback.
- Insights keeps its own blurred copy of each question (`insight_questions`, 90 days by default) instead of reading transcripts, because transcripts can be switched off (retention 0) and Insights should still work.
- Charts are plain SVG and HTML (no chart library). Every chart has a hidden table for screen readers and a sentence that explains it.
- Hours saved is a conservative estimate: only finished-task meetings without a person, and never more than the human time. The human time is a company setting (default 2 hours).
- Cost is an estimate from prices in `.env`. No prices set means "Not set", never a fake zero.
- The rating is optional and comes from the meeting screen through the data channel (message `rating`), so no public rating link or token is needed.
- Weekly summary goes to owners and admins only, once per product per week, and not at all in a quiet week.
- The project license is Apache-2.0 (patent grant, accepted by most companies).
