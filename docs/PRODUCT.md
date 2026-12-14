# Showpath — Product

## Problem
Every time a SaaS company gets a new customer, a person sits in a Google Meet call and explains the
product: what each page, tab and button does, and how to do tasks. New users are lost in big dashboards.

## Solution
The company teaches Showpath its product once. Then an AI presenter with a human-like face sits in the
onboarding meeting instead of a person. The customer shares their screen; the AI sees the page, explains
by voice in the customer's language, and shows an arrow on the exact button to click, step by step.

## Users
- **Customer** (e.g. Ravi, new Orvyn PMS user): joins, shares screen, asks, follows arrows, practises.
- **Company admin**: adds product, teaches the AI, sets the presenter, reads insights.
- **Support person**: joins a meeting when the AI needs help; adds answers to knowledge.
- **Business owner**: sees confusion points and time saved.

## One meeting (happy path)
1. Customer opens meeting link → pre-meeting check → sees AI presenter "Maya".
2. Maya asks the role (accountant/admin/sales) → loads learning plan.
3. Customer shares the product tab (Helper extension connects).
4. "How do I create an invoice?" → AI detects current page, loads workflow.
5. Arrow on "Sales" + voice "Click Sales on the left" → user clicks → next step … until done.
6. Wrong click → AI explains and guides back.
7. "Now you try" → user repeats alone, AI only hints when stuck.
8. Unknown question → AI calls a human who joins the same room.
9. Meeting ends → recap email/PDF; progress saved for next time.

## Features (60) — grouped
**In meeting:** join by link, human-like avatar, voice conversation with interruptions, chat, screen share,
arrow on real screen (Helper/product script), arrow on video (fallback), step-by-step guidance,
wrong-click correction, explain this page, field explainer, now-you-try mode, role-based plan,
continue next time, own language (EN/ML/HI), ask for a human, captions, recap, booking, rating.
**AI abilities:** page detection, screen understanding, button finder, grounded answers, workflow guidance,
conversation memory, progress tracking, stuck detection, privacy blur, point-only safety.
**Teaching the AI:** add product, upload documents, Teach mode (record one expert session → page cards +
workflows), auto page explorer (optional), page card editor, workflow editor, role plan builder,
test the AI (eval score gate), outdated step alert, knowledge per release.
**Presenter & branding:** avatar, voice & tone, branding & arrow colour, booking page & calendar.
**Support:** live meetings view, join any meeting, handoff alert with summary, transcripts, add answer to knowledge.
**Insights:** top questions, confusing pages, missing knowledge, plan progress, meeting stats & time saved.
**Platform:** Helper extension, product script, multi-company/multi-product, team roles.
**Trust:** privacy controls (consent, retention, delete), open source & swappable providers.
**Extra:** pre-meeting check, voice-only mode, "Show me" deep links, group onboarding, proactive tips,
quiz & certificate, CRM/helpdesk sync, auto tutorial videos, (later) desktop helper, usage meter.

## Out of scope (for now)
Desktop (non-web) software, mobile browsers (no screen share), AI clicking for the user.
