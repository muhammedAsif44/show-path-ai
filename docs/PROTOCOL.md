# Data-channel protocol (v1)

Source of truth: `packages/protocol/schema/*.json` → generated Pydantic (Python) and Zod (TS).
Every message: `{ "v": 1, "id": "<uuid>", "ts": <epoch_ms>, "type": "<type>", ...payload }`

## Agent → client
| type | payload |
|---|---|
| arrow.show | step_id, label, mode ("dom"/"video"), target {text?, role?, aria_label?, selector?, box? [x,y,w,h normalised 0–1]}, color? ("#RRGGBB", the company's arrow colour). mode "video": box is a share of the shared-screen PICTURE (0 to 1); the meeting page draws the arrow over the video. mode "dom": the Helper draws it on the real page |
| arrow.clear | step_id? |
| status | state: thinking / looking / speaking / waiting_click / idle |
| plan.update | plan_id, items[{id, title, state: todo/active/done}] |
| caption | text, lang, final (bool), speaker? ("presenter" / "customer" / "staff"; missing = presenter) |
| handoff | state: requested / joined / ended, staff_name? |

## Client → agent
| type | payload |
|---|---|
| page.snapshot | url, title, headings[], elements[{id, text, role, aria_label?, box}] (max 80, never input values) |
| page.changed | url, title |
| click | element {id, text, role} |
| helper.status | installed, permitted, product_tab_found |
| chat | text |
| staff.release | (none). A staff member hands the talk back to the AI. The agent accepts it only from a participant whose token says `showpath.role = staff` |
| rating | stars (1 to 5), comment (optional). The customer rates the meeting just before leaving; the agent saves it |

## Page card (JSON)
{ id, product_id, url_pattern, title, headings[], description, elements[{name, role, purpose}], screenshot_key }

## Workflow (JSON)
{ id, name, description, example_questions[], steps[{ id, page_id, target{text, role, aria_label?, selector?},
  narration{en, ml?, hi?}, optional: bool }] }

Change process: edit schema → regenerate (`pnpm protocol:gen`) → update both sides → update this doc → bump `v` if breaking.

## Over LiveKit
- All messages travel on the LiveKit data channel with topic `showpath.v1`, as UTF-8 JSON, sent reliable.
- Size: LiveKit reliable data packets hold up to 15 KiB. The browser refuses to send more. A `page.snapshot` with 80 elements stays well below that, but keep element text short.
- **Trust rule (apps/meet):** the browser only accepts agent-to-browser messages from the participant LiveKit marks as the AI agent (`participant.isAgent`). Messages from anyone else, on another topic, invalid, or of a browser-to-agent type are ignored with a `console.warn`.
- **Sending:** messages are checked with the Zod schema before they are sent, and only browser-to-agent types may be sent.
- Direction lists: `AGENT_TO_CLIENT_TYPES` / `CLIENT_TO_AGENT_TYPES` (TS and Python) are generated from `x-direction` in each schema.

## Where it lives
- Schemas: `packages/protocol/schema/` (one file per message, plus `common.json`, `page_card.json`, `workflow.json`).
- TypeScript: `import { parseMessage, safeParseMessage, envelope } from '@showpath/protocol'` (Zod 4).
- Python: `from showpath_protocol import parse_message, dump_message` (Pydantic v2).
- Examples (used by tests in both languages): `packages/protocol/examples/{valid,invalid}`.
- Rules enforced by the schemas: unknown fields are rejected, `id` is a UUID, `ts` is an integer, box numbers are 0–1,
  `page.snapshot` has at most 80 elements, workflow narration needs `en`, workflow `optional` defaults to false,
  page card `screenshot_key` is optional.

## Meet <-> Helper bridge (not the data channel)
Chrome extension port from the meeting page (externally_connectable). Schemas: packages/protocol/ts/bridge.ts (TypeScript only).
- Meet -> Helper: hello {meeting_id, product_domain}, end, ping (every 20 s), arrow {message: arrow.show | arrow.clear}
- Helper -> Meet: state {active, permitted, product_tab_found}, event {message: page.snapshot | page.changed | click}
Meet forwards events to the agent and sends helper.status itself. An element's title is folded into aria_label. Page urls have no query or hash (except #/route).
