Reference commit: `620a699b` — demo-erp19 — 2026-12-19
Subject: MAJOR UPD add json_metadata and json_message to synced headers

Current changes before commit:
- Accept online treasury transfers into Central cashier accounts, with one balanced posting per Branch reference and no drawer or Accounting journal effects.

Files changed:
- `__manifest__.py`
- `models/journal.py`, `models/journal_mirror.py`
- `i18n/ar.po`, `i18n/ar_001.po`
