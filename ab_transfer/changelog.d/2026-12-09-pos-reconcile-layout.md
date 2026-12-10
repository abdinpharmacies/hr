eb5f84e1 | Hossam Elsheikh | 2026-12-09 | ab_transfer: align Pending Stock and Transfer POS in the centered header group

Current changes before commit:

- Keep Pending Stock and Transfer POS scoped to the matching draft store.
- Check outstanding shortages and unsynced saved movements before dispatching, independently of invoice delivery.

Files changed:

- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-09-pos-reconcile-layout.md
- ab_transfer/models/workflow.py
- ab_transfer/static/src/pending_stock.xml
- ab_transfer/static/src/transfer_window.xml
