Reference commit: `56cfccd4` — emadco88 — 2026-12-19
Subject: REFACTOR use json_metadata and json_message compatible with central api

Current changes before commit:
- Support Central cashier accounts and treasury transfers in the cashier journal without changing drawer openings or shift closure.

Files changed:
- `__manifest__.py`
- `models/journal.py`
- `models/journal_workflow.py`
- `i18n/ar.po`, `i18n/ar_001.po`
