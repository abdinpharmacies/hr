# Monitoring UI Validation

## Current changes before commit:

- Validate append-only event access, company isolation and protected HTTP pages.
- Check English/Arabic rendering, escaped content and idempotent historical import.
- Keep validation actors and test-only credentials outside production addons.

Files changed:

- __init__.py
- __manifest__.py
- changelog.d/current.md
- security/actors.xml
- tests/__init__.py
- tests/test_monitoring.py
