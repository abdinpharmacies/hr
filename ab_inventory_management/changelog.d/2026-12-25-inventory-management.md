# Current changes before commit:

- Add the Central correction request, per-store hold, and audit history.
- Connect acknowledged store approvals to the existing stock reservation receiver.
- Convert verified reservations, stage partial releases, recall unreceived releases, and track applied Branch receipts.
- Scope manager access to assigned stores and companies and localize the workflow in both Arabic variants.

- Authorize unused reservation cancellation from Central and preserve the original hold after Branch reconciliation.
- Record physical customer returns in a quarantined stock state and link them to the original correction history.
- Require an explicit recount after a discrepancy and show unresolved in-transit transfers on the store line.

- Let managers approve resale of eligible quarantined returns through a linked corrected receipt or authorize store disposal.
- Record the store disposal reference and reduce quarantine only upon confirmed disposal or corrected receipt. Preserve the original return and batch hold.

Files changed:

- `__init__.py`
- `__manifest__.py`
- `changelog.d/2026-12-25-inventory-management.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/correction.py`
- `models/disposition.py`
- `models/quarantine.py`
- `models/release.py`
- `models/stock.py`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `security/security_groups.xml`
- `views/correction.xml`
- `views/menus.xml`

Development verification passed on a disposable Odoo 19 database for scoped manager access, hold acknowledgement, reservation replay, 10-piece conversion, partial recall, receipt replay, closure, and the Arabic menu.

A loopback HTTPS test against the disposable Central database covered correction reservation and receipt acknowledgement loss, cancellation, and quarantined return replay. Additional fixture checks covered discrepancy recount, pending supplier-notice netting, and in-transit review.

The disposable HTTPS rehearsal exercised resale approval, recall and reapproval, disposal authorization, lost acknowledgements, and exactly-once quarantine offsets.
