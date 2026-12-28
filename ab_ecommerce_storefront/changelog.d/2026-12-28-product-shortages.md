# Storefront product shortages — 2026-12-28

## Current changes before commit:

- Add **Define Shortages** (`تحديد النواقص`) to the Abdin Products list and kanban toolbars. Open a dedicated product list with an **Upload Excel** button, editable shortage flags and a restore action.
- Support the supplied market-shortage workbook directly through its `كود الصنف` column, as well as `code` / `item code` headers. Ignore product names and selling prices. Preserve leading zeros supplied as text, deduplicate codes, reject formulas and bound workbook size/rows.
- Add imported codes to existing shortages, or restore only products explicitly listed in the uploaded file. Reject unmatched or ambiguous codes before changing any product, with the affected codes in the error message.
- Keep marked products published but sold out on storefront cards, product pages, stock filters and offer eligibility. Block adding them to a cart, paying an existing cart and confirming a draft website order, including products allowing backorders.
- Preserve physical inventory, stock snapshots, displayed-stock settings, product names and prices. Source-product flags survive ordinary website synchronization.
- Enforce authorized product/inventory manager or administrator access on direct writes and actions. Validate normal ORM write access and the allowed companies of linked website products. Prevent directly overwriting the stored template mirror. Uploads use transient-record ownership and explicit ACLs.
- Add English source and both Arabic catalogs for the page, upload instructions and errors. Preserve unrelated uncommitted permission work.

Files changed:

- `__manifest__.py`
- `models/__init__.py`
- `models/product_shortage.py`
- `models/shortage_xlsx.py`
- `models/stock_availability.py`
- `security/ir.model.access.csv`
- `views/product_shortage_views.xml`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-28-product-shortages.md`

## Validation

- Targeted storefront upgrade passed on neutralized database `codex_shortage_20261228`, cloned from an existing development snapshot. Used this checkout's addons, `/tmp/ab_shortage_validation`, ports 5069/5072, workers=0, cron threads=0 and no HTTP. No live database upgrade, import, deployment or service restart was performed.
- **20 focused tests passed, 0 failures and 0 errors.** Covered the actual supplied workbook, Arabic headers, price/name/quantity preservation, additive import/restoration, unmatched/duplicate codes, positive-stock availability, fast catalog filtering, offers, cart/payment/confirmation, direct unauthorized access, normal product staff, inventory manager, inherited administrator access and denied cross-company updates.
- Runtime checks confirmed the action name, upload button, shortage field label and unmatched-code error in `ar_001`. Both catalogs passed `msgfmt --check-format`; exported POT entries were used for new references.
- Supplied workbook: one sheet, 274 data rows, 274 distinct product codes. The older development snapshot matches 247 codes and lacks 27. This is a snapshot diagnostic, not a claim about the live catalog. No supplied workbook changes were applied to live products.
- Python/XML syntax, manifest data paths, unique ACL identifiers and diff whitespace passed. Development QA source and test result are retained under repository `outputs/validation/storefront-shortages-20261228/`, outside the runtime addon.
- Limits: no interactive browser check or clean fresh installation was performed. The inherited validation snapshot emits existing legacy SQL-view/table warnings and missing historical filestore-attachment messages; focused tests and the targeted upgrade completed successfully.

## Recent relevant commit

Commit: `202f7161c78bd527c76074a2ec268121fa6564b1`
Author: Mohamed Fawzy
Date: 2026-12-07 10:59:55 +0200
Original subject: `ab_ecommerce_storefront/IMP: show publication stock issues beside offer products`

- Added product-specific stock issues for offer publication; shortages now reduce the quantities consumed by that validation.

Files changed:

- `models/stock_availability.py`
