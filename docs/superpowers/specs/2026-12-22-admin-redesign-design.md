# Admin panel redesign (design)

Date: 2026-12-22. Approved by Asif ("do it").

## Why
The admin panel works but looks plain: no icons, a flat 15-item menu, browser `confirm()` popups,
a native product dropdown and narrow pages. Asif wants it modern and easy to learn, for the demo
video and for companies.

## Goals
- Modern, consistent look across all admin pages, same brand (violet #5B47FB, ink #14122B,
  coral #FF6B4A, mint #14B88F, canvas #F7F6FD, Poppins).
- Radix UI parts (`radix-ui` package) and `lucide-react` icons, the same libraries apps/meet uses.
- Grouped sidebar with icons; product switcher as a dropdown; phone drawer.
- Every page: title, one line saying what it is for, main action on the right.
- Dialogs instead of `confirm()`; toasts for saved and errors; skeleton loading; empty states with icon.
- WCAG AA: contrast, visible focus, 44 px targets, keyboard use, reduced motion.

## Non-goals
- No change to API calls, routes, data or page flows. No backend change.
- No new pages or features. No dark mode.

## Anti-goals
- Breaking a label or URL that tests, docs or docs/MANUAL_TEST_GUIDE.md rely on.
- Generic "AI look": gradients everywhere, cards inside cards, emoji icons.

## Approaches considered
1. **Restyle on Radix primitives with shadcn-style local components (chosen).** Same pattern as
   apps/meet (`src/components/ui/*`), so both apps match; full control of style; accessible behaviour
   from Radix.
2. Full component library (MUI, Mantine). Faster screens but a second design language, heavy, and
   does not match apps/meet.
3. Tailwind only, no Radix. No new dependency, but dialogs, menus and tabs would need hand-written
   focus and keyboard handling.

## Decided
- Sidebar groups: Set up Maya (Presenter settings, Teach mode, Test the AI); Knowledge (Documents,
  Pages, Workflows, Learning plans, Knowledge suggestions); Customers (Share, Booking, Live meetings,
  Meetings); Results (Insights). Products and Team below. User and Sign out at the bottom.
- Role rules for menu items stay exactly as in Layout.tsx today.
- Existing small kit (`ui.tsx`: Button, Input, Textarea, Select, Title, Panel, ErrorText, Saved,
  Empty, Loaded) keeps its exports and props, so pages keep working; its insides are restyled.
  New parts are added next to it.
- Content width up to 6xl.

## Left to the builder
- Exact icons per item, spacing scale, motion timing (short, respecting reduced motion).
- Which page forms move into dialogs, as long as labels stay the same.
