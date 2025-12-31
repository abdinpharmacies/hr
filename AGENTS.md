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
- Odoo 17.0 uses <t t-name="kanban-box">
- Odoo 19.0 uses <t t-name="card">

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

# AGENTS.md — Odoo 19.0 Development Strategy (Python + XML)

This repository targets **Odoo 19.0**.
Primary focus: **backend (Python ORM)** and **UI/data definition (XML)**.

Agent goals:
- Implement features using **standard Odoo patterns** (models, views, actions, security, data files).
- Keep code maintainable and upgrade-friendly.
- Respect Odoo 19.0 deprecations and new behaviors.

---

## 1) Odoo 19 development strategy (high-level)

### 1.1 Build in thin vertical slices
For each feature, implement in this order:
1) **Business model (Python)**: fields, constraints, compute/inverse, onchange, access rules, record rules.
2) **Security**: groups, access CSV, record rules.
3) **Views (XML)**: form/list/search, actions, menus.
4) **Data (XML/CSV)**: configuration, sequences, default records.
5) **Tests**: minimal but meaningful (business rules + access rights).

### 1.2 Prefer extension over replacement
- Inherit models via `_inherit` and override small methods.
- Inherit views with `xpath` and **avoid full view replacement** unless necessary.
- Keep diffs small to reduce breakage during upgrades.

### 1.3 Keep modules cohesive
- Each custom module should have one clear purpose.
- Avoid cross-module circular dependencies.
- Put shared helpers into a small “base” module if needed.

---

## 2) Core backend patterns (Python / ORM)

### 2.1 Model layout conventions
Recommended file layout:
- `models/`: business models
- `wizard/`: transient models (wizards)
- `controllers/`: HTTP controllers (only if needed)
- `security/`: `ir.model.access.csv`, record rules XML
- `views/`: all view/action/menu XML
- `data/`: sequences, default configuration, scheduled actions, etc.
- `report/`: QWeb reports + report actions
- `tests/`: unit/integration tests

### 2.2 ORM rules of thumb
- Prefer `@api.depends` computes with stored fields when needed for searching/reporting.
- Use `constrains` for integrity, and SQL constraints where safe.
- Keep `create/write/unlink` overrides short:
  - call `super()` early unless you must validate first
  - avoid side effects inside loops; batch operations
- For performance: prefer vectorized recordset operations, avoid per-record searches.

### 2.3 Context & environment
- Always use `self.env` (company, user, context).
- Avoid direct cursor usage patterns; do not rely on private attributes.

---

## 3) XML strategy (views + data)

### 3.1 Views are records
Views are defined in **XML** and stored as `ir.ui.view`. Use inheritance heavily. (See Odoo docs about view records and architectures.)  
Key view types: form, list, kanban, search, pivot, graph, qweb.

### 3.2 View inheritance rules
- Use `inherit_id` + `xpath` with the smallest change possible.
- Prefer stable anchors (`name` attributes, unique groups) to avoid fragile xpaths.
- Keep `groups="..."` on specific elements rather than entire views when possible.

### 3.3 Data files execution order
XML data is applied sequentially; later records can reference earlier ones.
Keep module `__manifest__.py` data order sensible:
1) security
2) data (sequences/config)
3) views/actions/menus
4) demo (optional)

---

## 4) “What’s new / changed” in Odoo 19.0 (developer-relevant)

This section lists **notable Odoo 19.0 platform changes** that affect Python/XML development.

### 4.1 ORM & backend technical changes (Odoo 19.0)
- **Pivot views:** Added support for `GROUPING SETS` (affects reporting/pivot capabilities).  
- **Domains:** Added support for **dynamic dates in domains** (useful for XML domains and server-side filters).
- **Deprecations:**
  - Legacy `odoo.osv` is **deprecated**.
  - `record._cr`, `record._context`, `record._uid` are **deprecated** — use `record.env.cr`, `record.env.context`, `record.env.uid` instead.

Practical guidance:
- If you see old code importing `odoo.osv` or accessing `record._cr/_uid/_context`, refactor immediately.
- If you build complex filters (especially in XML search views), consider dynamic-date domain support where it reduces custom Python.

### 4.2 External API direction
- **XML-RPC and JSON-RPC endpoints** (`/xmlrpc`, `/xmlrpc/2`, `/jsonrpc`) and their `common/db/object` services are **deprecated** and scheduled for removal in **Odoo 20**.
- This does NOT apply to other controllers declared with `@route(type='jsonrpc')` (previously known as `type='json'` until Odoo 18).

Practical guidance:
- For new integrations, avoid building long-term dependencies on the deprecated RPC services.
- Prefer modern HTTP controller patterns / supported APIs when available in your context.

### 4.3 UI / view architecture notes
- Views remain XML-defined and interpreted by the web client; follow the official view-record and architecture patterns.

### 4.4 Product feature highlights (FYI, may influence custom modules)
Odoo 19 includes major functional updates and even new apps (e.g., AI, Equity, ESG) and many UX/reporting improvements.
These are not “developer APIs” by themselves but they can affect:
- fields added/changed in core models
- new menus/actions and flows that customizations must integrate with
- performance expectations and UI behaviors

---

## 5) How the agent should implement changes in this repo

### 5.1 Before coding
1) Identify the target model(s), workflow, and user roles.
2) Check if a standard Odoo mechanism already solves it:
   - computed fields, related fields, server actions, automated actions, mail.thread
   - view inheritance instead of copying views
3) Confirm constraints and access rules early.

### 5.2 When editing Python
- Keep methods small; add docstrings for non-obvious business logic.
- Use meaningful field names; avoid “temp_” fields in final design.
- Prefer Odoo exceptions: `ValidationError`, `UserError`.

### 5.3 When editing XML
- No hard-coded IDs inside logic unless necessary (use XML IDs and `ref()`).
- Keep `xpath` expressions minimal and resilient.
- Use `context`, `domain`, `attrs`/modifiers carefully and test in UI.

### 5.4 Security is not optional
Every new model must have:
- `ir.model.access.csv` entries
- record rules if data is user-specific / company-specific / supervisor-specific
- correct `groups` usage on menus/actions/views where relevant

---

## 6) Quick “Definition of Done” checklist
- [ ] Python: fields + constraints + business rules implemented
- [ ] XML: views/actions/menus added or inherited cleanly
- [ ] Security: access + record rules validated for each persona
- [ ] Data: sequences/config/defaults loaded in correct order
- [ ] Tests: at least one test for the key business rule OR access rule
- [ ] Upgrade-safe: no deprecated APIs (`odoo.osv`, `record._cr/_uid/_context`)
- [ ] Performance: no obvious N+1 searches in create/write loops

---

## 7) Agent operating rules (important)
- Do not rewrite entire modules when a small inheritance/override is enough.
- Avoid monkey-patching core unless explicitly required.
- Do not introduce new dependencies without strong reason.
- Keep diffs focused: one feature per PR/commit in spirit.

---

## 8) References (official docs)
- Developer tutorials (server framework, building modules, basic views)
- Backend reference: ORM API + ORM changelog
- UI reference: view records + view architectures
- External API: deprecation notes for XML-RPC/JSON-RPC services
- Odoo 19 release notes for functional highlights

(Agent: prefer official Odoo docs pages when unsure.)
