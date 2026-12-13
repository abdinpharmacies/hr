import re
from uuid import uuid4

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class CustomerRegistration(models.Model):
    _inherit = 'ab_sales_sync_request'

    def _customer_registration_store(self, serial, origin, store_code):
        _replica, stores = self._scope(serial, origin, write=True)
        store = stores.filtered(lambda candidate: candidate.code == store_code)
        if len(store) != 1:
            raise AccessError(_('Branch sales stock access is unavailable.'))
        return store

    @api.model
    def register_customer(self, serial, origin, store, phone, name, address):
        self._customer_registration_store(serial, origin, store)
        if not all(isinstance(value, str) for value in (phone, name, address)):
            raise ValidationError(_('Invalid customer registration details.'))
        phone, name, address = phone.strip(), name.strip(), address.strip()
        words = name.split()
        if (not re.fullmatch(r'01[0125]\d{8}', phone)
                or not re.fullmatch(r'[\u0600-\u06FF\s\-_]+', name)
                or len(words) < 2 or any(len(word) < 2 for word in words)
                or len(address) < 2 or '\x00' in address):
            raise ValidationError(_('Invalid customer registration details.'))

        # Acquire the phone lock before opening the ORM snapshot used for the
        # lookup and create. A waiting repeatable-read snapshot could miss the
        # preceding registration even after its lock has been released.
        with self.env.registry.cursor() as lock_cr:
            lock_cr.execute(
                'SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))',
                ('ab_sales:customer-registration:' + phone,),
            )
            with self.env.registry.cursor() as cr:
                receiver = self.with_env(api.Environment(cr, self.env.uid, self.env.context))
                branch_store = receiver._customer_registration_store(serial, origin, store)
                return receiver._register_customer(branch_store, phone, name, address)

    def _register_customer(self, store, phone, name, address):
        # The API caller is scoped above and may only create these fields.
        customers = self.env['ab_customer'].sudo().with_context(
            {}, active_test=False, allowed_company_ids=store.sudo().sales_company_id.ids,
        )
        phone_domain = fields.Domain.OR(
            fields.Domain(field_name, '=', phone)
            for field_name in ('mobile_phone', 'work_phone', 'delivery_phone')
        )
        matches = customers.search(phone_domain, limit=2)
        if matches:
            if len(matches) != 1 or not matches.active:
                return {'status': 'conflict'}
            return {'status': 'found', 'id': matches.id, 'code': matches.code}
        customer = customers.create({
            'code': 'P' + uuid4().hex[:15],
            'name': name,
            'mobile_phone': phone,
            'work_phone': phone,
            'address': address,
            'default_store_id': store.id,
        })
        return {'status': 'created', 'id': customer.id, 'code': customer.code}
