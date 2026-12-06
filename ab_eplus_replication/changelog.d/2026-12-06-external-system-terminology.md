Current changes before commit:

- Clarify external data replication and the replicated master reference labels. Includes Arabic translations.

Files changed:
- ab_eplus_replication/__manifest__.py
- ab_eplus_replication/changelog.d/2026-12-06-external-system-terminology.md
- ab_eplus_replication/i18n/ar.po
- ab_eplus_replication/i18n/ar_001.po
- ab_eplus_replication/models/ab_eplus_replication.py
- ab_eplus_replication/models/eplus_product_inherit.py
- ab_eplus_replication/models/eplus_store_inherit.py

d44486ac8 | hossam elsheikh | 2026-12-01 | ab_eplus_replication: Preserve selling units during E-Plus product imports

- ab_eplus_replication: Preserve selling units during E-Plus product imports.

Files changed:
- ab_eplus_replication/changelog.d/2026-12-01-unified-units.md
- ab_eplus_replication/models/ab_eplus_replication_product.py
- ab_eplus_replication/models/eplus_product_inherit.py
