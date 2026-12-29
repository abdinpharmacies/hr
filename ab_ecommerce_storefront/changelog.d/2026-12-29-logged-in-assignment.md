# Logged-in customer service assignment — 2026-12-29

## Current changes before commit:

- Rotate automatic website-order and prescription assignments between eligible follow-up employees with an existing, non-revoked Odoo login session within the configured session inactivity lifetime.
- Use native device logs and the native session-store existence check. Chat presence, inactivity and manual busy status no longer determine assignment eligibility.
- Stop selecting logged-out employees even when historical device logs still say non-revoked. Count employees once across multiple devices; another logged-in device keeps an employee eligible.
- Preserve company boundaries, eligible follow-up roles, manager/admin exclusions, existing assigned orders and authorized manual assignments. Leave new orders unassigned when no eligible employee has a login session.
- Add no user-facing strings, fields, ACLs, scheduled jobs or session hooks.

Files changed:

- `models/call_center_assignment.py`
- `changelog.d/2026-12-29-logged-in-assignment.md`

## Recent relevant commit

Commit: `51a8ed375b124ac37e2e47a295bed33829fe800c`
Author: Mohamed Fawzy
Date: 2026-12-29 10:14:34 +0200
Original subject: `ab_ecommerce_storefront/FIX: restrict customer service assignment to follow-up employees`

- Restricted automatic assignment to company follow-up employees with fresh online chat presence; this change replaces the chat-presence requirement with logged-in sessions.

Files changed:

- `models/call_center_assignment.py`
- `views/call_center_order_views.xml`
- `views/prescription_order_views.xml`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-29-followup-assignment.md`
- `changelog.d/current.md`

## Validation

- Targeted upgrade of `ab_ecommerce_storefront,ab_followup_qa` passed on the existing idle neutralized development database `codex_call_center_20261228`, using this checkout and `/tmp/ab_call_center_validation`. Workers=0, cron threads=0, no HTTP, alternate ports 5369/5372.
- **6 executed test methods passed, 0 failures and 0 errors.** Odoo statistics include setup/teardown as two additional entries.
- Covered round-robin assignment, stale/away/busy chat presence, online presence without a login, native logout and session rotation, multiple sessions per employee, missing files, revoked/expired sessions, inactive accounts, role/company exclusions, prescription assignment, retained manual/existing assignments, record ownership and denied user creation of forged device logs.
- The logout tests use Odoo's real session store and native `Session.logout()`/session rotation with a mocked HTTP request. No live browser login/logout was executed.
- Python AST parsing, diff whitespace and both Arabic catalogs' `msgfmt --check-format` passed. No English or Arabic UI strings changed.
- The first QA run passed four methods and hit two mocked-language serialization errors in logout fixtures. Corrected the request fixture; the final run passed all six methods.
- Existing snapshot warnings for historical filestore files, legacy tables/constraints and a partially removed Telegram model remain outside this change. No production deployment, live DB upgrade or service restart was performed.
- QA source and reproduction notes: `outputs/validation/logged-in-assignment-20261229/`. Final log: `/tmp/ab_call_center_validation/login-assignment-final-20261229.log`.
