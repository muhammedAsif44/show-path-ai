# Orvyn PMS screenshots for page detection

31 screenshots of the Orvyn PMS web app (1440x900 PNG) and `labels.json`, the answer key.

## Format
- Files: `<page-id>-<number>.png` in this folder, for example `bookings-list-1.png`.
- `labels.json` maps each file to the page `id` from `evals/seed/orvynpms/page_cards.json`:

```json
{
  "bookings-list-1.png": "bookings-list",
  "rooms-1.png": "rooms"
}
```

## Where they came from
Taken on 2026-12-14 from a local demo copy of Orvyn PMS (its own seed data: fictional international guests,
12 rooms, 10 bookings, a demo hotel). Not your real hotel data. The demo copy used a separate local
database; your cloud database was not used. Two or three shots per page: normal view, scrolled, a filter,
a menu open, the first steps of the new booking form.

## Add more
Save a PNG here and add a line to `labels.json` with the page id. Good extras: empty states, dialogs, dark
mode, Malayalam. Demo data only, never real guests. The meeting itself never saves screenshots.

## Score it
Start the API (`pnpm run dev:api`), put `GEMINI_API_KEY` and `SHOWPATH_AGENT_VISION_MODEL` in
`services/agent/.env`, then run `pnpm run eval:pages -- <product_id>`. The product id is printed by
`pnpm run db:seed`. Target: 90% or more. Not run yet (needs your Gemini key).
