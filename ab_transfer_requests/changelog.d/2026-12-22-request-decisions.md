Commit: 56cfccd4e5600327da46facfd0bb5287617265ad
Author: emadco88
Date: 2026-12-19T12:14:31Z
Subject: REFACTOR use json_metadata and json_message compatible with central api

- Submit Branch transfer requests through the shared Central sync endpoint.

Files changed:

- ab_transfer_requests/changelog.d/2026-12-19-branch-sync-v2.md
- ab_transfer_requests/models/transfer.py

Current changes before commit:

- Show incoming and sent transfer requests in POS and display Central's status and rejection reason for sent requests.
- Let the supplying branch reject an incoming request with one of three reasons.
- Open the transfer editor with the requested items and blank quantities for the available batches.
- Add English and Arabic labels for request decisions and history.

Files changed:

- ab_transfer_requests/changelog.d/2026-12-22-request-decisions.md
- ab_transfer_requests/i18n/ar.po
- ab_transfer_requests/i18n/ar_001.po
- ab_transfer_requests/models/transfer.py
- ab_transfer_requests/static/src/requests.js
- ab_transfer_requests/static/src/requests.scss
- ab_transfer_requests/static/src/requests.xml
