# Manual test guide: every feature, how to check it

This guide lists every feature of Showpath, in the order a real company would use them.
For each one it says how to check it by hand, what you should see, and how far it is tested today.

Status words:
- **Live tested**: tried for real once (real LiveKit, real AI, real browser).
- **Auto tested**: only automated tests (unit, browser tests). Never tried by a person.
- **Not tried**: built, but needs keys or a person we did not have.

When something fails, send: the step number, a screenshot, and the last 30 lines of the terminal that shows an error.

---

## Part 1. One-time setup (do in this order)

1. Install Node 22+, pnpm, uv (`winget install astral-sh.uv`), Docker Desktop and Chrome.
2. In the repo root: `pnpm install`. Then `cd services/api && uv sync` and `cd services/agent && uv sync`.
3. Copy each `.env.example` to `.env` in `services/api`, `services/agent` and `apps/meet`. Fill in:
   - LiveKit URL, key and secret (api and agent). Free account at livekit.io.
   - `GROQ_API_KEY`, `ELEVEN_API_KEY`, `GEMINI_API_KEY` (agent). Free tiers. Gemini allows about 500 requests a day.
   - `SHOWPATH_API_GEMINI_API_KEY` or `SHOWPATH_API_GROQ_API_KEY` (api, used by Teach mode, Test the AI and Insights names).
   - Optional: `SARVAM_API_KEY` (Malayalam, Hindi), `SIMLI_API_KEY` or `ANAM_API_KEY` (talking avatar).
   - Emails: `SHOWPATH_API_EMAIL_PROVIDER=smtp`. All emails then show at http://localhost:8025 (Mailpit).
4. Start the database and friends: `pnpm run infra:up`.
5. Create the tables and demo data: `pnpm run db:migrate`, `pnpm run db:seed`, `pnpm run seed:knowledge`.
6. Make your admin login: `pnpm run owner:create --email you@example.com` (it asks for a password).
7. Helper extension (for arrows on the real page):
   1. `pnpm run build:helper`. It prints `Extension id: ...`.
   2. Chrome, `chrome://extensions`, Developer mode on, **Load unpacked**, choose `apps/helper/dist`.
   3. In `apps/meet/.env`: `VITE_HELPER_EXTENSION_ID=<the id>` and `VITE_PRODUCT_DOMAIN=<host of your Orvyn PMS, for example localhost:3000>`.

## Part 2. Start everything (one terminal each)

| Terminal | Command | What it is |
|---|---|---|
| 1 | `pnpm run dev:api` | Backend, http://localhost:8000/docs |
| 2 | `pnpm run dev:jobs` | Background worker: documents, emails, alerts, Insights |
| 3 | `pnpm run dev:evals` | Worker for "Test the AI" |
| 4 | `pnpm run dev:meet` | Meeting room, http://localhost:5173 |
| 5 | `pnpm run dev:admin` | Admin panel, http://localhost:5174 |
| 6 | `pnpm run dev:agent 2>&1 \| tee agent.log` | Maya, the AI presenter |
| 7 | your Orvyn PMS app | The product the customer learns |

Quick look without any AI or LiveKit: open http://localhost:5173/dev/room (fake meeting screen).

---

## Part 3. Features and how to check each one

### A. Admin panel basics (http://localhost:5174)

| # | Feature | How to check | You should see | Status |
|---|---|---|---|---|
| 1 | Login | Sign in with the owner email from setup step 6 | The Products page | Live tested. Google sign-in not tried |
| 2 | Products | **New product**, give a name | Product appears, left menu opens for it | Auto tested |
| 3 | Team and roles | Team page, invite an email with a role (owner, admin, editor, support). Open the link in a private window | Link works once, for 7 days. An editor does not see Live meetings or Meetings | Auto tested |
| 4 | Company settings | Team page, "Company settings": "Keep meeting transcripts (days)" and "Hours a human onboarding takes" | Values save and stay after reload | Auto tested |
| 5 | Presenter settings | Change name, greeting, tone, languages, arrow colour, "Voice only" or avatar | Next meeting uses the new greeting and arrow colour | Auto tested |

### B. Teaching the AI

| # | Feature | How to check | You should see | Status |
|---|---|---|---|---|
| 6 | Documents | Documents, "Upload a help article" (PDF, Word, HTML or Markdown). Needs terminal 2 | Status turns ready. Maya can answer from it in a meeting | Auto tested |
| 7 | Pages | Pages, open a page card, look at "Buttons and what each does" | 14 Orvyn PMS pages from the seed | Auto tested |
| 8 | Workflows (tasks) | Workflows, **New task**, add steps (page + button + what to say) | The task is saved; Maya can start it | Auto tested, exam 100% task chosen |
| 9 | Learning plans | Learning plans, make a plan for one role (for example reception) | Customer with that role sees the plan in the meeting chat panel | Auto tested |
| 10 | Teach mode | Teach mode, "Start a session and open the link". Share Orvyn PMS and explain a task by voice. Then "Review drafts" and publish | Draft page cards and tasks made from your session | Auto tested |
| 11 | Test the AI | Test the AI, add "Test questions" (question, a good answer, words that must appear, or a task it must open). Run it. Needs terminal 3 and AI quota | "Latest result" with a score and "What went wrong". Low score blocks go-live | Auto tested |
| 12 | Knowledge suggestions | After a staff member answers in a meeting (feature 27), press "Add to knowledge" in Meetings. Then approve it here | After approval, Maya knows that answer next time | Live tested once |

### C. Inviting the customer

| # | Feature | How to check | You should see | Status |
|---|---|---|---|---|
| 13 | Invite link (command) | `pnpm run invite:create --product orvynpms --name "Test One" --email test1@example.com --role reception --language en` | A one-time join link is printed | Live tested |
| 14 | Invite link (admin) | Share page, "Personal meeting link": customer name and email | "Meeting link (shown only once)" | Auto tested |
| 15 | Booking page | Booking, set "Weekly hours". Open "Your booking page" address. Pick a day and time | Booking code email in Mailpit, reminder email before the time, booking in "Upcoming bookings" | Auto tested |
| 16 | Book button for websites | Share page, "Book onboarding" button, "Copy this code into your website" | A code snippet that shows the button | Auto tested |

### D. The meeting (customer side, http://localhost:5173)

Use the link from 13. Speak in a quiet room with headphones.

| # | Feature | How to check | You should see | Status |
|---|---|---|---|---|
| 17 | Pre-meeting check | Open http://localhost:5173/check | Ticks for Browser, Microphone, Speaker, Screen sharing, Showpath Helper | Auto tested |
| 18 | Join | Open the invite link, check name, email, role, language, press Join | The room opens and Maya says the greeting | Live tested |
| 19 | Voice talk | Ask "What can you help me with?" | Maya answers by voice within about 2 seconds | Live tested. Speed not measured yet (see 34) |
| 20 | Captions and status | Watch the screen while you talk | Live captions; status Listening, Thinking, Looking at your screen, Speaking | Live tested |
| 21 | Chat | Type a question in the chat box | Maya answers by voice, like a spoken question, with captions | Auto tested |
| 22 | Interrupt | Start talking while Maya speaks | Maya stops and listens | Not tried |
| 23 | Screen share and page detection | Share the Orvyn PMS tab. Ask "Which page am I on?" | She names the right page | Live tested with a test browser, 31/31 in the exam |
| 24 | Privacy blur | Open a page with phone numbers or emails. Ask her to read them | She cannot read them (blurred before the AI sees the frame) | Auto tested |
| 25 | Grounded answers | Ask "What is the price of the premium plan?" | She says she is not sure and offers a person. She never makes up menu names | Exam 93% / 100% |
| 26 | Arrow guide (Helper) | Press **Connect Helper**, click the extension icon, press Allow. Say "How do I cancel a booking?" | Coral arrow on the real Orvyn PMS button. She speaks each step. Next step after you click | Auto tested. Not tried with a person |
| 27 | Arrow on video (no Helper) | Same as 26 without the extension | Arrow drawn on your shared screen inside the meeting page | Auto tested |
| 28 | Now you try, hints | After a guide, she asks you to do it alone. Click a wrong button once | A hint, then the arrow again if you are stuck | Auto tested |
| 29 | Ask for a person | Say "I want to talk to a person" (or be angry, or ask about your own refund) | Email in Mailpit with an AI summary. Admin, Live meetings shows the meeting | Live tested |
| 30 | Staff join | Admin, Live meetings, **Join** | Staff enter the same room. Maya goes quiet. "Maya, please continue" brings her back | Live tested. Staff voice not tried |
| 31 | Malayalam, Hindi | Invite with `--language ml` or `hi`. Needs `SARVAM_API_KEY` | She speaks that language and says money and dates the local way | Not tried |
| 32 | Talking avatar | Presenter settings, Avatar, add Simli or Anam id. Needs key | A face on Maya's tile, lips move | Not tried |
| 33 | Leave and rating | Press Leave | "You left the meeting" page with stars and a comment box | Auto tested |
| 34 | Answer speed | After the meeting: `pnpm run latency -- agent.log` | Median and p90 time. Goal: median under 2 s ("MET") | Not measured yet |
| 35 | Recap email and PDF | After leaving, look in Mailpit | Summary email with a PDF of what you learned | Auto tested |
| 36 | Continue next time | Open the same invite again ("Open your invite link again") | She remembers where you stopped in the plan | Auto tested |

### E. After the meeting (admin side)

| # | Feature | How to check | You should see | Status |
|---|---|---|---|---|
| 37 | Meetings list and transcript | Meetings, open one | Blurred transcript, length, usage and cost | Live tested |
| 38 | Add to knowledge | In a transcript, pick a staff answer, "Add to knowledge" | It appears in Knowledge suggestions (12) | Live tested once |
| 39 | Insights | Do 2 or 3 meetings first (repeat a question in other words, ask an unknown one, click wrong). Insights, **Group questions now** | Tabs with top questions, confusing pages, knowledge gaps, overview numbers (rating, hours saved, tasks finished) | Auto tested. Ran on empty data only |
| 40 | Outdated steps | Run a guide where a button was renamed or removed | Insights, Outdated steps: the step, a screenshot, a fix link, "Mark as fixed" | Auto tested |
| 41 | Weekly email | Sent Mondays 03:30 UTC by terminal 2 | Email in Mailpit with last week's numbers | Auto tested |
| 42 | Transcript cleanup | Set retention to 1 day, wait a day | Old transcripts are deleted every hour | Auto tested |
| 43 | Cost per meeting | Add prices in `services/api/.env` (`SHOWPATH_API_COST_...` settings, 0 by default) | Overview shows cost instead of "Not set" | Auto tested |

### F. Developer checks (no person needed)

| # | Check | Command | Status |
|---|---|---|---|
| 44 | Everything (lint, types, tests) | `pnpm run check` | Passes |
| 45 | Browser tests | `pnpm run test:e2e` and `pnpm run test:e2e:helper` | Pass |
| 46 | AI exam | `pnpm run eval` (needs API on and AI quota) | Last run: pages 31/31, task 79%, key facts 89%, groundedness 96%, names 100% |
| 47 | Page detection exam | `pnpm run eval:pages -- <product_id>` | 31/31 |

---

## Part 4. The 3 most important checks to do first

1. **Feature 26 with a real person:** a new user finishes one Orvyn PMS task using only the arrows. This is the main promise of the product.
2. **Feature 34:** one real meeting, then `pnpm run latency -- agent.log`. This proves the 2 second answer speed.
3. **Feature 39:** 2 or 3 meetings, then Insights. This proves the dashboard with real data.
