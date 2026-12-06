Current changes before commit:

- Describe the external sales database connector in Apps without changing its technical name.

Files changed:
- ab_eplus_connect/__manifest__.py
- ab_eplus_connect/changelog.d/2026-12-06-external-sales-terminology.md
- ab_eplus_connect/i18n/ar.po
- ab_eplus_connect/i18n/ar_001.po
- ab_eplus_connect/models/ab_eplus_connect.py

064022bd2 | emadco88 | 2026-10-14 | ab_eplus_connect/ FIX enforce timeouts and isolate POS balance reads without reconnect retries

- ab_eplus_connect/ FIX enforce timeouts and isolate POS balance reads without reconnect retries.

Files changed:
- ab_eplus_connect/changelog.d/2026-10-14-balance-refresh.md
- ab_eplus_connect/models/ab_eplus_connect.py
