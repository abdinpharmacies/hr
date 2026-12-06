Current changes before commit:

- Rename the replication action to Replicate External Data and align its user guide. Includes Arabic translations.

Files changed:
- web_progress/README.rst
- web_progress/changelog.d
- web_progress/i18n/ar.po
- web_progress/i18n/ar_001.po
- web_progress/views/progress_action.xml

f230e5724 | emadco88 | 2026-11-30 | web_progress/ UPD minimize and maximize progressbar

- web_progress/ UPD minimize and maximize progressbar.

Files changed:
- web_progress/README.rst
- web_progress/__manifest__.py
- web_progress/changelog.d
- web_progress/i18n/ar.po
- web_progress/i18n/ar_001.po
- web_progress/models/__init__.py
- web_progress/models/ir_ui_menu.py
- web_progress/models/web_progress.py
- web_progress/static/src/js/explicit_progress.js
- web_progress/static/src/scss/explicit_progress.scss
- web_progress/static/src/xml/explicit_progress.xml
- web_progress/views/progress_action.xml

Earlier development notes:
- Replace the corner card with an owner-scoped Progress dropdown and an optional centered phase window.
- Tag only the Replicate ePlus menu launch; keep other tabs and scheduled jobs dropdown-only.
- Show translated, allowlisted titles and owner names, and preserve minimization across phases.
- Fix the progress stylesheet compilation error while keeping both views within the viewport on narrow screens.
Files changed:
  web_progress/README.rst
  web_progress/__manifest__.py
  web_progress/changelog.d
  web_progress/i18n/ar.po
  web_progress/i18n/ar_001.po
  web_progress/models/__init__.py
  web_progress/models/ir_ui_menu.py
  web_progress/models/web_progress.py
  web_progress/static/src/js/explicit_progress.js
  web_progress/static/src/scss/explicit_progress.scss
  web_progress/static/src/xml/explicit_progress.xml
  web_progress/views/progress_action.xml

81ec8ed28 | emadco88 | 2026-11-30 | web_progress/ REFACTOR simplify it and just use method web_progress_iter
- Replaced automatic instrumentation with explicit, independently cancellable iterators and a corner progress bar.
Files changed:
  web_progress/README.rst
  web_progress/__init__.py
  web_progress/__manifest__.py
  web_progress/changelog.d
  web_progress/controllers/__init__.py
  web_progress/controllers/main.py
  web_progress/doc/index.rst
  web_progress/i18n/ar.po
  web_progress/i18n/ar_001.po
  web_progress/models/__init__.py
  web_progress/models/base.py
  web_progress/models/base_import.py
  web_progress/models/ir_actions_report.py
  web_progress/models/ir_cron.py
  web_progress/models/web_progress.py
  web_progress/security/ir.model.access.csv
  web_progress/static/description/index.html
  web_progress/static/description/progress_bar_loading_cancelling.gif
  web_progress/static/description/progress_bar_loading_compact.gif
  web_progress/static/description/progress_bar_loading_systray.gif
  web_progress/static/src/img/nyancat_bckgr.gif
  web_progress/static/src/img/nyancat_rainbow.gif
  web_progress/static/src/img/nyanimated.gif
  web_progress/static/src/js/block_ui_patch.js
  web_progress/static/src/js/explicit_progress.js
  web_progress/static/src/js/import_block_ui_patch.js
  web_progress/static/src/js/progress_bar.js
  web_progress/static/src/js/progress_bar_body.js
  web_progress/static/src/js/progress_bar_header.js
  web_progress/static/src/js/progress_bar_sub_item.js
  web_progress/static/src/js/progress_bar_sub_list.js
  web_progress/static/src/js/progress_menu.js
  web_progress/static/src/js/progress_service.js
  web_progress/static/src/js/rpc_service.js
  web_progress/static/src/scss/explicit_progress.scss
  web_progress/static/src/scss/views.scss
  web_progress/static/src/scss/views_styles.scss
  web_progress/static/src/xml/block_ui.xml
  web_progress/static/src/xml/explicit_progress.xml
  web_progress/static/src/xml/progress_bar.xml
  web_progress/static/src/xml/web_progress_menu.xml
  web_progress/tests/__init__.py
  web_progress/tests/common.py
  web_progress/tests/test_base.py
  web_progress/tests/test_base_import.py
  web_progress/tests/test_controllers.py
  web_progress/tests/test_ir_actions_report.py
  web_progress/tests/test_ir_cron.py
  web_progress/tests/test_web_progress.py
  web_progress/tests/test_web_progress_model.py

43af83499 | emadco88 | 2026-11-09 | migrate19 INIT
- Introduced the dynamic progress addon with automatic workflow tracking.
Files changed:
  web_progress/README.rst
  web_progress/__init__.py
  web_progress/__manifest__.py
  web_progress/controllers/__init__.py
  web_progress/controllers/main.py
  web_progress/doc/index.rst
  web_progress/i18n/fr.po
  web_progress/i18n/pl.po
  web_progress/models/__init__.py
  web_progress/models/base.py
  web_progress/models/base_import.py
  web_progress/models/ir_actions_report.py
  web_progress/models/ir_cron.py
  web_progress/models/web_progress.py
  web_progress/security/ir.model.access.csv
  web_progress/static/description/icon.png
  web_progress/static/description/index.html
  web_progress/static/description/progress_bar_loading_cancelling.gif
  web_progress/static/description/progress_bar_loading_compact.gif
  web_progress/static/description/progress_bar_loading_systray.gif
  web_progress/static/src/img/nyancat_bckgr.gif
  web_progress/static/src/img/nyancat_rainbow.gif
  web_progress/static/src/img/nyanimated.gif
  web_progress/static/src/js/block_ui_patch.js
  web_progress/static/src/js/import_block_ui_patch.js
  web_progress/static/src/js/progress_bar.js
  web_progress/static/src/js/progress_bar_body.js
  web_progress/static/src/js/progress_bar_header.js
  web_progress/static/src/js/progress_bar_sub_item.js
  web_progress/static/src/js/progress_bar_sub_list.js
  web_progress/static/src/js/progress_menu.js
  web_progress/static/src/js/progress_service.js
  web_progress/static/src/js/rpc_service.js
  web_progress/static/src/scss/views.scss
  web_progress/static/src/scss/views_styles.scss
  web_progress/static/src/xml/block_ui.xml
  web_progress/static/src/xml/progress_bar.xml
  web_progress/static/src/xml/web_progress_menu.xml
  web_progress/tests/__init__.py
  web_progress/tests/common.py
  web_progress/tests/test_base.py
  web_progress/tests/test_base_import.py
  web_progress/tests/test_controllers.py
  web_progress/tests/test_ir_actions_report.py
  web_progress/tests/test_ir_cron.py
  web_progress/tests/test_web_progress.py
  web_progress/tests/test_web_progress_model.py
