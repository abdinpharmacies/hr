from odoo import api, fields, models


class AbProduct(models.Model):
    _inherit = 'ab_product'

    is_priced = fields.Boolean(default=False, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        values = [dict(vals) for vals in vals_list]
        card_field = self._fields['product_card_id']
        inherit_medicine = [
            (vals, card_field.convert_to_cache(vals['product_card_id'], self))
            for vals in values
            if vals.get('product_card_id') and 'is_priced' not in vals and 'is_medicine' not in vals
        ]
        cards = self.env['ab_product_card'].browse([card_id for _, card_id in inherit_medicine if card_id]).exists()
        medicine_ids = set(cards.filtered('is_medicine').ids)
        for vals, card_id in inherit_medicine:
            if card_id in medicine_ids:
                vals['is_priced'] = True
        for vals in values:
            if vals.get('is_medicine'):
                vals.setdefault('is_priced', True)
        return super().create(values)
