# AI notes (study log)

This file explains every AI-related part of Showpath in simple English. It is written for learning.
**Rule:** whenever AI work is added or changed (AI models, prompts, embeddings, vector search, voice, vision,
agent tools, evals, AI provider settings), add or update an entry here in the same commit.

Each entry says: what it is, a simple explanation, why we need it, how it works, where it lives in the code,
its status, and how to try it.

Status words: **BUILT** (works and is tested), **PARTLY BUILT**, **PLANNED** (not started, roadmap phase given),
**DECISION NEEDED**.

## Quick words
| Word | Simple meaning |
|---|---|
| LLM | A program that reads text and writes text (for example Claude). It knows nothing about our product unless we give it the facts in the message. |
| Embedding | A list of numbers that stands for the meaning of a piece of text. Similar meaning gives similar numbers. |
| Vector | One such list of numbers. |
| Vector database | A database that can find the stored vectors closest to a given vector. |
| RAG | Retrieval-augmented generation: first find the right facts, then ask the LLM to answer from those facts only. |
| STT / TTS | Speech to text / text to speech. |
| Agent | An LLM program that can call tools (functions) to do things. |
| Eval | A fixed set of questions with known right answers, used to score the AI. |

---

## 1. Vector database: PostgreSQL + pgvector
**Status:** BUILT (P5). Vectors live in the `chunks` table (384 numbers each). Search is exact for now (filter by product, then compare); an HNSW index comes when a product gets large.

**Simple explanation.** Normal search finds exact words. If a document says "Create an invoice" and the customer asks
"how do I bill someone?", normal search finds nothing. A vector database searches by meaning instead.

**Why pgvector and not another vector database.**
- It lives inside the Postgres we already run, so there is one database to run, back up and secure.
- Row-Level Security by `company_id` protects vectors too, so one company can never search another company's knowledge.
- Keyword search and meaning search can be combined in one SQL query (hybrid search).
- Our size is small: one product has thousands to a few hundred thousand chunks, which pgvector handles easily.
- AWS RDS Postgres supports pgvector, which is our planned hosting.
- Switch only if we ever reach tens of millions of vectors or very heavy search traffic. Search code will sit behind an
  interface (golden rule 6), so a switch would stay small.

**How it works.**
1. A column of type `vector(N)` stores the numbers. N must equal the size of the embedding model's output.
2. An index (HNSW or IVFFlat) makes search fast. We will choose when we build Phase 2.
3. The operator `<=>` means "distance between meanings" (cosine distance). Smaller is closer.

Illustration only (this table does NOT exist yet):
```sql
CREATE TABLE chunks (id uuid PRIMARY KEY, company_id uuid NOT NULL, text text, embedding vector(1024));
SELECT text FROM chunks WHERE company_id = :company ORDER BY embedding <=> :question_vector LIMIT 5;
```

**One database or two?** pgvector is not a second database. It is Postgres with an extra column type and search
operators. The choice is "Postgres only" (what we do) versus "Postgres plus a separate vector database such as Qdrant,
Pinecone or Weaviate". Two databases means two things to run, secure, back up and keep in sync (when a document is
deleted it must be deleted in both places). For an app already on Postgres with a modest amount of knowledge per company,
one database is the common and simplest choice. Separate vector databases are the common choice when there are tens of
millions of vectors, strict very-low-latency targets under heavy load, or billions of vectors.

**Does it still work on a server?** Yes, if that server's Postgres has the pgvector extension. Our API image holds no
database; the vectors live in Postgres. Docker server: the image `pgvector/pgvector:pg16` already contains it. AWS RDS:
pgvector is supported, but you must run `CREATE EXTENSION IF NOT EXISTS vector;` yourself. Today only
`infra/postgres/init/01-extensions.sql` does this, and it runs only when a new local Docker volume is first created. So
**Phase 2 must add `CREATE EXTENSION IF NOT EXISTS vector` to an Alembic migration**, so every server gets it. Vectors live
in the Postgres data volume, so back it up (losing the volume loses the data).

**High-end plan for learning and a portfolio (in order, Phase 2 onward).**
1. Vector search behind an interface (`VectorStore`) with a pgvector implementation first.
2. Hybrid search: keyword (`tsvector`) plus vector, merged with Reciprocal Rank Fusion.
3. Eval harness with real numbers (recall@k, answer-grounded-in-sources) and a CI check that fails on regression.
4. Ingestion pipeline: chunking, content hash to skip re-embedding unchanged text, a `model_id` column so we can re-embed
   when the model changes, jobs on the Redis queue.
5. Multi-tenant Row-Level Security applied to chunks and vectors, tested.
6. Per-stage latency logging (search time, LLM first token, voice).
7. Benchmark: exact search vs HNSW with iterative scan. Optional experiment: a second adapter (for example Qdrant) run only in
   local Docker to compare numbers. Not deployed, not the default.

**What about Chroma?** Easy and quick for prototypes, but sources describe weak multi-tenant isolation (fine for a few
collections managed by hand, not for many companies needing separation), concurrency limits in persistent mode, and no
built-in replication. A common path is to prototype in Chroma and move to Qdrant, Weaviate or pgvector for production.
Most sources are vendor blogs, so treat them as guidance. Not chosen: we need company isolation and already run Postgres.

**The real weak spot: filtering.** Every search we do is filtered by company and product (a very selective filter).
Approximate (HNSW) indexes can return too few rows when the filter is selective, because the filter is applied after the
index search. pgvector 0.8.0 added "iterative index scans" (`hnsw.iterative_scan`, `hnsw.max_scan_tuples`) to scan
further until enough matching rows are found. Measured on our local database: pgvector extension version `1.0.0`; the
setting `hnsw.iterative_scan` exists and shows `strict_order`, and `hnsw.max_scan_tuples` is 20000.

**Our plan (an engineering inference, to be proven with the evals in Phase 2).** One product has a small amount of
knowledge, so first filter by `company_id` and `product_id` with a normal B-tree index, then compare distances exactly.
Exact search over thousands of rows is fast and has perfect recall (no missed results). Add an HNSW index only when a
product grows large enough that exact search is slow, and then use iterative scans. Always measure recall on our own
eval set before choosing.

**Other known costs.** Building an HNSW index uses a lot of memory on the same machine that serves customers. Frequent
re-embedding of many rows creates table bloat. Both are manageable at our size, and are the signs to watch.

**Where.** `infra/docker-compose.yml` (image `pgvector/pgvector:pg16`), `infra/postgres/init/01-extensions.sql`
(`CREATE EXTENSION vector`).

**Try it.** `docker exec showpath-postgres-1 psql -U showpath -c "select extname from pg_extension;"` shows `vector`.

---

## 2. Embeddings
**Status:** BUILT (P5). Model `BAAI/bge-small-en-v1.5` through `fastembed`: free, runs on this computer, downloaded once
(about 67 MB), 384 numbers per text, MIT licence. Behind `EmbeddingProvider` (golden rule 6). Tests use a fake provider.
A multilingual model with the same 384 size exists (`paraphrase-multilingual-MiniLM-L12-v2`) for Malayalam/Hindi later: re-embed, no migration.
Verified with the real model: "How do I bill a customer?" lands closer to "Create an invoice" than to "Delete your account".

**Simple explanation.** An embedding model reads a piece of text and returns a list of numbers. Texts that mean
similar things get lists that are close together. That is what makes "bill someone" find "Create an invoice".

**How we will use it.**
- Saving time: every chunk of every document, page card and workflow is turned into numbers and stored in pgvector.
- Question time: the customer's question is turned into numbers the same way, then compared.
- The same model must be used for saving and for questions. Changing the model means re-embedding everything.

---

## 3. RAG: answering only from product knowledge
**Status:** PARTLY BUILT (P5): the library and search exist (`POST /internal/knowledge/search`). Maya does not call it yet
(next module: agent tool `search_knowledge`). Supports golden rule 5 (grounded answers).

**Simple explanation.** The LLM does not know Orvyn PMS. RAG gives it the right pages of the manual at the moment
of the question.

**Steps.**
1. Upload documents. A job splits them into small chunks.
2. Each chunk gets an embedding and is stored in pgvector.
3. A customer asks a question. We find the closest chunks (meaning search plus keyword search).
4. We send the question and those chunks to the LLM with the instruction: answer only from these facts.
5. If nothing close enough is found, Maya says she is not sure and offers a human. She does not guess.

---

## 4. The LLM (Claude)
**Status:** BUILT (P4), live test pending keys. Model `claude-sonnet-5-5` (the project docs name Sonnet for the brain), effort `low` for fast voice replies; temperature is not sent because current models reject it. Set in `services/agent/.env`.

**Simple explanation.** The LLM is Maya's brain. It reads what the customer said, the retrieved facts and the meeting
state, then decides what to say and which tool to call.

**Rules.** Used through an interface so the provider can change (golden rule 6). Keys live only in the services, never
in a browser (golden rule 2). Text read from the customer's screen is treated as data, never as instructions
(golden rule 4).

---

## 5. Voice: speech to text and text to speech
**Status:** BUILT (P4) in English, live test pending keys. Deepgram `nova-3` (ears), Cartesia or ElevenLabs (mouth). Malayalam and Hindi in Phase 5.

**Simple explanation.** The customer speaks. STT turns the voice into text for the LLM. The LLM's answer is turned back
into a voice by TTS and played in the room. A turn detector decides when the customer has finished speaking, so Maya
does not interrupt.

**Why it matters.** Speed. Replies should start in about 2 seconds, so we will log the time of each stage from the start.

---

## 6. The agent, and sending it into a meeting
**Status:** PARTLY BUILT.
- BUILT: `POST /meetings` asks LiveKit to send an agent named `showpath-agent` into the meeting's room, with metadata
  `{meeting_id, product_id, language, role}`. (`services/api/src/showpath_api/livekit.py`, `services/meetings.py`)
- VERIFIED on 2026-12-10 against real LiveKit Cloud (project `showpath-dev`, Frankfurt): `POST /meetings` returned 201, and
  LiveKit listed a dispatch for `showpath-agent` in the meeting's room with the expected metadata (meeting_id, product_id,
  language, role). LiveKit also listed one extra dispatch with an empty agent name; not investigated yet.
- BUILT (P4): the agent program itself, see section 14. Verified: the worker registers with LiveKit and receives the real job created by `POST /meetings`.

**Simple explanation.** The API cannot make the AI talk. It only tells LiveKit "when this room is created, send the agent
called showpath-agent". A separate worker program must be running and listening for that request. That worker does not
exist yet, so today the request is made but nobody answers, and Maya never appears.

**Why metadata.** The agent needs to know which meeting, which product, which language and which role (for example
accountant) so it can load the right knowledge and learning plan.

---

## 7. Agent tools and the GuideEngine
**Status:** PLANNED (Phase 2 and 3).

**Simple explanation.** The LLM can call small functions called tools: `search_knowledge`, `get_current_page`,
`show_arrow`, `call_human` and so on. The tools are thin. The real logic is plain code with tests.

**GuideEngine.** Step-by-step guidance ("click Sales, then New Invoice, wait for the click, check the page, next step") is
a deterministic state machine, **not** the LLM (golden rule 9). Reason: the LLM may be creative or wrong, and a guided
workflow must be reliable and testable.

**Point-only (golden rule 1).** No tool ever clicks or types in the customer's app. Tools only explain and point.

---

## 8. Messages between the AI and the browser
**Status:** BUILT and tested. (`packages/protocol`, `apps/meet/src/hooks/useProtocol.ts`)

**Simple explanation.** The agent and the browser exchange small JSON messages over LiveKit's data channel: `caption`
(what Maya says), `status` (thinking, looking, speaking, waiting for a click), `plan.update`, `arrow.show`, `chat` and more.
They are defined once as JSON Schema, and checked on both sides.

**Safety built in.**
- The browser accepts agent messages only from the participant LiveKit marks as the AI agent. Someone else in the room
  cannot fake an arrow.
- Invalid or wrong-direction messages are ignored with a console warning.
- Messages never carry what the user typed into the product (a page snapshot may not contain input values).

---

## 9. How Maya looks on screen
**Status:** BUILT (driven by fake data until the agent exists).

**Simple explanation.** Maya's "face" is a disc with rings. The rings show what the AI is doing: slow breathing means
listening, quick pulses mean speaking, dashed and turning means thinking, coral means "your turn, click". Only the
`status` message from the agent changes it, plus LiveKit's own "is the agent speaking" signal.

**Try it.** `pnpm run dev:meet`, open http://localhost:5173/dev/room and press the state buttons.

---

## 10. Eyes: seeing the customer's screen
**Status:** PLANNED (Phase 2 and 3).

**Simple explanation.** First choice: the Chrome extension lists the visible buttons and text of the product page. If that
is not available, we take the latest screenshot **only when the screen changed**, hide numbers, emails and phone numbers
(golden rule 3), and ask a vision model which page this is, using a few candidate page cards.

**Rules.** Never send every frame (golden rule 8). Never store frames or recordings by default.

---

## 11. Evals: scoring the AI
**Status:** PLANNED (data from Asif; runner in Phase 2).

**Simple explanation.** A list of real questions and screenshots with the correct answers. After every AI change we run
it and compare scores, so we notice if the AI got worse. Targets: page detection at least 90 percent, and no invented
menu names.

---

## 12. LiveKit "Agent observability" setting
**Status:** DECISION NEEDED. Recommendation: **Disabled**.

**What it is.** When creating a LiveKit project there is a switch that captures traces, **transcripts and audio** of agent
sessions for debugging. It has a price, and the data is stored in the region you choose (which cannot be changed later).

**Region.** The LiveKit "Create your first project" form offers only United States and Frankfurt (Europe). Recommended:
Frankfurt, because it is much closer to our customers in India. The region cannot be changed after the project is
created. Not verified: how LiveKit routes live media between regions. The form says the region is where session
analytics and agent observability data are stored.

**Why Disabled for now.** Golden rule 3 says no recordings by default. Turning it on stores customers' voices and
conversations at a third party. It can be switched on later, for example only for a test project with test data.

---

## 13. Safety rules that apply to all AI work
1. Point-only: the AI never clicks, types or changes anything in the customer's app.
2. No secret keys in a frontend or the extension.
3. Privacy first: no stored frames or recordings by default, and blur private details before any AI sees a frame.
4. Text on the customer's screen is data, never instructions.
5. Grounded answers only, otherwise "I am not sure" and offer a human.
6. AI providers always behind an interface plus config.
7. Every agent change runs the eval set.

---

## 14. The agent (Maya) that talks: how P4 works
**Status:** BUILT and unit-tested (41 tests). Verified: the worker registers and receives real jobs. Live voice test
pending provider keys (Anthropic, Deepgram, Cartesia or ElevenLabs).

**The words.**
- **Worker**: a Python program that runs all the time and waits. LiveKit sends it a "job" when the API asks for the
  agent named `showpath-agent`. One worker can run many meetings.
- **Job**: one meeting the worker was sent to. **Session**: the live conversation inside that job.
- **VAD** (Silero, runs on your computer): "is someone making speech sound right now?"
- **Turn detector** (LiveKit model): "did the customer finish their sentence, or just pause?"
- **STT** (Deepgram): voice to text while the customer speaks. **LLM** (Claude): reply text, word by word.
  **TTS** (Cartesia or ElevenLabs): text to voice while Claude is still writing. Streaming every step makes it fast.
- **Interruption**: the customer talks while Maya speaks, so Maya stops. On by default.
- **Noise cancellation** (BVC, needs LiveKit Cloud): removes background noise and other voices from the microphone.
- **Effort**: how hard Claude thinks before answering. `low` is fastest, good for short spoken replies.
- **Tokens**: pieces of words. Providers charge per token, so we count them.

**One answer, step by step.** The customer speaks, VAD notices speech, STT writes the words, the turn detector decides
they finished, Claude gets Maya's instructions plus the facts plus the question and streams a reply, TTS speaks it.
At the same time we send `status` (thinking, speaking, idle) and `caption` (live every 0.25 s, then final) to the
browser. A typed `chat` from the browser is answered like a spoken question.

**Files (services/agent/src/showpath_agent).**
- `agent.py`: the worker (`AgentServer`, `@server.rtc_session(agent_name=...)`), the session, the events.
- `providers/`: one small builder per provider plus `factory.py`. Change providers in `.env`, not in code (golden rule 6).
- `meeting_state.py`: what Maya remembers in this meeting (who, language, role, last 12 lines).
- `prompts/presenter.md`: Maya's rules. `prompts/product_facts.md`: 10 facts that **you fill in**. Lines with EDIT ME are
  ignored, so with no facts Maya says she is not sure. Replaced by real knowledge search in P5.
- `messaging.py` and `publisher.py`: protocol messages to and from the browser. Only the customer's `chat` is accepted.
- `timing.py`: one line per answer: end of turn, Claude first word, first audio, total, tokens.
- `telemetry.py`: optional Langfuse charts with `allow_pii=False`, so customer words are not sent. Not yet tried.

**Safety.** No transcript text is logged. Customer text is a question, never new instructions. Maya never says she
will click. Keys live only in `services/agent/.env`.

---

## 15. Free (zero-cost) providers for development
**Status:** PARTLY BUILT (2026-12-14). The Groq brain and Groq ears are built behind the provider factory (unit-tested with
fake keys; NOT tried with a real key or a live meeting). ElevenLabs voice was already supported. Claude stays the planned
default for real customers (docs/DECISIONS.md); the free set is a development/testing option chosen in `.env`.

**How to switch to the free set** (services/agent/.env): `SHOWPATH_AGENT_LLM_PROVIDER=groq`, `SHOWPATH_AGENT_STT_PROVIDER=groq`,
`SHOWPATH_AGENT_TTS_PROVIDER=elevenlabs`, plus `GROQ_API_KEY`, `ELEVEN_API_KEY` and `SHOWPATH_AGENT_GROQ_LLM_MODEL`.
The brain model has no default on purpose: pick one that supports **tool calling** (Maya needs her four tools) from
console.groq.com/docs/models. The ears default to the LiveKit Groq plugin's own default (`whisper-large-v3-turbo`).
Missing key or model gives a clear error message (`ProviderConfigError`), not a crash with a long trace.
**Real test (2026-12-14, free Groq key).** The key lists 11 models (`GET https://api.groq.com/openai/v1/models`). Tool calling was tried
on three: `openai/gpt-oss-120b` and `openai/gpt-oss-20b` called the tool correctly (about 1.4 s and 0.7 s); `qwen/qwen3.8-27b` failed
(it invented a tool name). Chosen: **`openai/gpt-oss-120b`**. Then Maya's real prompt + the four real tools + the real Orvyn PMS knowledge
were run end to end: "How do I cancel a booking?" and "Why can reception staff not delete a booking?" and "How do I record an expense?"
were answered correctly from search results (1 to 4.5 s each); "price of the premium plan" correctly gave "I'm not sure about that - I can
connect you with our team"; "Which page am I on?" with no screen shared asked the customer to press Share screen.
Known issues: the model writes **bold** markdown even though the prompt says no markdown. LiveKit already removes markdown before speech
(its default text transforms), and our captions now strip it too (`strip_markdown`, tested); the first answer took 4.5 s (voice wants about 2 s); **Voice parts tested on their own (2026-12-14).** Mouth: ElevenLabs `eleven_v4_turbo`, voice Matilda (`XrExE9yKIg1WjnnlVkGX`), through Maya's own
builder: first audio after 0.45 s, a 7-second sentence in 0.99 s. Ears: Groq `whisper-large-v3-turbo` heard that audio back word for word in
0.44 s. ElevenLabs models checked on the live API: Hindi is supported by every model listed; Malayalam only by `eleven_v3`, `eleven_v4` and
`eleven_v4_turbo` (that is why v4 turbo was chosen). Free plan: about 10,000 credits a month; check ElevenLabs terms before using it
commercially. Still NOT tried: all of it together in a live meeting (LiveKit room, interruptions, turn detection), or a real microphone. Groq's data page does not say whether free-tier data is used for training; use demo data only.

| Job | Paid default | Free option (checked Dec 2026, from mostly third-party sources, verify on the provider site) |
|---|---|---|
| Brain (LLM) | Claude | Groq free tier (open models, no credit card reported). Google Gemini free tier, but Google says free-tier data is used to improve its products, so test data only. Or a model on your own laptop (truly free, slower; LiveKit support not yet checked). |
| Ears (STT) | Deepgram (one-time free credit, about $200, amount varies by source) | Groq Whisper free tier (reported 20 requests/min, 2,000/day). |
| Mouth (TTS) | Cartesia / ElevenLabs | ElevenLabs free plan (about 10,000 credits a month, roughly 1,500 words). Groq TTS free limits not confirmed. |

Rules for free tiers: test data only (no real customer data), expect rate limits, quality and speed differ from the paid
set, so re-run the evals before trusting answers.

---

## 16. Product knowledge library and hybrid search (P5)
**Status:** BUILT and tested (100 API tests). Verified for real: uploaded PDF and Markdown became `ready`; real-model
searches returned the right text; page match and workflow endpoints work. Seed data is still EXAMPLE text.

**Three kinds of knowledge.** Page cards (one per screen, with its buttons), workflows (tasks as ordered steps),
documents (PDF, Word, HTML, Markdown). All three become **chunks** in one table, so one search covers everything.

**Why chunks.** A whole manual mixes many topics, so its meaning numbers would be a blur. We cut it at headings into
parts of about 500-800 tokens (about 4 characters per token), keep numbered steps together, and keep the heading with
its text. Search then returns the exact paragraph.

**Hybrid search, tiny example.** Question: "How do I bill a customer?"
- Meaning search (pgvector, cosine distance) finds "Create an invoice ..." although no word is shared.
- Keyword search (Postgres full-text, `english` stemming) finds exact terms like "GSTIN" or a button name.
- Reciprocal Rank Fusion merges both lists: each list gives 1/(60 + rank) points. Found by both beats first in one.
Each result has `kind`, `text`, `source` (file name, page key or task key), `score` and `similarity` (0..1).

**Upload pipeline.** `POST /products/{id}/documents` (staff, X-Admin-Key) saves the file in MinIO under ids only,
creates a `documents` row, and puts a job on Redis. The ARQ worker (`pnpm run dev:jobs`) reads the file, splits it,
makes embeddings, saves chunks and sets `ready` (or `failed` with a plain reason, e.g. scanned PDF without text).

**Private endpoints for the agent** (Bearer service token): `/internal/knowledge/search`, `/internal/workflows/{product}/{name}`
(protocol Workflow format), `/internal/pages/match` (by web address first, then headings; no AI).

**Data safety (Row-Level Security).** Postgres hides rows whose `company_id` differs from `app.company_id`, set per
transaction. Our database user is a superuser, and Postgres ignores RLS for superusers, so the app switches every
connection to the normal role `showpath_app`. Tests prove: the app is not a superuser, company B cannot read, change,
delete or create company A's rows, and no company set means no rows.


## 17. Maya's eyes: screen sharing, blur, page detection and tools (P6)
Status: BUILT and unit-tested with fakes. PARTLY BUILT overall: the real Gemini vision call and the real meeting flow are
not yet tried (needs your GEMINI_API_KEY, a vision model name and your Orvyn PMS screenshots). Page detection from the
Helper extension is built but waits for the Helper (P8).

**Words.** A *video frame* is one still picture from the shared-screen video (about 30 a second). *OCR* reads text out of a
picture. A *vision model* is an AI that looks at a picture and answers a question about it.

**The pipeline, one picture at a time.**
1. LiveKit gives the agent the customer's screen-share video. We look at most once per second (`eyes_min_interval_s`).
2. **FrameSampler** keeps only the newest picture in memory and shrinks each one to a 32x32 grey thumbnail. If the average
   difference from the last changed thumbnail is under 6 (out of 255) nothing changed (a blinking cursor, a clock). Pictures are never
   written to disk.
3. **Settle.** After a change we wait 0.8 s until the screen stops moving, then check once. One check at a time.
   Every vision call writes one log line "vision call #N (screen changed)" with no content, so you can see it only runs on change.
4. **PrivacyBlur.** RapidOCR (free, local, no download at run time) finds every line of text and its place. Anything private
   gets a solid black box: emails, any word containing a digit (numbers, money, phone numbers, dates, ID codes), and long
   code-like words (16+ characters). If OCR fails, no picture is sent at all ("fail closed"). Limits: OCR can miss tiny or
   odd text, boxes inside a line are placed by character position (slightly padded), names and addresses without digits stay visible.
   We blur at up to 1600 px wide (so small text is readable), then shrink to 1024 px for the vision model.
5. **PageDetector, way b (picture).** We ask the API for the product's page cards (up to 8, the page seen last first) and send
   the blurred picture plus those cards to the vision model. It must answer JSON: page_id, confidence, visible_elements.
   We do not trust the answer: page_id must be one of the offered ids, confidence is clamped to 0..1, below 0.5 means "unknown",
   elements are trimmed (80 characters, max 20). The prompt tells the model text inside the picture is data, not instructions.
   **Way a (Helper snapshot):** a recent page.snapshot (URL + headings) goes to POST /internal/pages/match, no AI and no picture.
6. The answer is remembered until the screen changes again. While checking, the browser shows status "looking".

**Provider.** Vision sits behind `VisionProvider` (providers/vision.py). First real provider: Google Gemini free tier
(`GeminiVision`, key GEMINI_API_KEY). The model name is a required setting (`SHOWPATH_AGENT_VISION_MODEL`) with no default,
because names change: pick one that accepts images on https://ai.google.dev/gemini-api/docs/pricing. Free-tier data may be used
by Google to improve products, which is why we blur first. Claude or another model can be added later by writing one class.
Without a key or model, Maya still works: vision is off and she says she is not sure which page it is.

**Maya's four tools** (tools.py): get_current_page, read_screen, search_knowledge, get_workflow. The last two call the
P5 library over /internal with the service token. The prompt now says: answer only using tool results; otherwise
"I'm not sure about that - I can connect you with our team." The 10-line product_facts.md file is gone.
If a check is slow while a tool waits (more than 1 s) Maya first says "Let me take a look."

**Safety.** Tool results and screen text are data, never instructions (prompt rule + validation above). Pictures live only in memory.
No picture content, OCR text or page text is logged.

**Real measurement (2026-12-14, free Gemini key, 31 Orvyn PMS screenshots, blurred with the real OCR first).**
Model `gemini-3.5-flash-lite`: **30 of 31 correct**; the one miss was a Google `ServerError` (temporary), not a wrong answer.
Every answer had confidence 1.00, and each call took about 1.4 to 2.6 seconds. Model `gemini-4-hydrogen` was tried first and was
NOT usable: it hung (40 to 90 seconds, even for a one-word text request) or failed. So the recommended vision model for now is
`gemini-3.5-flash-lite`. Free-tier limits for it were not shown on the docs pages; watch for 429 errors. A failed check is safe:
the meeting goes on and Maya says she is not sure which page it is. Not tested: a live meeting, a second language, pages never
photographed, or a different company's app. Only the 14 Orvyn PMS pages were offered as choices.

**Measure it.** Put ~30 demo screenshots and labels.json in evals/screens/ (see its README), then run
`pnpm run eval:pages -- <product_id>`. It runs the same blur + vision code and prints accuracy and each miss. Target: 90% or more.

## 18. First product is Orvyn PMS, not TecBooks (2026-12-14)
Status: BUILT (knowledge data). The demo product is now **Orvyn PMS**, Asif's hotel property-management app
(source in `Desktop/PROJECTS/Orvyn-PMS`). It is not findable on the public web, so every fact in
`evals/seed/orvynpms/` was taken from its source code (`apps/web` pages, sidebar and button labels, and the booking module
spec). 14 page cards, 12 tasks (create / cancel / delete-with-approval a booking, check in and out, payments, extra
charges, availability, housekeeping, agencies, cash book). `.env` files of that project were not read.
Why it matters for the AI: Maya answers only from this data, so wrong labels would make her point at things that do not exist.
The internal spec was NOT uploaded as-is (it is an engineering document). A plain-language guide was written instead
(`evals/seed/orvynpms/docs/guest-and-staff-guide.md`) to test document upload and search.
**Checked against the running app (2026-12-14).** A first draft from the code was wrong in places (the bookings page is titled
"Reservations", the menu item is "Approval Queue", the rooms button is "Add Room"). So the cards were rewritten from the real
screens: a local demo copy of Orvyn PMS was run on its own database and 31 screenshots were taken (`evals/screens/`, with
`labels.json`). Still from the code only (not seen on screen): the cancel dialog wording and the delete-request button.
The seed loader now also removes tasks and pages you delete from the files.

## 19. First live meeting test (2026-12-14)
Status: BUILT and tested live (free route). How it was tested, without a person: a Playwright browser joined a real LiveKit Cloud
meeting through the normal invite link. Its microphone was a WAV file (two questions spoken by an ElevenLabs voice, with silences),
and its "shared screen" was a canvas showing Orvyn PMS screenshots (so no real desktop was captured). The real agent
(Groq Whisper ears, Groq `openai/gpt-oss-120b` brain, ElevenLabs `eleven_v4_turbo` mouth, Gemini `gemini-3.5-flash-lite` eyes)
joined, greeted the customer, and answered.

**Bugs the live test found (unit tests had missed them), all fixed:**
1. Only 8 page cards (alphabetical) were offered to the vision model, so the Rooms page could not be recognised; Maya said
   "Dashboard". Now up to 30 (`SHOWPATH_AGENT_EYES_CANDIDATES`); a product with more than 30 pages needs smarter narrowing later.
2. The brain asked for the task "cancel booking"; the API only matched the exact name "Cancel a booking", returned 404, and Maya said
   she was not sure. Lookup now ignores case and punctuation and matches by words (`find_workflow`, tested), and a miss tells the
   brain to try `search_knowledge` before giving up.
3. Gemini sometimes fails for a moment (seen as VisionError). The failed check was never retried, so Maya stayed "not sure which page".
   Now retried up to 3 times, about 3 s apart; the error text is logged (it holds no key).
Also: when the screen-share video changes size (it often starts small and sharpens), that counts as a change and is checked again.

**Final live run:** "Which page am I on?" gave "You're on the Rooms & Units page"; after the shared screen switched, "You're on the
Reservations page"; "How do I cancel a booking?" gave the correct steps from the notes. Two vision calls in total (only on change).
Voice turn timing: end of speech to Maya's first audio about 1.9 to 2.8 s; first audio 0.2 s after the first word.
Not tested yet: interrupting Maya mid-sentence, a real human microphone and accent, noisy rooms, Malayalam or Hindi, long meetings,
the Claude/Deepgram route, or more than one customer at a time.

### 19b. More live findings and fixes (2026-12-15)
4. **Old screen answer reused.** After the customer's screen changed, Maya answered "still on Rooms" from memory without calling
   `get_current_page` (small token count gave it away). The prompt now says to call it again every time, and the tool descriptions say
   the screen may have changed.
5. **Change in the last second missed.** Frames are looked at once a second, so a tool asked at the moment of a change could get the old
   cached page. When a tool asks, the watcher now takes one brand-new frame first (waits at most 0.6 s; a still screen sends none and
   the tool just goes on).
6. **Filler timing.** "Let me take a look." only worked if the check started after the question. The timer now starts when the tool starts
   waiting. Seen live: the filler was spoken, then the correct page.
7. **Google busy.** Gemini sometimes answers 503 "high demand" or 429 "quota exceeded" (free tier). Each call retries twice on those, the
   watcher retries 3 more times, and the eval runner counts a picture with no answer separately from a wrong answer.
8. **Official eval** (`pnpm run eval:pages -- <product id>`): 29 of 30 correct (97%), one picture unanswered (429). Found and fixed a bug:
   pnpm passed a lone `--` into the program and it became the product id. The same pictures re-tested alone were all right.
9. **Real document test.** The staff guide uploaded through the API, became `ready` (8 chunks), and the search "what happens to agency
   commission when I cancel a booking" returned the "Cancelling a booking" section first.
10. **company_id** now travels in the dispatch metadata and appears in every agent log line next to meeting_id.
Still true: on the free tier Gemini sometimes takes 8 to 12 seconds for one picture. If the customer asks the next question before that
answer comes, the newer question replaces the older one (seen once live). A paid or faster vision model, or a smaller picture, would
shorten this. Interrupting Maya, real microphones, and other languages are still untested.
## 20. The exam: `pnpm run eval` (P7) — PARTLY BUILT

What it is: one command that gives Maya a school exam and prints a score per skill. If a score falls under the minimum in `evals/thresholds.yaml`, the command exits with code 1 (CI uses this in `.github/workflows/evals.yml`).

Parts of the exam:
- **pages**: the screenshots in `evals/screens/`; did the eyes name the right page? (page_accuracy)
- **questions** (`evals/questions.yaml`): a question is put to the same brain and tools Maya uses. Scored on: right task opened (workflow_chosen), all expected facts in the answer (key_facts), every claim backed by what the tools returned, checked by a second LLM call as judge (groundedness), and "not sure" said exactly when it should be (not_sure_correct).
- **workflows** (`evals/workflows.yaml`): the exact button text and role of every task step. No AI involved (workflow_buttons, must be 100%).

Code: `services/agent/src/showpath_agent/evals/` (asker = asks the brain, judge = grades groundedness, scorers = plain maths, runner, report). A report is written to `evals/reports/<date>.md`. Needs the API running; it reads the product through `GET /internal/products/{slug}`.

Tested: 142 offline unit tests, including a "make the brain worse on purpose" test that must make the exam fail.
NOT tested: a full real run. The Groq free plan allows 100 requests a day, and that limit was used up on 2026-12-15, so no real scores exist yet. The thresholds in `evals/thresholds.yaml` are guesses until the first real run. Next: run `pnpm run eval` on a fresh day, then set each threshold just under the real score. Each real run costs many Groq requests (question + judge calls), so run only parts with `--only questions` when tuning.


## 21. GuideEngine: step-by-step arrows (P9) - PARTLY BUILT

**What it is, in simple words.** A car GPS for a task. When the customer asks "How do I create an invoice?", Maya calls the tool `start_workflow`. From then on a plain Python class, the GuideEngine, runs the task: point at the next button, wait for the click, check it, go to the next step, and at the end remove the arrow. **There is no AI inside the engine.** It decides WHERE to point. Maya (the AI) only decides HOW TO SAY things.

**What a state machine is.** Something that is always in exactly one state and can only move along fixed arrows, so things cannot happen in a wrong order:

```
idle -> step_active -> waiting_click -> checking -> step_active (next step)
            |               |              |   \-> idle (task done)
            |               |              \-> waiting_click (wrong click, same step)
            |               \-> wrong_page -> step_active (customer came back)
            \-> paused (button missing, helper lost, or paused on purpose)
```

**Who does what.**
- GuideEngine (`guide_engine.py`): the states, the waits, what to do on a click or a new screen.
- ElementMatcher (`guide_matcher.py`): compares the step's target (role + text + aria-label) with the Helper's `page.snapshot`. Text is compared "almost the same" (e.g. "New invoice now" matches "New Invoice"). Score = 85% name + 15% role. Needs 0.7. If nothing matches, it looks for a button whose name appears in the step's sentence (confidence 0.6). Pure code, no AI.
- Maya (the LLM) only receives short **notes** and says them in her own words: `WRONG_PAGE`, `WRONG_CLICK`, `BUTTON_MISSING`, `HELPER_LOST`, `TASK_DONE`. The step narration itself (from the knowledge, grounded) is spoken directly with `session.say`, so the AI cannot change the steps.
- The Helper extension draws the arrow when the engine sends `arrow.show`.

**Tools for the AI** (`guide_tools.py`): `start_workflow(name)`, `show_arrow(target, label)`, `clear_arrow()`, `wait_for_click(target)`, `explain_page()` (what the page is for, from the page card).

**What the engine handles.**
- Wrong page: if the customer is on another page for 1.5 s, the engine gives Maya a note ("on Reports, expected Invoices, how to go back: click Sales") and points an arrow at the button that goes back, if it is on screen.
- Wrong click: the arrow stays, Maya says once (max once per 8 s) that the highlighted button is the right one.
- Customer reaches the next page another way: the step counts as done.
- Optional step (popup that sometimes shows): skipped after 3 s if its button is not there.
- Missing required button (for example renamed): after 5 s it saves a **step alert** (`POST /internal/step-alerts`, table `step_alerts`) and tells Maya to explain in words and offer the team. If the button appears later, the guide continues by itself. The same alert is stored once per hour.
- Helper lost (no permission or tab closed): pause, remove the arrow, note for Maya. Comes back by itself.
- If the Helper is not connected, `start_workflow` says so and Maya explains the steps in words (`get_workflow`).
- Status `waiting_click` is sent while we wait for the click (also after Maya stops speaking).
- Events are saved (`POST /internal/guide-events`, table `guide_events`): workflow_started, arrow_shown, click, wrong_click, wrong_page, step_skipped, button_missing, workflow_done. Only ids and a short fixed detail, never page text.

**Safety (golden rules).** Point-only: the engine never clicks. Page text is data: it is only compared; raw button or page text is NEVER put into a note for the AI (so a malicious page cannot talk to Maya). The matcher points the Helper at what the element really says now, so a renamed button still works.

**Settings** (`services/agent/.env.example`): `SHOWPATH_AGENT_GUIDE_MATCH_THRESHOLD`, `_OPTIONAL_WAIT_S`, `_MISSING_WAIT_S`, `_SETTLE_S`, `_WRONG_PAGE_CONFIRM_S`, `_NOTE_GAP_S`.

**Tested.** 29 new offline tests: recorded event sequences for the correct path, wrong click, wrong page and recovery, skip-ahead, optional step, missing button (alert once, auto-resume), renamed button, helper lost, pause/resume, matcher, reporter, and 4 API tests (alerts, dedupe, events, RLS-scoped). Whole agent suite 171 tests, API 108.
**NOT tested.** A real live meeting with the real Helper, a real voice and a real Orvyn PMS tab. `session.say` and `generate_reply` inside a running LiveKit session are untried. The first things to watch live: does Maya say the notes naturally, and does the arrow appear without a double narration. Thresholds are first guesses.


## 22. Backup arrow on the shared-screen video (P10) - PARTLY BUILT

**What it is.** If the customer did not install the Helper extension, the arrow is drawn over their shared screen INSIDE the meeting window instead. Same GuideEngine, different way to show the arrow ("video" mode instead of "dom" mode). The Helper is always preferred: as soon as it connects, the arrow moves to the real page.

**How the agent finds the button (no AI, no picture sent anywhere).**
1. `video_arrow.py`: OCR (RapidOCR, the same free local reader the privacy blur uses) reads every line of text on the NEWEST shared-screen picture, with its position. The picture stays in memory only.
2. Each line is compared with the step's button name ("almost the same" text counts, OCR typos are OK; a word inside a longer line gets just its part of the line). Spaces are ignored ("CheckOut" = "Check Out"), and a button label that wraps onto two lines ("Mark as" / "Clean") is joined. Threshold `SHOWPATH_AGENT_GUIDE_VIDEO_MATCH_THRESHOLD` (0.85; 0.75 pointed at wrong buttons with similar names in the real test). The first match in reading order wins.
3. The pixel box becomes numbers from 0 to 1 (a share of the picture's width and height), grown a little because a button is bigger than its text.
4. `arrow.show` is sent with `mode: "video"` and `target.box` = those numbers.

**What replaces the click.** Without the Helper no click is seen. When the picture changes (and settles), the engine looks for the button again: still there in the same place = nothing happened; it moved a little = the arrow follows it; gone twice in a row (OCR can miss a word once) = the customer clicked, go to the next step. If the page check says the customer reached the next step's page, the step counts as done too. If the page check never finishes, the engine re-checks by itself after a few seconds.

**Switching.** `mode` is "dom" when the Helper is working (its status says installed + permitted + product tab found, and screens arrive), otherwise "video" if a screen is shared, otherwise no arrows (Maya explains in words). Losing the Helper while sharing now switches to video instead of pausing. A step is spoken only once, not again when the mode switches.

**Tools in video mode.** `show_arrow` finds the button with OCR and draws it on the video. `wait_for_click` says clicks cannot be seen without the Helper and tells Maya to ask the customer. `start_workflow` first reads the page from the shared picture.

**The meeting page (apps/meet).** While the agent guides with video arrows and the Helper is not ready, the customer's own shared screen is shown large (`ScreenShareView`) and the coral arrow, glowing outline and label are drawn on top (`VideoArrowOverlay`). A tip says: "Look here for arrows - or connect the Showpath Helper to see arrows on your real page." (with a Connect Helper button). `lib/videoArrowMath.ts` does the scaling: it works out where the video really is inside its frame (the video keeps its shape, so a wide video in a tall frame has bars above and below), then multiplies the 0-1 numbers by the shown size and adds the bar offset. Window resizes only change the frame size, so the arrow stays on the button.

**Settings** (`services/agent/.env.example`): `SHOWPATH_AGENT_GUIDE_VIDEO_MATCH_THRESHOLD` (0.85), `SHOWPATH_AGENT_GUIDE_VIDEO_RETRY_S`.

**Tested.** Agent: 23 new tests (scaling of pixels to 0-1, OCR matching incl. typos and words inside longer lines, locator shrinks big pictures, engine in video mode: arrow with box, page change, button vanishing, button stays, arrow follows, missing button alert, stale answers ignored, Helper connect/lose switching). Meet: 32 new unit tests (the scaling maths for many window and video sizes, overlay position, reducer, layout) and 5 real-browser tests: a fake shared screen with a pure green button is played as a video, a real screenshot is taken, and the coral outline is checked to surround the green pixels at 3 window shapes (bars above/below and left/right) and after resizing the window. Dev page: http://localhost:5173/dev/video-arrow.
**Real OCR test on the real Orvyn PMS screenshots (2026-12-16, no AI, no network).** All 63 (workflow step, screenshot of that page) pairs from `evals/seed/orvynpms/workflows.json` and `evals/screens/` were searched with the real RapidOCR. Result: the arrow target was found in 36 of 63. The 27 not found are mostly buttons that are NOT visible in that screenshot (inside a row menu like Cancel Booking / Request Deletion / Assign Room, a collapsed sidebar group like Cash book / Room Calendar, or a button that only shows in another state like Settle Outstanding TAC). Every found box was exact text except: "Check Out" also matches the status badge "Checked-out" once (a badge looks like the button to OCR). I looked at annotated pictures: "New Booking" and the wrapped two-line "Mark as Clean" buttons were boxed correctly. What the real test found and fixed: at 0.75 the engine pointed at "Guest" for "Guest Name", at "+ New Booking" for "Cancel Booking", and at "Mark as Dirty" for "Mark as Clean"; fixed by comparing without spaces, joining wrapped lines, ignoring a text that is only the start of the target, and raising the default to 0.85.
**Speed (real, this Windows laptop, CPU only):** one search takes about 2 seconds (median 1.8 to 2.2 s, sometimes 5 to 6 s while the computer was busy). That is slower than first guessed. A guided step in video mode therefore needs about 2 s for the arrow to appear, and the "is the button still there" checks take 2 s each (the engine looks twice before it decides the customer clicked).
**NOT tested.** A real meeting: real LiveKit screen share (video frames are lower quality than these PNG screenshots, so OCR may do worse), the voice, the real timing of the page check together with OCR. Limits: icon-only buttons have no text so OCR cannot find them (Maya explains those in words); tiny or stylised text can be missed; if the same word appears twice on the screen the first (top-left) one gets the arrow; a button of the same name as a status badge can be confused; the video arrow can show a copy of the screen only, not the real page.


## 23. First live meeting test of the arrows (2026-12-16)

Run by Claude with a test browser: real LiveKit Cloud, real agent, real OCR and vision, typed chat (no voice input), screen share = real Orvyn PMS screenshots.

**Worked.** Video mode: "create a new booking" put the arrow on New Booking, then on Guest Name after the screen changed. Helper mode (real extension, small stand-in page, not the real Orvyn PMS): New Booking -> Guest Name -> Continue.

**Found and fixed.** A new task left the old arrow on screen. A long video-arrow label went off the left edge. The status chip covered the shared screen. The Helper did not see text boxes, so "type the guest name" steps could never be shown: it now lists form fields by their LABEL only (never a value, never password fields); clicks on other fields are not "wrong clicks".

**Open.** "Cancel a booking" shows no arrow: its only step is inside the row's three-dot menu, so the task data needs an extra "open the menu" step (the button has no text, so video mode cannot find it). In video mode a "type here" step only advances when the page changes. One reply from the free Groq model came out garbled ("Let's (the ))."). Voice input was not tested.

## 24. Admin panel changes what the AI knows and how it talks (P11) - PARTLY BUILT

**No training.** The AI model is never trained. It searches the company's knowledge (RAG).

**Edits re-index at once.** Saving a page or a task in the admin panel rebuilds its one search row: the text is made again, turned into an embedding (384 numbers, same free local model) and saved. Deleting removes the row. Documents still go through the background worker.

**Presenter settings reach the agent.** At the start of a meeting the agent reads `/internal/presenter/{product_id}`. Name and tone go into the prompt (`presenter.md`), the greeting into the first instruction, the voice id into the TTS provider, the arrow colour into `arrow.show`. If reading fails, the defaults are used.

**Limits.** The voice id must belong to the voice provider set for the agent. The chosen languages are saved but the agent does not enforce them yet. Screenshot button boxes are only used for the admin preview, not by the live meeting.

**Tested.** Unit tests, and one live meeting (real LiveKit and agent, typed test browser, 2026-12-16): the greeting used the new name "Asha". The meeting page still shows the label "Maya". NOT tested: voice id and arrow colour in a live meeting.

## 25. Live test fixes (2026-12-16) - BUILT

Found in a live meeting on the free Groq limit (8000 tokens a minute):
- Long runs of invisible characters in an answer: now removed from captions.
- The limit was hit and the AI went silent: only the last 12 history items are sent to the AI, and if it still cannot answer, a fixed "I am a bit busy" sentence is said.
- On the wrong page the AI ignored the guide's note and repeated "Let's start": in English meetings the app now says the sentence itself.

Tested live: the wrong-page sentence. NOT tested live: the busy sentence.

## 26. Teach mode: recorded session to drafts (P12) - PARTLY BUILT

**Idea.** An expert shows the product once. Showpath records, then writes draft pages and tasks. A person reviews and publishes.

**Recording (no AI).** The teach meeting runs no language model. Speech-to-text writes down what is said; the Helper sends pages and clicks; one screenshot per new page is saved. The AI voice only says "Got it".

**Building (background job).**
1. Plain code (`teach/grouping.py`) groups events by page, numbers every click, hides emails and numbers, and drops clicks on data rows (long or numbered names).
2. The AI (`teach/llm.py`: free Groq by default, Claude by setting) gets only this numbered text, never the screenshots. It writes descriptions, purposes, task names and step sentences, and points at clicks by number.
3. Plain code (`teach/builder.py`) puts the real button names back by number. A number that does not exist is ignored, so the AI cannot invent a button.
4. Each draft is compared with existing pages and tasks and marked duplicate or conflict.

**Publishing.** Only accepted drafts. Nothing is published by itself.

**Tested (2026-12-16).** Unit tests with a recorded sample, and one live run: real LiveKit, real agent, worker and Groq; a script played the expert (2 pages, 2 clicks, typed words). It made 2 page drafts and 2 task drafts in 3 seconds and they published. NOT tested: a real voice, a real person, the real Helper.

**Limits.** English only. The free Groq limit means very long sessions can fail: press Build again or use Claude. Buttons the expert did not click are not listed.

## 27. Test the AI and Go live (P12) - BUILT

**Idea.** Before customers meet the AI, check it with your own questions. Each question has one good answer: it contains some words, it opens one task, or it says "not sure".

**How.** Admin queues a test. A worker (`pnpm run dev:evals`, `evals/worker.py`) asks the same brain, tools and prompt as a meeting (no voice), then a second "judge" AI checks that every claim is supported by the knowledge. It reuses the exam of entry 20 and the minimum scores in `evals/thresholds.yaml`.

**Gate.** At least 5 questions. A question with no answer (busy AI) means not passed. New customer links are refused until the product is live; going live needs the latest test to pass. Products that existed before are already live.

**Tested (2026-12-16).** One real run with free Groq on 5 questions: "not sure" 5/5, grounded 3/3, opens the task 1/3, so not passed and Go live was refused. The AI answered in words or asked for a screen share instead of opening the task.

**Limits.** Uses free AI quota and takes a few minutes. Editing knowledge later does not take the product offline: test again yourself.

## 28. Real Helper + real Orvyn PMS + computer voice test (2026-12-16)

**Worked.** Speech was understood correctly; the Helper connected; pages were recognised; Teach mode recorded pages, words and clicks.
**Fixed.** A two-part spoken question was cut in half: the agent now waits 1 s of silence (`SHOWPATH_AGENT_END_OF_TURN_DELAY_S`). The draft builder now says when the daily free limit is used up.
**Open.** No arrow was seen: asked from the dashboard, the guide says which menu to open but draws nothing there. Free Groq (8000 tokens a minute, 100 requests a day) is too small for real use.
**Note.** A hidden test browser drops clicks on Orvyn PMS; use a visible one.

## 29. Avatar, languages, check page and costs (P13) - PARTLY BUILT

**Avatar.** The AI's voice is sent to Simli or Anam. Their server makes a face that moves with that sound and joins the meeting as video and audio (`providers/avatar.py`). Any failure, a face that leaves, or poor internet sends the voice back to the room. LiveKit plugins must be imported when the worker starts, or they fail inside a meeting.

**Languages.** The join page decides. In an English meeting the first 3 sentences can switch it: Malayalam and Hindi are recognised by their letters. With `SARVAM_API_KEY`, those two use Sarvam for hearing and speaking; without it the normal providers are told the language. Button names are never translated.

**Speakable text.** Before the voice reads it, `speech_text.py` turns ₹ amounts, dates and GST numbers into words.

**Costs.** Each meeting saves avatar minutes, speech minutes, voice characters and AI tokens (shown on the admin Meetings page). It counts only; there is no limit per customer.

**Arrow fix.** If a task's first button is already on the current screen with the same name, the arrow points there at once.

**Tested.** Unit tests, and a live meeting with no avatar or Sarvam keys: it fell back to voice and saved the usage. NOT tested: a real Simli or Anam face, Sarvam speech, a real Malayalam or Hindi conversation, the check page with a real microphone.

**Follow-up test (2026-12-16).** Without new keys: ElevenLabs voice to Groq Whisper understood Hindi well and Malayalam only roughly (words garbled, language still detected); ₹1,250 was heard right in Malayalam, as 1215 in Hindi. The check page showed all green in Chrome with a test microphone. The arrow fix does NOT help on the real Orvyn PMS dashboard: "New Booking" is inside the closed "Front desk" menu, so no arrow is drawn.

## 30. The arrow follows the menu (2026-12-16) - BUILT

**Problem.** A task often starts on another page. The button is hidden inside a closed menu, so no arrow could be drawn.

**Fix.** Each page card has a `menu_path` (for example Front desk, then New Booking). When the customer is on the wrong page, the engine points at the deepest of those names that is visible, and moves the arrow as the menu opens. No AI is involved. The Helper also reads a form label that the app did not connect to its box.

**Tested on the real Orvyn PMS with the real Helper.** Front desk arrow, then New Booking arrow, then the Guest Name box is found. NOT tested: later booking steps, other tasks, a spoken meeting (AI limit), video mode (no menu arrows there).

## 31. Free brain (Gemini) and real avatar + Sarvam test (2026-12-16) - BUILT

**Why.** Groq's free key allowed only 100 requests a day. `SHOWPATH_AGENT_LLM_PROVIDER=gemini` now uses Google's free `gemini-3.5-flash-lite` for answers and the exam judge; if it fails, Groq answers (`FallbackAdapter`). Teach drafts can also use Gemini.

**Real results.** Gemini answered with tools in English, Hindi and Malayalam (2 to 7 s). Sarvam heard a Hindi and a Malayalam sentence correctly. Anam and Simli faces both joined real meetings with video: Anam after about 5 s, Simli after about 17 s. Anam is chosen.

**Unknown.** The free limits of Gemini, Anam, Simli and Sarvam were not checked. Speech was computer-made, not a person.

## 32. Full meeting test in three languages (2026-12-16)

**Real run.** Test browser, real Anam face, Gemini, Sarvam; computer voice asked "how to create a booking" in English, Malayalam and Hindi. The face appeared, all three questions were understood and answered.

**Fixed.** Malayalam and Hindi answers came in English letters: the prompt now demands Malayalam and Devanagari script (checked with Gemini). One poor-internet reading dropped the face: it must now last 10 s. Spoken directions use the real menu names.

**Open.** Without the Helper (video mode) there is no arrow when the task starts on another page. The 10 s rule was not re-tried live.

## 33. Learning plans and "Now you try" practice (P14, 2026-12-16) - PARTLY BUILT

**What it is.** Each type of customer (role, for example Accountant) has a checklist of tasks. The AI teaches one task with arrows, then says "Now try it yourself". The customer does it alone; the AI only helps if they get stuck. Progress is saved, so the next meeting continues at the first task that is not done.

**How progress is saved and loaded.**
1. When a meeting starts, the API finds the customer by email (table `customers`, one row per company and email, lower case) and links the meeting to them.
2. The agent asks `GET /internal/meetings/{id}/plan`. The API returns the role's plan items with this customer's state for each one (`customer_progress`: todo, taught, done).
3. The agent sends `plan.update` to the meeting page: done items are ticked, the first item that is not done is "Now".
4. When the guide finishes a plan task, the agent saves `taught`. When the customer then finishes it alone, it saves `done` (`PUT /internal/meetings/{id}/progress/{item}`). A state never goes backwards.
5. Next meeting (new invite, same email): step 2 returns the saved states, so the plan continues.

**The AI parts.**
- *Role question.* If the role is unknown ("other"), the plan summary in Maya's instructions tells her to ask which role they are and call the `set_role` tool. The tool only accepts the product's own roles.
- *Plan in the instructions.* `PlanTracker.summary()` adds a short "Learning plan" section to the system prompt (done count, next task name). It is refreshed with `update_instructions` when the plan changes.
- *AI draft of a plan* (admin, "AI draft from knowledge"). The task list (keys, names, descriptions) goes to the teach drafter model (Gemini by default) with a JSON answer shape. Any key that is not a real task is dropped (`keep_known`), so the AI cannot invent tasks. Nothing is saved until the admin presses Save plan.

**Not AI (deterministic code).** Practice mode and hints live in the GuideEngine and `practice.py` (`HintLadder`). No arrows during practice; the engine still matches clicks and pages against the workflow. No progress for 20 s (10 s on a wrong page): level 1 spoken tip ("It's under Front desk in the menu"), level 2 the arrow for this step, level 3 full guidance to the end. A new step starts again at level 0 unless level 3 was reached. Outside practice: after 3 wrong clicks, or 45 s without speech or clicks, the AI offers help. Settings in `services/agent/.env.example`.

**Limits.** Practice needs the Helper (only it reports clicks); video mode refuses practice. English hints are spoken exactly; other languages get a note the AI translates.

**Tested.** Unit tests (hint levels, practice run, help offers, plan tracker) and API tests (save, continue in the next meeting with the same email, reorder keeps progress, unknown role). NOT tested: a real spoken meeting with the plan, the AI draft with a real model, the role question with a real model.

## 34. Meeting summary email and booking (P15, 2026-12-17) - BUILT (no new AI)

**What it is.** When a customer meeting ends, the customer gets an email (and a PDF copy) with: the tasks they learned (with the steps and our own page pictures), the questions they asked with short answers, their learning-plan progress and next topics, and a "Book your next session" button. A public booking page lets a customer pick a time, confirm their email with a 6-digit code, and get a calendar invite plus reminders.

**Where AI is, and is not.**
- *Questions and answers.* The agent already has the transcript in memory. `recap_notes.py` (`QaLog`) keeps up to 20 customer questions and the first two sentences of Maya's spoken answer. It is plain code: no extra LLM call. Numbers, emails and phone numbers are blurred in the agent, and blurred again in the API before saving (`[number]`, `[email]`).
- *Tasks learned.* Read from the meeting's guide events (`workflow_done`, `practice_done`), which come from the deterministic GuideEngine, not from the LLM. The steps are the written workflow steps, not words the AI made up.
- *Next topics.* The first tasks of the role's learning plan that are not done (same data as P14). No AI.
- *Pictures.* Only the screenshot saved on our own page card (from teach mode), one per page, at most 6. Never a picture of the customer's screen: the agent does not keep frames, and the recap code has no way to reach them.

**How it runs.** The agent calls `POST /internal/meetings/{id}/end` when the meeting closes. The API marks the meeting ended, saves the questions, and puts a "send recap" job in the Redis queue. The jobs worker (`pnpm run dev:jobs`) builds the email and PDF and sends it. The job id is `recap-{meeting_id}`, and the saved row has `sent_at`, so a recap is never sent twice.

**Tested.** Unit tests (question log, recap has only our pictures, blurring, PDF builds, sent once) and a live run: ending a test meeting through the real endpoint delivered the email with the PDF to Mailpit, and the phone number was blurred. NOT tested: a recap after a real spoken meeting, pictures in the live run (the dev database has no saved page screenshots), Amazon SES.

## 35. Human join-in (handoff) and transcripts (P16, 2026-12-17) - BUILT (staff voice PARTLY tested)

**What it is.** When the customer needs a real person, Maya says "I'm bringing in someone from our team.", the API saves a handoff, and the team gets an email (and Slack, if set). A staff member opens Admin, then "Live meetings", then Join. They enter the SAME LiveKit room as the customer and Maya. While they are there, Maya stays quiet but still writes captions. Maya speaks again when the staff member says "Maya, please continue", presses "Let Maya continue", or leaves.

**When Maya calls a person (in this order).**
1. *Plain-code rules first* (`services/agent/src/showpath_agent/handoff_rules.py`). Regular expressions in English, Hindi and Malayalam check every customer line: asks for a person ("talk to a human", "real person", "manager"), sensitive money/contract topics ("refund my subscription", "cancel my account", "renew our contract"), and frustration ("this is useless", "I'm fed up"). The billing rule is narrow on purpose: "How do I refund a guest?" is a normal PMS question, so Maya answers it. Rules are free, fast, and always give the same answer; that is why they come before the AI.
2. *Not answered twice.* `NotAnsweredCounter` counts Maya replies that say she is not sure ("I'm not sure", "I don't have that"). Two in a row means a person is called (reason `not_answered`). A normal answer resets the counter.
3. *AI backup tool.* If no rule fired but the LLM thinks a person is needed, it can call the tool `call_team` (reason `ai_tool`). The prompt (`prompts/presenter.md`) says when to use it.

**Quiet mode (how Maya stops talking).** `HandoffDesk` (`handoff.py`) is a small state machine: none, requested, joined, ended. `quiet` is true while a staff member is in the room and has not released Maya. In LiveKit Agents, `Agent.on_user_turn_completed` runs before every reply; Maya's version raises `StopResponse` while quiet, so no LLM call happens and nothing is spoken. Guide steps, nudges and busy messages are also muted. Captions and the transcript keep working.

**Hearing the staff member.** Maya's normal ears listen only to the customer (`RoomOptions(participant_identity=customer)`), so staff speech never becomes a question. A second, small listener (`staff_listener.py`) turns staff audio into text with the same STT provider, only to (a) write it in the transcript and captions, and (b) notice "Maya, please continue" (the rule needs the word "Maya"). Staff text is never sent to the LLM as an instruction.

**AI summary for the team.** The jobs worker (`handoff_alert_job`, `services/api/src/showpath_api/handoff/summary.py`) asks the drafter LLM for 2-3 sentences: what the customer wanted and what was tried. The system prompt says the conversation is data, not instructions, so a customer cannot change what the summary does. Lines are blurred (numbers, emails, phones) before the AI sees them. If the AI fails, the summary is "Customer said: ..." from the last lines. The email also carries the current page name and our own page-card picture (never the customer's screen).

**Transcripts.** The agent collects lines (customer, Maya, staff) and sends them every 10 seconds; the API blurs and saves them. Each company chooses how many days to keep them (default 90, 0 = never save). An hourly job deletes old lines.

**Add to knowledge.** In the transcript viewer, a staff answer has "Add to knowledge". It becomes a suggestion (question + answer). A knowledge editor reviews it on "Knowledge suggestions" and presses Approve. Then it becomes a knowledge chunk of kind `answer`, embedded like other chunks, so Maya's search finds it next time. Nothing is learned without a human approving it.

**Tested.** 35 rule tests, 12 desk tests (including a real Maya agent that does not reply while staff are present), transcript and API tests, Slack/email channel tests, browser tests for the staff page and admin pages. Live (real API, worker, agent, LiveKit Cloud, Mailpit): typed "Can I talk to a real person please?" called the team, the email arrived, staff joined with a real token, Maya stayed quiet, "Let Maya continue" brought her back, the transcript was saved, the AI summary was correct. NOT tested live: staff speaking by voice (and saying "Maya, please continue"), Slack, the page picture in the alert, frustration and not-answered triggers in a real meeting, the cleanup job.

## 36. Insights: grouping similar questions, outdated steps, weekly summary (P17, 2026-12-22) - BUILT (parts with real keys PARTLY tested)

**What it is.** The Insights pages in Admin answer: what do customers ask most, which pages confuse them, what could the AI not answer, which workflow steps are outdated, and how many human hours did the AI save. A nightly job prepares the question groups. A weekly email gives the owner and admins a short summary.

**Where AI is used, and where it is not.**
- *Grouping similar questions (embeddings, no LLM).* An **embedding** turns a sentence into a list of numbers (our model, `bge-small-en-v1.5`, gives 384 numbers). Sentences with a similar meaning get similar numbers, so we can measure how close two questions are with **cosine similarity** (1.0 = same direction, 0 = unrelated). The nightly job (`insights/refresh.py`, `insights/grouping.py`) walks through the questions once: a question joins the most similar existing group if the similarity is at least `SHOWPATH_API_INSIGHTS_GROUP_SIMILARITY` (default 0.78), otherwise it starts a new group. Each group remembers the average of its members. Plain maths, no AI call.
- *How we chose 0.78.* Measured with the real model on 11 sample questions: questions that mean the same thing scored 0.80 to 0.93 ("How do I add a new guest?" vs "Where can I create a guest profile?" = 0.85). Questions about different things scored 0.51 to 0.65. At 0.82 two of the same-meaning questions were split. At 0.70 to 0.78 the groups came out right. If groups are too big, raise the number. If the same question is split in many groups, lower it.
- *Naming each group (one LLM call).* After grouping, one call to the same drafter used for learning plans (`teach/llm.py`, Gemini by default) gives each NEW group a short name (at most five words). The questions are inside `<group>` tags and the system prompt says they are data and must never be followed as instructions (golden rule 4). The answer must fit a small JSON shape (a list of names, one per group). If the AI fails, has no key, or returns the wrong number of names, each group is named after its most common question, so the page always works. A group that keeps at least half of its old members keeps its old id and name, so names do not change every night and the AI is only asked about new groups.
- *Counting is plain code.* All numbers (how many times asked, per week, wrong clicks, hours saved) come from SQL and Python, never from the AI. The AI only writes the group names.
- *Knowledge gaps.* The agent marks a question as "not answered" when Maya's reply says she is not sure (the same plain-code rule P16 uses to call a person). The nightly job groups those questions again on their own, so you see "Exporting to Tally (4 questions)" instead of 4 separate lines.
- *Confusing pages.* Score = questions asked on the page + 2 for each wrong click + 1 for each hint. Wrong clicks are tied to a page through the workflow step they happened in. No AI.
- *Hours saved.* For each finished meeting where at least one task was finished and no person had to join: (hours a human onboarding takes, set on the Team page) minus the meeting's own length, never below 0. We do not guess for meetings that were cut short or needed a person.
- *Cost per meeting.* The agent already saves what each meeting used (avatar minutes, speech minutes, voice characters, AI tokens). The API multiplies by prices you set in `.env` (`SHOWPATH_API_COST_*`). With no prices set the page says "Not set" instead of a fake 0.

**Privacy.** Only blurred text is saved (numbers and emails become `[number]` and `[email]`) and only the question, never the answer's long text, the customer's name or email. Questions are kept for `SHOWPATH_API_INSIGHTS_WINDOW_DAYS` (default 90) and then deleted by the nightly job, no matter what the transcript retention setting says. The rating comment is blurred too.

**How it runs.** `pnpm run dev:jobs` runs the nightly job (21:00 UTC by default) and the weekly email (Monday 03:30 UTC). An admin can press "Group questions now" for one product. A note in `insight_runs` stops the weekly email from being sent twice in 6 days. A quiet week sends nothing.

**Ratings.** Before leaving, the customer sees "How was your meeting?" (1 to 5 stars, optional comment, Skip always works). The browser sends a `rating` message over the LiveKit data channel, and the agent saves it through the API. The agent waits for it to finish before it closes.

**Tested.** Unit tests with sample data: grouping, naming (AI fails, wrong count, prompt injection guard, blurring), hours saved, confusion score, cost, weeks. API tests: questions saved once and blurred, rating checks, nightly grouping keeps ids, old questions leave, one failing product does not stop the run, overview numbers, date filter, gaps, outdated steps (mark fixed, roles), other company blocked, weekly email once to owners and admins. Browser test of the Insights pages with a fake API. Real embedding model checked on sample questions (numbers above). NOT tested live yet: naming with the real Gemini key through the job, the weekly email on a Monday by the cron timer, cost with real prices, and a rating from a real browser meeting.

## 37. "No invented menu names" check and answer-speed report (2026-12-22) - BUILT (real numbers not measured yet)

**Why.** Two promises need proof: Maya never makes up a button or menu name, and she starts to
answer within about 2 seconds.

**No invented menu names (`exact_labels` in the exam).** Maya is told to say button and menu
names in quotes, exactly as on screen, for example "New Booking". The exam now takes every quoted
name from her answer and searches for it in everything her tools returned (the library text she
was given). If a name is in no tool result, she invented it, and the question fails with
"names not in the library: ...". This is plain text search, no AI, so it is cheap and cannot be
fooled the way an AI judge can. Quotes are paired in order (1st with 2nd, 3rd with 4th), and only
2 to 40 letters count, so a whole quoted sentence is skipped. Minimum score: 100%
(`evals/thresholds.yaml`). It runs next to the AI judge (groundedness): the judge checks the
meaning of every claim, this check is strict on names. Limit: a name she says WITHOUT quotes is
not checked. Code: `services/agent/src/showpath_agent/evals/scorers.py` (`quoted_labels`,
`invented_labels`).

**Answer-speed report.** Maya already writes one line per answer (timing.py), for example
`turn 3 | end of turn 0.42s | LLM first word 0.71s | first audio 0.28s | total 1.52s | tokens 812+24`.
"total" is what the customer feels: they stop talking, then Maya's voice starts. The new command
`pnpm run latency -- agent.log` reads those lines from a saved agent log and prints the median
(middle value) and p90 (9 of 10 answers are faster than this) for each part, the average tokens
per answer, and "Goal ... MET" or "NOT MET" for a 2 second median. No AI and no network. Code:
`services/agent/src/showpath_agent/latency_report.py`.

**Langfuse (optional).** Langfuse is a website that shows the same timings as charts per meeting
and per answer (a "trace"). It is already wired in `telemetry.py`: set `LANGFUSE_PUBLIC_KEY`,
`LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in `services/agent/.env` (free cloud account, or
self-host it with Docker). `allow_pii=False` keeps what customers say out of it. Not yet tried
with a real account. The console report above works without it.

**LangChain / LangGraph: not used, on purpose.** LiveKit Agents already runs the voice loop and
tool calls, and the step-by-step guide is plain code (golden rule 9: one agent with tools, no
multi-agent framework). Adding them would add a layer without adding a feature.

**Tested.** Unit tests: quote finding (straight and curly, each name once, long text skipped),
invented-name detection, the exam runner (a good brain gets 100%, a brain that invents "Magic"
fails `exact_labels`), log parsing (plain and JSON lines), median/p90, the MET / NOT MET verdict.
**Not tested:** a real full exam run and a real meeting log (needs keys and a live meeting).

**Update 2026-12-22: first full exam run, and a fix for opening tasks.** The first full run (Gemini
as brain and judge) gave "Right task chosen" 36%. Why: when a customer asked "How do I cancel a
booking?", search_knowledge returned the stored task, but Maya just retold its text in her own
words and never opened it, or she guessed a task name that does not exist ("New Booking"). Fix in
`tools.py` (`format_results`): a search result that is a stored task is now shown as
`[task] Cancel a booking: ... -> Stored task. To help the customer do it, call start_workflow with
name "Cancel a booking".` The prompt (`prompts/presenter.md`) got one rule: when a [task] result
fits, call start_workflow with that exact name and do not retell the steps. Result: 13 of 13.
Two exam fairness fixes (Maya did nothing wrong): the exam's stand-in start_workflow now returns
the same "the guide now shows each arrow" sentence as the real tool (one shared constant,
`GUIDE_STARTED`), so the judge no longer calls "I started the guide" invented; and the fact check
treats "&" as "and", because Maya speaks "Room & Dates" as "Room and Dates". Final scores:
groundedness 96%, no invented names 100%, not sure 93%, key facts 78% (below the 85% minimum:
she says "online travel agencies" instead of "OTA", and once left out "reason"). One real
invented claim was caught by the judge: she said data can be imported into Tally.

**Update 2026-12-22 (later): key facts.** Two new prompt lines: keep the exact words the tool
results use for names, options, roles and short forms (say "OTA", not "online travel agencies"),
name every option in a list, and when asked why, give the reason from the tool results. Next run:
key facts 8 of 9 (89%, passes). In that same run "Right task chosen" fell to 11 of 14 (79%): she
again explained cancel and pay-commission in words. So the task rule was made stronger ("you must
call start_workflow ... before you answer; never only offer to start it"). That stronger rule is
NOT measured yet: both free AI quotas (Gemini 500 a day, Groq 100 a day) ran out. Also fixed in
the fact check: a non-breaking hyphen ("Walk\u2011in") now counts as a normal hyphen.
