# Use replica stores in employee POS

Previous module commit: 09729f72 | Alhassan Hossny | 2026-12-13 | ab_employee_access_sales/fix: scope POS sessions to connected stores

Current changes before commit:

- Show the replica's sales stores after applying employee store permissions.
- Prefer the replica's default store when its new Branch API connection is ready.
- Require a ready Branch API connection before opening or using an employee POS session.

Validation:

- The targeted addon upgrade passed on a disposable copy of `callcenter` using ports 5069 and 5072.
- ORM checks found four visible replica stores, two ready connections, and the replica default; an unready connection and an out-of-scope store were rejected.
- Both Arabic catalogs passed `msgfmt --check-format`, and an Arabic menu differed from English at runtime.

Files changed:

- `ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py`
