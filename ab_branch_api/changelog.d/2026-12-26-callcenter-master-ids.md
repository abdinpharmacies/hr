# Current changes before commit:

- Require shared Odoo IDs for native Call Center sales, returns, balance and sales-day reads, and option and customer lookups.
- Accept an existing customer at any authorized sales store where the caller can read the customer; never create a replacement customer from a sale.
- Remove native code/name routing and local customer creation. Keep explicit registration Central-first and retain original document status lookup by token.

Files changed:
- `README.md`
- `models/branch_api.py`
- `models/callcenter_services.py`
- `models/credentials.py`
- `models/native_v2.py`
- `models/routing.py`
- `changelog.d/2026-12-26-callcenter-master-ids.md`
