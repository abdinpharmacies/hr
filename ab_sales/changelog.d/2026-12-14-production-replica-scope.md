# Match production replica store scope

Previous module commit: 9c4088bf | Alhassan Hossny | 2026-12-14 | ab_sales: select Call Center POS stores from replica

Current changes before commit:

- Read allowed sales stores and the default sales store with the same replica rules as production.
- When the replica has no allowed sales stores, use active Branch connections for store searches and remote operations.
- Keep the native Branch API contract and existing module dependencies.

Validation:

- The targeted Sales addon upgrade passed in a disposable copy of `callcenter` on ports 5069 and 5072.
- ORM checks passed for populated and empty replica scopes, and rejected a store outside a populated replica scope.
- Python syntax, both Arabic catalogs, and `git diff --check` passed.

Files changed:

- `ab_sales/models/ab_sales_header.py`
- `ab_sales/models/ab_sales_branch_api_client.py`
- `ab_sales/models/ab_sales_pos_api.py`
- `ab_sales/models/ab_sales_return_header.py`
- `ab_sales/models/branch_services.py`
