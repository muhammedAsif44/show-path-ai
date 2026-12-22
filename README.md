# Showpath

**An AI onboarding meeting for SaaS products.** A new customer joins a meeting, shares their
screen, and an AI presenter called Maya answers their questions by voice and shows an **arrow on
the real page** of their own app. The customer does each step themselves, so they actually learn
the product. When Maya cannot help, a person from the team joins the same meeting.

Open source (Apache-2.0) and self-hostable. First product taught: Orvyn PMS (hotel software).

> Demo video and hosted demo: coming soon.

## Why point-only

Most "AI demo agents" click inside the customer's app for them. Showpath never does.

- **Safe:** the AI has no way to click, type or change anything. A trick sentence on the screen cannot make it delete a booking.
- **Real learning:** the customer's own hands do the task, on their own data, not in a sandbox.
- **Trust:** companies with strict data rules can run it on their own servers.

## How a meeting works

```mermaid
flowchart LR
  C[Customer browser<br/>apps/meet] <-- voice, video, screen --> LK[(LiveKit room)]
  LK <--> A[Maya agent<br/>services/agent]
  A -- questions, page, steps --> API[API + Postgres<br/>services/api]
  A -- "point at New Booking" --> H[Helper extension<br/>apps/helper]
  H -- arrow on the real page --> C
  S[Team member<br/>apps/admin] -- joins when asked --> LK
```

1. The customer opens a one-time join link and shares their screen.
2. Maya listens (speech to text), thinks (LLM with tools) and speaks (text to speech), optionally with a talking face.
3. She knows which page is on screen (Helper page snapshot, or a blurred screenshot to a vision model) and answers only from the product's knowledge.
4. For a task like "create a booking", a plain-code step machine (GuideEngine) shows one arrow per step and waits for the customer's click.
5. Then "Now you try": the customer repeats it alone, with hints only if stuck.
6. Afterwards: a summary email with a PDF, a learning plan that continues next time, and Insights for the company.

## What is built

| Area | What it does |
|---|---|
| Meeting | LiveKit room, voice talk, captions, avatar (Simli / Anam), English, Malayalam and Hindi |
| Eyes | Page detection, privacy blur before any AI sees a picture, frames only on change |
| Arrows | Chrome extension (Manifest V3) draws the arrow; video arrow fallback without it |
| Knowledge | Document upload, hybrid search (vector + keyword), page cards, workflows |
| Teach mode | An expert shows a task once; it becomes page cards and a workflow draft |
| Learning | Plans per role, saved progress, "Now you try" practice |
| Handoff | Calls a person on request, after two "not sure" answers, or when the customer is upset; staff join the same room |
| Insights | Top questions grouped by meaning, confusing pages, knowledge gaps, outdated steps, hours saved, ratings, weekly email |
| Admin | Companies, roles, products, presenter, editors, AI test and go-live gate |

## Numbers so far

| Measure | Result | Notes |
|---|---|---|
| Page detection | 31 of 31 screenshots (100%) | full exam 2026-12-22 |
| Right task opened | 13 of 13 (100%) | `pnpm run eval` writes the full report to `evals/reports/` (kept local) |
| Groundedness (AI judge) | 22 of 23 (96%) | one invented claim (Tally import) |
| No invented menu names | 24 of 24 (100%) | plain check, no AI |
| Says "not sure" correctly | 28 of 30 (93%) | |
| Key facts in the answer | 7 of 9 (78%) | below the 85% minimum, still to improve |
| Exact task buttons | 12 of 12 | plain check, no AI |
| Reply starts within 2 s | not measured yet | `pnpm run latency -- agent.log` after a real meeting |

Brain and judge: Gemini (free tier). A latency measurement from a real meeting is the next step.

## Quick start

Needs Node 22+, pnpm, uv and Docker.

```bash
pnpm install && pnpm run infra:up
pnpm run db:migrate && pnpm run db:seed
pnpm run dev:api   # then, in other terminals: pnpm run dev:meet, pnpm run dev:admin, pnpm run dev:agent
```

See the meeting screen without any AI keys: run `pnpm run dev:meet` and open
http://localhost:5173/dev/room. Full setup: [GETTING_STARTED.md](GETTING_STARTED.md). Every
command: the "Commands" section of [CLAUDE.md](CLAUDE.md).

## Engineering

- Monorepo: React + TypeScript apps, Python services (FastAPI, SQLAlchemy async, LiveKit Agents).
- One typed message protocol (JSON Schema to Pydantic and Zod) shared by every part.
- Multi-tenant with PostgreSQL Row-Level Security on every company table.
- Every AI provider (LLM, speech, voice, avatar, embeddings, vision) behind an interface and config.
- Evals with minimum scores before a product goes live; CI runs lint, type checks and tests on every push.

## Docs

- [Product](docs/PRODUCT.md), [Architecture](docs/ARCHITECTURE.md), [Protocol](docs/PROTOCOL.md)
- [Security and privacy](docs/SECURITY.md), [Decisions](docs/DECISIONS.md), [Roadmap](docs/ROADMAP.md)
- [AI notes](docs/AI_NOTES.md): every AI part explained in plain English
- [Manual test guide](docs/MANUAL_TEST_GUIDE.md): every feature and how to check it by hand

## License

Apache License 2.0. See [LICENSE](LICENSE).
