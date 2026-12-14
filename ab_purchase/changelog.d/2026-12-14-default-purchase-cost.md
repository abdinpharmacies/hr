9d267f6b | emadco88 | 2026-12-06 | ab_purchase: clarify external references on purchases, notices, and supplier claims

- Clarify external reference labels on purchase lines.

Files changed:

- ab_purchase/models/ab_purchase_line.py

Current changes before commit:

- Initialize a new invoice line's purchase price from the Sub Product default cost when neither same-supplier nor any-supplier purchase history exists.
- Preserve historical price priority, unit conversion, selling prices, taxes, and conversion warnings. An existing zero historical price does not trigger the fallback.

Files changed:

- ab_purchase/models/ab_purchase_line.py
- ab_purchase/changelog.d/2026-12-14-default-purchase-cost.md

Verification:

- Isolated method checks passed for same-supplier priority, any-supplier fallback, historical conversion, zero historical prices, invalid conversions, and unchanged selling price and taxes.
- Rollback-only Odoo checks passed for product and supplier onchange with default costs of 75 and zero, and denied public-user creation onchange. No business records were retained.
- No user-facing source strings changed; neither Arabic catalog needs updates.
- Targeted ab_purchase upgrade on migrate19_worktree_test_20261129 exited 0. Existing unrelated missing report models and inconsistent replication module states remain in /tmp/ab_purchase_price_fallback_upgrade.log.
- Development checks and logs: /tmp/ab_purchase_price_fallback_check.py and /tmp/ab_purchase_price_fallback_check.log.
