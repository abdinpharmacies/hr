ee1ee8bb | hager yasser | 2026-12-17 | ab_transfer/FEAT:  show available quantity in source batch options

- Show each source batch's available pieces beside its number.

Files changed:

- ab_transfer/changelog.d/2026-12-17-source-batch-availability.md
- ab_transfer/static/src/transfer_window.xml

Current changes before commit:

- Default receipt-based transfer returns to the largest active product unit and allow choosing other active units.
- Add transient unit metadata to return rows using the batch's recorded sales_reference_per_piece. Display balance columns in the chosen unit and limit entry to whole selected units and whole physical pieces.
- Preserve physical quantity when switching units if the new count is integral; otherwise reset the input and explain why. Invalid/missing conversions disable the affected line without inventing a conversion.
- Convert selections to the unchanged id/pieces confirmation payload. Preserve server stock/access/previous-return checks and restore selections on changed-stock responses.
- Freeze the original store/receipt/key/pieces request after uncertain delivery. Reuse it on retry; unlock editable inputs only after a confirmed validation error or changed-stock response.
- Add new English/Arabic labels and validation messages through the exported POT, preserving existing translations in ar.po and ar_001.po.
- No fields, field types, tables, dependencies, hooks or security configuration changed. Selected units/quantities remain presentation state; qty_sent stays an Integer in physical pieces. Receipt picker and ordinary transfer dispatch retain their existing behavior.

Files changed:

- ab_transfer/changelog.d/2026-12-17-return-unit-selection.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/receipt_return.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml

Verification:

- Actual TransferWindow methods pass BOX/Strip default/conversion tests, whole-only entry, noninteger unit-change reset, selected-unit balances/maximum, over-limit rejection, unchanged payload, changed-stock recovery, frozen uncertain retries, validation-error unlock and invalid-conversion cases.
- Existing abdin_replica_branch19 read-only tests verify real product unit metadata, invalid recorded factors, unchanged Integer transfer quantity/Float inventory quantity field types, public-user access denial and runtime Arabic translations.
- Both catalogs pass msgfmt --check-format. Python/XML syntax, compiled backend selector/input assets and diff whitespace checks pass.
- Targeted ab_transfer upgrade on isolated 5069/5072 ports remains blocked by the pre-existing missing XML ID ab_inventory.model_ab_inventory_header in security/record_rules.xml:36. Unrelated security/database metadata was not repaired.
- Test evidence outside addon: /tmp/branch19-return-units-test.cjs, /tmp/branch19-return-units-backend-results.txt, /tmp/branch19-return-units-assets-results.txt and /tmp/branch19-return-units-upgrade.log. No test database or actual return created; PyCharm processes were not restarted. Local code only, no remote deployment or commit.
