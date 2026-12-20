# Homepage theme settings

## Current changes before commit:

- Add validated palette and seasonal settings, bilingual greetings and a New Year preset while preserving generic theme copying and publisher activation.
- Render draft and published decorations with the local Santa asset; retain live commerce data.
- Maintain both Arabic catalogs. Validation evidence: outputs/ab_ecommerce_editor_validation/new_year_20261216/VALIDATION.md.

Files changed:

- `ab_ecommerce_editor/__manifest__.py`
- `ab_ecommerce_editor/models/editor_document.py`
- `ab_ecommerce_editor/models/themes.py`
- `ab_ecommerce_editor/static/schema/content-v1.json`
- `ab_ecommerce_editor/static/src/themes.js`
- `ab_ecommerce_editor/static/src/themes.json`
- `ab_ecommerce_editor/static/src/themes.scss`
- `ab_ecommerce_editor/static/src/theme_public.scss`
- `ab_ecommerce_editor/views/homepage.xml`
- `ab_ecommerce_editor/controllers/editor_content.py`
- `ab_ecommerce_editor/static/src/editor_workspace.js`
- `ab_ecommerce_editor/static/src/editor_workspace.xml`
- `ab_ecommerce_editor/static/src/themes.xml`
- `ab_ecommerce_editor/README.md`
- `ab_ecommerce_editor/i18n/ar.po`
- `ab_ecommerce_editor/i18n/ar_001.po`
- `ab_ecommerce_editor/static/src/img/new-year-santa.svg`
- `ab_ecommerce_editor/changelog.d/2026-12-20-theme-settings.md`
