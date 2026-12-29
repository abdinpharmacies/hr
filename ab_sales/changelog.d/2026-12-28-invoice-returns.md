## 36d8655ae930024c7a10ebdbe70b55e6ba509489 - hager yasser - 2026-12-28

Original commit subject: feat(ab_sales): add invoice and return pivots, filters and audit fields

User-facing changes:
- Add invoice and return Pivot views, filters, grouping, and audit fields.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-28-received-document-reporting.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/views/sales_receiver.xml

## Current changes before commit:

User-facing changes:
- Add a read-only Returns tab to Branch Invoices, using the existing return-to-invoice relation.
- Show total_returns_amount as the sum of all linked return amounts, including pending returns.
- Calculate net_amount as total_returns_amount minus the reported invoice amount, as requested.
- Compute the totals on read without adding invoice table columns.
- Translate the new fields and tab in both Arabic catalogs and increment the module version to 19.0.5.0.26.

Verification:
- Upgrade ab_sales successfully in the isolated codex_invoice_returns_20261228 database.
- Pass 28 ORM checks covering absent, multiple, pending, edited, reassigned, and full returns, invoice amount changes, existing read-only access, and English/Arabic forms and field labels.
- Roll back verification fixtures; validate both catalogs with msgfmt --check-format and check the patch with git diff --check.

Files changed:
- ab_sales/__manifest__.py
- ab_sales/changelog.d/2026-12-28-invoice-returns.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/received_documents.py
- ab_sales/views/sales_receiver.xml
