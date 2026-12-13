# Apply connected store scope to employee POS

Previous module commit: 250b2bd6 | Alhassan Hossny | 2026-12-01 | ab_employee_access_sales/REMOVE: exclude development tests from production delivery

Current changes before commit:

- Build employee POS choices from connected sales stores and then apply employee store assignments.
- Show verification status for listed stores, use a specific empty-state message, and preserve an eligible store selected in an active POS session.
- Preserve the other current native Branch POS changes documented in the module's December 10 and December 13 changelog entries.

Validation:

- Store 27 was selectable. A restricted employee scope excluded it; mocked missing and verification-required connections preserved the expected selector status. The Arabic empty-state message translated at runtime.
- The targeted module upgrade completed on isolated ports 5069/5072 and both Arabic catalogs passed `msgfmt --check-format`.

Files changed:

- `ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py`
- `ab_employee_access_sales/models/ab_employee_access_sales_pos_session.py`
- `ab_employee_access_sales/i18n/ar.po`
- `ab_employee_access_sales/i18n/ar_001.po`
