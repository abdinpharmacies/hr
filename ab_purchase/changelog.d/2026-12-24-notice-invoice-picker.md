724c363f | Hossam Elsheikh | 2026-12-14 | ab_purchase/FEAT: Separate Purchase Approval from Data Entry for invoice and notice submission and stock release

- Require Purchase Approval to submit a notice.

Files changed in the notice form:

- ab_purchase/views/ab_purchase_notice_header.xml

Current changes before commit:

- Show the invoice Doc Code, supplier, and store in the notice Invoice picker and after selection.
- Keep typing the bill's Doc Code to find the invoice, including when several suppliers use the same code.

Files changed:

- ab_purchase/changelog.d/2026-12-24-notice-invoice-picker.md
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/views/ab_purchase_notice_header.xml

Verification:

- Upgraded ab_purchase on Central. Verified exact and partial search, shared codes, supplier autofill, and the selected label as a Data Entry user.
- Confirmed that the deployed English and Arabic forms apply the context only to the Invoice picker.
