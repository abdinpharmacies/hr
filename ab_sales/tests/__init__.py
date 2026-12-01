def catalog_unit_values(env):
    category, _reference, box = env['ab_product']._ensure_uom_category_and_uoms(1, 'Sales test unit')
    return {'uom_category_id': category.id, 'uom_id': box.id}


from . import test_unavailable_reason_required
from . import test_total_return_invoice
from . import test_bill_wizard_product_filter
from . import test_item_type_filters
from . import test_pos_price_badges
from . import test_sales_per_day
from . import test_inventory_total_balance
