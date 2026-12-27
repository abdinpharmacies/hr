2994291f | demo-erp19 | 2026-12-24 | ab_purchase/ When creating a purchase notice, type the Doc Code printed on the bill into the Invoice field. Each match now shows Doc Code · Supplier · Store so staff can choose the correct invoice.

- Show the invoice document code, supplier and store when linking a purchase notice.

Files changed:

- ab_purchase/changelog.d/2026-12-24-notice-invoice-picker.md
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/views/ab_purchase_notice_header.xml

39ab434a | erp19 | 2026-12-24 | ab_inventory/ UPD , accept uom 0.51 and 5.33 and 2.34 ..etc

- Preserve normalized stock quantities and existing supplier-notice conversion rules for fractional purchase units.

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

Current changes before commit:

- Add an explicit notice store and a module-owned batch picker. Search the actual batch number or product code; show product, batch number, expiry, unit, selling price, unit cost, returnable quantity/bonus and original document/supplier without presenting record IDs as batch numbers. Remove name and barcode matching at the user's request to limit the feature to the requested search keys.
- Add the optional text column batch_number to ab_product_source after explicit authorization. Enter the real number through the source or purchase line; display it through a nonstored related field on notice lines. Preserve leading zeros and allow the same manufacturer number on distinct source records; leave old sources unnumbered without generated values or a backfill.
- Include the batch number in the existing authorized Pending Main invoice-edit workflow while keeping its stock, journal, receipt and access restrictions.
- Filter returnable stock at the selected store before pagination; exclude depleted and already-entered sources, retain bonus-only sources, and apply the same filtering to Get All Lines. Keep existing selected lines readable after their balance is exhausted.
- Allow general supplier returns to use another supplier's original source. Keep linked-invoice supplier/source/store restrictions, copy the linked invoice store, and require removing lines before changing store or invoice.
- Keep legacy notices without a guessed store. Submitted records remain readable; drafts require an explicitly selected store before adding sources or submission. Enforce source/store restrictions for direct ORM calls as well as the form.
- Scope inventory selection and posting to the notice store while retaining existing Legacy/Native stage eligibility, stock ownership, quantity conversion, cost, tax, accounting and Purchase Approval rules. Keep fresh validation after existing submission locks.
- Add archive/restore for unsubmitted notices using current write permissions. Reject a whole archive batch if any changing notice is submitted, has a posted journal or owns stock movements. Reject submission of archived notices.
- Maintain both Arabic translations and increase the module version to 19.0.1.0.6. No dependency, hook or security configuration changes.
- Add an Arabic Markdown table summarizing all current local file changes, the three added database columns and the recorded verification scope.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/CHANGES_SUMMARY_AR.md
- ab_purchase/changelog.d/2026-12-26-notice-return-batches.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/__init__.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/models/notice_batches.py
- ab_purchase/models/submitted_edit.py
- ab_purchase/static/lib/notice_batches/picker.js
- ab_purchase/static/src_notice_batches/picker.xml
- ab_purchase/views/ab_product_source_batch.xml
- ab_purchase/views/ab_purchase_header.xml
- ab_purchase/views/ab_purchase_line.xml
- ab_purchase/views/ab_purchase_notice_header.xml
- ab_purchase/views/ab_purchase_notice_line.xml

Verification:

- Upgraded only ab_purchase successfully in the isolated local codex_opening_clean_20261224 database on ports 5069/5072; no live database or branch19 changes.
- Passed 78 ORM checks covering cross-supplier posting and accounting, store/company scope, batch-number and product-code search, removal of name/barcode matching, leading zeros, repeated real numbers on separate sources, pagination, bonus-only stock, Get All Lines, linked invoices, direct ORM restrictions, legacy records, archive/restore and existing approval permissions.
- Verified that batch metadata edits through the existing Pending Main workflow preserve source identity, stock movements and journal amounts. Confirmed that only ab_product_source stores the new batch_number column; purchase and notice lines read it through their existing source relation.
- Two concurrent returns against the same source produced one posted return and one rejection after fresh validation; no negative stock or duplicate debit.
- Verified entering and saving a real batch number in the purchase invoice through an authenticated Chromium session, then searching that number in the notice picker, selecting it, saving and reloading the related number and original source link without JavaScript errors.
- Exported the module POT, merged translations into both Arabic files, passed msgfmt format checks and verified translated form and picker strings at runtime with ar_001.
- Python parsing, changed XML parsing, JavaScript syntax and git diff whitespace checks passed. Development fixtures and checks remain outside the runtime addon.
- Native fields are absent from this isolated database; Native conditions were reviewed against the existing implementation but Native end-to-end posting was not exercised.
