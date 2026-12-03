import json
from unittest.mock import patch
import requests
from pathlib import Path
from uuid import uuid4
from odoo.addons.ab_odoo_connect.json2 import encrypt_secret, decrypt_secret
from odoo.exceptions import UserError
from odoo.tools import config
assert env.cr.dbname.startswith('codex_api_'), 'Use an isolated codex_api_ database'
c=json.loads(Path('/tmp/api-cycle-work/connection.json').read_text())
assert c['database'].startswith('codex_api_'), 'Use an isolated codex_api_ destination'
config['db_serial']=c['replica_serial']
p=env['ir.config_parameter'].sudo()
p.set_param('ab_central_branch_connection.url',c['url']);p.set_param('ab_central_branch_connection.database',c['database']);p.set_param('database.uuid',c['origin'])
encrypted=encrypt_secret(c['key']);assert encrypted!=c['key'] and decrypt_secret(encrypted)==c['key']
assert encrypt_secret(encrypted)==encrypted
p.set_param('ab_central_branch_connection.api_key',encrypted);p.set_param('server_gateway','True')
gateway=env['ab_branch_gateway_request']
info=gateway._client().request('connection',{})
p.set_param('ab_branch_gateway.policies',json.dumps(info['policies']))
p.set_param('ab_branch_gateway.capture','True')
code='B'+uuid4().hex[:8]
doctor=env['ab_doctor'].create({'name':'Branch Doctor','code':code,'specialty':'General'})
request=gateway.sudo().search([('local_id','=',doctor.id),('model_name','=','ab_doctor')],limit=1)
assert request and request.state=='queued'
with patch('requests.post', side_effect=requests.ConnectionError):
 env.cr.commit()
request.invalidate_recordset()
assert request.state == 'uncertain'
request._deliver()
assert request.state=='pending_replication', (request.state,request.error_code)
assert (Path('/tmp/api-cycle-work/data/branch_gateway')/env.cr.dbname/(request.request_id+'.json')).exists()
env.cr.commit()
request._acknowledge();assert request.state=='completed'
central_id=request.central_id
doctor.write({'phone':'123456'})
update=gateway.sudo().search([('local_id','=',doctor.id),('model_name','=','ab_doctor')],order='id desc',limit=1)
assert update.id!=request.id and update.payload['target_reference']==central_id
with patch('requests.post', side_effect=requests.ConnectionError):
 env.cr.commit()
update.invalidate_recordset()
update._deliver();assert update.state=='pending_replication'
env.cr.commit();update._acknowledge();assert update.state=='completed'
result=gateway._client().request('read',{'model':'ab_doctor','filters':[['code','=',code]],'fields':['phone']})
assert result['records'][0]['phone']=='123456'
env.cr.commit()
print('PASS: encrypted keys, automatic create/write capture, durable JSON export, HTTP submission, durable replication application and acknowledgment')

p.search([('key','=','ab_central_branch_connection.api_key')]).action_encrypt_api_keys()
assert p.get_param('ab_central_branch_connection.api_key') != c['key']

bad = gateway._enqueue('ab_doctor', 'create', {'name':'Duplicate doctor','code':code,'specialty':'General'})
with patch('requests.post', side_effect=requests.ConnectionError):
    env.cr.commit()
bad.invalidate_recordset()
bad._deliver()
assert bad.state == 'rejected' and bad.error_code == 'business_rejected'
env.cr.commit()
print('PASS: permanent business rejection leaves automatic retry')

pending = gateway._enqueue('ab_doctor','create',{'name':'Destination doctor','code':'D'+uuid4().hex[:8],'specialty':'General'})
with patch('requests.post', side_effect=requests.ConnectionError):
    env.cr.commit()
pending.invalidate_recordset()
pending._deliver()
assert pending.state == 'pending_replication'
env.cr.commit()
p.set_param('ab_central_branch_connection.database','codex_api_wrong_destination')
pending._acknowledge()
assert pending.state == 'rejected' and pending.error_code == 'destination_changed'
p.set_param('ab_central_branch_connection.database',c['database'])
pending._deliver(force_retry=True)
assert pending.state == 'pending_replication'
env.cr.commit()
pending._acknowledge()
assert pending.state == 'completed'
env.cr.commit()
print('PASS: destination change cannot acknowledge an old request; restoration resumes it')

p.set_param('ab_central_branch_connection.api_key',c['key'])
assert p.get_param('ab_central_branch_connection.api_key') != c['key']
p.set_param('server_gateway','False')
assert env['ab_branch_sync_operation']._param('api_key') == c['key']
p.set_param('server_gateway','True')
env.cr.commit()
print('PASS: legacy inventory key is encrypted and remains usable by inventory transport')

from types import SimpleNamespace
missing_model='ab_external_snapshot_only'
assert missing_model not in env.registry
fake_client=SimpleNamespace(request=lambda action,payload:{'records':[{'id':73,'name':'Snapshot only','computed_value':42.5}],'after':False})
fake=SimpleNamespace(is_gateway=True,get_policies=lambda:[{'model':missing_model,'need_replication':True,'readable_fields':['name','computed_value']}],client=fake_client)
with patch('odoo.addons.ab_odoo_replication.models.ab_odoo_replication.OdooConnectionSingleton',return_value=fake), patch('odoo.addons.ab_branch_gateway.models.replication.OdooConnectionSingleton',return_value=fake):
    env['ab_odoo_replication'].replicate_model(missing_model,commit=False)
    env['ab_odoo_replication'].replicate_model(missing_model,commit=False)
cache=env['ab_branch_gateway_snapshot'].search([('model_name','=',missing_model),('request_id','=',False),('destination','=',gateway._destination())])
assert len(cache)==1 and cache.values['computed_value']==42.5
from psycopg2 import IntegrityError
try:
    with env.cr.savepoint():
        env['ab_branch_gateway_snapshot'].create({'model_name':missing_model,'central_id':73,'values':cache.values,'revision':cache.revision})
except IntegrityError:
    pass
else:
    raise AssertionError('Duplicate snapshot identity accepted')
with patch('odoo.addons.ab_odoo_connect.OdooConnectionSingleton',return_value=fake), patch.object(type(env['ab_odoo_replication']),'replicate_model') as replicate:
    env['ab_odoo_replication'].run_replication_schema()
    replicate.assert_called_once_with(missing_model)
env.cr.commit()
print('PASS: computed snapshot retained without business addon; duplicate snapshot rejected; scheduled download includes missing models')

accounts=env['ab_accounting_account_guide'].browse()
for code in c['account_codes']:
    record=env['ab_accounting_account_guide'].search([('code','=',code)],limit=1)
    accounts |= record or env['ab_accounting_account_guide'].create({'code':code,'name':code,'internal_group':'asset','has_due_date':False,'calc_balance':False})
doctype=env['ab_accounting_doctype'].search([('name','=',c['doctype_name'])],limit=1) or env['ab_accounting_doctype'].create({'name':c['doctype_name']})
def journal(amount):
    return env['ab_accounting_je_header'].create({'account_id':accounts[0].id,'doctype_id':doctype.id,'line_ids':[(0,0,{'account_id':accounts[0].id,'debit_val':25,'explain':'Branch debit'}),(0,0,{'account_id':accounts[1].id,'credit_val':amount,'explain':'Branch credit'})]})
header=journal(25)
action=header.action_send_to_central()
request=gateway.browse(action['res_id'])
assert request.payload['values']['account_id']=={'code':accounts[0].code}
env.cr.commit()
request.invalidate_recordset()
assert request.state=='completed' and request.result['is_posted'] is True,(request.state,request.error_code)
assert not header.is_posted
assert header.action_send_to_central()['res_id']==request.id
try:
    with env.cr.savepoint():
        header.write({'is_posted':True})
except UserError:
    pass
else:
    raise AssertionError('Journal posted again locally')
invalid=journal(24)
action=invalid.action_send_to_central()
rejected=gateway.browse(action['res_id'])
env.cr.commit()
rejected.invalidate_recordset()
assert rejected.state=='rejected' and not invalid.is_posted
print('PASS: accounting action posts only on Central, repeated send reuses the request, local double-post blocked, invalid journal rejected')

suffix=uuid4().hex[:8]
mirror_id=int(uuid4().hex[:7],16)+100000000
cc=env['ab_costcenter'].with_context(install_mode=True).create({'name':'Local cost center','code':'1-'+suffix})
cache=env['ab_branch_gateway_snapshot'].create({'model_name':'ab_costcenter','central_id':mirror_id,'values':{'id':mirror_id,'code':cc.code,'name':'Central cost center','active':True},'revision':suffix})
cache._apply_to_local()
assert cc.name=='Central cost center' and cache.local_id==cc.id
employee=env['ab_hr_employee'].with_context(install_mode=True).create({'name':'Local employee','costcenter_id':cc.id,'accid':cc.code})
cache=env['ab_branch_gateway_snapshot'].create({'model_name':'ab_hr_employee','central_id':mirror_id+1,'values':{'id':mirror_id+1,'accid':cc.code,'name':'Central employee','active':True},'revision':suffix})
cache._apply_to_local()
assert employee.name=='Central employee' and cache.local_id==employee.id
print('PASS: cost-center and employee native mirrors resolve stable codes without sharing database IDs')
env.cr.commit()
assert employee._gateway_capture_values(['costcenter_id']) == {'costcenter_id': {'code': cc.code}}
p.set_param('ab_central_branch_connection.database','codex_api_other_destination')
doctor.write({'phone':'789123'})
new_destination=gateway.sudo().search([('model_name','=','ab_doctor'),('local_id','=',doctor.id)],order='id desc',limit=1)
assert not new_destination.payload.get('target_reference') and not new_destination.payload['dependencies']
assert new_destination.payload['target_code']==doctor.code
env.cr.rollback()
print('PASS: captured relations use stable codes; changing destination cannot reuse another Central record ID')
