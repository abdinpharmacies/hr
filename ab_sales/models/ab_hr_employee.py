from odoo import api, fields, models


class Employee(models.Model):
    _inherit = "ab_hr_employee"

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        store_id = self.env.context.get("pos_salesperson_store_id")
        if not store_id:
            return super().name_search(name, domain, operator, limit)

        search_domain = fields.Domain(domain or fields.Domain.TRUE)
        preferred_domain = search_domain & fields.Domain("department_id.store_id", "=", store_id)
        preferred = super().name_search(name, preferred_domain, operator, limit)
        if limit and len(preferred) >= limit:
            return preferred

        remaining_domain = search_domain & fields.Domain("id", "not in", [row[0] for row in preferred])
        remaining = super().name_search(
            name, remaining_domain, operator, limit - len(preferred) if limit else limit
        )
        return preferred + remaining
