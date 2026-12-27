2e4fdd7e | hager yasser | 2026-12-27 | fix(ab_purchase): prevent division by zero for batches with invalid unit conversions

- Excluded batches with missing products, units, or invalid recorded unit conversions from return availability calculations.

Current changes before commit:

- Add 343 missing Arabic translations to each catalog for purchase menus, invoice and notice fields, supplier claims, reports, statuses, validation messages, and view titles.
- Cover all 464 terms exported from Odoo 19 while preserving all 158 existing message IDs, including older messages no longer exported. Each catalog now contains 501 entries.
- Align current references with the export and include the original field references used by Odoo for inherited purchase labels, so quantity, prices, bonus, expiry, and taxes display in Arabic at runtime.
- Use consistent approval terminology in submitted-invoice messages and correct the Internal Type label. Maintain identical translations for ar and ar_001 with their respective language headers.

Files changed:

- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/changelog.d/2026-12-27-arabic-translations.md

Verification:

- Exported /tmp/ab_purchase-ar-fix.pot from the isolated local codex_opening_clean_20261224 database before editing.
- Both catalogs pass msgfmt --check-format. Checked exported-term coverage, preserved message IDs, unique entries, matching Arabic catalogs, placeholders, and HTML structure.
- Targeted ab_purchase upgrade passed on that isolated database. A temporary addons path excluded an unrelated invalid backup directory that blocked the initial upgrade attempt; no project directories were moved or renamed.
- Passed 18 runtime checks for English versus Arabic actions and menus, inherited and local field labels, the translated Submit button, a Python validation message, and a frontend dialog translation. Evidence: /tmp/purchase-ar-fix/runtime-results.json.
- Changes remain local and uncommitted on dev-migrate19. No remote deployment or live database upgrade was performed.
