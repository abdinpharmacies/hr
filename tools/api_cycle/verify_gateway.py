from uuid import uuid4
from pathlib import Path
from lxml import etree
from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.base.models.ir_ui_view import get_view_arch_from_file
from odoo.modules.module import get_module_path

from odoo.tools import config
config['is_control_server'] = True
assert env.cr.dbname.startswith('codex_api_'), 'Use an isolated codex_api_ database'
view_path=Path(get_module_path('ab_central_sync'))/'views/gateway.xml'
for definition in etree.parse(str(view_path)).xpath("//record[@model='ir.ui.view'][field[@name='arch']]"):
 architecture=get_view_arch_from_file(str(view_path),'ab_central_sync.'+definition.attrib['id'])
 assert architecture and etree.fromstring(architecture.encode()) is not None
print('PASS: Central API management views support the Odoo XML developer-mode reader')
suffix=uuid4().hex[:8]
user=env.ref('ab_central_sync.user_gateway_service')
assert user.has_group('ab_central_sync.group_inventory_writer')
store=env['ab_store'].with_context(install_mode=True).create({'name':'API Store '+suffix,'code':'API'+suffix})
user.write({'inventory_store_ids':[(4,store.id)]})
replica=env['ab_replica_db'].create({'name':'API Replica '+suffix,'allowed_sales_store_ids':[(6,0,store.ids)],'default_sales_store_id':store.id})
origin=str(uuid4())
key_name='Central API test '+suffix
key=env['res.users.apikeys'].with_user(user).sudo()._generate('rpc',key_name,fields.Datetime.add(fields.Datetime.now(),days=1))
key_record=env['res.users.apikeys'].sudo().search([('user_id','=',user.id),('name','=',key_name)],limit=1)
binding=env['ab_central_sync_binding']._authenticate('Bearer '+key,origin,replica.db_serial)
assert env['ab_central_sync_binding']._authenticate('Bearer '+key,origin,replica.db_serial)==binding
assert env['res.users.apikeys']._check_credentials(scope='rpc',key=key)==user.id
assert env['ab_replica_db']._authenticate_inventory_key('Bearer '+key).id == user.id
try:
 env['ab_replica_db']._inventory_connection(user,replica.db_serial+1,origin,allow_legacy_ledger=True)
except AccessError: pass
else: raise AssertionError('Inventory accepted a different branch serial')
try: env['ab_central_sync_binding']._authenticate('Bearer '+key,str(uuid4()),replica.db_serial)
except AccessError: pass
else: raise AssertionError('Cross-branch authentication allowed')
gateway=env['ab_central_sync_request']
policy=env['ab_central_sync_policy'].search([('model_name','=','ab_doctor')])
body={'version':4,'request_id':str(uuid4()),'origin':origin,'model':'ab_doctor','operation':'create','source_reference':'event-'+suffix,'values':{'name':'API Doctor','code':'API'+suffix,'specialty':'General'}}
response=gateway._execute(binding,'submit',body)

assert response['state']=='pending_replication', response
assert gateway._execute(binding,'submit',body)['result']['id']==response['result']['id']
changed=dict(body,values=dict(body['values'],name='Different'))
assert gateway._execute(binding,'submit',changed)['error_code']=='identity_conflict'
other=dict(body,request_id=str(uuid4()))
assert gateway._execute(binding,'submit',other)['error_code']=='identity_conflict'
query={'origin':origin,'request_id':body['request_id']}
batch=gateway._execute(binding,'replication',query)['replication']
assert gateway._execute(binding,'acknowledge',dict(query,revision=batch['revision']))['state']=='completed'
assert gateway._execute(binding,'acknowledge',dict(query,revision=batch['revision']))['state']=='completed'
phone_field=env['ir.model.fields'].search([('model','=','ab_doctor'),('name','=','phone')])
policy.write({'readable_field_ids':[(3,phone_field.id)]})
rows=gateway._execute(binding,'read',{'origin':origin,'model':'ab_doctor','fields':['name','phone']})['records']
assert next(r for r in rows if r['id']==response['result']['id'])['phone'] is None
try: gateway._execute(binding,'read',{'origin':origin,'model':'ab_doctor','filters':[['phone','=','x']]})
except AccessError: pass
else: raise AssertionError('Hidden search allowed')
policy.write({'permission':'read'})
try: gateway._execute(binding,'submit',dict(body,request_id=str(uuid4()),source_reference='readonly'))
except AccessError: pass
else: raise AssertionError('Read-only write allowed')
policy.write({'permission':'write','readable_field_ids':[(4,phone_field.id)]})
customer={'version':4,'request_id':str(uuid4()),'origin':origin,'model':'ab_customer','operation':'create','source_reference':'customer-'+suffix,'values':{'code':'C'+suffix,'name':'Test Customer','mobile_phone':'01012345678','work_phone':'0212345678','address':'Test address'}}
result=gateway._execute(binding,'submit',customer)

assert result['state']=='pending_replication',result
customer2=dict(customer,request_id=str(uuid4()),source_reference='customer2-'+suffix,values=dict(customer['values'],code='D'+suffix))
result2=gateway._execute(binding,'submit',customer2)

assert result2['state']=='pending_replication',result2
customer_write=dict(customer,request_id=str(uuid4()),source_reference='customerwrite-'+suffix,operation='write',target_reference=result['result']['id'],values={'address':'Updated address'})
assert gateway._execute(binding,'submit',customer_write)['state']=='pending_replication'
store2 = env['ab_store'].with_context(install_mode=True).create({'name':'Other API '+suffix,'code':'OTHER'+suffix})
department1 = env['ab_hr_department'].with_context(install_mode=True).create({'name':'Allowed '+suffix,'store_id':store.id})
department2 = env['ab_hr_department'].with_context(install_mode=True).create({'name':'Forbidden '+suffix,'store_id':store2.id})
name_field = env['ir.model.fields'].search([('model','=','ab_hr_department'),('name','=','name')])
env['ab_central_sync_policy'].create({'model_name':'ab_hr_department','scope':'store','store_path':'store_id','readable_field_ids':[(6,0,name_field.ids)]})
scoped = gateway._execute(binding,'read',{'origin':origin,'model':'ab_hr_department','fields':['name']})['records']
assert department1.id in [r['id'] for r in scoped] and department2.id not in [r['id'] for r in scoped]
company_cc = env['ab_costcenter'].with_context(install_mode=True).create({'name':'API Company '+suffix,'code':'1-'+suffix})
other_replica=env['ab_replica_db'].create({'name':'Other Replica '+suffix,'allowed_sales_store_ids':[(6,0,store2.ids)]})
program=env['ab_promo_program'].create({'name':'Private promotion '+suffix,'compensation_company_id':company_cc.id,'replica_db_ids':[(6,0,other_replica.ids)]})
other_company=env['res.company'].create({'name':'Other Company '+suffix})
user.write({'company_ids':[(4,other_company.id)]})
other_company_program=env['ab_promo_program'].create({'name':'Other company promotion '+suffix,'compensation_company_id':company_cc.id,'company_id':other_company.id})
promotions=gateway._execute(binding,'read',{'origin':origin,'model':'ab_promo_program','fields':['name']})['records']
assert other_company_program.id not in [r['id'] for r in promotions]
assert program.id not in [r['id'] for r in promotions]
product_policy=env['ab_central_sync_policy'].search([('model_name','=','ab_product')])
quantity_field=env['ir.model.fields'].search([('model','=','ab_product'),('name','=','balance')])
if quantity_field:
 try:
  with env.cr.savepoint():
   product_policy.write({'readable_field_ids':[(4,quantity_field.id)]})
 except ValidationError: pass
 else: raise AssertionError('Global product stock exposed through shared catalog')
pending = dict(body,request_id=str(uuid4()),source_reference='revoked-fields-'+suffix,values=dict(body['values'],code='R'+suffix))
assert gateway._execute(binding,'submit',pending)['state']=='pending_replication'
policy.write({'readable_field_ids':[(3,phone_field.id)]})
try: gateway._execute(binding,'replication',{'origin':origin,'request_id':pending['request_id']})
except AccessError: pass
else: raise AssertionError('Removed required replication fields were silently dropped')
policy.write({'readable_field_ids':[(4,phone_field.id)]})
accounts=env['ab_accounting_account_guide'].create([
 {'name':'API Debit '+suffix,'code':'API-D-'+suffix,'internal_group':'asset','has_due_date':False,'calc_balance':False},
 {'name':'API Credit '+suffix,'code':'API-C-'+suffix,'internal_group':'liability','has_due_date':False,'calc_balance':False}])
doctype=env['ab_accounting_doctype'].create({'name':'API Journal '+suffix})
auth=env['ab_accounting_auth_group'].create({'name':'API Auth '+suffix,'doctype_ids':[(6,0,doctype.ids)],'account_auth_ids':[(0,0,{'account_id':a.id,'own_account':True,'allow_account':True}) for a in accounts]})
user.write({'accounting_auth_group_id':auth.id})
for model_name, records in [('ab_accounting_account_guide',accounts),('ab_accounting_doctype',doctype)]:
 definition=env['ir.model.fields'].search([('model','=',model_name),('name','=','name')])
 reference_policy=env['ab_central_sync_policy'].search([('model_name','=',model_name)])
 if reference_policy:
  reference_policy.write({'scope':'explicit','readable_field_ids':[(6,0,definition.ids)]})
 else:
  reference_policy=env['ab_central_sync_policy'].create({'model_name':model_name,'scope':'explicit','readable_field_ids':[(6,0,definition.ids)]})
 for record in records:
  env['ab_central_sync_record_scope'].create({'policy_id':reference_policy.id,'record_id':record.id})
header_policy=env['ab_central_sync_policy'].search([('model_name','=','ab_accounting_je_header')])
header_fields=env['ir.model.fields'].search([('model','=','ab_accounting_je_header'),('name','in',['account_id','doctype_id'])])
header_policy.write({'permission':'write','writable_field_ids':[(6,0,header_fields.ids)]})
line_policy=env['ab_central_sync_policy'].search([('model_name','=','ab_accounting_je_line')])
line_fields=env['ir.model.fields'].search([('model','=','ab_accounting_je_line'),('name','in',['account_id','debit_val','credit_val','explain'])])
line_policy.write({'permission':'write','writable_field_ids':[(6,0,line_fields.ids)]})
journal={'version':4,'request_id':str(uuid4()),'origin':origin,'model':'ab_accounting_je_header','operation':'create','source_reference':'journal-'+suffix,'values':{'account_id':accounts[0].id,'doctype_id':doctype.id},'post':True,'lines':[{'account_id':accounts[0].id,'debit_val':10,'explain':'API debit'},{'account_id':accounts[1].id,'credit_val':10,'explain':'API credit'}]}
result=gateway._execute(binding,'submit',journal)
assert result['state']=='completed',result
header=env['ab_accounting_je_header'].browse(result['result']['id'])
assert header.is_posted and len(header.line_ids)==2
invalid=dict(journal,request_id=str(uuid4()),source_reference='unbalanced-'+suffix,lines=[dict(journal['lines'][0],debit_val=11),journal['lines'][1]])
count=env['ab_accounting_je_header'].search_count([])
result=gateway._execute(binding,'submit',invalid)
assert result['state']=='rejected',result
assert env['ab_accounting_je_header'].search_count([])==count
nonfinite=dict(journal,request_id=str(uuid4()),source_reference='invalid-number-'+suffix,lines=[dict(journal['lines'][0],debit_val='Infinity'),dict(journal['lines'][1],credit_val='Infinity')])
assert gateway._execute(binding,'submit',nonfinite)['state']=='rejected'
assert env['ab_accounting_je_header'].search_count([])==count
print('PASS: approved accounting posting and atomic rejection of unbalanced journal')

key_record._remove()
try: env['ab_central_sync_binding']._authenticate('Bearer '+key,origin,replica.db_serial)
except AccessError: pass
else: raise AssertionError('Revoked key authenticated')
category = env['ab_product_uom_category'].with_context(install_mode=True).create({'name': 'API units '+suffix})
reference = env['ab_product_uom'].with_context(install_mode=True).create({'name':'API reference','category_id':category.id,'factor':1,'uom_type':'reference'})
box = env['ab_product_uom'].with_context(install_mode=True).create({'name':'API box','category_id':category.id,'factor':12,'uom_type':'bigger'})
assert box.convert_qty(2, reference) == 24
assert reference.convert_qty(24, box) == 2
product = env['ab_product'].new({'uom_category_id': category.id})
assert product._stock_reference_unit() == reference
assert float(product._stock_unit_factor(box)) == 12
other_category = env['ab_product_uom_category'].with_context(install_mode=True).create({'name':'Other API units '+suffix})
wrong_unit = env['ab_product_uom'].with_context(install_mode=True).create({'name':'Wrong API unit','category_id':other_category.id,'factor':1,'uom_type':'reference'})
try: product._stock_unit_factor(wrong_unit)
except ValidationError: pass
else: raise AssertionError('Cross-category stock conversion accepted')
print('PASS: UOM round-trip, Central credentials, serial/origin isolation, shared permissions, masking, duplicate identity, acknowledgment, customer create/write')
env.cr.rollback()
