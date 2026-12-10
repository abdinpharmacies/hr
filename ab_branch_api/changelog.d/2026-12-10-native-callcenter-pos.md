# Post Call Center orders on the Branch stock ledger

Previous module commit: 58d2f186 | emadco88 | 2026-12-07 | ab_branch_api/ FIX for new eplus-free code

Current changes before commit:

- Route authenticated version 2 sales and returns through the local Branch stock ledger.
- Report pending and paid or refunded documents using posted stock and cashier journal evidence.
- Expose store stock readiness, scoped daily sales, and verified return batches including outstanding quantities.
- Store the Call Center operator and keep repeated submissions tied to the original token and revision.

Validation:

- A targeted Odoo 19 upgrade passed in a disposable database. The native API smoke test exercised sale, payment, return, and refund in two stores, including a no-stock receipt, an out-of-scope store, queued delivery, and concurrent requests with the same token. Both Arabic catalogs passed format checks and the Branch provider action was verified in ar_001.

Files changed:

- `ab_branch_api/README.md`
- `ab_branch_api/__manifest__.py`
- `ab_branch_api/changelog.d/2026-12-08-native-callcenter-sales.md`
- `ab_branch_api/changelog.d/2026-12-10-native-callcenter-pos.md`
- `ab_branch_api/i18n/ar.po`
- `ab_branch_api/i18n/ar_001.po`
- `ab_branch_api/models/__init__.py`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/callcenter_services.py`
- `ab_branch_api/models/credentials.py`
- `ab_branch_api/models/native_v2.py`
- `ab_branch_api/models/routing.py`
- `ab_branch_api/views/api_views.xml`
