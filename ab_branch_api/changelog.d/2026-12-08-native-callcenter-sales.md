# Native Callcenter sales API

Developer: Alhassan Hossny

Previous module commit: 58d2f186 | emadco88 | 2026-12-07 | ab_branch_api/ FIX for new eplus-free code

Current changes before commit:

- Add a store-code-scoped version 2 API for native Branch stock snapshots, sale options, customers, sale submission, verified-batch returns, and document status.
- Gate native writes behind a disabled-by-default store switch and require the native sales stock operator checks. Keep old write endpoints unavailable.
- Resolve Branch records by unique codes and Branch IDs, record request revisions and hashes, and report stock and posted cashier status.
- Document the paired rollout and translate new interface and error text in both Arabic catalogs.

Validation:

- Targeted `ab_branch_api` upgrade loaded. Version 2 connection handshake succeeded on an alternate-port Branch server with writes disabled.
- A stale inherited cashier view in the isolated Branch database was deactivated and a targeted `ab_sales_cashier` upgrade created its missing tables. No cashier addon source changed.
- A live Callcenter-to-Branch test pair cloned from the authorized databases passed stock, native sale, cashier payment, verified-batch return, cashier refund, replay, revision conflict, shortage, expired batch, concurrent request, and lost response checks. Stock authority and inventory were simulated only in the disposable Branch clone.
- The working Branch store still has no sales stock epoch or inventory; its native write switch remains off pending genuine stock ownership.

Files changed:
- `ab_branch_api/__manifest__.py`
- `ab_branch_api/README.md`
- `ab_branch_api/changelog.d/2026-12-08-native-callcenter-sales.md`
- `ab_branch_api/i18n/ar.po`
- `ab_branch_api/i18n/ar_001.po`
- `ab_branch_api/models/__init__.py`
- `ab_branch_api/models/branch_api.py`
- `ab_branch_api/models/callcenter_services.py`
- `ab_branch_api/models/credentials.py`
- `ab_branch_api/models/native_v2.py`
- `ab_branch_api/models/routing.py`
- `ab_branch_api/views/api_views.xml`
