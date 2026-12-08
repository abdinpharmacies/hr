# Monitoring UI validation

This development-only addon is outside production addon packaging. It depends
on `ab_ecommerce_monitoring`, uses module-owned XML actors in `security/`, and
contains no demo records or custom test models. Test passwords are synthetic
and must never be used for a real account.

The verified run used Odoo 19.0, Python
`/opt/odoo19/venv19/bin/python3`, an isolated configuration at
`/tmp/ab_monitoring_ui_qa.conf`, and database
`scratch_ab_monitoring_ui_20261208`. Both `db_name` and `dbfilter` must target
only the scratch database. The temporary data directory was
`/tmp/ab_monitoring_ui_qa_data`; HTTP/gevent ports were 5069/5072. No production
server was stopped. Load `ar_001` on the scratch database before running the
bilingual tests.

Include this directory as an additional addons root and run:

```bash
/opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin \
  -c /tmp/ab_monitoring_ui_qa.conf \
  -d scratch_ab_monitoring_ui_20261208 \
  -i ab_monitor_ui_qa --test-tags /ab_monitor_ui_qa \
  --workers=0 --max-cron-threads=0 \
  --http-port=5069 --gevent-port=5072 --stop-after-init
```

The final run reported **0 failed, 0 error(s) of 9 tests**. Coverage includes
append-only admin access, direct ORM denials, company isolation, malformed
measurements, an idempotent bilingual eight-event import, escaped HTTP output,
filters, Arabic runtime content/RTL, login enforcement, and an empty journal.
Python/XML/SCSS parsing, targeted install/upgrade, module load listing, both
PO catalogs and preservation of existing translations were also checked.

An initial test configuration inherited the development database filter; it
was corrected to isolate the scratch database before the successful runs.
An intermediate QWeb percentage-formatting error was fixed and the complete
suite rerun. Unrelated addon manifest warnings came from scanning the shared
addons root; the final run had no ERROR/CRITICAL entries.

No browser surface was connected for interactive visual verification. A
sanitized server-rendered Arabic preview with embedded CSS and expandable
details is retained in `outputs/monitoring-ui-20261208/preview-ar.html`.
This is a static preview; navigation and search require the Odoo application.
The successful test summary and validation JSON are in the same directory.
