from collections import Counter

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .catalog_cache import _invalidate_catalog
from .shortage_xlsx import read_shortage_codes


def _check_shortage_access(env):
    from .staff_permissions import _check_operation

    _check_operation(env, 'products')
    if not (env.su or env.user.has_group('base.group_system')
            or env.user.has_group('stock.group_stock_manager')
            or env.user.has_group('ab_ecommerce_storefront.group_staff_products')):
        raise AccessError(env._('Only product managers, inventory managers or administrators can manage shortages.'))


class AbProduct(models.Model):
    _inherit = 'ab_product'

    ab_storefront_shortage = fields.Boolean(string='Storefront Shortage', copy=False, index=True)

    def _check_shortage_targets(self):
        _check_shortage_access(self.env)
        self.check_access('write')
        templates = self.sudo().website_sync_template_ids
        if any((template.company_id and template.company_id not in self.env.companies)
               or (template.website_id and template.website_id.company_id not in self.env.companies)
               for template in templates):
            raise AccessError(_('You cannot change shortages shared with an unavailable company.'))

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('ab_storefront_shortage', self.env.context.get('default_ab_storefront_shortage'))
               for vals in vals_list):
            _check_shortage_access(self.env)
        products = super().create(vals_list)
        products.filtered('ab_storefront_shortage')._check_shortage_targets()
        return products

    def write(self, vals):
        if 'ab_storefront_shortage' in vals:
            self._check_shortage_targets()
        result = super().write(vals)
        if 'ab_storefront_shortage' in vals:
            _invalidate_catalog(self.env)
        return result

    def action_restore_storefront_availability(self):
        self.write({'ab_storefront_shortage': False})
        return True


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    ab_storefront_shortage = fields.Boolean(related='ab_product_id.ab_storefront_shortage', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        if any('ab_storefront_shortage' in values for values in vals_list):
            raise AccessError(_('Manage shortages from Abdin Products.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'ab_storefront_shortage' in vals:
            raise AccessError(_('Manage shortages from Abdin Products.'))
        return super().write(vals)

    def _is_sold_out(self):
        self.ensure_one()
        return self.sudo().ab_storefront_shortage or super()._is_sold_out()

    def _get_additionnal_combination_info(self, product_or_template, quantity, uom, date, website):
        result = super()._get_additionnal_combination_info(product_or_template, quantity, uom, date, website)
        if self.sudo().ab_storefront_shortage:
            result.update(is_storable=True, allow_out_of_stock_order=False, free_qty=0, show_availability=True)
        return result


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _get_ab_website_available_qty(self):
        self.ensure_one()
        if self.sudo().product_tmpl_id.ab_storefront_shortage:
            return 0.0
        return super()._get_ab_website_available_qty()

    def _is_sold_out(self):
        self.ensure_one()
        return self.sudo().product_tmpl_id.ab_storefront_shortage or super()._is_sold_out()


class Website(models.Model):
    _inherit = 'website'

    def _get_product_available_qty(self, product, **kwargs):
        if product.sudo().product_tmpl_id.ab_storefront_shortage:
            return 0.0
        return super()._get_product_available_qty(product, **kwargs)

    def _ab_offer_available_quantities(self, products):
        quantities = super()._ab_offer_available_quantities(products)
        quantities.update({product.id: 0.0 for product in products
                           if product.sudo().product_tmpl_id.ab_storefront_shortage})
        return quantities


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_free_qty(self, product):
        if self.website_id and product.sudo().product_tmpl_id.ab_storefront_shortage:
            return 0.0
        return super()._get_free_qty(product)

    def _verify_updated_quantity(self, order_line, product_id, new_qty, uom_id, **kwargs):
        product = self.env['product.product'].browse(product_id)
        if self.website_id and new_qty > 0 and product.sudo().product_tmpl_id.ab_storefront_shortage:
            return 0, _('This product is unavailable on the storefront.')
        return super()._verify_updated_quantity(order_line, product_id, new_qty, uom_id, **kwargs)

    def _check_shortage_lines(self):
        for order in self.filtered('website_id'):
            if any(line.product_id.sudo().product_tmpl_id.ab_storefront_shortage
                   for line in order.order_line if not line.display_type):
                raise UserError(_('This order contains a product marked as unavailable on the storefront.'))

    def _check_cart_is_ready_to_be_paid(self):
        self._check_shortage_lines()
        return super()._check_cart_is_ready_to_be_paid()

    def action_confirm(self):
        self.filtered(lambda order: order.state in ('draft', 'sent'))._check_shortage_lines()
        return super().action_confirm()


class ShortageImport(models.TransientModel):
    _name = 'ab_storefront_shortage_import'
    _description = 'Storefront Shortage Import'

    file = fields.Binary(string='Excel File', required=True, attachment=False)
    filename = fields.Char(string='Filename')
    operation = fields.Selection([
        ('mark', 'Mark as Unavailable'), ('restore', 'Restore Availability'),
    ], string='Operation', default='mark', required=True)

    def action_import(self):
        self.ensure_one()
        self.check_access('read')
        _check_shortage_access(self.env)
        try:
            codes = read_shortage_codes(self.file, self.filename)
        except ValueError as error:
            messages = {
                'Upload an Excel file in .xlsx format.': _('Upload an Excel file in .xlsx format.'),
                'The Excel file must not exceed 5 MB or 10000 product rows.': _(
                    'The Excel file must not exceed 5 MB or 10000 product rows.'
                ),
                'The Excel file could not be read.': _('The Excel file could not be read.'),
                'The first row must contain exactly one product code column.': _(
                    'The first row must contain exactly one product code column.'
                ),
                'Product codes must be text or whole numbers, without formulas.': _(
                    'Product codes must be text or whole numbers, without formulas.'
                ),
                'The Excel file contains no product codes.': _('The Excel file contains no product codes.'),
            }
            raise UserError(messages.get(str(error), _('The Excel file could not be read.'))) from error
        products = self.env['ab_product'].search(fields.Domain('code', 'in', codes))
        matched = set(products.mapped('code'))
        missing = sorted(set(codes) - matched)
        if missing:
            raise UserError(_(
                'Product codes not found or not accessible: %s. No products were changed.',
                ', '.join(missing),
            ))
        duplicates = sorted(code for code, count in Counter(products.mapped('code')).items() if count > 1)
        if duplicates:
            raise UserError(_(
                'Product codes match multiple products: %s. No products were changed.',
                ', '.join(duplicates),
            ))
        products._check_shortage_targets()
        products.write({'ab_storefront_shortage': self.operation == 'mark'})
        return self.env['ir.actions.actions']._for_xml_id('ab_ecommerce_storefront.action_product_shortages')
