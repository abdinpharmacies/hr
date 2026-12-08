8c4317a1 | demo-erp19 | 2026-12-08 | ab_purchase/ ab_sales/ UPD add reject purchase to make it pending_main again

Current changes before commit:

- Record the authenticated Branch serial and each original journal or line ID without changing existing UUID retry references.
- Keep unmapped extensions and allow administrators to move safe reporting values without changing posted accounting.

Files changed:

- ab_sales_cashier/README.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-08-branch-record-metadata.md
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/handover.py
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py
- ab_sales_cashier/models/journal_receiver.py
- ab_sales_cashier/views/journal.xml

Live verification (`erp19`): module upgrade succeeded. Branch journal `32`
and line `30` were posted for sale `217104` (cash amount 146). Central's
existing Cashier Handover API permission rejected the transport principal
(HTTP 403). No Central cashier journal was written and no permission was
changed. The original Branch job `941323` can be requeued after enrollment
is corrected; do not create a replacement payment.
