from uuid import uuid4
from odoo import fields
from pathlib import Path
import json
assert env.cr.dbname.startswith('codex_api_'), 'Use an isolated codex_api_ database'
suffix=uuid4().hex[:8]
user=env.ref('ab_central_sync.user_gateway_service')
assert user.has_group('ab_central_sync.group_inventory_writer')
store=env['ab_store'].with_context(install_mode=True).create({'name':'HTTP API '+suffix,'code':'HTTP'+suffix})
replica=env['ab_replica_db'].create({'name':'HTTP API '+suffix,'allowed_sales_store_ids':[(6,0,store.ids)],'default_sales_store_id':store.id})
other_store=env['ab_store'].with_context(install_mode=True).create({'name':'HTTP other '+suffix,'code':'HTTPB'+suffix})
other_replica=env['ab_replica_db'].create({'name':'HTTP other '+suffix,'allowed_sales_store_ids':[(6,0,other_store.ids)],'default_sales_store_id':other_store.id})
origin=str(uuid4())
other_origin=str(uuid4())
if 'inventory_store_ids' in user._fields:
 user.write({'inventory_store_ids':[(6,0,(store|other_store).ids)]})
key=env['res.users.apikeys'].with_user(user).sudo()._generate('rpc','Central HTTP fixture '+suffix,fields.Datetime.add(fields.Datetime.now(),days=1))
config={'key':key,'origin':origin,'url':'http://127.0.0.1:5069','database':env.cr.dbname,'replica_serial':replica.db_serial,'user_id':user.id,'login':user.login,'other_origin':other_origin,'other_replica_serial':other_replica.db_serial,'store_code':store.code,'other_store_code':other_store.code}
p=Path('/tmp/api-cycle-work/connection.json');p.write_text(json.dumps(config));p.chmod(0o600)
accounts=env['ab_accounting_account_guide'].create([{'name':'HTTP debit '+suffix,'code':'HTTPD'+suffix,'internal_group':'asset','has_due_date':False,'calc_balance':False},{'name':'HTTP credit '+suffix,'code':'HTTPC'+suffix,'internal_group':'liability','has_due_date':False,'calc_balance':False}])
doctype=env['ab_accounting_doctype'].create({'name':'HTTP journal '+suffix})
auth=env['ab_accounting_auth_group'].create({'name':'HTTP journal access '+suffix,'doctype_ids':[(6,0,doctype.ids)],'account_auth_ids':[(0,0,{'account_id':record.id,'own_account':True,'allow_account':True}) for record in accounts]})
user.write({'accounting_auth_group_id':auth.id})
for model,records,names in [('ab_accounting_account_guide',accounts,['code','name']),('ab_accounting_doctype',doctype,['name'])]:
    policy=env['ab_central_sync_policy'].search([('model_name','=',model)],limit=1)
    definitions=env['ir.model.fields'].search([('model','=',model),('name','in',names)])
    if not policy:
        policy=env['ab_central_sync_policy'].create({'model_name':model,'scope':'explicit','readable_field_ids':[(6,0,definitions.ids)]})
    for record in records:
        env['ab_central_sync_record_scope'].create({'policy_id':policy.id,'record_id':record.id})
for model,names in [('ab_accounting_je_header',['account_id','doctype_id']),('ab_accounting_je_line',['account_id','debit_val','credit_val','explain'])]:
    policy=env['ab_central_sync_policy'].search([('model_name','=',model)],limit=1)
    definitions=env['ir.model.fields'].search([('model','=',model),('name','in',names)])
    policy.write({'permission':'write','writable_field_ids':[(6,0,definitions.ids)]})
config['account_codes']=accounts.mapped('code')
config['doctype_name']=doctype.name
p.write_text(json.dumps(config));p.chmod(0o600)
env.cr.commit()
print('HTTP fixture committed in isolated Central database')
