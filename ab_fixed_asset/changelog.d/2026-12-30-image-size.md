f75b1515 | erp19 | 2026-11-30 | ab_fixed_asset/ FIX security for accountant to readonly all fixed assets

Current changes before commit:

- Increase Fixed Assets image widget dimensions to width 300 and height 400 in both the base form and inherited layout.
- Remove the avatar class so its default fixed picture styling does not restrict the larger image.
- Keep the existing image field and upload controls; no new fields, dependencies, permissions or user-facing strings.

Files changed:

- ab_fixed_asset/views/ab_fixed_asset_assets_inventory.xml
- ab_fixed_asset/changelog.d/2026-12-30-image-size.md

Validation:

- Targeted addon installation passed in isolated database codex_migrate_purchase_tax_20261229 without ERROR or CRITICAL log entries.
- Combined form architecture contains exactly one image widget with size [300, 400] and no oe_avatar class.
- Original application database and configuration were not changed. Original addon backup: /tmp/fixed-asset-before-image-resize-20261230.
