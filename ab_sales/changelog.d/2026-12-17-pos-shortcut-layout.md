f776adcf | emadco88 | 2026-12-16 | ab_sales/ FIX fraction

- Existing commit: fixes fractional stock handling.

Files changed:

- ab_sales/changelog.d/2026-12-16-fractional-pieces.md
- ab_sales/models/record_sync.py
- ab_sales/models/stock_ledger.py

Current changes before commit:

- Keep the shortcut footer inside the POS main panel, beside the resizable or collapsed bills sidebar, with wrapping limited to the available main-panel width.
- Remove the visible heading and Backspace, F1/F6, and F12 hints. Retain F2 and all keyboard actions.
- Preserve existing Arabic translations; no new captions are introduced.

Files changed:

- ab_sales/changelog.d/2026-12-17-pos-shortcut-layout.md
- ab_sales/static/src/pos/pos_action.scss
- ab_sales/static/src/pos/pos_action.xml

Validation:

- XML parsing, footer placement/removal assertions, standalone SCSS compilation, and both Arabic catalog checks passed.
- Targeted ab_sales upgrade on abdin_replica19 exited 0 using ports 5069/5072; existing unrelated module warnings were logged.
- Runtime POS action translation differs between en_US and ar_001; backend CSS compilation passed for both LTR and RTL.
- Keyboard JavaScript is unchanged. Visual browser and interactive keyboard checks were unavailable because no browser session is connected.
- GNU msgfmt --check-format passed for both Arabic catalogs using the local validator; git diff --check passed and temporary ports were released.
