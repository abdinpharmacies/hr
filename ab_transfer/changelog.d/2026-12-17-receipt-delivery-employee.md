734d3b9e | emadco88 | 2026-12-17 | ab_transfer: Receive standalone pending stock at the destination store

- Receive standalone pending stock through the destination store workflow.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-standalone-pending-receipt.md
- ab_transfer/models/__init__.py
- ab_transfer/models/standalone_receipt.py
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.xml

Current changes before commit:

- Require an employee or explicit No delivery representative choice for every new branch-transfer receipt. Exempt purchases, standalone inventory receipts and reservation releases; retain rejection behavior.
- Use Odoo's standard Many2One component for ab_hr_employee, following existing employee fields. Display employee names and provide native Search More using ab_hr.ab_hr_employee_view_tree and ab_hr.ab_hr_employee_view_search. Remove the custom autocomplete and receipt_delivery_employees endpoint.
- Keep employee creation/editing disabled in the selector. Use existing employee read permissions and no branch/job restrictions; omit whitespace placeholder names from the selection domain.
- Resolve selections from the HR dialog to employee display names. Block receipt while input is unselected or a name read is pending; invalidate stale reads when another employee or No delivery representative is chosen.
- Capture attribution in existing receipt JSON before sending to Central. Retries retain their original request and choice; set existing delivery_id after acknowledgement. Record attribution only, without calculating points.
- Maintain Arabic labels and validation messages in both catalogs; retain existing translations. Use scoped overflow styling while the employee selector is open. Module version is 19.0.1.0.19.
- No schema, dependency, hook or security configuration changes. No shared frontend components changed.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-17-receipt-delivery-employee.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.js
- ab_transfer/static/src/pending_stock.scss
- ab_transfer/static/src/pending_stock.xml

Verification:

- Existing abdin_replica19: read-only native web_name_search and HR list/search view loading succeed for five current internal/POS service users. Dropdown returns named records and selection reads the employee display name.
- Actual Odoo Search More handler test verifies ab_hr_employee, the existing HR view context and search filters. Frontend tests verify ID-only dialog selections resolve to displayed names, unselected input blocks confirmation, and the checkbox/receipt payload remain correct.
- Existing-employee/absence validation, invalid/neither/both choices, missing-choice denial before Central communication, immutable queued attribution and acknowledgement-only delivery_id persistence pass using read-only and simulated tests. No live stock received or reconciled; no test database or saved test records.
- Targeted ab_transfer upgrade succeeds on isolated ports 5069/5072. Compiled backend assets contain the native selector/HR view context and no custom lookup calls. Arabic catalogs previously passed msgfmt --check-format; no new strings introduced by the native replacement.
- Evidence outside addon: /tmp/branch19-native-employee-results.txt, /tmp/branch19-native-employee-frontend.cjs, /tmp/branch19-native-receipt-results.txt, /tmp/branch19-native-employee-upgrade.log and /tmp/branch19-native-employee-assets-results.txt.
