# Settings view loading

Latest committed baseline: 61eb8d32 | Alhassan Hossny | 2026-12-08 | ab_crm_core/feat: rename CRM customers to contacts and show channel identities

Current changes before commit:

- Restore whitespace before the CRM Settings view architecture so Odoo can load the view from its XML file.

Validation:

- Targeted `ab_crm_core` upgrade passed on isolated ports; the Settings form loaded in both XML development mode and normal mode.
- The XML parsed successfully and `git diff --check` passed. No user-facing strings changed.

Files changed:

- `views/views.xml`
- `changelog.d/2026-12-10-settings-view.md`
