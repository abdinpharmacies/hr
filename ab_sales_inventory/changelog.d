Current changes before commit:

- Name the external sales backend explicitly in backend selection and validation messages.

Files changed:
- ab_sales_inventory/README.md
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py

1a84f8344 | emadco88 | 2026-12-05 | ab_sales_inventory/ FIX for ab_sales_cashier

- ab_sales_inventory/ FIX for ab_sales_cashier.

Files changed:
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/backend.py

5b25a4d90 | emadco88 | 2026-12-05 | ab_sales_inventory/ FIX performance by adding ab_sales_line.header_id index and other fixes

- Improve native sale line lookup and cashier performance.

Files changed:

- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/pos.py

Current changes before commit:

- Reuse server-fetched preliminary product stock across draft line pricing during a single native Submit or Retry. Final allocation still checks stock separately under the store lock.

Files changed:
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/changelog.d

e265eaabf | emadco88 | 2026-12-05 | ab_sales_inventory: use the original sale ID for native returns and refunds

- Resolve native refund and stock evidence through the local original sale. Classify native returns at creation and retain branch restrictions on headers and lines.
- Keep stock restoration and settlement in their explicit workflow actions.

Files changed:

- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/security/record_rules.xml
- ab_sales_inventory/views/native_sales.xml

ff7e83cac | emadco88 | 2026-12-05 | ab_sales_inventory/ FIX inventory lookup and treat unknown as zero stock

- Improved native POS stock handling.

Files changed:

- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/sale.py

93bf87077 | emadco88 | 2026-12-05 | ab_sales_inventory/ FIX huge online queries for balance
- Switched catalog search to scoped local stock snapshots.

Current changes before commit:
- Accept a reasoned shortage on Submit or Retry when stock is unknown. Allocate no unverified batches and retain the outstanding quantity for reconciliation.

Files changed:
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/changelog.d

488361bf3 | emadco88 | 2026-12-05 | ab_sales_inventory/ UPD Track shortage confirmations and guard returns and cancellations

Current changes before commit:
- Filter local catalog and barcode results using scoped snapshots. Refresh branch batch prices and reservation-adjusted stock only for a selected product.

Files changed:
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d

1f307a119 | emadco88 | 2026-12-05 | ab_sales_inventory/ FIX lock

Current changes before commit:
- Preserve approved sale evidence while recording shortage confirmations. Guard cancellation and returns against unresolved online stock issues.

Files changed:
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/changelog.d

0cffd9a72 | emadco88 | 2026-12-05 | ab_sales_inventory/ FIX sales on broken connection with central (sell whatever happens rule)

Current changes before commit:

- Keep the store lock and stock snapshot write during checkout so competing tills cannot reserve the same available quantity.

Files changed:
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/changelog.d

405f1f10f | emadco88 | 2026-12-05 | ab_sales_inventory/ FEAT Allow sales and returns without a Central connection or stock snapshot

Current changes before commit:

- Show local catalog matches with unknown stock and retain unverified orders as editable drafts. Retry uses the same bill and validates stock and employee access before approval.

Files changed:

- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/changelog.d

35c0b3df | hossam elsheikh | 2026-12-01 | ab_sales_inventory: Preserve return drafts and limit returns to confirmed stock

- Preserved return drafts and limited returns to confirmed stock.

Files changed:

- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py

Current changes before commit:

- Use the same eligible stock for POS buttons and approval. Revalidate the price at posting and allocate by earliest expiry across the applicable batches.
- Keep the charged price, source price and source cost in their existing posting records and compare quantities at stock precision on retry.

Files changed:

- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/sale.py

6059a23a | Hossam Elsheikh | 2026-12-01 | ab_sales_inventory: Page POS product searches and load prices from stock batches

Current changes before commit:

- Preserve the selected quantities when reopening a native return draft and recheck the return window.
- Identify the missing Submit Sales Returns permission when an employee attempts to submit a return.
- Open the native return screen from the original bill and retain its Send to Cashier workflow after employee login.

Files changed:

- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/models/returns.py

6059a23a | Hossam Elsheikh | 2026-12-01 | ab_sales_inventory: Page POS product searches and load prices from stock batches

- Paged POS product searches and read prices from available stock batches.

Current changes before commit:

- Use the posted stock limit when loading native return lines and submitting returns, with unit conversion at stock precision.

Files changed:

- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py

Current changes before commit:

- Page the native POS product search in name order and calculate availability for the candidates needed to fill the result list. Match barcodes independently of the name and code scan. Preserve price rounding, services and stock filters.

- Build native POS line price badges and balances from the same batch read. Product search continues to request balances only.

Files changed:

- ab_sales_inventory/models/pos.py
- ab_sales_inventory/changelog.d

Commit: 03593cc5724b3d448e9e0d154df1963079e78209
Author: Hossam Elsheikh
Date: 2026-11-17
Original subject: ab_sales_inventory/UI: hide Inventory Stores field without changing permissions

- Hide the Inventory Stores section on the user form by deactivating its inherited view.
- Retain the underlying field, saved store assignments and all existing permission logic. No cashier or cash-shift files are changed.
- Bump the branch module to 19.0.1.1.3 and document this UI-only change.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/views/res_users_stores.xml

Verification:

- Transactionally load the view and inspect the resolved user form: inventory_store_ids is absent, the model field remains available, and every record-rule domain is unchanged. Test metadata changes rolled back.
- Source syntax and both Arabic catalog format checks passed. Worktree changes only; no running instance upgrade or remote deployment was performed.

Commit: 52233dce8914609d00111e4e433d743fa1d83140
Author: hossam elsheikh <hossam.m.elsheikh@gmail.com>
Date: 2026-11-08T11:20:30+02:00
Original subject: refactor(ab_sales_inventory): use central stock cache without local ledger

- Previous module change: refactor(ab_sales_inventory): use central stock cache without local ledger.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/__init__.py
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/models/stock_support.py
- ab_sales_inventory/security/security_groups.xml
- ab_sales_inventory/views/res_users_stores.xml

Historical change details (branch ledger removal):

- Keep branch store assignments, stock-scope locking, and product-UoM conversion available without installing the inventory ledger.
- Require central snapshots for native stock reads and approvals; remove branch movement fields and local movement posting paths.
- Preserve the pending fractional reference-unit sale and return changes.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/__init__.py
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/models/stock_support.py
- ab_sales_inventory/security/security_groups.xml
- ab_sales_inventory/views/res_users_stores.xml

Recent relevant commit:

- Commit: 3d19a4af
- Author: Hossam Elsheikh
- Date: 2026-11-05
- Original subject: refactor(ab_sales_inventory): expose product-UoM hooks for stock allocations
- User-facing change: native sales allocation uses product unit hooks.

Files changed:

- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/sale.py

Current changes before commit:

- Allocate sales and returns in fractional reference units with canonical unit pricing.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py

Current changes before commit:

- Allocate sales and returns in fractional reference units with canonical unit pricing.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py

Current changes before commit:

- Extract native approval evidence and POS balance/stock lookup methods so central synchronization can reuse approval and pricing logic with JSON cache evidence.
- Keep the default native allocation and inventory behavior in the existing implementation.

Validation: Targeted upgrade and central-sync lifecycle/freshness checks on disposable databases.

Files changed:

- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/sale.py

Recent relevant commit:

- Commit: c98e1e1b
- Author: Alhassan Hossny
- Date: 2026-10-28
- Original subject: ab_sales_inventory/fix: post stock exactly once at sale and return approval

Historical notes recorded in that commit:

Recorded change summary:

- Attribute every new local payment or refund to the employee authenticated by the PIN session while retaining the service user only for compatibility.
- Restore stock exactly once when an approved local return is sent to Cashier and reject refund settlement when that restoration is incomplete.
- Keep cashier settlement payment-only so sale approval is the sole sale deduction and refund collection never creates an additional stock movement.
- Show the operational employee in local payment history and maintain both Arabic catalogs from the exported Odoo template.
- Allow the cancellation wizard to open before its mandatory reason is entered, then validate the reason on confirmation.
- Permit audited cancellation of legacy pending native invoices only when no stock or payment activity exists; retain normal reversal for current approvals and reject ambiguous historical stock activity.

Validation: The targeted three-module upgrade passed. The 54-assertion rollback lifecycle verified one stock deduction on sale approval, no stock movement on collection, one restoration on return submission, no stock movement on refund settlement, PIN employee attribution, branch isolation and complete fingerprint restoration with every E-Plus connector blocked. A targeted `ab_sales_inventory` upgrade and rollback-only validation on legacy invoice N-18942 confirmed that the unsaved cancellation dialog keeps the reason mandatory, creates no stock or payment effect, and restores the original pending state after rollback. Python, XML, Arabic catalog and whitespace checks passed, and the running Odoo process was gracefully reloaded.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/views/native_sales.xml

Earlier recorded changes:

- Deduct local stock during sale approval, using exact unit conversion, matching-price FEFO source allocation and one atomic pending transition.
- Record immutable allocations, sold-without-stock shortages and one-time cancellation reversals without company-based sales scope.
- Keep cashier settlement payment-only, reject incomplete legacy pending snapshots and preserve request/payment idempotency.
- Add administrator-only pending cancellation, branch-scoped shortage reporting and cancelled-state protections.
- Separate cashier cash-count models and employee cashier access into optional addons.
- Replace hardcoded cashier Arabic labels with English source strings and maintain both Arabic catalogs.
- Preserve the authenticated POS employee on sold-without-stock audit rows.
- Keep branch-assigned payment and cashier-balance access stable when ordinary users switch active companies, while retaining company scope for managers.
- Honor Sales Manager access before applying lower inventory-user store restrictions in native POS and cashier flows.

Validation: A fresh isolated installation passed with E-Plus and cashier modules absent, followed by successful optional cashier/employee-bridge installation and targeted upgrades. Rollback-only suites passed 33 core approval/inventory/cancellation checks and 27 cashier/refund/security checks. Six independent-cursor concurrency checks passed for oversell prevention, exact exhaustion, serialization retry, and settlement-versus-cancellation. Server validation compiled 122 English/Arabic views, resolved 23 actions, verified runtime translations, and compiled 24 target JavaScript files plus OWL templates. The named-user Cash Management Playwright suite passed ten allowed branch cases, five denied-store cases and one complete rollback-only native sale lifecycle.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/__init__.py
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/cancel_wizard.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/security/ir.model.access.csv
- ab_sales_inventory/security/record_rules.xml
- ab_sales_inventory/security/security_groups.xml
- ab_sales_inventory/views/native_cancel_wizard.xml
- ab_sales_inventory/views/native_sales.xml

836e082b | Alhassan Hossny | 2026-10-19 | ab_sales_inventory/fix: defer stock posting to cashier and repair native POS flows

- Deferred native stock posting to cashier settlement and repaired native POS, return and price-search flows.
- Added isolated and live validation evidence for the previous cashier-posting design.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/changelog.d
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/cashier.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/security/record_rules.xml
- ab_sales_inventory/views/native_sales.xml

620bec92 | Alhassan Hossny | 2026-10-18 | feat(ab_sales_inventory): add native POS stock, cashier payments and refunds

- Serialize branch configuration, cashier projections and native unit inputs against concurrent snapshots.
- Add an explicit per-store native sales backend while retaining the existing POS and cashier interfaces.
- Post immutable sales through scoped stock reservations and restore original allocations for returns, including authorized shortage reconciliation.
- Settle native payments and refunds exactly once, record employee-authorized cash counts and prevent raw payment or cash-balance edits.
- Enforce branch/company and employee-session permissions, freeze service classifications and protect units used by posted sales.
- Preserve local promotion and contract pricing/refund calculations without external database access and supply both Arabic catalogs.

Files changed:

- ab_sales_inventory/README.md
- ab_sales_inventory/__init__.py
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/changelog.d
- ab_sales_inventory/i18n/ar.po
- ab_sales_inventory/i18n/ar_001.po
- ab_sales_inventory/models/__init__.py
- ab_sales_inventory/models/backend.py
- ab_sales_inventory/models/cashier.py
- ab_sales_inventory/models/pos.py
- ab_sales_inventory/models/returns.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/security/ir.model.access.csv
- ab_sales_inventory/security/record_rules.xml
- ab_sales_inventory/security/security_groups.xml
- ab_sales_inventory/static/src/returns/native_return.js
- ab_sales_inventory/static/src/returns/native_return.xml
- ab_sales_inventory/views/native_sales.xml

Validation:

- Fresh isolated installation, targeted upgrades, behavior/security checks, translation validation and operational evidence are recorded in `ab_independence_dev_plans/13_phase_1_6_execution.md`.


Current changes before commit (2026-11-05):
Reference commit: 6262be0f — Hossam Elsheikh — 2026-11-03
Original subject: ab_sales_inventory/refactor: expose approval and POS stock hooks for central synchronization
- Add a unit-metadata hook so synchronization modules can store ab_product_uom on new allocations and approval context. Default native behavior remains available to other installations.
Files changed:
- ab_sales_inventory/__manifest__.py
- ab_sales_inventory/models/allocation.py
- ab_sales_inventory/models/sale.py
- ab_sales_inventory/changelog.d
