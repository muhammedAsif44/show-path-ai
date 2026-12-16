# apps/helper rules (Chrome MV3)
- Accept messages only from the Showpath Meet origin (externally_connectable). Validate with Zod.
- Request optional host permission for the product domain at runtime; never `<all_urls>`.
- Active only during a meeting session.
- Snapshot: visible clickable elements, plus form fields by LABEL only (text, role, aria-label, title, box); max 80; NEVER input values, never password fields.
- Overlay inside Shadow DOM; must not break host page styles; follow scroll/resize; remove on clear/end.
- No network requests to any server; no secrets.
- Playwright tests against `apps/helper/test-app`.
