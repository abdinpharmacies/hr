da8630b4 | Hossam Elsheikh | 2026-12-08 | ab_purchase/FEAT: track purchase receipt actions in Pending Inventory chatter

- Record purchase submission, release, return, and receipt actions in Pending Inventory chatter.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-08-pos-purchase-rejection.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/security/record_rules_purchase_header.xml
- ab_purchase/views/ab_inventory_header_inherit.xml

Current changes before commit:

- Add To Store All to the purchase receipt Lines tab, releasing every Pending Main line through the existing To Store action.
- Preserve existing line permissions and chatter; skip saved, released, and rejected lines and leave other receipts unchanged.
- Add the button label in both Arabic translation files using the exported Odoo 19 template reference.

Files changed:

- ab_purchase/changelog.d/2026-12-14-to-store-all.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_inventory_inherit.py
- ab_purchase/views/ab_inventory_header_inherit.xml

Verification:

- Rollback-only Odoo checks passed for 85 pending lines, skipped statuses, receipt scope, repeat clicks, chatter, Data Entry access, denied access, and English/Arabic runtime labels.
- Both Arabic catalogs passed msgfmt --check-format; Python/XML syntax and git diff --check passed.
- Targeted ab_purchase upgrade on migrate19 exited 0. The database also logs unrelated missing report/replication models and inconsistent replication module states.
- No test records or stock changes were retained. Validation ports 5069 and 5072 were released.
