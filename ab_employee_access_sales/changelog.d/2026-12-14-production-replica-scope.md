# Match production employee POS store scope

Previous module commit: 04e5ec60 | Alhassan Hossny | 2026-12-14 | ab_employee_access_sales: honor replica POS scope

Current changes before commit:

- Apply the replica's allowed sales store list to employee POS when the list is populated.
- Fall back to active sales stores when the replica has no allowed sales stores, while retaining employee permissions and Branch connection readiness checks.

Validation:

- The targeted addon upgrade passed in a disposable copy of `callcenter` on ports 5069 and 5072.
- ORM checks passed for both replica list states, and an Arabic menu differed from English at runtime.
- Both Arabic catalogs passed `msgfmt --check-format`.

Files changed:

- `ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py`
