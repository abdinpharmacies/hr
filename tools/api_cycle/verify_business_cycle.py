from uuid import uuid4
from odoo import fields
from odoo.exceptions import ValidationError,UserError
from odoo.addons.ab_central_sync.controllers.main import CentralSync
from odoo.addons.ab_central_sync.models.operation import digest

assert env.cr.dbname.startswith('codex_api_')
suffix=uuid4().hex[:8]
store=env['ab_store'].with_context(install_mode=True).create({'name':'Cycle store '+suffix,'code':'ST'+suffix,'allow_sale':True,'allow_purchase':True})
other=env['ab_store'].with_context(install_mode=True).create({'name':'Other cycle '+suffix,'code':'OT'+suffix,'allow_sale':True,'allow_purchase':True})
env['ab_store_native_ledger'].create({'store_id':store.id,'origin':'synthetic-cycle-'+suffix,'start_serial':0})
category=env['ab_product_uom_category'].with_context(install_mode=True).create({'name':'Cycle units '+suffix})
unit=env['ab_product_uom'].with_context(install_mode=True).create({'name':'BOX','category_id':category.id,'factor':1,'uom_type':'reference'})
legacy_type=env['ab_uom_type'].with_context(install_mode=True).create({'name':'Cycle package '+suffix})
legacy={size:env['ab_uom'].with_context(install_mode=True).create({'type_id':env['ab_uom_type'].with_context(install_mode=True).create({'name':'Cycle '+size+' '+suffix}).id,'unit_size':size,'unit_no':count}) for size,count in [('large',1),('medium',2),('small',12)]}
card=env['ab_product_card'].with_context(install_mode=True).create({'name':'Cycle product '+suffix,'is_medicine':True})
product=env['ab_product'].with_context(install_mode=True).create({'product_card_id':card.id,'code':'P'+suffix,'unit_l_id':legacy['large'].id,'unit_m_id':legacy['medium'].id,'unit_s_id':legacy['small'].id,'uom_category_id':category.id,'uom_id':unit.id,'uom_pur_id':unit.id,'default_price':12,'default_cost':6,'allow_sell_fraction':True})
env['ab_store_native_package'].create({'store_id':store.id,'product_id':product.id,'large_unit_id':unit.id,'reference_id':unit.id,'large_factor':1,'small_per_box':12})
env['ab_sales_backend'].create({'store_id':store.id,'backend':'native'})
tax=env['ab_taxes'].with_context(install_mode=True).create({'name':'Cycle zero '+suffix,'percentage':0,'status':'purchase'})
opening=env['ab_purchase_ob_header'].create({'store_id':store.id,'description':'Disposable stock cycle','line_ids':[(0,0,{'product_id':product.id,'uom_id':legacy['large'].id,'qty':10,'price':12,'purchase_price':6,'taxes_ids':[(6,0,tax.ids)]})]})
process=env['ab_inventory_process']
def balance():return process.get_balance(store.id,product_id=product.id)
opening.btn_submit_inventory()
assert balance()==10,balance()
count=env['ab_inventory'].search_count([('store_id','=',store.id)])
opening.btn_submit_inventory()
assert balance()==10 and env['ab_inventory'].search_count([('store_id','=',store.id)])==count
assert not env['ab_inventory'].search_count([('store_id','=',other.id),('source_id.product_id','=',product.id)])
print('PASS: opening stock posts 10 boxes once; another store remains zero')
cc=env['ab_costcenter'].with_context(install_mode=True).create({'name':'Cycle supplier '+suffix,'code':'1-'+suffix})
supplier=env['ab_supplier'].with_context(install_mode=True).create({'name':'Cycle supplier '+suffix,'code':'S'+suffix,'costcenter_id':cc.id})
accounts=env['ab_accounting_account_guide'].browse([env.ref('ab_accounting_base.ab_accounting_account_guide_'+key).id for key in ['suppliers','inventory','vat']])
auto_type=env.ref('ab_accounting.ab_accounting_doctype_auto_je')
authorization=env['ab_accounting_auth_group'].create({'name':'Cycle accounting '+suffix,'doctype_ids':[(6,0,auto_type.ids)],'account_auth_ids':[(0,0,{'account_id':account.id,'own_account':True,'allow_account':True}) for account in accounts]})
env.user.write({'accounting_auth_group_id':authorization.id})
purchase=env['ab_purchase_header'].create({'supplier_id':supplier.id,'store_id':store.id,'doc_code':'PUR'+suffix,'net_invoice':12,'net_tax':0,'line_ids':[(0,0,{'product_id':product.id,'purchase_uom_id':unit.id,'qty':2,'bonus':1,'price':12,'purchase_price':6,'taxes_ids':[(6,0,tax.ids)]})]})
denied_auth=env['ab_accounting_auth_group'].create({'name':'Cycle no posting rights '+suffix})
env.user.write({'accounting_auth_group_id':denied_auth.id})
try:
    with env.cr.savepoint():purchase.btn_submit_inventory()
except (ValidationError,UserError):pass
else:raise AssertionError('Purchase posted without account authorization')
assert purchase.status=='prepending' and not purchase.branch_receipt_key and not purchase.je_header_id.line_ids and balance()==10
print('PASS: missing accounting authorization rejects purchase atomically without a receipt key, stock effect or partial journal')
env.user.write({'accounting_auth_group_id':authorization.id})
purchase.btn_submit_inventory()
assert purchase.je_header_id.is_posted and abs(purchase.je_header_id.total_debit_val-12)<.0001 and abs(purchase.je_header_id.total_credit_val-12)<.0001
assert purchase.status=='pending' and purchase.branch_receipt_key and balance()==10
replica=env['ab_replica_db'].create({'name':'Cycle replica '+suffix,'allowed_sales_store_ids':[(6,0,store.ids)],'default_sales_store_id':store.id})
payload={'receipt_key':purchase.branch_receipt_key,'revision':digest(purchase._branch_receipt_details()),'actor':'Disposable receiver'}
controller=CentralSync()
invoice,state=controller._receive_purchase(env,store,replica,payload)
assert state=='received' and balance()==13,(state,balance())
invoice,state=controller._receive_purchase(env,store,replica,payload)
assert state=='already_received' and balance()==13
print('PASS: submitted purchase waits for physical receipt; receipt adds 2 paid boxes plus 1 bonus once')
empcc=env['ab_costcenter'].with_context(install_mode=True).create({'name':'Cycle employee '+suffix,'code':'0-E'+suffix})
department=env['ab_hr_department'].with_context(install_mode=True).create({'name':'Cycle department '+suffix,'store_id':store.id})
employee=env['ab_hr_employee'].with_context(install_mode=True).create({'name':'Cycle employee '+suffix,'costcenter_id':empcc.id,'department_id':department.id})
profile=env['ab_employee_access'].create({'costcenter_id':empcc.id,'pos_use_custom_permissions':True,'pos_allow_login':True,'pos_allow_pos_screen':True,'pos_allow_sale':True,'pos_allow_cashier_screen':True,'pos_allow_return_screen':True,'pos_allow_return':True,'pos_allow_manager_approval':True,'pos_allowed_store_ids':[(6,0,store.ids)]})
assert profile.employee_id==employee
session=env['ab_employee_access_sales_pos_session'].create({'employee_id':employee.id,'profile_id':profile.id,'service_user_id':env.uid,'store_id':store.id,'device_uid':'cycle-'+suffix})
context={'native_pos_hr_token':session.session_token,'ab_return_session_token':session.session_token,'native_cashier_session_token':session.session_token}
sale=env['ab_sales_header'].with_context(**context).create({'store_id':store.id,'employee_id':employee.id,'pos_client_token':str(uuid4()),'line_ids':[(0,0,{'product_id':product.id,'uom_id':unit.id,'qty_str':'1.5','sell_price':12,'target_sell_price':12})]})
sale.action_submit(request_token=sale.pos_client_token)
assert sale.native_posted and balance()==11.5,(sale.status,balance())
sale.action_submit(request_token=sale.pos_client_token)
assert balance()==11.5
print('PASS: fractional native sale deducts 1.5 boxes once and preserves its stock approval')
payments=env['ab_sales_native_payment'].with_context(**context)
payment_id,created=payments._settle(sale)
assert created and sale.status=='saved' and balance()==11.5
same,created=payments._settle(sale)
assert same==payment_id and not created and balance()==11.5
print('PASS: cashier collection settles once without a second stock deduction')
returns=env['ab_sales_return_header'].with_context(**context).create({'store_id':store.id,'native_origin_id':sale.id})
returns.action_load_lines()
returns.line_ids.write({'qty_str':'0.5'})
returns.action_set_pending()
assert returns.native_posted and balance()==12,(returns.status,balance())
returns.action_set_pending()
assert balance()==12
refund_id,created=payments._settle(sale,return_header=returns)
assert created and balance()==12
same,created=payments._settle(sale,return_header=returns)
assert same==refund_id and not created and balance()==12
assert abs(env['ab_sales_native_payment'].browse(payment_id).amount-18)<.0001
assert abs(env['ab_sales_native_payment'].browse(refund_id).amount+6)<.0001
assert not env['ab_inventory'].search_count([('store_id','=',other.id),('source_id.product_id','=',product.id)])
print('PASS: customer return restores 0.5 box once; 6-unit cash refund occurs once; other store unchanged')
source=purchase.line_ids.source_id
notice=env['ab_purchase_notice_header'].create({'supplier_id':supplier.id,'purchase_header_id':purchase.id,'doc_code':'CR'+suffix,'line_ids':[(0,0,{'source_id':source.id,'uom_id':legacy['large'].id,'qty':1,'bonus':0})]})
notice.btn_submit_inventory()
assert notice.je_header_id.is_posted and abs(notice.je_header_id.total_debit_val-6)<.0001 and abs(notice.je_header_id.total_credit_val-6)<.0001
assert notice.status=='saved' and balance()==11,(notice.status,balance())
try:
    with env.cr.savepoint():notice.btn_submit_inventory()
except UserError:pass
else:raise AssertionError('Repeated supplier return accepted')
assert balance()==11
print('PASS: supplier credit notice removes one received box; repeat cannot remove it again; final quantity is 10+3-1.5+0.5-1=11 boxes')
env.cr.rollback()
print('PASS: all synthetic stock, sales, cash, purchase and return fixtures rolled back')
