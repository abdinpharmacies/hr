from unittest.mock import patch
from types import SimpleNamespace
import hashlib,json
from odoo.addons.ab_odoo_connect import OdooConnectionSingleton
from odoo.addons.ab_odoo_connect.json2 import encrypt_secret, JSON2Connection
from odoo.exceptions import UserError
from odoo.tools import config
import requests
assert env.cr.dbname.startswith('codex_api_')
p=env['ir.config_parameter'].sudo()
url='http://127.0.0.1:5069'
db='codex_api_cycle_20261201'
key='local-shared-key'
for name,value in [('url',url),('database',db),('api_key',key)]:p.set_param('ab_central_branch_connection.'+name,value)
for name,value in [('server_address','http://old.invalid'),('server_db','old-database'),('server_api_key','old-key')]:p.set_param(name,value)
p.set_param('server_gateway','True')
client=env['ab_branch_gateway_request']._client()
connection=OdooConnectionSingleton(env)
ops=env['ab_branch_sync_operation']
assert (client.url,client.database,client.key)==(url,db,key)
assert client.replica_serial == int(config['db_serial'])
assert (connection.url,connection.database,connection.key)==(url,db,key)
assert connection.client.replica_serial == client.replica_serial
for enabled in ('True','False'):
 p.set_param('server_gateway',enabled)
 assert [ops._param(n) for n in ('url','database','api_key')]==[url,db,key]
expected=hashlib.sha256(json.dumps([url,db]).encode()).hexdigest()
assert env['ab_branch_gateway_request']._destination()==expected
print('PASS: inventory, model API and replication share parameters; conflicting legacy keys ignored; destination hash unchanged')
p.set_param('ab_central_branch_connection.ready','True')
p.set_param('ab_central_branch_connection.url',url+'/changed')
assert p.get_param('ab_central_branch_connection.ready') in (False, 'False')
p.set_param('ab_central_branch_connection.url',url)
p.set_param('server_gateway','True')
policies=[{'model':'ab_doctor','permission':'write','readable_fields':['name'],'writable_fields':['name'],'need_replication':True}]
fake=SimpleNamespace(request=lambda *a: {'policies':policies})
with patch.object(type(env['ab_branch_gateway_request']),'_client',return_value=fake),patch.object(type(ops),'_request',return_value={}),patch.object(type(ops),'_save_connection',return_value=False),patch.object(type(ops),'_legacy_connection_message',return_value='Inventory remains legacy'):
 result=ops.action_connect_central()
assert json.loads(p.get_param('ab_branch_gateway.policies'))==policies
assert result['params']['message']=='Inventory remains legacy'
with patch.object(type(env['ab_branch_gateway_request']),'_client',side_effect=requests.ConnectionError),patch.object(type(ops),'_request') as inventory:
 result=ops.action_connect_central()
 inventory.assert_not_called()
assert result['params']['type']=='warning'
assert p.get_param('ab_central_branch_connection.ready') in (False, 'False')
assert json.loads(p.get_param('ab_branch_gateway.policies'))==[]
print('PASS: existing Connect action refreshes policies, retains inventory result and reports model failure without stock readiness')
p.set_param('server_gateway','False')
with patch('odoo.addons.ab_odoo_connect.json2.config', {'db_serial':0,'decryption_key':config['decryption_key']}), patch('requests.post') as post:
 post.return_value=SimpleNamespace(raise_for_status=lambda:None,json=lambda:[])
 raw=JSON2Connection(env)
 assert raw.execute_kw('ab_doctor','search_read',[[]])==[]
 assert 'X-Branch-Replica' not in post.call_args.kwargs['headers']
print('PASS: ordinary JSON-2 connections do not require a branch serial')
p.set_param('server_gateway','True')
for serial in (0,-1,'invalid'):
 with patch('odoo.addons.ab_odoo_connect.json2.config', {'db_serial':serial,'decryption_key':config['decryption_key']}), patch('requests.post') as post:
  try:JSON2Connection(env).get_policies()
  except UserError:pass
  else:raise AssertionError('Invalid branch serial sent to Central')
  post.assert_not_called()
print('PASS: gateway connections reject invalid branch serials before network delivery')
env.cr.rollback()
