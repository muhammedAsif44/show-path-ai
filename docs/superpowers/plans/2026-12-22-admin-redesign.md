# Admin Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Modern, consistent admin panel on Radix UI + lucide icons, same pages, flows, labels and URLs.

**Architecture:** Restyle the shared kit in `apps/admin/src/components/ui.tsx` (same exports and props, so
pages keep working), add a few Radix-based parts next to it, rebuild `Layout.tsx` (grouped sidebar,
product dropdown, phone drawer), then give each page a description line and swap `confirm()` for a dialog.

**Tech Stack:** React 19, Tailwind 4, `radix-ui` ^1.8.4, `lucide-react` ^1.89.0, `clsx` + `tailwind-merge` (same versions as apps/meet), vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-22-admin-redesign-design.md`

## Global Constraints
- Brand: violet #5B47FB, ink #14122B, coral #FF6B4A, mint #14B88F, canvas #F7F6FD, Poppins. Text on coral or mint uses ink, or coral-text #B83A1C / mint-text #0B6E55.
- No change to API calls, routes, data, page flows, visible labels or accessible names (tests, docs/MANUAL_TEST_GUIDE.md rely on them).
- Form selects stay native `<select>` (e2e uses `selectOption`). Insights section switcher stays `button`s.
- `Saved` stays an inline `role="status"` (e2e filters status by "Saved"); no global toast region.
- WCAG AA, visible focus ring, targets >= 44 px, `motion-reduce:` respected. No emoji icons, no gradients.

## Review Focus
- Role filters stay as today: support does not see Teach mode; editor does not see Share, Booking, Live meetings, Meetings. Layout test pins this.
- Delete dialog: Cancel or Escape must not delete; confirm deletes once. ConfirmButton test pins this.
- Phone width (375 px): sidebar hidden behind a Menu button, drawer closes after choosing a page. Layout test pins close-on-navigate.
- No products yet: sidebar shows only Products (and Team for managers), no empty dropdown. Layout test pins this.
- Long product or company names must wrap or truncate with a title, not break the sidebar.

---

### Task 1: Foundation (deps, tokens, kit)

**Files:**
- Modify: `apps/admin/package.json` (add `radix-ui`, `lucide-react`, `clsx`, `tailwind-merge`)
- Create: `apps/admin/src/lib/cn.ts`
- Modify: `apps/admin/src/index.css`, `apps/admin/src/components/ui.tsx`
- Test: `apps/admin/tests/ui.test.tsx`

**Interfaces (Produces):**
- `cn(...inputs: ClassValue[]): string`
- `Button` gains `size?: 'md' | 'sm'` and `variant` adds `'ghost'`; existing props unchanged.
- `Title({ text, description?, children })` (description = one grey line under the h1).
- `Panel({ title?, children })`, `Empty({ title, hint, icon?, children? })` (children = action).
- `Badge({ tone: 'neutral' | 'primary' | 'success' | 'warning' | 'danger', children })`.
- `ConfirmButton({ label, title, description, confirmLabel = 'Delete', onConfirm, disabled? })`: a danger Button that opens a Radix AlertDialog.
- `Loaded` shows a 3-line skeleton with `role="status"` and text "Loading…" for screen readers.

- [ ] Step 1: `pnpm --filter @showpath/admin add radix-ui@^1.8.4 lucide-react@^1.89.0 clsx@^2.1.1 tailwind-merge@^3.7.3`
- [ ] Step 2: failing tests in `tests/ui.test.tsx`: `confirm button deletes only after confirming` (click label opens dialog with title text; Cancel: onConfirm not called; open again, click confirmLabel: called once); `title shows description`; `badge renders text`.
- [ ] Step 3: run `pnpm --filter @showpath/admin test` and see them fail.
- [ ] Step 4: implement tokens (surface, border, muted text #5E5B78, primary-soft #ECE9FF, coral-text, mint-text, shadows) and the kit.
- [ ] Step 5: tests, lint, typecheck pass; commit.

### Task 2: Layout (sidebar, product switcher, drawer)

**Files:** Modify `apps/admin/src/components/Layout.tsx`; Test `apps/admin/tests/layout.test.tsx`.

**Interfaces:** Consumes kit from Task 1. Keeps `useCtx`, `Ctx`, `isManager` exports.

- Groups and icons: Set up Maya (Presenter settings `UserRound`, Teach mode `GraduationCap`, Test the AI `ClipboardCheck`); Knowledge (Documents `FileText`, Pages `PanelsTopLeft`, Workflows `Route`, Learning plans `ListChecks`, Knowledge suggestions `Lightbulb`); Customers (Share `Share2`, Booking `CalendarDays`, Live meetings `Radio`, Meetings `Video`); Results (Insights `ChartColumn`). Bottom: Products `Boxes`, Team `Users`.
- Product switcher: Radix DropdownMenu, trigger shows product name, items navigate to `/p/<id>/documents` (same as today).
- Phone (< md): top bar with "Showpath" and a "Menu" button opening a Radix Dialog drawer; drawer closes on navigate.
- Main: `max-w-6xl`.

- [ ] Step 1: failing tests: `editor does not see customer pages` (no link Share, Booking, Live meetings, Meetings; sees Workflows); `support does not see Teach mode`; `no products shows only Products link`.
- [ ] Step 2: run, see fail. Step 3: implement. Step 4: tests + e2e (`pnpm --filter @showpath/admin test:e2e`) pass. Step 5: commit.

### Task 3: Pages

**Files:** Modify all 15 `apps/admin/src/pages/*.tsx` with a `Title`, plus `Login.tsx`, `charts.tsx`.

- Descriptions (exact copy):
  - Products: "Each app Maya teaches. Pick one in the menu to set it up."
  - Team: "People who run Showpath, their roles, and company settings."
  - Presenter settings: "How Maya looks, sounds and greets your customers."
  - Documents: "Help articles Maya reads to answer questions."
  - Pages: "Each screen of your product and what its buttons do."
  - Workflows: "Step-by-step tasks Maya guides customers through with arrows."
  - Learning plans: "What each role learns, in order."
  - Teach mode: "Show and explain your product once. AI writes the drafts."
  - Test the AI: "An exam with your questions. Pass it before going live."
  - Share: "Send meeting links or add a booking button to your site."
  - Booking: "When customers can book an onboarding meeting."
  - Live meetings: "Meetings happening now. Join when a customer asks for a person."
  - Meetings: "Past meetings with transcripts, length and cost."
  - Insights: "What customers ask, where they get stuck, and time saved."
  - Knowledge suggestions: "Answers from your team, waiting to become knowledge."
- Replace the 4 `confirm()` calls with `ConfirmButton` (same button label "Delete", same message text as title).
- Status words use `Badge` where a page already shows a status string (do not add new data).
- Login: centered card, logo mark, same labels and button names.
- Charts: brand colours, light grid.

- [ ] Step 1: apply; Step 2: `pnpm --filter @showpath/admin test`, `test:e2e`, lint, typecheck pass; Step 3: screenshots at 1440 px and 375 px of Login, Products, Workflows, Insights, checked by eye; Step 4: commit.

### Task 4: Finish
- [ ] `pnpm run check` passes; ROADMAP progress line; push to main.
