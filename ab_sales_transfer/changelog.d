Current changes before commit:

- Add the live Sales transfer screen with POS employee roles, direct dispatch, requests, partial receipt and confirmation retry.
- Open Transfers from the POS header using the signed-in employee and store.
- Check current screen and action rights on every call.
- Confirm movements under the employee identity for the active store.
- Browse catalog products and see matching names, codes and barcodes while typing in Transfers. Explain the central setup when there is no partner for the operation.

Files changed:

- ab_sales_transfer/__init__.py
- ab_sales_transfer/__manifest__.py
- ab_sales_transfer/i18n/ar.po
- ab_sales_transfer/i18n/ar_001.po
- ab_sales_transfer/models/__init__.py
- ab_sales_transfer/models/transfer.py
- ab_sales_transfer/static/src/transfers.js
- ab_sales_transfer/static/src/transfers.xml
- ab_sales_transfer/changelog.d
