# TecBooks seed knowledge (edit me)

These two files teach Maya about TecBooks. **They contain EXAMPLE data right now.**
Replace it with real notes: Maya answers only from what is here, so it must be true.

- `page_cards.json`: one item per page. `id` is a short stable name (e.g. `invoices-list`),
  `url_pattern` is the address path (`/invoices`, or `/invoices/:id` for pages with a number),
  `elements` lists buttons and links with their exact on-screen names.
- `workflows.json`: one item per task. Each step points at a page `id` and the exact button
  (`target.text`), and has what Maya says (`narration.en`).

Load (or re-load after editing): `pnpm run seed:knowledge`. Loading again updates, it does not duplicate.
The loader checks the shape with the shared protocol schemas and warns while "EXAMPLE" text remains.
