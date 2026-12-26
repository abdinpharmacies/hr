## 12425a80a9bca09281bbe42d149bbd5ec057bfd9 - emadco88 - 2026-12-26

Original commit subject: ab_branch_api/ FIX major

- Maintain the native Call Center sale submission workflow and shared record references.

Files changed:
- `models/native_v2.py`
- `models/routing.py`
- `README.md`
- `changelog.d/2026-12-26-archived-customer-sales.md`
- `changelog.d/2026-12-26-durable-customer-registration.md`

## Current changes before commit:

- Advertise native sale stock-group support to Call Center clients.
- Forward each selected price-and-expiry group or explicit shortage to the Branch stock ledger without accepting a client inventory snapshot.
- Retain previous behavior for legacy lines and keep retry identities unchanged.

Files changed:
- `models/branch_api.py`
- `models/native_v2.py`
- `README.md`
- `changelog.d/2026-12-26-callcenter-stock-groups.md`
