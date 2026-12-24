a915afce | demo-erp19 | 2026-12-23 | ab_purchase: Add price discounts to draft invoice lines

- Added discount entry and recalculation of draft purchase prices and totals.

Files changed:

- ab_purchase/changelog.d/2026-12-23-partial-notice-submission.md
- ab_purchase/changelog.d/2026-12-23-price-discount.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models_accounting/ab_purchase__notice_inherit.py
- ab_purchase/static/src/draft_line_navigation.js
- ab_purchase/views/ab_purchase_header.xml

Current changes before commit:

- Accept the approved `1/2` through `1/8` ranges for any purchase unit when the recorded factor yields an unambiguous whole stock quantity, even for a whole-only UoM. Combine whole purchase units with the converted remainder, keep invoice quantities and amounts, and post stock and bonuses without changing the UoM configuration.
- Ask the operator to use a smaller unit when more than one stock count matches.
- Use the original normalized movement for a full supplier notice; keep the existing notice precision and stock limits.

Files changed:

- ab_purchase/changelog.d/2026-12-24-fractional-package-quantities.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/models/submitted_edit.py
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_line.xml

Verification:

- Upgraded the affected modules in a disposable Odoo 19 database. Tested all seven ranges and their boundaries with whole-only UoMs, `2.34 Box` as seven strips, non-Box UoMs, ambiguity and approval rejection, supplier returns, and Arabic validation.
