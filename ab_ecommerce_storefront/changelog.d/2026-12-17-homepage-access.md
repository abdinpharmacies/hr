# Homepage-only staff permission — 2026-12-17

## Current changes before commit:

- Add View Website Homepage / عرض الصفحة الرئيسية للموقع as the first of nine choices in both staff editors. Order the group name search only for the two module-owned checkbox fields; leave unrelated selectors unchanged.
- Show Site → Homepage for that operation and keep Menu Editor, Content, current-page tools, Reporting and Configuration behind Website Tools.
- Display the public homepage in a module-owned backend client action for the homepage-only role, preserving the Site → Homepage dropdown and other authorized operation menus. Do not redirect the entire backend tab to `/` or grant website-editor membership. Administrators and Website Tools users retain Odoo's native website-preview action. Validate role before reading that single configured action with sudo.
- Render homepage product data with the website's public user and company for homepage-only staff; do not grant access to internal product records or private wishlist data.
- Preserve independent barcode and other operational menu paths. No frontend menu service, sidebar component or shared widget is overridden.

## Validation and observed deployment state

- Read-only inspection of the actual trial account in `ecom19` confirmed the barcode permission and internal-user group are effective. The web-menu payload contains the Website app with a launch action, the product menu and Product Barcode Checks. No live account, menu or database record was modified. Existing browser menus require a page reload or a new sign-in after assigning operations.
- The targeted storefront upgrade completed with exit 0 in `scratch_staff_offers_password_20261217`, the isolated validation database, with HTTP disabled, workers/cron threads 0 and ports 5069/5072.
- Added five test methods for first-choice order, homepage-only menus and editing denial, preserving the native editor, sidebar roots/actions for every operation, and public homepage catalog access while internal costs remain denied. The full suite passed 43 test methods with 0 failures/errors (45 statistics entries including setup/teardown); the final log is retained outside the runtime addon.
- Fresh POT export and scoped Arabic import cover the new label and action. Both Arabic catalogs pass `msgfmt --check-format`. Runtime checks cover the label and first position in both languages/forms.
- The navigation correction passed a dedicated HttpCase browser test in Arabic and English: the homepage renders in a usable iframe, the browser remains under `/odoo`, and Site → Homepage can be opened and selected while the backend navbar remains visible. Four focused ORM checks also passed for menu permissions, native administrator/editor routing, all operation app entries and public catalog access.
- The new iframe title is exported into the existing POT and translated in both Arabic catalogs. Keeping this scoped term in the POT prevents Odoo's PO reader from marking it obsolete during its template merge. Browser assertions verify the translated title.
- For browser validation, 45 referenced missing filestore files were copied by verified content hash into the isolated test filestore. Existing unrelated legacy-schema limitations remain described in earlier validation records. No production upgrade, inventory operation or external SQL write was performed.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/static/src/js/staff_homepage_preview.js`
- `ab_ecommerce_storefront/static/src/xml/staff_homepage_preview.xml`
- `ab_ecommerce_storefront/security/security_groups.xml`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/models/website.py`
- `ab_ecommerce_storefront/wizard/staff_user.py`
- `ab_ecommerce_storefront/views/staff_operation_views.xml`
- `ab_ecommerce_storefront/views/staff_user_views.xml`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/i18n/ab_ecommerce_storefront.pot`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-17-homepage-access.md`

## Relevant committed history

Commit: `123e3a7c`
Author: Mohamed Fawzy
Date: 2026-12-16
Original subject: `ab_ecommerce_storefront/IMP: add an administrator-managed staff directory`

- Establish the staff directory extended by this permission; its original file list is retained in the earlier staff-operation change record.
