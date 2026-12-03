from uuid import uuid4
from odoo.addons.ab_branch_sync.models.sales import reference,snapshot
from odoo.exceptions import ValidationError
assert env.cr.dbname.startswith('codex_api_')
suffix=uuid4().hex[:8]
cc=env['ab_costcenter'].with_context(install_mode=True).create({'name':'Identity test','code':'1-'+suffix})
employee=env['ab_hr_employee'].with_context(install_mode=True,replication=True,branch_gateway_apply=True).create({'name':'Identity test','costcenter_id':cc.id,'accid':False})
assert reference(employee)=={'accid':cc.code}
sale=env['ab_sales_header'].new({'employee_id':employee})
assert snapshot(sale,['employee_id'])=={'employee_id':{'accid':cc.code}}
employee.write({'accid':'EXPLICIT-'+suffix})
assert reference(employee)=={'accid':'EXPLICIT-'+suffix}
employee.write({'accid':False,'costcenter_id':False})
try:reference(employee)
except ValidationError as error:
 assert 'ab_hr_employee' in str(error) and str(employee.id) in str(error)
else:raise AssertionError('Missing identity was silently accepted')
assert reference(env['ab_doctor'].new({'code':'D-'+suffix}))=={'code':'D-'+suffix}
assert reference(env['ab_hr_employee'].browse()) is False
print('PASS: bill employee reference uses linked cost-center code; explicit accid wins; missing identities remain rejected with model/record details; unrelated references unchanged')
env.cr.rollback()
