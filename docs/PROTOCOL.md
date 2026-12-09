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

Change process: edit schema → regenerate → update both sides → update this doc → bump `v` if breaking.
