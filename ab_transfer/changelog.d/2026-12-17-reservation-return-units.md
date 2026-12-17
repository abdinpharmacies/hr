129779df | hager yasser | 2026-12-17 | ab_transfer/FEAT: support return units with largest unit selected by default

- Added selectable units to the separate physical return-to-Central screen.

Files changed:

- ab_transfer/changelog.d/2026-12-17-return-unit-selection.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/receipt_return.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml

Current changes before commit:

- Apply unit selection to Reserve for Return/Action, the same-store pending-main workflow used by Data Entry purchase notices.
- Default catalog and previous-receipt lines to the largest active unit. Preserve recorded batch conversion, whole-unit input, receipt provenance and exact retry identity.
- Display reservation availability and prices in the chosen unit, while submitting the existing integer pieces payload. Ordinary store transfers retain their pieces entry.
- Reuse existing translated strings; both Arabic catalogs pass format and translated-value checks. Exported the deployed Odoo 19 POT without replacing translations.
- Fix the OWL Add-item crash in both unit selectors: use the component returnUnit lookup instead of calling Number from template context, where OWL resolves it as the missing ctx.Number function.
- No fields, field types, dependencies, hooks, security rules or destination settings changed.

Files changed:

- ab_transfer/changelog.d/2026-12-17-reservation-return-units.md
- ab_transfer/models/pending_receipt.py
- ab_transfer/models/receipt_return.py
- ab_transfer/static/src/transfer_window.js
- ab_transfer/static/src/transfer_window.xml

Verification:

- Headless Chrome with the actual Odoo OWL compiler reproduces ctx.Number is not a function from the previous template when clicking Add. The corrected full templates render catalog Add in reservation and ordinary transfer modes; both selectors default to BOX and update rendered BOX/Strip quantities without lifecycle errors. Test harness/evidence: /tmp/build-transfer-render-test.py and /tmp/transfer-unit-render-{before,after}.{html,dom}. No live stock or accounting records changed for this repair.

- Frontend checks pass catalog/receipt selection, BOX default, BOX/Strip conversions, fractional/over-limit rejection, selected-unit totals, frozen retries, receipt provenance and unchanged ordinary-transfer batch quantities. Existing physical-return tests still pass.
- Live current databases: Central erp19 on vps-demo-erp19 and Branch abdin_replica19 on proxmox-1. No test database, product, supplier, employee or inter-branch transfer created.
- Purchase RU-20261217-B1-01 (354312), batch 2827161, product 53356: 2 BOX = 4 Strip, purchase total 67.00. Normal posted purchase released and received at Branch store 1.
- Deployed frontend methods defaulted to BOX, converted 2 BOX to 4 Strip, and submitted reservation RSV/78/243 with UUID 41249a62-df5c-4a2c-a476-21573e28c0e6 through the live Branch API. Central saved balance became 0 and pending_main became 4.
- Posted credit notice RU-20261217-B1-N01 (68501): 1 BOX = 2 Strip, amount 33.50. Consumed pending_main only; saved balance stayed 0. Released remaining 1 BOX through Pending by Batch and received it at Branch.
- Final saved balance for the new batch is 2 Strip in both ledgers; net pending_main and pending_store are 0. One original reservation debit and one release credit remain after replaying both original requests.
- Purchase journal 503417 balances 67.00/67.00; notice journal 503418 balances 33.50/33.50. Both posted; documents remain in current databases for review.
- Read-only checks pass public-user access denial, catalog metadata, receipt remaining limit and runtime Arabic strings. Main Branch Odoo service reloaded for the correction; queue runner unchanged. No browser click-through was available: actual deployed frontend methods and live workflow APIs were used.
- Local targeted module-upgrade validation remains limited by the previously identified missing ab_inventory.model_ab_inventory_header XML ID; no unrelated metadata repair or live schema upgrade performed.
- Evidence scripts and request/replay data are under /tmp/live-return-cycle-* and /tmp/live-cycle-*; no tests shipped in the addon. No commit created.
