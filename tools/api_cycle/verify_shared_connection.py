from types import SimpleNamespace
from unittest.mock import patch

from odoo.addons.ab_odoo_connect.json2 import JSON2Connection, connection_parameters, encrypt_secret
from odoo.addons.ab_odoo_replication.models.replication_connection import ReplicationJSON2Connection
from odoo.exceptions import UserError

assert env.cr.dbname.startswith('codex_api_')
params = env['ir.config_parameter'].sudo()
key = 'local-shared-key'
ops_url = 'https://central.example.test'
ops_db = 'operations'
replication_url = 'https://source.example.test'
replication_db = 'replication'
for module, url, database in (
    ('ab_sales', ops_url, ops_db),
    ('ab_odoo_replication', replication_url, replication_db),
):
    for suffix, value in (
        ('central_url', url), ('central_db', database), ('central_api_key', encrypt_secret(key)),
    ):
        params.set_param(f'{module}.{suffix}', value)
params.set_param('server_gateway', 'True')

sales = JSON2Connection(env)
replication = ReplicationJSON2Connection(env)
assert (sales.url, sales.database, sales.key) == (ops_url, ops_db, key)
assert (replication.url, replication.database, replication.key) == (replication_url, replication_db, key)
assert connection_parameters(env)['database'] == ops_db
assert sales.is_gateway and not replication.is_gateway
with patch('requests.post') as post:
    post.return_value = SimpleNamespace(raise_for_status=lambda: None, json=lambda: [])
    assert replication.execute_kw('ab_store', 'search_read', [[]]) == []
    assert post.call_args.args[0] == f'{replication_url}/json/2/ab_store/search_read'
    assert post.call_args.kwargs['headers']['X-Odoo-Database'] == replication_db
    assert 'X-Branch-Replica' not in post.call_args.kwargs['headers']
    try:
        replication.execute_kw('ab_store', 'write', [[1], {'name': 'not allowed'}])
    except UserError:
        pass
    else:
        raise AssertionError('Replication accepted a write operation')
    assert post.call_count == 1
print('PASS: separate destinations can use one key; the replication connector remains read-only')
env.cr.rollback()
