def catalog_unit_values(env):
    if env['ab_product']._fields['unit_l_id'].comodel_name != 'ab_uom':
        return {}
    types = env['ab_uom_type']
    unit_type = types.search([('name', '=', 'Sales test unit')], limit=1)
    if not unit_type:
        unit_type = types.create({'name': 'Sales test unit'})
        env['ab_uom'].create([
            {'type_id': unit_type.id, 'unit_size': size, 'unit_no': 1}
            for size in ('large', 'medium', 'small')
        ])
    units = env['ab_uom'].search([('type_id', '=', unit_type.id)])
    return {f'unit_{unit.unit_size[0]}_id': unit.id for unit in units}


from . import test_unavailable_reason_required
from . import test_total_return_invoice
from . import test_bill_wizard_product_filter
from . import test_item_type_filters
from . import test_pos_price_badges
from . import test_sales_per_day
from . import test_inventory_total_balance
