from decimal import Decimal
from math import isclose

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class AbSalesReturnHeaderContract(models.Model):
    _inherit = "ab_sales_return_header"

    def _get_return_adjustments(self, cur, sth_id, total_value, net_return):
        adjustments = super()._get_return_adjustments(cur, sth_id, total_value, net_return)
        source = self._contract_return_get_source_header()
        if not source or not source.contract_promotion_pricing:
            return adjustments
        if int(sth_id) != source.eplus_serial:
            raise UserError(_('Source invoice was not found in the selected branch.'))
        # This runs inside the existing approved return transaction. Keep the
        # company's balance aligned as well as the customer's cash refund.
        cur.execute(
            'SELECT ISNULL(total_bill_after_disc, 0), ISNULL(total_bill_net, 0), '
            'ISNULL(fh_company_part, 0) FROM sales_trans_h WHERE sth_id = ? AND sto_id = ?',
            (int(sth_id), int(self.sto_eplus_serial)),
        )
        row = cur.fetchone()
        if not row:
            raise UserError(_('Source invoice was not found in the selected branch.'))
        if self._is_total_return_invoice():
            after_disc, customer = float(row[0] or 0.0), float(row[1] or 0.0)
            adjustments.update({
                'total_bill_after_disc_delta': after_disc,
                'total_bill_net_delta': customer,
                'fcs_current_balance_delta': customer,
                'fh_value_delta': customer,
                'sales_return_payment_value': -customer,
                'returned_items_value': customer,
            })
            company = float(row[2] or 0.0)
        else:
            company = max(0.0, adjustments['total_bill_after_disc_delta'] - adjustments['total_bill_net_delta'])
        cur.execute(
            'UPDATE sales_trans_h SET fh_company_part = ? WHERE sth_id = ? AND sto_id = ?',
            (max(0.0, float(row[2] or 0.0) - company), int(sth_id), int(self.sto_eplus_serial)),
        )
        return adjustments

    @api.model
    def _contract_stock_return_invoice(self, sale, sold, returned):
        lines = []
        for line, factor, price in sold:
            quantity = Decimal(str(line.qty)) - returned.get(line.id, 0) / factor
            if quantity > 0:
                lines.append(fields.Command.create({
                    'product_id': line.product_id.id, 'uom_id': line.uom_id.id,
                    'qty': float(quantity), 'sell_price': price, 'discount': line.discount,
                    'ab_contract_discount_source': line.ab_contract_discount_source,
                }))
        values = {
            'store_id': sale.store_id.id, 'company_id': sale.company_id.id,
            'customer_id': sale.customer_id.id, 'contract_id': sale.contract_id.id,
            'contract_promotion_pricing': sale.contract_promotion_pricing,
            'contract_promotion_customer_pays': sale.contract_promotion_customer_pays,
            'total_invoice_discount': sale.total_invoice_discount,
            'status': 'saved', 'line_ids': lines,
        }
        if 'currency_id' in sale._fields:
            values['currency_id'] = sale.currency_id.id
        if 'applied_program_ids' in sale._fields:
            values['applied_program_ids'] = [fields.Command.set(sale.applied_program_ids.ids)]
        virtual = sale.with_context(force_program_effective=True).new(values)
        # This is an in-memory replay of a saved bill, including archived contracts.
        virtual._ab_contract_recompute_lines_single(return_repricing=True)
        return virtual

    @api.model
    def _contract_stock_return_refund(self, sale, returned_before, requested, paid, *, historical=False):
        if not paid:
            return 0.0
        sale = sale.sudo().with_context(active_test=False)
        error = self.env._('The original contract pricing could not be verified for this return.')
        sold = []
        for line in sale.line_ids:
            facts = ({'factor': line.uom_id.factor, 'price': line.sell_price} if historical
                     else (line.stock_evidence_json or {}))
            factor = facts.get('factor', 0)
            if not factor or 'price' not in facts or not isclose(line.uom_id.factor, factor, rel_tol=1e-9):
                raise ValidationError(error)
            sold.append((line, Decimal(str(factor)), facts['price']))

        def net(invoice):
            return invoice.cust_pay if historical else invoice._compute_header_numbers()['total_bill_net']

        original = self._contract_stock_return_invoice(sale, sold, {})
        totals = original._compute_header_numbers()
        original_net = original.cust_pay if historical else totals['total_bill_net']
        if (len(original.line_ids) != len(sold)
                or not isclose(original_net, float(paid), rel_tol=0, abs_tol=0.00005)
                or (not historical and totals['total_bill'] != sale.posted_gross_amount)):
            raise ValidationError(error)
        fields_to_verify = ('ab_contract_discount_amount', 'ab_customer_amount', 'ab_company_amount')
        for (sold_line, _, _), replayed_line in zip(sold, original.line_ids):
            if any(not isclose(sold_line[name], replayed_line[name], rel_tol=0, abs_tol=0.00005)
                   for name in fields_to_verify):
                raise ValidationError(error)

        before = original_net
        if any(returned_before.values()):
            before = net(self._contract_stock_return_invoice(sale, sold, returned_before))
        returned_after = dict(returned_before)
        for line_id, quantity in requested.items():
            returned_after[line_id] = returned_after.get(line_id, 0) + quantity
        after = net(self._contract_stock_return_invoice(sale, sold, returned_after))
        return max(0.0, before - after)

    def _contract_return_is_contract_source(self, source_header):
        self.ensure_one()
        if not source_header:
            return False
        fields_map = getattr(source_header, "_fields", {}) or {}
        if "contract_id" not in fields_map:
            return False
        return bool(source_header.contract_id)

    def _contract_return_get_source_header(self):
        self.ensure_one()
        return self._origin_sale()

    @staticmethod
    def _contract_return_qty_text(value):
        value = float(value or 0.0)
        return f"{value:.4f}".rstrip("0").rstrip(".") or "0"

    @staticmethod
    def _contract_return_default_factor(product):
        factor = float(product.uom_id.factor or 0.0) if product and product.uom_id else 0.0
        if factor <= 0.0:
            factor = 1.0
        return factor

    def _contract_return_qty_in_default_uom(self, line, qty_source):
        self.ensure_one()
        qty_source = float(qty_source or 0.0)
        if qty_source <= 0.0 or not line.product_id:
            return 0.0
        source_factor = float(line.source_uom_factor or 0.0) or 1.0
        default_factor = self._contract_return_default_factor(line.product_id)
        return qty_source * source_factor / default_factor

    def _contract_return_price_ref(self, source_header, line):
        self.ensure_one()
        if not source_header or not line.product_id:
            return 0.0
        default_factor = self._contract_return_default_factor(line.product_id)
        selected_factor = float(line.uom_id.factor or 0.0) if line.uom_id else 0.0
        if selected_factor <= 0.0:
            selected_factor = float(line.source_uom_factor or 0.0) or default_factor
        ratio = selected_factor / default_factor if default_factor > 0.0 else 1.0
        if ratio <= 0.0:
            ratio = 1.0
        return float(source_header._price_ref_from_line(line, ratio) or 0.0)

    def _contract_return_line_qty_source(self, line, mode="remaining"):
        self.ensure_one()
        sold_qty = float(line.qty_sold_source or 0.0)
        current_qty = float(line.max_returnable_source or 0.0)
        returned_qty = float(line._qty_to_source_unit() or 0.0)
        if mode == "current":
            return max(0.0, current_qty)
        if mode == "sold":
            return sold_qty
        if mode == "returned":
            return returned_qty
        return max(0.0, current_qty - returned_qty)

    def _contract_return_build_virtual_header(self, source_header, mode="remaining"):
        self.ensure_one()
        if not source_header:
            return self.env["ab_sales_header"].new({})

        line_commands = []
        for line in self.line_ids.filtered(lambda l: l.product_id and float(l.qty_sold_source or 0.0) > 0.0):
            qty_source = self._contract_return_line_qty_source(line, mode=mode)
            qty_default = self._contract_return_qty_in_default_uom(line, qty_source)
            if qty_default <= 1e-8:
                continue
            price_ref = self._contract_return_price_ref(source_header, line)
            default_uom = line.product_id.uom_id or line.uom_id
            line_commands.append(
                (0, 0, {
                    "product_id": line.product_id.id,
                    "uom_id": default_uom.id if default_uom else False,
                    "qty_str": self._contract_return_qty_text(qty_default),
                    "sell_price": price_ref,
                })
            )

        source_contract_id = source_header.contract_id.id if self._contract_return_is_contract_source(source_header) else False
        header = self.env["ab_sales_header"].new(
            {
                "store_id": source_header.store_id.id,
                "company_id": source_header.company_id.id,
                "customer_id": source_header.customer_id.id if source_header.customer_id else False,
                "contract_id": source_contract_id,
                "line_ids": line_commands,
            }
        )
        if header.line_ids:
            header.line_ids._compute_qty()
            header.line_ids._compute_amount()
            if header.contract_id:
                header._ab_contract_recompute_lines()
                header._compute_contract_totals()
        return header

    def _contract_return_virtual_totals(self, source_header, mode="remaining"):
        self.ensure_one()
        if not source_header:
            return {
                "after_disc": 0.0,
                "net": 0.0,
            }

        if source_header.contract_promotion_pricing:
            if hasattr(self, '_promo_return_virtual_total'):
                total = self._promo_return_virtual_total(source_header, mode=mode)
            else:
                total = sum(
                    self._contract_return_qty_in_default_uom(
                        line, self._contract_return_line_qty_source(line, mode=mode),
                    ) * self._contract_return_price_ref(source_header, line)
                    for line in self.line_ids
                )
            return {'after_disc': total,
                    'net': total if source_header.contract_promotion_customer_pays else 0.0}

        virtual_header = self._contract_return_build_virtual_header(source_header, mode=mode)
        amount_total = 0.0
        if virtual_header.line_ids:
            amount_total = float(
                sum(
                    float(line.price_subtotal or (line.qty or 0.0) * (line.sell_price or 0.0))
                    for line in virtual_header.line_ids
                )
            )
        if not self._contract_return_is_contract_source(virtual_header):
            return {
                "after_disc": amount_total,
                "net": amount_total,
            }

        after_discount = virtual_header.total_after_discount
        customer_pay = virtual_header.cust_pay
        return {
            "after_disc": float(after_discount if after_discount is not None else amount_total or 0.0),
            "net": float(customer_pay if customer_pay is not None else after_discount or amount_total or 0.0),
        }

    def _contract_return_reprice_values(self, before_after_disc=False, before_net=False):
        self.ensure_one()
        source_header = self._contract_return_get_source_header()
        if not self._contract_return_is_contract_source(source_header):
            return {
                "source_header": source_header,
                "is_contract": False,
                "original_after_disc": 0.0,
                "remaining_after_disc": 0.0,
                "refund_after_disc": 0.0,
                "original_net": 0.0,
                "remaining_net": 0.0,
                "refund_net": 0.0,
            }

        remaining = self._contract_return_virtual_totals(source_header, mode="remaining")
        original = self._contract_return_virtual_totals(source_header, mode="current")

        original_after_disc = float(original.get("after_disc") or 0.0)
        remaining_after_disc = float(remaining.get("after_disc") or 0.0)
        original_net = float(original.get("net") or 0.0)
        remaining_net = float(remaining.get("net") or 0.0)

        if before_after_disc is not False:
            before_after_disc_val = float(before_after_disc)
        else:
            before_after_disc_val = float(
                source_header.total_after_discount
                if source_header.total_after_discount is not None
                else (original_after_disc or 0.0)
            )

        if before_net is not False:
            before_net_val = float(before_net)
        else:
            before_net_val = float(
                self.total_sales_net
                if self.total_sales_net is not None
                else (original_net or 0.0)
            )

        return {
            "source_header": source_header,
            "is_contract": True,
            "original_after_disc": before_after_disc_val,
            "remaining_after_disc": remaining_after_disc,
            "refund_after_disc": max(0.0, before_after_disc_val - remaining_after_disc),
            "original_net": before_net_val,
            "remaining_net": remaining_net,
            "refund_net": max(0.0, before_net_val - remaining_net),
        }

