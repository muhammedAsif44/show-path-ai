# apps/helper: Showpath Helper (Chrome extension, Manifest V3)

Reads the visible buttons on the product tab and draws the arrow on the real page.
It only points. It never clicks or types, never reads what you type, has no network access and no secrets.

## The pieces (simple English)
- **Background script** (`src/background`): the coordinator. Chrome runs it only when needed and may stop it at any time,
  so anything it must remember goes into `chrome.storage.session`. It talks to the meeting page and to the content scripts.
- **Content script** (`src/content`): a script Chrome injects INTO the product web page (all frames). It sees the page's
  buttons, reports clicks and page changes, and draws the arrow. It has no direct line to the internet or the meeting page.
- **Popup** (`src/popup`): the small window when you click the extension icon. Shows three checks and the "Allow" button.
- **Permissions**: the manifest lists what the extension may do. Access to a website is NOT given at install time.
  The product site is only known during a meeting, so Chrome asks the customer to allow that ONE site (popup button),
  and the permission is handed back when the meeting ends.
- **Shadow DOM**: a private mini-page inside an element. The arrow lives in one, so the product's CSS cannot change the arrow
  and the arrow's CSS cannot change the product.

## How the pieces talk
```
AI agent <-LiveKit-> meeting page (apps/meet) <-port-> background <-messages-> content script (product tab)
```
The port uses `externally_connectable`: only pages listed in `HELPER_MEET_ORIGINS` may connect.
Bridge messages: `packages/protocol/ts/bridge.ts`. Protocol messages inside are validated with the same Zod schemas.

## Load it in Chrome (Developer mode, Load unpacked)
1. `pnpm run build:helper` (prints `Extension id: ...`).
2. Open `chrome://extensions`, switch on **Developer mode** (top right).
3. Click **Load unpacked** and choose the folder `apps/helper/dist`.
4. Put the printed id in `apps/meet/.env`: `VITE_HELPER_EXTENSION_ID=<id>` and `VITE_PRODUCT_DOMAIN=localhost:5180` (for the test app).
   Restart `pnpm run dev:meet`. After you change code, run the build again and press the reload icon on the extension card.
The id is stable because `dev-extension-key.txt` (a public key, safe to commit) is in the manifest.

## Try it on the fake app
1. `pnpm run dev:test-app` (http://localhost:5180, a fake accounting app) and `pnpm run dev:meet`.
2. Join a meeting, press **Connect Helper**, click the extension icon and press **Allow on localhost:5180**.
3. Open http://localhost:5180 in another tab. The popup shows three ticks.
4. Real meeting: the agent has to send `arrow.show` (GuideEngine, next roadmap step). Until then use the Playwright test, which sends arrows itself.

## Commands
`pnpm test` (unit, jsdom), `pnpm test:e2e` (builds `dist-test` and runs real Chromium with the extension),
`pnpm lint`, `pnpm typecheck`, `pnpm build`.
The test build also has `http://localhost/*` as a normal permission, because automated tests cannot click Chrome's permission question.

## Rules
See `CLAUDE.md` here. Elements: max 80, text max 60 characters. `title` and icon names go in `aria_label` (the protocol has no title field).
URLs are sent without query string or hash (only `#/route` hashes are kept).
