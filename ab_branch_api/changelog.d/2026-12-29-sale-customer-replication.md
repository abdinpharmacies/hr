## eb2b7ffe2b060594d35feb110748551e97eed798 - emadco88 - 2026-12-28

Original commit subject: ab_branch_api/ Verified corrected units, POS refund parity and rejection checks in an isolated database.

- Check Call Center return units against the original sale line.

Files changed:
- `models/native_v2.py`
- `changelog.d/2026-12-28-callcenter-return-units.md`

## Current changes before commit:

- Retrieve a missing sale customer from Central by shared ID and verify the imported record before posting.
- Check optional customer codes while accepting existing ID-only submissions.
- Reject conflicting identities and allow the same bill to retry after a connection failure.
- Document the sale reference and translate the new messages for both Arabic locales.

Files changed:
- `models/native_v2.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `README.md`
- `changelog.d/2026-12-29-sale-customer-replication.md`
