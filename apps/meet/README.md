# apps/meet: the customer's meeting room

React + TypeScript + Vite + Tailwind + shadcn/ui. Customers arrive through a personal invite link.

## Pages
| Address | Page |
|---|---|
| `/join/:code` | Join page. Looks the invite up (`POST /invites/lookup`), prefills name and language, asks for the role only if the invite has none, asks for consent, then calls `POST /meetings`. |
| `/m/:meetingId` | Meeting room (LiveKit). Needs the pass saved by the join page in this tab (`sessionStorage`). |
| `/left` | After leaving, when the meeting ended, when the same invite joined elsewhere, or when the connection was lost (with "Rejoin meeting"). |
| `/dev/room` | **Development only.** The room with pretend data and buttons for every state. |

## Folders
```
src/lib/       api.ts (calls + Zod checks), session.ts, protocolFilter.ts, joinValidation.ts, disconnect.ts, config.ts
src/hooks/     useProtocol.ts  (send/receive protocol messages over the LiveKit data channel)
src/room/      meetingState.ts (reducer), RoomLayout.tsx (drawing only), LiveRoom.tsx (LiveKit hooks), Stage, Captions, ...
src/routes/    JoinPage, RoomPage, LeftPage, NotFoundPage
src/components/ui/   shadcn parts
tests/         Vitest (fake browser). e2e/  Playwright (real Chromium, API faked)
```

## Design rules
- Poppins. Colours have jobs: **violet** = Maya and the main action, **coral** = "your turn, click" only, **mint** = connected/done, **ink** = text.
- Coral and mint are too light for text (contrast 2.6 and 2.4). Text on them is ink; when they must be the text colour use `coral-text` / `mint-text`.
- Maya's rings are the one expressive element. Motion stops when the device asks for reduced motion.
- Laptop and desktop only (1024px and up). Smaller screens see a short notice.

## Commands (from the repo root)
`pnpm run dev:meet`, `pnpm run test`, `pnpm run test:e2e`, `pnpm run lint`, `pnpm run typecheck`.
