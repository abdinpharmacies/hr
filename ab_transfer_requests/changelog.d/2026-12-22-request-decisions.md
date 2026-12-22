Commit: 620a699b13e2375a234dc887cbab6028e856d679
Author: demo-erp19
Date: 2026-12-19T12:03:30Z
Subject: MAJOR UPD add json_metadata and json_message to synced headers

- Accept transfer requests through the common Central sync dispatcher and retain optional metadata and warnings.

Files changed:

- ab_transfer_requests/__manifest__.py
- ab_transfer_requests/changelog.d/2026-12-19-central-sync-v2.md
- ab_transfer_requests/i18n/ar.po
- ab_transfer_requests/i18n/ar_001.po
- ab_transfer_requests/models/request.py

Current changes before commit:

- Record a rejection reason only for the authorized supplying branch and keep the original decision on retries.
- List sent requests for their requesting store with pending, accepted, and rejected statuses.
- Remove rejected requests from the incoming queue and refuse dispatch against them.

Files changed:

- ab_transfer_requests/changelog.d/2026-12-22-request-decisions.md
- ab_transfer_requests/models/request.py
