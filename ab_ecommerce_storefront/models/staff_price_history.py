from odoo import fields, models
from odoo.exceptions import AccessError


def _price_snapshot(records, values):
    names = {"default_price", "default_cost"} if records._name == "ab_product" else {"list_price", "standard_price"}
    names &= values.keys()
    if not names:
        return {}
    return {record.id: {name: record[name] for name in names} for record in records}


def _record_price_changes(records, snapshot):
    if not snapshot:
        return
    history = []
    for record in records:
        for name, old in snapshot.get(record.id, {}).items():
            if old == record[name]:
                continue
            history.append({
                "record_model": record._name,
                "record_id": record.id,
                "product_name": record.display_name or (
                    record.product_card_name or record.code if record._name == "ab_product" else record.name
                ) or str(record.id),
                "field_name": name,
                "old_price": old,
                "new_price": record[name],
                "changed_by": records.env.uid,
                "change_date": fields.Datetime.now(),
                "company_id": (record.company_id or records.env.company).id
                if record._name != "ab_product" else records.env.company.id,
            })
    if history:
        records.env["ab_storefront_product_price_history"].sudo().create(history)


class StorefrontProductPriceHistory(models.Model):
    _name = "ab_storefront_product_price_history"
    _description = "Storefront Product Price History"
    _order = "change_date desc, id desc"

    record_model = fields.Char(required=True, readonly=True)
    record_id = fields.Integer(required=True, readonly=True)
    product_name = fields.Char(string="Product", required=True, readonly=True)
    field_name = fields.Selection([
        ("default_price", "Default Price"), ("default_cost", "Default Cost"),
        ("list_price", "Sales Price"), ("standard_price", "Cost"),
    ], string="Price Type", required=True, readonly=True)
    old_price = fields.Float(required=True, readonly=True, digits="Product Price")
    new_price = fields.Float(required=True, readonly=True, digits="Product Price")
    changed_by = fields.Many2one("res.users", required=True, readonly=True)
    change_date = fields.Datetime(required=True, readonly=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True)

    def write(self, values):
        raise AccessError(self.env._("Price change history cannot be edited or deleted."))

    def unlink(self):
        raise AccessError(self.env._("Price change history cannot be edited or deleted."))


def _check_product_identifiers(records, values):
    protected = {"code", "default_code", "eplus_serial", "ab_product_id", "product_card_id", "barcode", "barcode_ids", "ab_barcode_verified", "ab_barcode_value", "ab_barcode_product_code", "ab_barcode_eplus_serial"}
    if records._name == "ab_product_barcode":
        protected |= {"name", "product_ids"}
    if protected.intersection(values) and not (records.env.su or records.env.user.has_group("base.group_system") or records.env.user.has_group("stock.group_stock_manager")):
        raise AccessError(records.env._("Only inventory managers or administrators can change product identifiers."))


class ProductMasterAudit(models.Model):
    _inherit = "ab_product"

    def write(self, values):
        _check_product_identifiers(self, values)
        self.check_access("write")
        snapshot = _price_snapshot(self, values)
        result = super().write(values)
        _record_price_changes(self, snapshot)
        return result


class ProductTemplateAudit(models.Model):
    _inherit = "product.template"

    def write(self, values):
        _check_product_identifiers(self, values)
        self.check_access("write")
        snapshot = _price_snapshot(self, values)
        result = super().write(values)
        _record_price_changes(self, snapshot)
        return result


class ProductVariantAudit(models.Model):
    _inherit = "product.product"

    def write(self, values):
        _check_product_identifiers(self, values)
        self.check_access("write")
        snapshot = _price_snapshot(self, values)
        result = super().write(values)
        _record_price_changes(self, snapshot)
        return result


class ProductBarcodeProtection(models.Model):
    _inherit = "ab_product_barcode"

    def write(self, values):
        _check_product_identifiers(self, values)
        return super().write(values)
