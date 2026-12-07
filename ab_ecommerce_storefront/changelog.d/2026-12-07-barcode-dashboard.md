# Repeatable catalog barcode checks

## Recent relevant commit

Commit: `60a0fe07982a18566a2da86768fdffb604999421`
Author: Mohamed Fawzy
Date: 2026-12-06
Original commit subject: `ab_ecommerce_storefront/IMP: edit images from Abdin product forms`

- Add product-form operations that preserve native product permissions and existing website links.

Files changed:

- `changelog.d/2026-12-06-abdin-product-image.md`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/ab_product.py`
- `tests/__init__.py`
- `tests/test_ab_product_image.py`
- `views/ab_product_views.xml`

## Current changes before commit:

- Open the barcode dashboard from existing product buttons and the Products menu, following the classification dashboard layout without changing its components or shared styles.
- Allow repeated checks of all active linked products in a website, all active linked products in the current company, or up to 1,000 explicitly selected products. Every new check includes previously checked products; it does not only process uncategorized or previously unseen items.
- Default to local replicated `ab_product` barcode data and retain the explicit E-Plus source. No remote replication download or master barcode relationship write is introduced.
- Prepare a bounded membership snapshot in background checkpoints and check up to 100 products per batch. Products created above the captured ID boundary are included in a later check.
- Save matching, proposed, conflicting, failed and applied results, with clickable result lists and a history of independent runs. Checking never applies product changes.
- Apply reviewed changes through the existing barcode update engine, re-reading the source and comparing identities and values with the saved preview before each atomic batch. Conflicts and unavailable products are excluded from automatic application.
- Preserve reviewed E-Plus corrections during website synchronization and require explicit confirmation for clearing an existing barcode whose matched source is empty.
- Support pause, stop and resume between committed batches. Saved applied items are not repeated on resume. One active run per operator/company is enforced, and source outages stop safely with an actionable error.
- Use the existing integration queue and bus services, without adding a cron. Background jobs retain the initiating operator and company; the page also refreshes active progress periodically and cleans up subscriptions/timers on navigation.
- Protect run/result mutations with internal workflow guards, role checks, owner checks, company record rules and existing native product ACLs. No elevated recordsets are returned to RPC callers.
- Use Odoo 19 `user.activeCompany` in the module-scoped Owl action. Maintain both Arabic catalogs, including JavaScript extraction markers for labels shared with backend fields.

Files changed:

- `__manifest__.py`
- `models/__init__.py`
- `models/barcode_update.py`
- `models/barcode_dashboard.py`
- `security/ir.model.access.csv`
- `security/barcode_update_rules.xml`
- `data/barcode_queue.xml`
- `views/barcode_dashboard_views.xml`
- `static/src/js/barcode_dashboard.js`
- `static/src/xml/barcode_dashboard.xml`
- `static/src/scss/barcode_dashboard.scss`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `tests/__init__.py`
- `tests/test_barcode_dashboard.py`
- `tests/test_barcode_dashboard_ui.py`
- `changelog.d/2026-12-07-barcode-dashboard.md`

## Validation

- Odoo 19 isolated dependency installation, storefront installation and targeted upgrade were performed on `scratch_ab_barcode_dashboard_20261207` using the ecommerce addons roots, workers/cron disabled and ports 5369/5372. The installation used Arabic activation and the three legacy loyalty prerequisites already documented in the previous barcode change; no production hooks or loyalty changes were added.
- Final targeted upgrade and model/browser suite: **42 tests, 0 failures, 0 errors**, comprising 26 existing barcode tests, 15 dashboard tests and one Arabic browser flow. Final-process log: `/tmp/ab_barcode_dashboard_validation/verified-tests.log`; reproducible runner: `/tmp/ab_barcode_dashboard_validate.py`.
- Verified actual queue creation with the initiating user's ID, company and model. Regression coverage includes full-scope repeated checks, membership boundaries, multiple batches, pause/stop/resume, duplicate source ownership, stale previews, empty source confirmation, source outages, denied native writes and foreign-company/other-operator access.
- The Arabic browser flow opens the action, starts a check, reaches review before application, applies the reviewed update and checks the retained old/new values. It asserts translated title/source controls, a progress indicator and absence of horizontal overflow. Test-only synchronous queue execution makes that browser flow deterministic; a continuously running production queue worker was not exercised.
- Reviewed the successful 1456-pixel Arabic screenshot: `/tmp/ab_barcode_dashboard_validation/screenshots/scratch_ab_barcode_dashboard_20261207/screenshots/barcode_dashboard_20261207_082906_914147_test_arabic_dashboard_checks_reviews_and_applies.png`.
- Removed the scratch database and its filestore after successful verification. Screenshots, final-process logs and validation scripts remain under `/tmp/ab_barcode_dashboard_validation`.
- Early browser attempts exposed fixture authentication requirements, an inherited test DB filter and the removed company service. The final test config pins HTTP exclusively to the scratch DB, the fixture uses the existing login-anywhere group, and the component uses the verified Odoo 19 company API. Final screenshot also confirms source controls are translated after preserving JavaScript PO markers.
- Python/XML/JavaScript syntax, Arabic catalog format checks, translation coverage, file registration and whitespace checks were performed. Existing warnings concern unrelated modules/views and pre-existing duplicate labels, not the barcode dashboard.
- No working-database upgrade, Odoo restart, external database write, live barcode correction, migration, hook, demo data or new cron is part of this change. The previous live E-Plus connection limitation remains; integration reads are mocked in tests. Development tests are excluded from any production runtime package.
