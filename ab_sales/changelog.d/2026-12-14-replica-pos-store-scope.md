# Select Call Center POS stores from the replica

Previous module commit: 29b2c0e8 | Alhassan Hossny | 2026-12-13 | ab_sales/feat: route Call Center sales through connected Branch APIs

Current changes before commit:

- Use the replica's allowed sales stores and default sales store for Call Center POS scope.
- Keep the connected Branch API and its existing module dependencies unchanged.

Validation:

- The targeted Sales addon upgrade passed on a disposable copy of `callcenter` using ports 5069 and 5072.
- ORM checks matched four allowed sales stores and the replica default store.
- Python syntax, both Arabic catalogs, and `git diff --check` passed.

Files changed:

- `ab_sales/models/ab_sales_header.py`
