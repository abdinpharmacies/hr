# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 3db5d596 | emadco88 | 2026-07-28 | INIT commit pos19

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `report_xlsx/tests/__init__.py`
- `report_xlsx/tests/test_report.py`
