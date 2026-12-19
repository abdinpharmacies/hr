git pull --all

git checkout prod-branch19 # on prod use: git checkout prod-branch19

systemctl stop odoo19-queue-runner.service odoo19.service;


sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin shell  -c /opt/odoo19/odoo19.conf -d abdin_replica19 <<'PY'
views = env['ir.ui.view'].search([('model', '=', 'ab_hr_employee')]).unlink()
env.cr.commit()
PY



sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin module uninstall -c /opt/odoo19/odoo19.conf -d abdin_replica19 ab_transfer;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin module uninstall -c /opt/odoo19/odoo19.conf -d abdin_replica19 queue_job;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin module uninstall -c /opt/odoo19/odoo19.conf -d abdin_replica19 ab_sales_cashier;

sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin -c /opt/odoo19/odoo19.conf -d abdin_replica19 -u base --stop-after-init;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin -c /opt/odoo19/odoo19.conf -d abdin_replica19 -i ab_sales_cashier --stop-after-init;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin -c /opt/odoo19/odoo19.conf -d abdin_replica19 -i ab_sales_queue --stop-after-init;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin -c /opt/odoo19/odoo19.conf -d abdin_replica19 -i ab_transfer --stop-after-init;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin -c /opt/odoo19/odoo19.conf -d abdin_replica19 -i ab_transfer_requests --stop-after-init;
sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin -c /opt/odoo19/odoo19.conf -d abdin_replica19 -i ab_sales_historical_return --stop-after-init;

sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin shell  -c /opt/odoo19/odoo19.conf -d abdin_replica19 <<'PY'
for e in env['ab_hr_employee'].search([]):
    e.with_context(replication=True).sudo().write({'accid': e.costcenter_id.code})

env.cr.commit()
PY

sudo -u odoo19 -- /opt/odoo19/venv19/bin/python3 /opt/odoo19/server/odoo-bin shell -c /opt/odoo19/odoo19.conf -d abdin_replica19 --no-http --workers=0 --max-cron-threads=0 --http-port=5069 --gevent-port=5072 <<'PY'
from odoo.addons.ab_odoo_connect.json2 import encrypt_secret

stock_key = '06aaecfe6cfc93bf585895c34d33fcf701f7d970'
replication_key = '06aaecfe6cfc93bf585895c34d33fcf701f7d970'

if any(not key or key.startswith('PASTE_') for key in (stock_key, replication_key)):
    raise ValueError('Replace both API key placeholders before running.')

params = env['ir.config_parameter'].sudo()
params.set_param('ab_sales.central_url', 'https://erp.abdinpharmacies.com')
params.set_param('ab_sales.central_db', 'erp19')
params.set_param('ab_odoo_replication.central_url', params.get_param('ab_sales.central_url'))
params.set_param('ab_odoo_replication.central_db', params.get_param('ab_sales.central_db'))
params.set_param('ab_sales.central_api_key', encrypt_secret(stock_key))
params.set_param('ab_odoo_replication.central_api_key', encrypt_secret(replication_key))
env.cr.commit()
PY


systemctl start odoo19-queue-runner.service odoo19.service;
