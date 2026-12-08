# Central Cashier Close reports

Commit `5a2b7e27` — demo-erp19 — 2026-12-07  
`ab_sales_cashier/ UPD Support HDD journal identities and retain company rules`

- Supported HDD-authenticated Branch journal delivery while retaining company scope.

## Current changes before commit:

- Added Cashier Close Reports for authorized Finance and Settings users. Keep the original report and accept discrepancies as Needs Review without posting unverified totals.
- Deduplicate identical retries and retain conflicting submissions separately. Keep the legacy endpoint behavior for Branches not yet upgraded.
- Verify continuity with the previous journal reference when an enrolled Branch is using a new HDD identity.
- Added Arabic translations for both supported language codes.

Files changed:

- `__manifest__.py`
- `controllers/handover.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/journal_receiver.py`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `views/journal.xml`
- `changelog.d/2026-12-08-close-report-review.md`
