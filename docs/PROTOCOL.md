# Data-channel protocol (v1)

Source of truth: `packages/protocol/schema/*.json` → generated Pydantic (Python) and Zod (TS).
Every message: `{ "v": 1, "id": "<uuid>", "ts": <epoch_ms>, "type": "<type>", ...payload }`

## Agent → client
| type | payload |
|---|---|
| arrow.show | step_id, label, mode ("dom"/"video"), target {text?, role?, aria_label?, selector?, box? [x,y,w,h normalised 0–1]} |
| arrow.clear | step_id? |
| status | state: thinking / looking / speaking / waiting_click / idle |
| plan.update | plan_id, items[{id, title, state: todo/active/done}] |
| caption | text, lang, final (bool) |
| handoff | state: requested / joined / ended, staff_name? |

## Client → agent
| type | payload |
|---|---|
| page.snapshot | url, title, headings[], elements[{id, text, role, aria_label?, box}] (max 80, never input values) |
| page.changed | url, title |
| click | element {id, text, role} |
| helper.status | installed, permitted, product_tab_found |
| chat | text |

## Page card (JSON)
{ id, product_id, url_pattern, title, headings[], description, elements[{name, role, purpose}], screenshot_key }

## Workflow (JSON)
{ id, name, description, example_questions[], steps[{ id, page_id, target{text, role, aria_label?, selector?},
  narration{en, ml?, hi?}, optional: bool }] }

Change process: edit schema → regenerate (`pnpm protocol:gen`) → update both sides → update this doc → bump `v` if breaking.

## Where it lives
- Schemas: `packages/protocol/schema/` (one file per message, plus `common.json`, `page_card.json`, `workflow.json`).
- TypeScript: `import { parseMessage, safeParseMessage, envelope } from '@showpath/protocol'` (Zod 4).
- Python: `from showpath_protocol import parse_message, dump_message` (Pydantic v2).
- Examples (used by tests in both languages): `packages/protocol/examples/{valid,invalid}`.
- Rules enforced by the schemas: unknown fields are rejected, `id` is a UUID, `ts` is an integer, box numbers are 0–1,
  `page.snapshot` has at most 80 elements, workflow narration needs `en`, workflow `optional` defaults to false,
  page card `screenshot_key` is optional.
