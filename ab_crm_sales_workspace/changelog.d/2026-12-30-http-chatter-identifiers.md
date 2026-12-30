# Sales Chatter identifiers on HTTP

f6a89a8b | Alhassan Hossny | 2026-12-30 | ab_crm_sales_workspace/FIX: avoid secure-context UUID calls

- Restore browser draft storage on HTTP using a persistent tab key without `crypto.randomUUID()`.
- Keep reply timing correlation and branch picker label targeting without requiring UUIDs.
- Remove the unused branch details token and generate only the required canonical branch-share UUID with `crypto.getRandomValues()`.

Files changed:
- `static/src/composer.js`
- `static/src/shared_drafts.js`
- `static/src/uuid.js`
- `static/src/workspace.js`

Validation:

- JavaScript syntax checks and 1,000 unique canonical UUID samples passed.
- Targeted local `callcenter19` module upgrade completed without errors on isolated ports 5069 and 5072.
