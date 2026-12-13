import logging

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError

from .offline_sales import central_unreachable


_logger = logging.getLogger(__name__)


class AbSalesPosCustomerApi(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _validate_new_customer_payload(self, phone=None, name=None, address=None):
        if not all(isinstance(value, str) for value in (phone, name, address)):
            raise UserError(_('Customer name, phone and address are required.'))
        details = {'phone': phone.strip(), 'name': name.strip(), 'address': address.strip()}
        header = self.env['ab_sales_header'].new({
            'new_customer_' + field: value for field, value in details.items()
        })
        if not header._validate_new_customer():
            raise UserError(_('Customer name, phone and address are required.'))
        return details

    def _local_customer_by_phone(self, phone):
        return self.env['ab_customer'].with_context(active_test=True).search(
            fields.Domain('mobile_phone', '=', phone) | fields.Domain('work_phone', '=', phone), limit=1)

    def _customer_payload(self, customer):
        return {'id': customer.id, 'name': customer.name, 'code': customer.code,
                'work_phone': customer.work_phone or '', 'mobile_phone': customer.mobile_phone or '',
                'phone': customer.work_phone or '', 'mobile': customer.mobile_phone or '',
                'address': customer.address or ''}

    def _replicated_customer(self, central_id, code):
        if (type(central_id) is not int or not 0 < central_id < 2**31
                or not isinstance(code, str) or not 0 < len(code) <= 16):
            raise UserError(_('Invalid Central customer reference.'))
        customers = self.env['ab_customer'].with_context(active_test=True)
        identity = 'main_rec_id' if 'main_rec_id' in customers._fields else 'id'
        matches = customers.search(
            fields.Domain(identity, '=', central_id) & fields.Domain('code', '=', code), limit=2,
        )
        return matches if len(matches) == 1 else customers.browse()

    def _schedule_customer_replication(self):
        job = self.env.ref('ab_sales_models_replication.ab_odoo_replication_3_customer', raise_if_not_found=False)
        if not job or not job.sudo().active:
            return
        params = self.env['ir.config_parameter'].sudo()
        if (params.get_param('ab_odoo_replication.central_url', '').strip().rstrip('/')
                == params.get_param('ab_sales.central_url', '').rstrip('/')
                and params.get_param('ab_odoo_replication.central_db', '').strip()
                == params.get_param('ab_sales.central_db', '')):
            job.sudo()._trigger()

    @api.model
    def pos_customer_lookup(self, phone=None, store_id=None, pos_hr_session_token=None, central_ref=None):
        self._authorize_sale_submission(store_id, pos_hr_session_token)
        if central_ref is not None:
            if not isinstance(central_ref, dict) or set(central_ref) != {'id', 'code'}:
                raise UserError(_('Invalid Central customer reference.'))
            customer = self._replicated_customer(central_ref['id'], central_ref['code'])
            missing_status = 'replication_pending'
        else:
            phone = (phone or '').strip()
            if not phone:
                raise UserError(_('Phone is required.'))
            customer = self._local_customer_by_phone(phone)
            missing_status = 'not_found'
        return {'status': 'found', 'customer': self._customer_payload(customer)} if customer else {'status': missing_status}

    @api.model
    def pos_validate_new_customer(self, phone=None, name=None, address=None):
        self._validate_new_customer_payload(phone=phone, name=name, address=address)
        return True

    @api.model
    def pos_customer_create(self, phone=None, name=None, address=None, store_id=None, pos_hr_session_token=None):
        self._authorize_sale_submission(store_id, pos_hr_session_token)
        store = self.env['ab_store'].browse(int(store_id))
        details = self._validate_new_customer_payload(phone=phone, name=name, address=address)
        try:
            result = self.env['ab_sales_inventory']._sales_stock_rpc('register_customer', store=store.code, **details)
        except requests.RequestException as error:
            if central_unreachable(error):
                return {'status': 'central_unavailable', 'details': details}
            raise UserError(_('Central rejected the customer registration request.')) from error
        if result.get('status') == 'conflict':
            raise UserError(_('Central has archived or multiple customers with this phone number. Ask an administrator to review them.'))
        if result.get('status') not in ('created', 'found'):
            raise UserError(_('Central returned an invalid customer registration response.'))
        central_id, code = result.get('id'), result.get('code')
        customer = self._replicated_customer(central_id, code)
        if customer:
            return {'status': 'found', 'customer': self._customer_payload(customer)}
        try:
            with self.env.cr.savepoint():
                self._schedule_customer_replication()
        except Exception:
            _logger.exception('Could not schedule the optional customer replication job')
        return {'status': 'replication_pending', 'central_ref': {'id': central_id, 'code': code}, 'details': details}
