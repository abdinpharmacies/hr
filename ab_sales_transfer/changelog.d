Current changes before commit:

- Open the transfer lists, forms and details in a full-screen dialog. Keep the selected tab on refresh.

Files changed:

- ab_sales_transfer/__manifest__.py
- ab_sales_transfer/changelog.d
- ab_sales_transfer/static/src/transfers.js
- ab_sales_transfer/static/src/transfers.xml

e1c9f01f | Hossam Elsheikh | 2026-12-03 | ab_sales_transfer/fix transfer access

- Check the selected store and the employee’s View Transfers permission before opening the popup. Show and authorize request, dispatch and receipt actions according to the employee’s POS role, including on custom profiles.
- Open Transfers for the selected POS bill after authorizing the employee's store switch. Close the popup when the selected bill's store changes.
- When no bill is selected, use the signed-in store if available, or the default from the employee's allowed POS stores.
- Show the store, replica and reason central denied a transfer. Identify HTTP refusals from older services or proxies.

Files changed:

- ab_sales_transfer/__manifest__.py
- ab_sales_transfer/changelog.d
- ab_sales_transfer/i18n/ar.po
- ab_sales_transfer/i18n/ar_001.po
- ab_sales_transfer/models/transfer.py
- ab_sales_transfer/static/src/transfers.js
- ab_sales_transfer/static/src/transfers.xml

36c44fa5 | Hossam Elsheikh | 2026-12-02 | ab_sales_transfer/new module for branch to branch transfer, not working yet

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
