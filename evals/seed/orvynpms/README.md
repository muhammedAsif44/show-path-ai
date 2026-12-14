# Orvyn PMS seed knowledge

These files teach Maya about Orvyn PMS (the hotel property-management app in
`Desktop/PROJECTS/Orvyn-PMS`). Page ids, URL paths, button and menu names were taken from that app's
source code (`apps/web`) and then checked against the running demo app on 2026-12-14 (screens, menus, dialogs), not invented. Maya answers only from what is here, so keep it true.

- `page_cards.json`: one item per page. `id` is a short stable name, `url_pattern` is the address path
  (`/bookings/:id` for pages with an id), `elements` lists buttons with their exact on-screen names.
- `workflows.json`: one item per task. Each step points at a page `id` and the exact button
  (`target.text`), and has what Maya says (`narration.en`).
- `docs/guest-and-staff-guide.md`: plain-language rules (cancel, delete approval, roles). Upload it
  through the API to test document search.

Check against the running app: names marked in the code as translatable can differ in Malayalam, and
buttons can change. When you take screenshots for `evals/screens/`, fix anything that is wrong here.

Load (or re-load after editing): `pnpm run seed:knowledge`. Loading again updates, it does not duplicate.
