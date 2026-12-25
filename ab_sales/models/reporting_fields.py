"""Approved optional sales reporting fields; keep this list aligned with Central."""
import json
from math import isfinite


SALES_REPORTING_FIELDS = {
    'ab_sales_header': frozenset({
        'customer_id', 'contract_id', 'employee_id', 'pos_hr_employee_id', 'employee_delivery_id',
        'amount_untaxed', 'amount_tax', 'amount_total', 'posted_gross_amount',
        'discount', 'total_after_discount', 'total_invoice_discount',
        'applied_program_ids', 'promo_discount_amount', 'amount_total_after_promo',
        'promo_manual_override', 'contract_promotion_pricing', 'contract_promotion_customer_pays',
        'eplus_serial', 'is_callcenter_order', 'description',
        'doctor_id', 'is_doctor_prescription', 'bill_customer_name', 'bill_customer_phone',
        'bill_customer_address', 'new_customer_name', 'new_customer_phone', 'new_customer_address',
        'invoice_address', 'customer_insurance_name', 'customer_insurance_number', 'delivery_instructions',
    }),
    'ab_sales_line': frozenset({
        'product_id', 'uom_id', 'price_subtotal', 'price_tax', 'discount', 'cost',
        'ab_customer_amount', 'ab_company_amount', 'ab_contract_gross_amount',
        'ab_contract_discount_amount', 'ab_contract_net_amount', 'ab_contract_copay_percent',
        'ab_contract_copay_mode', 'ab_contract_discount_source', 'price', 'target_sell_price',
        'unavailable_reason', 'unavailable_reason_other', 'is_doctor_prescription_product',
    }),
    'ab_sales_return_header': frozenset({
        'total_return_qty', 'total_sales_net', 'origin_eplus_serial', 'sales_return_id',
        'f_transaction_id', 'is_callcenter_order', 'notes',
    }),
    'ab_sales_return_line': frozenset({
        'product_id', 'uom_id', 'line_value', 'cost', 'qty_sold', 'max_returnable_qty',
        'sales_return_source_id', 'itm_eplus_id', 'std_id',
    }),
}

# This is a Branch copy of a Central stock batch, not a shared master ID.
_CENTRAL_BATCH_REFERENCES = {('ab_sales_return_line', 'sales_return_source_id')}


def sales_reporting_payload(record):
    """Serialize only explicitly approved business values on this Branch."""
    result = {}
    for name in sorted(SALES_REPORTING_FIELDS[record._name] & record._fields.keys()):
        field = record._fields[name]
        value = record[name]
        if field.type == 'many2one':
            if value:
                reference = value.res_id if (record._name, name) in _CENTRAL_BATCH_REFERENCES else value.id
                if type(reference) is int and 0 < reference < 2**31:
                    result[name] = reference
        elif field.type == 'many2many':
            ids = sorted(value.ids)
            if len(ids) <= 250 and all(type(item) is int and 0 < item < 2**31 for item in ids):
                result[name] = ids
        elif type(value) is bool and field.type == 'boolean':
            result[name] = value
        elif type(value) is int and field.type == 'integer' and -2**31 <= value < 2**31:
            result[name] = value
        elif type(value) in (int, float) and field.type in ('float', 'monetary'):
            if abs(value) <= 10**12 and isfinite(value):
                result[name] = value
        elif field.type in ('char', 'text', 'selection') and isinstance(value, str):
            if len(value) <= 4096 and '\x00' not in value:
                result[name] = value
    # Match the receiver's metadata budget. Omit oversized text snapshots;
    # never block delivery of the committed sale or return for reporting data.
    if len(json.dumps(result, ensure_ascii=False).encode()) > 32768:
        for name in sorted(result, key=lambda key: len(result[key]) if isinstance(result[key], str) else 0,
                           reverse=True):
            if isinstance(result[name], str):
                del result[name]
            if len(json.dumps(result, ensure_ascii=False).encode()) <= 32768:
                break
    return result
