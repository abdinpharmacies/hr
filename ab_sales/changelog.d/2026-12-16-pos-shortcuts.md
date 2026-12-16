a567aa3c | Hossam Elsheikh | 2026-12-15 | ab_sales/ UPD Retain purchase invoice numbers for receipt returns

- Retains the purchase invoice number for receipt return lookup.

Files changed:

- ab_sales/changelog.d/2026-12-15-receipt-return-invoice-number.md
- ab_sales/models/stock_ledger.py

Current changes before commit:

- Show the existing Sales POS keyboard shortcuts in a footer below the work area, including product and selector search, barcode registration/scanning, bill submission, navigation, quantity entry/correction, and line removal.
- Wrap the shortcut list to fit the POS window and hide it while the window is minimized.
- Provide English captions and Arabic translations for both Arabic language codes.

Files changed:

- ab_sales/changelog.d/2026-12-16-pos-shortcuts.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/static/src/pos/pos_action.scss
- ab_sales/static/src/pos/pos_action.xml
