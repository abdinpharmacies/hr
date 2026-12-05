from uuid import uuid4
from types import SimpleNamespace
from unittest.mock import patch

from lxml import etree
from odoo import fields
from odoo.exceptions import AccessError

assert env.cr.dbname.startswith('codex_api_'), 'Use an isolated codex_api_ database'
for identifier in ('menu_gateway_binding', 'gateway_binding_action', 'gateway_binding_list', 'gateway_binding_form'):
    assert not env.ref('ab_central_sync.' + identifier, raise_if_not_found=False), identifier
view = env['ab_replica_db'].get_view(view_id=env.ref('ab_store.ab_replica_db_view_form').id, view_type='form')
architecture = etree.fromstring(view['arch'].encode())
assert 'central_api_binding_ids' not in env['ab_replica_db']._fields
assert not architecture.xpath("//button[@name='action_generate_key']")
assert not architecture.xpath("//field[@name='central_api_binding_ids']")
print('PASS: no standalone or embedded branch key setup remains')

suffix = uuid4().hex[:8]
user = env.ref('ab_central_sync.user_gateway_service')
stores = env['ab_store'].with_context(install_mode=True).create([
    {'name': 'Shared key A ' + suffix, 'code': 'A' + suffix},
    {'name': 'Shared key B ' + suffix, 'code': 'B' + suffix},
])
user.write({'inventory_store_ids': [fields.Command.link(store.id) for store in stores]})
replicas = env['ab_replica_db'].create([
    {'name': 'Shared key ' + store.code, 'allowed_sales_store_ids': [fields.Command.set(store.ids)]}
    for store in stores
])
key_name = 'Shared Central test ' + suffix
key = env['res.users.apikeys'].with_user(user).sudo()._generate(
    'rpc', key_name, fields.Datetime.add(fields.Datetime.now(), days=1))
service = env['ab_central_sync_binding']
origins = [str(uuid4()), str(uuid4())]
installations = [service._authenticate('Bearer ' + key, origin, replica.db_serial)
                 for origin, replica in zip(origins, replicas)]
assert installations[0] != installations[1]
assert installations[0]._stores() == stores[0]
assert installations[1]._stores() == stores[1]
assert all(name not in service._fields for name in ('api_key_id', 'fingerprint', 'expires_at'))
assert service._authenticate('Bearer ' + key, origins[0], replicas[0].db_serial) == installations[0]
print('PASS: one standard Central API key connects two branches without per-branch key setup')
original_has_group = type(user).has_group
def without_inventory_role(record, group):
    if record.id == user.id and group == 'ab_central_sync.group_inventory_writer':
        return False
    return original_has_group(record, group)
with patch('odoo.addons.ab_central_sync.models.gateway_inventory.request',
           SimpleNamespace(httprequest=SimpleNamespace(path='/json/2/ab_doctor/search_read'))), patch.object(
               type(user), 'has_group', without_inventory_role):
    assert env['res.users.apikeys']._check_credentials(scope='rpc', key=key) == user.id
with patch('odoo.addons.ab_central_sync.models.gateway_inventory.request',
           SimpleNamespace(httprequest=SimpleNamespace(path='/xmlrpc/2/object'))):
    assert not env['res.users.apikeys']._check_credentials(scope='rpc', key=key)
print('PASS: enrolled users can authenticate ordinary JSON-2 but not legacy XML-RPC')
ordinary = env['res.users'].with_context(no_reset_password=True).create({
    'name': 'Ordinary API ' + suffix, 'login': 'ordinary-api-' + suffix,
    'company_id': env.company.id, 'company_ids': [fields.Command.set(env.company.ids)],
})
assert not ordinary.has_group('ab_central_sync.group_inventory_writer')
ordinary_key = env['res.users.apikeys'].with_user(ordinary).sudo()._generate(
    'rpc', 'Ordinary API test ' + suffix, fields.Datetime.add(fields.Datetime.now(), days=1))
with patch('odoo.addons.ab_central_sync.models.gateway_inventory.request',
           SimpleNamespace(httprequest=SimpleNamespace(path='/json/2/ab_doctor/search_read'))):
    assert env['res.users.apikeys']._check_credentials(scope='rpc', key=ordinary_key) == ordinary.id
print('PASS: ordinary users API-key authentication is unchanged')



for origin, serial in [(origins[0], replicas[1].db_serial), (str(uuid4()), replicas[0].db_serial)]:
    try:
        service._authenticate('Bearer ' + key, origin, serial)
    except AccessError:
        pass
    else:
        raise AssertionError('Serial/origin mismatch was accepted')
print('PASS: established branch serial and database UUID cannot be interchanged')
replicas[0].active = False
try:
    service._authenticate('Bearer ' + key, origins[0], replicas[0].db_serial)
except AccessError:
    pass
else:
    raise AssertionError('Inactive branch authenticated')
assert service._authenticate('Bearer ' + key, origins[1], replicas[1].db_serial) == installations[1]
replicas[0].active = True
print('PASS: disabling one branch leaves the other branch connected with the shared Central key')

departments = env['ab_hr_department'].with_context(install_mode=True).create([
    {'name': 'Scope ' + store.code, 'store_id': store.id} for store in stores
])
policy = env['ab_central_sync_policy'].search([('model_name', '=', 'ab_hr_department')], limit=1)
name_field = env['ir.model.fields'].search([('model', '=', 'ab_hr_department'), ('name', '=', 'name')])
if not policy:
    policy = env['ab_central_sync_policy'].create({
        'model_name': 'ab_hr_department', 'scope': 'store', 'store_path': 'store_id',
        'readable_field_ids': [fields.Command.set(name_field.ids)],
    })
for index, installation in enumerate(installations):
    result = env['ab_central_sync_request']._execute(
        installation, 'read', {'origin': origins[index], 'model': 'ab_hr_department', 'fields': ['name']})
    ids = {row['id'] for row in result['records']}
    assert departments[index].id in ids and departments[1 - index].id not in ids
print('PASS: branches share one model policy while their store-owned rows remain isolated')

gateway = env['ab_central_sync_request']
request_id = str(uuid4())
body = {'version': 4, 'origin': origins[0], 'request_id': request_id,
        'model': 'ab_doctor', 'operation': 'create', 'source_reference': request_id,
        'values': {'code': 'SK' + suffix, 'name': 'Shared Central key rotation', 'specialty': 'General'}}
response = gateway._execute(installations[0], 'submit', body)
assert response['state'] == 'pending_replication'
central_id = response['result']['id']
rotation_name = 'Rotated Central test ' + suffix
rotated_key = env['res.users.apikeys'].with_user(user).sudo()._generate(
    'rpc', rotation_name, fields.Datetime.add(fields.Datetime.now(), days=1))
rotated_installation = service._authenticate('Bearer ' + rotated_key, origins[0], replicas[0].db_serial)
assert rotated_installation == installations[0]
assert gateway._execute(rotated_installation, 'submit', body)['result']['id'] == central_id
assert env['ab_doctor'].search_count([('code', '=', 'SK' + suffix)]) == 1
print('PASS: rotating the Central key preserves a pending request and does not repeat its business effect')

key_record = env['res.users.apikeys'].sudo().search([('user_id', '=', user.id), ('name', '=', key_name)])
key_record._remove()
for origin, replica in zip(origins, replicas):
    try:
        service._authenticate('Bearer ' + key, origin, replica.db_serial)
    except AccessError:
        pass
    else:
        raise AssertionError('Revoked Central key authenticated')
print('PASS: Central key revocation stops both branches without deleting installation journals')
for origin, replica, installation in zip(origins, replicas, installations):
    assert service._authenticate('Bearer ' + rotated_key, origin, replica.db_serial) == installation
expired_key = env['res.users.apikeys'].with_user(user).sudo()._generate(
    'rpc', 'Expired Central test ' + suffix, fields.Datetime.subtract(fields.Datetime.now(), days=1))
try:
    service._authenticate('Bearer ' + expired_key, origins[0], replicas[0].db_serial)
except AccessError:
    pass
else:
    raise AssertionError('Expired Central key authenticated')
print('PASS: the replacement Central key serves both branches; expired Central keys are rejected')
assert env.ref('ab_central_sync.gateway_policy_action').with_context(lang='ar_001').name != env.ref(
    'ab_central_sync.gateway_policy_action').with_context(lang='en_US').name
print('PASS: shared policy management retains Arabic runtime labels')
env.cr.rollback()
