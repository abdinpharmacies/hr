"""Approved optional sales reporting fields; keep this list aligned with branch19."""
from math import isfinite

from odoo import fields

from .receiver import _invalid
from .sales_metadata import sync_metadata_input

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

_UNSET = object()


def reporting_input(raw, allowed):
    if not isinstance(raw, dict) or not raw.keys() <= allowed:
        raise _invalid()
    return sync_metadata_input(raw)


def _valid_id(value):
    return type(value) is int and 0 < value < 2**31


def _scalar_value(model, field, raw):
    kind = field.type
    if kind == 'boolean' and type(raw) is bool:
        return raw
    if kind == 'integer' and type(raw) is int and -2**31 <= raw < 2**31:
        return raw
    if kind in ('float', 'monetary') and type(raw) in (int, float) and abs(raw) <= 10**12 and isfinite(raw):
        return raw
    if kind in ('char', 'text') and isinstance(raw, str) and len(raw) <= min(getattr(field, 'size', None) or 4096, 4096):
        return raw
    if kind == 'selection' and isinstance(raw, str) and raw in field.get_values(model.env):
        return raw
    return _UNSET


class ReportingValues:
    """Resolve approved references in bulk with the original API user's access."""

    def __init__(self, model, store, rows, allowed):
        self.model = model
        self.store = store
        self.references = {}
        for key in allowed:
            field = model._fields[key]
            if field.type == 'many2one':
                ids = {row[key] for row in rows if _valid_id(row.get(key))}
            elif field.type == 'many2many':
                ids = {item for row in rows if isinstance(row.get(key), list) and len(row[key]) <= 250
                       for item in row[key] if _valid_id(item)}
            else:
                continue
            target = model.env[field.comodel_name].with_context(active_test=False)
            result = target.search(fields.Domain('id', 'in', list(ids))) if ids and target.has_access('read') else target
            if result and field.comodel_name == 'ab_product_source':
                # A returned batch must already be known to this store's saved ledger.
                scoped = model.env['ab_inventory']._read_group(
                    fields.Domain('store_id', '=', store.id) & fields.Domain('status', '=', 'saved')
                    & fields.Domain('source_id', 'in', result.ids), ['source_id'],
                )
                batch_ids = {batch.id for batch, in scoped}
                result = result.filtered(lambda batch: batch.id in batch_ids)
            self.references[key] = {record.id: record for record in result if self._in_scope(record)}

    def _in_scope(self, record):
        # ACLs and record rules apply above. Check explicit business scopes too.
        record = record.sudo()
        for key, comodel, expected in (
            ('store_id', 'ab_store', self.store),
            ('store_ids', 'ab_store', self.store),
            ('allowed_store_ids', 'ab_store', self.store),
            ('company_id', 'res.company', self.store.sales_company_id),
            ('company_ids', 'res.company', self.store.sales_company_id),
        ):
            field = record._fields.get(key)
            if (field and field.type in ('many2one', 'many2many') and field.comodel_name == comodel
                    and record[key] and expected.id not in record[key].ids):
                return False
        return True

    def values(self, raw, *, product_code=None):
        vals, unresolved = {}, {}
        product = self.references.get('product_id', {}).get(raw.get('product_id')) if _valid_id(raw.get('product_id')) else None
        product = product.sudo() if product and product.sudo().code == product_code else None
        for key, value in raw.items():
            field = self.model._fields[key]
            if value is None or (value is False and field.type != 'boolean'):
                continue
            if field.type == 'many2one':
                target = self.references[key].get(value) if _valid_id(value) else None
                if key == 'product_id':
                    target = product
                elif key == 'uom_id' and target and (
                    not product or target.sudo().category_id != product.uom_category_id
                ):
                    target = None
                elif key == 'sales_return_source_id' and target and target.sudo().product_id.code != product_code:
                    target = None
                if target:
                    vals[key] = target.id
                elif _valid_id(value):
                    unresolved[key] = value
            elif field.type == 'many2many':
                if isinstance(value, list) and len(value) <= 250 and all(_valid_id(item) for item in value):
                    ids = set(value)
                    if ids <= self.references[key].keys():
                        vals[key] = [fields.Command.set(sorted(ids))]
                    else:
                        unresolved[key] = sorted(ids)
            else:
                converted = _scalar_value(self.model, field, value)
                if converted is not _UNSET:
                    vals[key] = converted
        return vals, unresolved
