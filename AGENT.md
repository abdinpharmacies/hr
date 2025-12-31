# Odoo 19.0 vs 17.0 (Project Migration Notes)

This file captures the Odoo 17.0 -> 19.0 differences that matter for this
codebase. It is meant to be the source of truth for refactors. Items are
derived from this repo's current Odoo 19 implementation and known migration
patterns. Update this list as new differences are discovered.

## Views (XML)

### List views

- Odoo 17: `<tree>`
- Odoo 19: `<list>`

Examples seen in this repo:

- Use `<list ...>` in view definitions (all list views here already use it).
- Use `view_mode` with `list` instead of `tree` in actions.

Action/view mode conversion:

- Odoo 17: `tree,form`
- Odoo 19: `list,form`

### View type names (general rule)

- If a view type or mode is required in code or XML, prefer `list` in 19.0
  where 17.0 used `tree`.

### Kanban views

- Odoo 17 and 19 docs both describe the same root element: `<kanban>`.
- No structural change documented between 17.0 and 19.0 for kanban view XML.

### `attrs` / `states` deprecation (view XML)

- Odoo 19 view validation raises: `Since 17.0, the "attrs" and "states"`
  attributes are no longer used.
- Replace `attrs`/`states` with boolean attributes using Python expressions
  (e.g., `invisible`, `readonly`, `required`).

Example conversion:

```
<!-- 17.0 and older style -->
<field name="field_b" attrs="{'invisible': [('field_a', '=', 4)]}"/>

<!-- 19.0 style -->
<field name="field_b" invisible="field_a == 4"/>
```

## JavaScript and Web Client

### Module format

- Odoo 17: legacy `odoo.define(...)` was commonly used.
- Odoo 19: ES module style is preferred.

Use:

```
/** @odoo-module **/
import { ... } from "@web/...";  // Example path
```

Legacy `odoo.define(...)` modules still exist in this repo, but new code should
use ES modules, and old code should be migrated when touched.

### Asset registration

- Odoo 19 uses the `assets` key in `__manifest__.py`.
- This repo uses `web.assets_backend`, `web.assets_frontend`,
  `web.assets_qweb`, `web._assets_primary_variables`, etc.

Avoid legacy `assets.xml` includes for new code.

## Server Actions / View Modes

When defining actions or view modes:

- Use `list` in view modes (example: `list,form,pivot`).
- Keep other modes unchanged (`form`, `kanban`, `graph`, `pivot`).

## Known Patterns To Preserve (Odoo 19 style)

- `multi_edit`, `editable`, and other list-view attributes are used directly
  on `<list>` in Odoo 19 views.
- `view_mode` values in this repo consistently use `list`.
- JS assets are registered in `__manifest__.py` under `assets`.

## Migration Checklist (apply when refactoring 17 -> 19)

1. Replace `<tree>` with `<list>` in XML list views.
2. Replace `view_mode` entries using `tree` with `list`.
3. Migrate `odoo.define(...)` JavaScript to ES module style and register
   assets via `__manifest__.py` (not assets XML files).

## ORM / SQL constraints

### SQL constraint definition

- Odoo 17: `_sql_constraints = [(name, sql_definition, message), ...]`
- Odoo 19: use SQL table objects via `models.Constraint` (or `models.UniqueIndex`)
  class attributes; attribute names must start with `_` and become part of the
  DB object name (`<table>_<attrname>`).

Examples:

```
# 17.0
_sql_constraints = [
    ('uniq_name', 'unique(name)', 'Name must be unique.'),
]

# 19.0
_uniq_name = models.Constraint(
    'UNIQUE(name)',
    'Name must be unique.',
)
```

## Domains / `fields.Domain`

### Domain builders

- Odoo 17: domain helpers are in `odoo.osv.expression` (e.g., `expression.OR`).
- Odoo 19: `Domain` is exported from `odoo.fields` (via `odoo/fields/__init__.py`).
  Use `fields.Domain(...)`, `Domain.AND/OR([...])`, or `&` / `|` operators.

Examples:

```
# 17.0
from odoo.osv import expression
domain = expression.OR([[('name', '=', 'abc')], [('phone', 'ilike', '7620')]])

# 19.0
from odoo import fields
domain = fields.Domain('name', '=', 'abc') | fields.Domain('phone', 'ilike', '7620')
```

## `__manifest__.py` structure

- Odoo 17 and 19 docs list the same manifest keys (e.g., `data`, `demo`,
  `depends`, `assets`, `external_dependencies`); no structural change noted
  between 17.0 and 19.0 in the official docs.

## Deprecations (Odoo 19.0 source)

- Domain operators must be lowercase; uppercase operators are deprecated.
- Domain operators `<>` and `==` are deprecated; use `!=` and `=` directly.
- Domain conditions using raw `SQL(...)` values are deprecated; use
  `Domain.custom(to_sql=lambda model, alias, query: SQL(...))`.
- `group_operator` on fields is deprecated since 18.0; use `aggregator`.
- View expressions should use Python `True`/`False`; JS `true`/`false` is
  deprecated in 19.0 view parsing.

## Notes / Unknowns

- If you encounter a feature that behaves differently between 17 and 19, add
  it here with the exact change and references.
- This file should be kept in sync with actual project conventions.
