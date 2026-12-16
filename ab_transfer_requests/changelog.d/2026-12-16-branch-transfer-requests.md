Current changes before commit:

- Route one request per supplying branch through Central and verify the existing transfer route and company scope.
- Deduplicate retries and show open requests only to their supplying branch.
- Close the request when the first linked shipment is dispatched, including partial shipments.

Files changed:

- ab_transfer_requests/__init__.py
- ab_transfer_requests/__manifest__.py
- ab_transfer_requests/changelog.d/2026-12-16-branch-transfer-requests.md
- ab_transfer_requests/i18n/ar.po
- ab_transfer_requests/i18n/ar_001.po
- ab_transfer_requests/models/__init__.py
- ab_transfer_requests/models/request.py
- ab_transfer_requests/security/ir.model.access.csv
