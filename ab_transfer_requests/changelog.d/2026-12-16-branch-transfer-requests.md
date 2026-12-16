Current changes before commit:

- Add a POS sidebar that groups requests by supplying branch and retries the original cart if Central's reply is lost.
- Let the supplying branch select the quantities it can send and review available batches in Transfer POS.
- Send the request reference with the ordinary transfer dispatch so Central can close the request.

Files changed:

- ab_transfer_requests/__init__.py
- ab_transfer_requests/__manifest__.py
- ab_transfer_requests/changelog.d/2026-12-16-branch-transfer-requests.md
- ab_transfer_requests/i18n/ar.po
- ab_transfer_requests/i18n/ar_001.po
- ab_transfer_requests/models/__init__.py
- ab_transfer_requests/models/transfer.py
- ab_transfer_requests/static/src/requests.js
- ab_transfer_requests/static/src/requests.scss
- ab_transfer_requests/static/src/requests.xml
