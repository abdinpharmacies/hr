from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AbSalesPosCustomerApi(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _validate_new_customer_payload(self, phone=None, name=None, address=None):
        details = {'phone': (phone or '').strip(), 'name': (name or '').strip(),
                   'address': (address or '').strip()}
        header = self.env['ab_sales_header'].new({
            'new_customer_' + field: value for field, value in details.items()
        })
        if not header._validate_new_customer():
            raise UserError(_('Customer name, phone and address are required.'))
        return details

    def _local_customer_by_phone(self, phone):
        return self.env['ab_customer'].search(
            fields.Domain('mobile_phone', '=', phone) | fields.Domain('work_phone', '=', phone), limit=1)

    def _customer_payload(self, customer):
        return {'id': customer.id, 'name': customer.display_name, 'code': customer.code,
                'phone': customer.work_phone or '', 'mobile': customer.mobile_phone or '',
                'address': customer.address or ''}

    @api.model
    def pos_customer_lookup(self, phone=None, store_id=None):
        phone = (phone or '').strip()
        if not phone:
            raise UserError(_('Phone is required.'))
        self._get_store_record(store_id or self.env['ab_sales_header']._get_default_store_id())
        customer = self._local_customer_by_phone(phone)
        return {'status': 'found', 'customer': self._customer_payload(customer)} if customer else {'status': 'not_found'}

    @api.model
    def pos_validate_new_customer(self, phone=None, name=None, address=None):
        self._validate_new_customer_payload(phone=phone, name=name, address=address)
        return True

    @api.model
    def pos_customer_create(self, phone=None, name=None, address=None, store_id=None):
        store = self._online_stock_store(store_id)
        details = self._validate_new_customer_payload(phone=phone, name=name, address=address)
        customer = self._local_customer_by_phone(details['phone'])
        if customer:
            return {'status': 'found', 'customer': self._customer_payload(customer)}
        customer = self.env['ab_customer'].create({
            'code': 'B' + uuid4().hex[:15],
            'name': details['name'],
            'mobile_phone': details['phone'],
            'address': details['address'],
            'default_store_id': store.id,
        })
        return {'status': 'created', 'customer': self._customer_payload(customer)}
