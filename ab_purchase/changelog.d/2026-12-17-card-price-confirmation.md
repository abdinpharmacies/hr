cf666e36 | hager yasser | 2026-12-15 | ab_purchase/FIX: validate source conversions before submitting notices

- Validate recorded source conversions before purchase notice submission.

Files changed:

- ab_purchase/changelog.d/2026-12-15-notice-source-conversion.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/purchase_unit.py

Current changes before commit:

- Ask whether to update item-card selling prices after a successful invoice save, including the automatic save before Submit. Keep invoice processing and card prices unchanged when the operator chooses No or closes the dialog.
- Display each affected product, sales unit, current price and proposed price in a purchase-only JavaScript dialog. Reuse the decision for an unchanged invoice snapshot during Save and Submit.
- Convert recorded purchase prices into the card's default sales unit. Group identical product prices and leave conflicting or invalid conversions unchanged for correction.
- Revalidate access and the reviewed snapshot under row locks before updating existing product prices. Refresh stale confirmations instead of overwriting concurrent changes. Imports and background writes do not update card prices automatically.
- Add both Arabic dialog translations using the exported Odoo POT, retain existing translations, register the module assets and increase the module version to 19.0.1.0.5.
- No wizard, new model, schema, dependency, hook or security configuration changes.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-17-card-price-confirmation.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/__init__.py
- ab_purchase/models/price_confirmation.py
- ab_purchase/static/src/price_confirmation.js
- ab_purchase/static/src/price_confirmation.xml
- ab_purchase/views/ab_purchase_header.xml

Verification:

- Isolated copy of erp19: targeted ab_purchase upgrade exits 0. Rollback-only tests pass for conversion, read-only preview, confirmed update, unchanged prices, stale snapshot rejection, unauthorized access, repeated products, conflicting prices, view wiring and runtime Arabic translations.
- Backend JavaScript/XML asset bundle compilation succeeds. Focused JavaScript tests pass for Save, direct Submit, Yes/No, dismissal, failed saves, duplicate suppression and stale-preview refresh.
- Both Arabic catalogs pass msgfmt --check-format. Python, manifest and XML syntax checks and git diff --check pass.
- Deployed to vps-demo-erp19:/opt/odoo19/custom-addons on dev-migrate19. Targeted erp19 upgrade exits 0 and odoo19.service is restarted. Development tests remain outside the addon.
- Development records: /tmp/purchase-price-results.txt, /tmp/purchase-price-test-upgrade.log, /tmp/purchase-price-live-upgrade.log and /tmp/purchase-price-live-results.txt. Original module backup: /tmp/purchase-price-original.tar.
