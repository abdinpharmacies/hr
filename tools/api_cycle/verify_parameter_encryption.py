from uuid import uuid4
from unittest.mock import patch

from lxml import etree
from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.addons.ab_odoo_connect.json2 import decrypt_secret

assert env.cr.dbname.startswith('codex_api_'), 'Use an isolated codex_api_ database'
params = env['ir.config_parameter']
names = ['ab_sales.central_api_key', 'ab_odoo_replication.central_api_key']
plaintext = dict(zip(names, ['local-encryption-test-one', 'local-encryption-test-two']))


def set_raw(values):
    with patch.object(type(params), '_gateway_secret_values', lambda self, vals: dict(vals)):
        for key, value in values.items():
            params.set_param(key, value)


set_raw(plaintext)
keys = params.search(fields.Domain('key', 'in', names), order='key')
other = params.create({'key': 'ab_branch_gateway.test_' + uuid4().hex, 'value': 'ordinary-value'})
before = keys.mapped('value')
try:
    (keys | other).action_encrypt_api_keys()
except ValidationError:
    pass
else:
    raise AssertionError('Unrelated parameter accepted')
assert keys.mapped('value') == before and other.value == 'ordinary-value'
print('PASS: mixed selection rejected before any parameter changes')

try:
    params.browse().action_encrypt_api_keys()
except ValidationError:
    pass
else:
    raise AssertionError('Empty selection accepted')

set_raw({names[0]: 'fernet:invalid'})
before = keys.mapped('value')
try:
    keys.action_encrypt_api_keys()
except UserError:
    pass
else:
    raise AssertionError('Invalid existing ciphertext accepted')
assert keys.mapped('value') == before
print('PASS: invalid ciphertext rejects the whole batch without partial encryption')

set_raw(plaintext)
before = keys.mapped('value')
with patch('odoo.addons.ab_odoo_connect.json2.config', {'decryption_key': 'invalid'}):
    try:
        keys.action_encrypt_api_keys()
    except UserError:
        pass
    else:
        raise AssertionError('Invalid configuration accepted')
assert keys.mapped('value') == before
print('PASS: invalid configuration does not change selected values')

action = env.ref('ab_branch_gateway.encrypt_parameter_action')
assert action.binding_model_id.model == 'ir.config_parameter'
assert action.binding_view_types == 'list,form'
response = action.with_context(active_model='ir.config_parameter', active_ids=keys.ids, active_id=keys[0].id).run()
assert response['tag'] == 'display_notification'
for record in keys:
    assert record.value.startswith('fernet:') and decrypt_secret(record.value) == plaintext[record.key]
ciphertext = keys.mapped('value')
keys.action_encrypt_api_keys()
assert keys.mapped('value') == ciphertext and other.value == 'ordinary-value'
print('PASS: System Parameters server action encrypts both key types; repeated action preserves ciphertext')

ordinary = env['res.users'].with_context(no_reset_password=True).create({
    'name': 'Encryption access test', 'login': 'parameter-access-' + uuid4().hex,
    'company_id': env.company.id, 'company_ids': [(6, 0, env.company.ids)],
})
assert not ordinary.has_group('base.group_system')
try:
    keys.with_user(ordinary).action_encrypt_api_keys()
except AccessError:
    pass
else:
    raise AssertionError('Ordinary user encrypted parameters')
bindings = env['ir.actions.actions'].get_bindings('ir.config_parameter')
assert any(item['id'] == action.id for item in bindings.get('action', []))
restricted = env['ir.actions.actions'].with_user(ordinary).get_bindings('ir.config_parameter')
assert all(item['id'] != action.id for item in restricted.get('action', []))
print('PASS: admin sees the bound action; ordinary user cannot see or invoke encryption')
assert action.with_context(lang='ar_001').name != action.with_context(lang='en_US').name
print('PASS: parameter action has an Arabic runtime label')

view = env['res.config.settings'].get_view(view_id=env.ref('base.res_config_settings_view_form').id, view_type='form')
architecture = etree.fromstring(view['arch'].encode())
assert not architecture.xpath("//app[@name='ab_branch_gateway']")
assert 'gateway_url' not in env['res.config.settings']._fields
assert not env.ref('ab_branch_gateway.gateway_settings', raise_if_not_found=False)
print('PASS: obsolete Settings tab, view and fields removed by targeted upgrade')
env.cr.rollback()
