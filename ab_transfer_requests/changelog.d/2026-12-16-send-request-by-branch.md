f1f3a446 | Hossam Elsheikh | 2026-12-16 | ab_transfer_requests: Add the POS request cart and supplier inbox

- Group requested products by the supplying branch in the POS cart.

Files changed:

- ab_transfer_requests/static/src/requests.js
- ab_transfer_requests/static/src/requests.xml

Current changes before commit:

- Send each supplying branch's request from its own section and keep the other sections in the cart.
- Retry an unconfirmed branch request with its original quantities and reference. The cart can also send all branches together.

Files changed:

- ab_transfer_requests/changelog.d/2026-12-16-send-request-by-branch.md
- ab_transfer_requests/i18n/ar.po
- ab_transfer_requests/i18n/ar_001.po
- ab_transfer_requests/static/src/requests.js
- ab_transfer_requests/static/src/requests.xml
