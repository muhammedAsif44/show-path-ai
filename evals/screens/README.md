# Orvyn PMS screenshots for page detection

Put about 30 screenshots of the Orvyn PMS demo app here (PNG), and describe them in `labels.json`:

```json
{
  "invoices.png": "invoices-list",
  "new-invoice.png": "invoice-new"
}
```

The value is the page `id` from `evals/seed/orvynpms/page_cards.json` (and what you loaded with
`pnpm run seed:knowledge`). Take a few screenshots of each page: empty, full, a dialog open.

Rules:
- Demo data only. Never real customer data. (The agent blurs numbers and emails before any AI
  sees a picture, but do not rely on that for files you commit.)
- Pictures are only read by `pnpm run eval:pages`. The meeting itself never saves screenshots.

Run: start the API (`pnpm run dev:api`), load the page cards, then
`pnpm run eval:pages -- <product_id>` (the product id is printed by `pnpm run db:seed`).
