# Website reply UUID on HTTP

7ea33717 | Alhassan Hossny | 2026-12-30 | ab_crm_website/FIX: generate website reply UUID on HTTP

- Keep the required website submission UUID for upload and reply retries.
- Generate the UUID through the Sales Chatter helper so replies work on HTTP browser origins.

Files changed:
- `static/src/reply.js`

Validation:

- JavaScript syntax and the local `ab_crm_website` module upgrade passed without errors.
