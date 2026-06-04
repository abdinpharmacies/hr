# -*- coding: utf-8 -*-
import ast
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

SMART_STOCK_METHOD_NORMAL = "normal"
SMART_STOCK_METHOD_WEIGHTED = "weighted"
SMART_NORMAL_PERIOD_DAYS = 90.0
SMART_WEIGHTED_PERIOD_DAYS = 30.0
SMART_WEIGHT_LAST_MONTH = 0.5
SMART_WEIGHT_PREVIOUS_MONTH = 0.3
SMART_WEIGHT_THIRD_MONTH = 0.2
SMART_ROW_PRODUCT_SERIAL = 0
SMART_ROW_BRANCH_STOCK_QTY = 4
SMART_ROW_LAST_MONTH_SALES = 5
SMART_ROW_PREVIOUS_MONTH_SALES = 6
SMART_ROW_THIRD_MONTH_SALES = 7
SMART_ROW_TOTAL_3_MONTHS_SALES = 8
SMART_TARGET_PRODUCT_LIMIT = 1000

SMART_TRANSFER_SQL = """
                     select ic.itm_id as [product_eplus_serial],
    ic.itm_code as [item_code],
    ic.itm_name_ar as [item_name],
    st.sto_id as [branch_id],
    st.stock_qty/ic.itm_unit1_unit3 as [branch_stock_qty],

    isnull(sa.month1_sales,0) as [month1_sales],
    isnull(sa.month2_sales,0) as [month2_sales],
    isnull(sa.month3_sales,0) as [month3_sales],
    isnull(sa.total_3_months_sales,0) as [total_3_months_sales]

                     from (
                         select
                         itm_id, sto_id, sum (isnull(itm_qty, 0)) as stock_qty
                         from Item_Class_Store
                         where sto_id = ?
                         and itm_id in ({product_placeholders})
                         group by itm_id, sto_id
                         ) st
                         join item_catalog ic
                     on ic.itm_id = st.itm_id
                         left join (
                         select
                         sd.itm_id,
                         sh.sto_id as sto_id,
                         sum (case
                         when sd.sec_insert_date >= dateadd(month,-1,getdate())
                         and sd.sec_insert_date < getdate()
                         then
                         case sd.itm_unit
                         when 1 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         when 2 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit2 as decimal (18,4)),0)
                         when 3 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit3 as decimal (18,4)),0)
                         else cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         end
                         else 0
                         end) as month1_sales,
                         sum (case
                         when sd.sec_insert_date >= dateadd(month,-2,getdate())
                         and sd.sec_insert_date < dateadd(month,-1,getdate())
                         then
                         case sd.itm_unit
                         when 1 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         when 2 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit2 as decimal (18,4)),0)
                         when 3 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit3 as decimal (18,4)),0)
                         else cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         end
                         else 0
                         end) as month2_sales,
                         sum (case
                         when sd.sec_insert_date >= dateadd(month,-3,getdate())
                         and sd.sec_insert_date < dateadd(month,-2,getdate())
                         then
                         case sd.itm_unit
                         when 1 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         when 2 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit2 as decimal (18,4)),0)
                         when 3 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit3 as decimal (18,4)),0)
                         else cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         end
                         else 0
                         end) as month3_sales,
                         sum (
                         case sd.itm_unit
                         when 1 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         when 2 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit2 as decimal (18,4)),0)
                         when 3 then cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4)) / nullif (cast (ic2.itm_unit1_unit3 as decimal (18,4)),0)
                         else cast (isnull(sd.qnty,0) - isnull(sd.itm_back,0) as decimal (18,4))
                         end
                         ) as total_3_months_sales
                         from sales_trans_d sd
                         join item_catalog ic2
                         on ic2.itm_id = sd.itm_id
                         join sales_trans_h sh
                         on sd.sth_id = sh.sth_id
                         where sh.sto_id = ?
                         and sd.itm_id in ({product_placeholders})
                         and sd.sec_insert_date >= dateadd(month,-3,getdate())
                         and sd.sec_insert_date < getdate()
                         group by
                         sd.itm_id,
                         sh.sto_id
                         ) sa
                         on sa.itm_id = st.itm_id
                         and sa.sto_id = st.sto_id

                     order by
                         ic.itm_code; \
                     """

SMART_OTHER_BRANCHES_SQL = """
                           WITH target_products AS (SELECT CAST(v.itm_id AS INT) AS itm_id
                                                    FROM (VALUES {product_values}) AS v(itm_id)),
                                target_stores AS (SELECT CAST(v.sto_id AS INT) AS sto_id
                                                  FROM (VALUES {store_values}) AS v(sto_id)),
                                stock AS (SELECT ics.itm_id,
                                                 ics.sto_id,
                                                 SUM(
                                                         CASE
                                                             WHEN ISNULL(ic.itm_unit1_unit3, 0) = 0 THEN 0
                                                             ELSE ISNULL(ics.itm_qty, 0) / ic.itm_unit1_unit3
                                                             END
                                                 ) AS branch_stock_qty
                                          FROM Item_Class_Store ics
                                                   INNER JOIN item_catalog ic
                                                              ON ic.itm_id = ics.itm_id
                                                   INNER JOIN target_products tp
                                                              ON tp.itm_id = ics.itm_id
                                                   INNER JOIN target_stores ts
                                                              ON ts.sto_id = ics.sto_id
                                          GROUP BY ics.itm_id,
                                                   ics.sto_id),
                                sales AS (SELECT sd.itm_id,
                                                 sh.sto_id,

                                                 SUM(CASE
                                                         WHEN sd.sec_insert_date >= dateadd(month,-1, getdate())
                                                             AND sd.sec_insert_date < getdate()
                                                             THEN
                                                             CASE sd.itm_unit
                                                                 WHEN 1
                                                                     THEN cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                                 WHEN 2 THEN
                                                                     cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                     nullif(cast(ic2.itm_unit1_unit2 as decimal(18, 4)), 0)
                                                                 WHEN 3 THEN
                                                                     cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                     nullif(cast(ic2.itm_unit1_unit3 as decimal(18, 4)), 0)
                                                                 ELSE cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                                 END
                                                         ELSE 0
                                                     END) AS month1_sales,

                                                 SUM(CASE
                                                         WHEN sd.sec_insert_date >= dateadd(month,-2, getdate())
                                                             AND sd.sec_insert_date < dateadd(month,-1, getdate())
                                                             THEN
                                                             CASE sd.itm_unit
                                                                 WHEN 1
                                                                     THEN cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                                 WHEN 2 THEN
                                                                     cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                     nullif(cast(ic2.itm_unit1_unit2 as decimal(18, 4)), 0)
                                                                 WHEN 3 THEN
                                                                     cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                     nullif(cast(ic2.itm_unit1_unit3 as decimal(18, 4)), 0)
                                                                 ELSE cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                                 END
                                                         ELSE 0
                                                     END) AS month2_sales,

                                                 SUM(CASE
                                                         WHEN sd.sec_insert_date >= dateadd(month,-3, getdate())
                                                             AND sd.sec_insert_date < dateadd(month,-2, getdate())
                                                             THEN
                                                             CASE sd.itm_unit
                                                                 WHEN 1
                                                                     THEN cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                                 WHEN 2 THEN
                                                                     cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                     nullif(cast(ic2.itm_unit1_unit2 as decimal(18, 4)), 0)
                                                                 WHEN 3 THEN
                                                                     cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                     nullif(cast(ic2.itm_unit1_unit3 as decimal(18, 4)), 0)
                                                                 ELSE cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                                 END
                                                         ELSE 0
                                                     END) AS month3_sales,

                                                 SUM(
                                                         CASE sd.itm_unit
                                                             WHEN 1
                                                                 THEN cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                             WHEN 2 THEN
                                                                 cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                 nullif(cast(ic2.itm_unit1_unit2 as decimal(18, 4)), 0)
                                                             WHEN 3 THEN
                                                                 cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4)) /
                                                                 nullif(cast(ic2.itm_unit1_unit3 as decimal(18, 4)), 0)
                                                             ELSE cast(isnull(sd.qnty, 0) - isnull(sd.itm_back, 0) as decimal(18, 4))
                                                             END
                                                 )        AS total_3_months_sales

                                          FROM r_sales_trans_d sd
                                                   INNER JOIN item_catalog ic2
                                                              ON ic2.itm_id = sd.itm_id
                                                   INNER JOIN r_sales_trans_h sh
                                                              ON sd.sth_id = sh.sth_id
                                                   INNER JOIN target_products tp
                                                              ON tp.itm_id = sd.itm_id
                                                   INNER JOIN target_stores ts
                                                              ON ts.sto_id = sh.sto_id
                                          WHERE sd.sec_insert_date >= dateadd(month,-3, getdate())
                                            AND sd.sec_insert_date < getdate()
                                          GROUP BY sd.itm_id,
                                                   sh.sto_id)
                           SELECT tp.itm_id AS [product_eplus_serial],
    CAST(NULL AS varchar(50)) AS [item_code],
    CAST(NULL AS nvarchar(255)) AS [item_name],
    ts.sto_id AS [branch_id],
    ISNULL(st.branch_stock_qty, 0) AS [branch_stock_qty],
    ISNULL(sa.month1_sales, 0) AS [month1_sales],
    ISNULL(sa.month2_sales, 0) AS [month2_sales],
    ISNULL(sa.month3_sales, 0) AS [month3_sales],
    ISNULL(sa.total_3_months_sales, 0) AS [total_3_months_sales]
                           FROM target_products tp
                               CROSS JOIN target_stores ts
                               LEFT JOIN stock st
                           ON st.itm_id = tp.itm_id
                               AND st.sto_id = ts.sto_id
                               LEFT JOIN sales sa
                               ON sa.itm_id = tp.itm_id
                               AND sa.sto_id = ts.sto_id
                           ORDER BY
                               tp.itm_id,
                               ts.sto_id; \
                           """


class AbTransferHeader(models.Model):
    _inherit = "ab_transfer_header"

    target_product_ids = fields.Many2many(
        comodel_name='ab_product',
        relation='ab_transfer_header_product_rel',
        column1='header_id',
        column2='product_id',
        string='Target Products')

    fair_store_ids = fields.Many2many(
        comodel_name='ab_store',
        relation='ab_transfer_header_fair_store_rel',
        column1='header_id',
        column2='store_id',
        string='Fair Stores')

    smart_product_domain = fields.Char(
        string="Product Filter",
        default="[]",
        help="Build a product filter to include matching products in Smart Transfer.",
    )

    smart_days = fields.Integer(
        string="Smart Days",
        default=60,
        required=True,
    )
    smart_stock_method = fields.Selection(
        selection=[
            (SMART_STOCK_METHOD_WEIGHTED, "طريقة الوزن"),
            (SMART_STOCK_METHOD_NORMAL, "الطريقة العادية"),
        ],
        string="Stock Calculation Method",
        default=SMART_STOCK_METHOD_WEIGHTED,
        required=True,
        help=(
            "طريقة الوزن: (آخر شهر × 50%) + (الشهر السابق × 30%) + "
            "(الشهر الثالث × 20%) ثم القسمة على 30 وضرب Smart Days. "
            "الطريقة العادية: إجمالي مبيعات آخر 3 شهور ÷ 90 × Smart Days. "
            "After planning, destination stock is deducted and the result is capped by source stock."
        ),
    )

    @api.constrains("smart_days")
    def _check_smart_days(self):
        for rec in self:
            if rec.smart_days < 1:
                raise ValidationError(_("Smart days must be at least 1."))

    @api.constrains("target_product_ids")
    def _check_target_product_limit(self):
        for rec in self:
            if len(rec.target_product_ids) > SMART_TARGET_PRODUCT_LIMIT:
                raise ValidationError(
                    _("Target products are limited to %s products.")
                    % SMART_TARGET_PRODUCT_LIMIT
                )

    def action_clear_target_products(self):
        for rec in self:
            if rec.sent_to_eplus:
                raise UserError(_("Submitted transfers cannot be edited."))
            rec.target_product_ids = [(5, 0, 0)]
        return self._smart_notification(
            _("Target Products"),
            _("Target products have been removed."),
            "success",
        )

    def action_open_smart_transfer_lines(self):
        self.ensure_one()
        list_view = self.env.ref("ab_transfer_smart.ab_transfer_line_view_list_smart_data")
        form_view = self.env.ref("ab_transfer.ab_transfer_line_view_form")
        search_view = self.env.ref("ab_transfer.ab_transfer_line_view_search")
        return {
            "type": "ir.actions.act_window",
            "name": _("Smart Transfer Data"),
            "res_model": "ab_transfer_line",
            "view_mode": "list,form",
            "views": [(list_view.id, "list"), (form_view.id, "form")],
            "search_view_id": search_view.id,
            "domain": [("header_id", "=", self.id)],
            "context": {"default_header_id": self.id},
        }

    def action_smart_transfer_calculation(self):
        self.ensure_one()
        self._validate_smart_transfer_header()

        destination_rows = self._fetch_destination_smart_rows()
        result = self._apply_smart_transfer_rows(destination_rows)

        if not result["created"] and not result["updated"]:
            return self._smart_notification(
                _("Smart Transfer Calculation"),
                _("No items are needed for transfer."),
                "warning",
            )

        return self._smart_notification(
            _("Smart Transfer Calculation"),
            _(
                "Smart transfer completed. Created: %(created)s, Updated: %(updated)s, "
                "Skipped missing products: %(missing)s, Skipped no source stock: %(no_stock)s."
            )
            % result,
            "success",
        )

    def _validate_smart_transfer_header(self):
        self.ensure_one()
        if self.sent_to_eplus:
            raise UserError(_("Submitted transfers cannot be recalculated."))
        if not self.from_store_id:
            raise UserError(_("Source store is required."))
        if not self.to_store_id:
            raise UserError(_("Destination store is required."))
        if self.from_store_id == self.to_store_id:
            raise UserError(_("Source store and destination store cannot be the same."))
        if self.smart_days < 1:
            raise UserError(_("Smart days must be at least 1."))
        if not self.smart_stock_method:
            raise UserError(_("Stock calculation method is required."))
        self._get_smart_candidate_products()

        self._get_ref_id(self.from_store_id, _("Source Store"))
        self._get_smart_destination_store_sql_id()
        self._validate_smart_source_connection()
        self._get_smart_destination_server()

    def _get_smart_product_filter_domain(self):
        self.ensure_one()
        try:
            parsed_domain = ast.literal_eval(self.smart_product_domain or "[]")
            return fields.Domain(parsed_domain)
        except (TypeError, ValueError, SyntaxError):
            raise UserError(_("Invalid product filter. Please review the filter conditions."))

    def _get_smart_candidate_products(self):
        self.ensure_one()
        Product = self.env["ab_product"]
        product_domain = self._get_smart_product_filter_domain()
        domain_products = Product.browse()
        if not product_domain.is_true():
            try:
                domain_products = Product.search(product_domain)
            except Exception:
                raise UserError(_("Invalid product filter. Please review the filter conditions."))

        products = domain_products | self.target_product_ids
        if not products:
            raise UserError(_("Please add target products or set a product filter."))
        return products

    def _validate_smart_source_connection(self):
        self.ensure_one()
        with self._get_sql_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()

    def _get_smart_destination_server(self):
        self.ensure_one()
        destination_store = self.to_store_id
        destination_server = destination_store.ip1
        if not destination_server:
            raise UserError(
                _("Destination store MSSQL server IP1 is missing: %s")
                % destination_store.display_name
            )
        if not self.is_port_open(destination_server, port=1433, timeout=3):
            _logger.warning(
                "Smart transfer destination IP1 is not reachable: store=%s server=%s",
                destination_store.display_name,
                destination_server,
            )
            raise UserError(
                _("Destination store MSSQL server IP1 is unreachable: %s")
                % destination_server
            )
        return destination_server

    def _get_smart_destination_store_sql_id(self):
        self.ensure_one()
        destination_store = self.to_store_id
        destination_store_sql_id = destination_store.eplus_serial
        if destination_store_sql_id in (False, None, "", 0):
            raise UserError(
                _("Destination store EPlus serial is missing: %s")
                % destination_store.display_name
            )
        return int(destination_store_sql_id)

    def _fetch_destination_smart_rows(self):
        self.ensure_one()
        destination_server = self._get_smart_destination_server()
        destination_store_sql_id = self._get_smart_destination_store_sql_id()
        product_serials = self._get_smart_target_product_serials_with_source_stock()
        if not product_serials:
            return []

        rows = []
        with self.connect_eplus(
                server=destination_server,
                param_str="?",
                autocommit=True,
                propagate_error=True,
        ) as conn:
            with conn.cursor() as cursor:
                for chunk in self._smart_chunks(product_serials, 900):
                    placeholders = ", ".join(["?"] * len(chunk))
                    cursor.execute(
                        SMART_TRANSFER_SQL.format(product_placeholders=placeholders),
                        (destination_store_sql_id, *chunk, destination_store_sql_id, *chunk),
                    )
                    rows.extend(cursor.fetchall() or [])
        return rows

    def _get_smart_target_product_serials_with_source_stock(self):
        self.ensure_one()
        product_serials = []
        target_products_by_serial = {}
        for product in self._get_smart_candidate_products():
            try:
                product_serial = int(product.eplus_serial or 0)
            except (TypeError, ValueError):
                product_serial = 0
            if product_serial and product_serial not in target_products_by_serial:
                product_serials.append(product_serial)
                target_products_by_serial[product_serial] = product

        if not product_serials:
            raise UserError(_("Target products must have EPlus serials."))

        source_stock_by_serial = self._get_smart_source_stock_by_product_serial(target_products_by_serial)
        return [
            serial
            for serial in product_serials
            if source_stock_by_serial.get(serial, 0.0) > 0.0
        ]

    def _apply_smart_transfer_rows(self, destination_rows):
        self.ensure_one()
        rows = destination_rows or []
        products_by_serial = self._get_smart_products_by_eplus_serial(rows)
        required_context_by_serial = self._get_smart_required_context_by_serial(rows, products_by_serial)
        required_products_by_serial = {
            serial: products_by_serial[serial]
            for serial in required_context_by_serial
        }
        source_stock_by_serial = self._get_smart_source_stock_by_product_serial(required_products_by_serial)
        other_branches_context_by_serial = self._get_smart_other_branches_context_by_serial(
            required_products_by_serial
        )
        existing_lines_by_product = {
            line.product_id.id: line
            for line in self.line_ids
            if line.product_id
        }

        result = {
            "created": 0,
            "updated": 0,
            "missing": 0,
            "no_stock": 0,
        }

        for row in rows:
            product_serial = self._smart_row_int(row, SMART_ROW_PRODUCT_SERIAL)
            if not product_serial:
                result["missing"] += 1
                _logger.warning("Smart transfer skipped SQL row without EPlus itm_id: %s", row)
                continue

            product = products_by_serial.get(product_serial)
            if not product:
                result["missing"] += 1
                _logger.warning(
                    "Smart transfer skipped missing Odoo product for EPlus itm_id: %s",
                    product_serial,
                )
                continue

            required_context = required_context_by_serial.get(product_serial)
            if not required_context:
                continue

            source_stock_qty = source_stock_by_serial.get(product_serial, 0.0)
            other_branches_context = other_branches_context_by_serial.get(product_serial, {})
            destination_required_qty = required_context["required_qty"]
            other_required_qty = other_branches_context.get("required_qty", 0.0)
            total_required_qty = destination_required_qty + other_required_qty
            transfer_required_qty = self._calculate_smart_distributed_qty(
                destination_required_qty,
                other_required_qty,
                source_stock_qty,
            )
            if transfer_required_qty <= 0:
                result["no_stock"] += 1
                continue

            line_vals = self._prepare_smart_line_vals(
                product,
                transfer_required_qty,
                source_stock_qty,
                required_context["destination_stock_qty"],
                required_context["month1_sales"],
                required_context["month2_sales"],
                required_context["month3_sales"],
                destination_required_qty,
                other_required_qty,
                total_required_qty,
                other_branches_context,
            )
            if not line_vals:
                result["no_stock"] += 1
                continue

            existing_line = existing_lines_by_product.get(product.id)
            if existing_line:
                existing_line.write(line_vals)
                result["updated"] += 1
            else:
                new_line = self.env["ab_transfer_line"].create({
                    **line_vals,
                    "header_id": self.id,
                    "product_id": product.id,
                })
                existing_lines_by_product[product.id] = new_line
                result["created"] += 1

        return result

    def _get_smart_products_by_eplus_serial(self, rows):
        product_serials = {
            self._smart_row_int(row, SMART_ROW_PRODUCT_SERIAL)
            for row in rows
            if self._smart_row_int(row, SMART_ROW_PRODUCT_SERIAL)
        }
        if not product_serials:
            return {}

        products_by_serial = {}
        for product in self._get_smart_candidate_products():
            try:
                product_serial = int(product.eplus_serial or 0)
            except (TypeError, ValueError):
                product_serial = 0
            if product_serial in product_serials and product_serial not in products_by_serial:
                products_by_serial[product_serial] = product
        return products_by_serial

    def _get_smart_required_context_by_serial(self, rows, products_by_serial):
        required_context_by_serial = {}
        for row in rows:
            product_serial = self._smart_row_int(row, SMART_ROW_PRODUCT_SERIAL)
            if not product_serial or product_serial not in products_by_serial:
                continue

            destination_stock_qty = self._smart_row_float(row, SMART_ROW_BRANCH_STOCK_QTY)
            last_month_sales = self._smart_row_float(row, SMART_ROW_LAST_MONTH_SALES)
            previous_month_sales = self._smart_row_float(row, SMART_ROW_PREVIOUS_MONTH_SALES)
            third_month_sales = self._smart_row_float(row, SMART_ROW_THIRD_MONTH_SALES)
            total_3_months_sales = self._smart_row_float(row, SMART_ROW_TOTAL_3_MONTHS_SALES)
            required_qty = self._calculate_smart_required_qty(
                total_3_months_sales,
                destination_stock_qty,
                self.smart_days,
                method=self.smart_stock_method,
                last_month_sales=last_month_sales,
                previous_month_sales=previous_month_sales,
                third_month_sales=third_month_sales,
            )
            if required_qty <= 0:
                continue

            required_context_by_serial[product_serial] = {
                "required_qty": required_qty,
                "destination_stock_qty": destination_stock_qty,
                "month1_sales": last_month_sales,
                "month2_sales": previous_month_sales,
                "month3_sales": third_month_sales,
            }
        return required_context_by_serial

    def _get_smart_other_branches_context_by_serial(self, products_by_serial):
        self.ensure_one()
        branch_sql_ids = self._get_smart_other_branch_store_sql_ids()
        product_serials = [serial for serial in products_by_serial if serial]
        if not branch_sql_ids or not product_serials:
            return {}

        result = {}
        product_chunk_size = self._get_smart_other_branches_product_chunk_size(branch_sql_ids)
        with self.connect_eplus(
                param_str="?",
                autocommit=True,
                propagate_error=True,
        ) as conn:
            with conn.cursor() as cursor:
                for chunk in self._smart_chunks(product_serials, product_chunk_size):
                    product_values = ", ".join(["(?)"] * len(chunk))
                    store_values = ", ".join(["(?)"] * len(branch_sql_ids))
                    cursor.execute(
                        SMART_OTHER_BRANCHES_SQL.format(
                            product_values=product_values,
                            store_values=store_values,
                        ),
                        (*chunk, *branch_sql_ids),
                    )
                    for row in cursor.fetchall() or []:
                        product_serial = self._smart_row_int(row, SMART_ROW_PRODUCT_SERIAL)
                        if not product_serial:
                            continue
                        branch_stock_qty = self._smart_row_float(row, SMART_ROW_BRANCH_STOCK_QTY)
                        month1_sales = self._smart_row_float(row, SMART_ROW_LAST_MONTH_SALES)
                        month2_sales = self._smart_row_float(row, SMART_ROW_PREVIOUS_MONTH_SALES)
                        month3_sales = self._smart_row_float(row, SMART_ROW_THIRD_MONTH_SALES)
                        total_3_months_sales = self._smart_row_float(row, SMART_ROW_TOTAL_3_MONTHS_SALES)
                        branch_need = self._calculate_smart_required_qty(
                            total_3_months_sales,
                            branch_stock_qty,
                            self.smart_days,
                            method=self.smart_stock_method,
                            last_month_sales=month1_sales,
                            previous_month_sales=month2_sales,
                            third_month_sales=month3_sales,
                        )
                        context = result.setdefault(product_serial, {
                            "required_qty": 0.0,
                            "stock_qty": 0.0,
                            "month1_sales": 0.0,
                            "month2_sales": 0.0,
                            "month3_sales": 0.0,
                        })
                        context["stock_qty"] += branch_stock_qty
                        context["month1_sales"] += month1_sales
                        context["month2_sales"] += month2_sales
                        context["month3_sales"] += month3_sales
                        if branch_need > 0:
                            context["required_qty"] += branch_need
        return result

    def _get_smart_other_branch_store_sql_ids(self):
        self.ensure_one()
        branch_stores = self.fair_store_ids
        use_sale_store_fallback = not branch_stores
        if not branch_stores:
            branch_stores = self.env["ab_store"].search([("allow_sale", "=", True)])

        excluded_store_ids = {self.from_store_id.id, self.to_store_id.id}
        excluded_sql_ids = {
            self._get_ref_id(self.from_store_id, _("Source Store")),
            self._get_ref_id(self.to_store_id, _("Destination Store")),
        }
        branch_sql_ids = []
        for store in branch_stores:
            if store.id in excluded_store_ids:
                continue
            if use_sale_store_fallback and store.eplus_serial in (False, None, "", 0):
                continue
            store_sql_id = self._get_ref_id(store, _("Fair Store"))
            if store_sql_id in excluded_sql_ids:
                continue
            branch_sql_ids.append(store_sql_id)
        return sorted(set(branch_sql_ids))

    @staticmethod
    def _get_smart_other_branches_product_chunk_size(branch_sql_ids):
        max_sql_parameters = 1800
        branch_count = len(branch_sql_ids or [])
        if branch_count >= max_sql_parameters:
            raise UserError(_("Too many fair stores are selected for Smart Transfer."))
        return max(1, min(900, max_sql_parameters - branch_count))

    def _get_smart_source_stock_by_product_serial(self, products_by_serial):
        self.ensure_one()
        product_serials = [serial for serial in products_by_serial if serial]
        if not product_serials:
            return {}

        from_store_sql_id = self._get_ref_id(self.from_store_id, _("Source Store"))
        source_stock_by_serial = {}
        with self._get_sql_connection() as conn:
            with conn.cursor() as cursor:
                for chunk in self._smart_chunks(product_serials, 900):
                    placeholders = ", ".join(["?"] * len(chunk))
                    cursor.execute(
                        f"""
                        SELECT
                            ics.itm_id,
                            SUM(
                                CASE
                                    WHEN ISNULL(ic.itm_unit1_unit3, 0) = 0 THEN 0
                                    ELSE ISNULL(ics.itm_qty, 0) / ic.itm_unit1_unit3
                                END
                            ) AS source_stock_qty
                        FROM Item_Class_Store ics
                        INNER JOIN item_catalog ic ON ic.itm_id = ics.itm_id
                        WHERE ics.sto_id = ?
                          AND ics.itm_id IN ({placeholders})
                        GROUP BY ics.itm_id
                        """,
                        (from_store_sql_id, *chunk),
                    )
                    for row in cursor.fetchall() or []:
                        source_stock_by_serial[int(row[0] or 0)] = float(row[1] or 0.0)
        return source_stock_by_serial

    def _prepare_smart_line_vals(
            self,
            product,
            required_qty,
            source_stock_qty,
            destination_stock_qty,
            month1_sales,
            month2_sales,
            month3_sales,
            destination_required_qty,
            other_required_qty,
            total_required_qty,
            other_branches_context=None,
    ):
        self.ensure_one()
        if not product.uom_id:
            _logger.warning("Smart transfer skipped product without default UOM: %s", product.display_name)
            return {}

        source_rows = self._get_source_inventory_rows(product)
        selected = self._select_smart_source_row(source_rows, required_qty)
        if not selected:
            _logger.warning("Smart transfer skipped product without source stock: %s", product.display_name)
            return {}

        available_qty = self._dict_float(selected, "qty")
        qty_before_int = min(required_qty, available_qty)
        if qty_before_int <= 0:
            return {}

        final_qty = self._calculate_smart_integer_qty(qty_before_int)
        if final_qty <= 0:
            return {}

        source_id = int(selected.get("source_id") or 0)
        expiry_date = str(selected.get("exp_date") or "").split(" ")[0]
        if not source_id or not expiry_date:
            _logger.warning(
                "Smart transfer skipped product with incomplete source row: product=%s source=%s expiry=%s",
                product.display_name,
                source_id,
                expiry_date,
            )
            return {}

        other_branches_context = other_branches_context or {}
        distribution_ratio = self._calculate_smart_distribution_ratio(
            final_qty,
            source_stock_qty,
        )
        return {
            "class_id": source_id,
            "qty": final_qty,
            "expiry_date": expiry_date,
            "uom_id": product.uom_id.id,
            "smart_source_stock_qty": source_stock_qty,
            "smart_qty_before_int": qty_before_int,
            "smart_destination_stock_qty": destination_stock_qty,
            "smart_month1_sales": month1_sales,
            "smart_month2_sales": month2_sales,
            "smart_month3_sales": month3_sales,
            "smart_other_stores_stock_qty": other_branches_context.get("stock_qty", 0.0),
            "smart_other_stores_month1_sales": other_branches_context.get("month1_sales", 0.0),
            "smart_other_stores_month2_sales": other_branches_context.get("month2_sales", 0.0),
            "smart_other_stores_month3_sales": other_branches_context.get("month3_sales", 0.0),
            "smart_need_destination_store": destination_required_qty,
            "smart_need_other_store": other_required_qty,
            "smart_total_need": total_required_qty,
            "smart_distribution_ratio": distribution_ratio,
        }

    def _get_source_inventory_rows(self, product):
        self.ensure_one()
        line = self.env["ab_transfer_line"].new({
            "header_id": self.id,
            "product_id": product.id,
            "uom_id": product.uom_id.id if product.uom_id else False,
        })
        line._recompute_inventory_json()
        return [
            row
            for row in line._get_inventory_rows()
            if self._dict_float(row, "qty") > 0
        ]

    def _select_smart_source_row(self, source_rows, required_qty):
        rows = source_rows or []
        if not rows:
            return {}
        for row in rows:
            if self._dict_float(row, "qty") >= required_qty:
                return row
        return max(rows, key=lambda row: self._dict_float(row, "qty"))

    @api.model
    def _calculate_smart_required_qty(
            self,
            total_3_months_sales,
            branch_stock_qty,
            smart_days,
            method=SMART_STOCK_METHOD_NORMAL,
            last_month_sales=0.0,
            previous_month_sales=0.0,
            third_month_sales=0.0,
    ):
        planned_qty = self._calculate_smart_planned_qty(
            total_3_months_sales=total_3_months_sales,
            smart_days=smart_days,
            method=method,
            last_month_sales=last_month_sales,
            previous_month_sales=previous_month_sales,
            third_month_sales=third_month_sales,
        )
        return planned_qty - float(branch_stock_qty or 0.0)

    @api.model
    def _calculate_smart_distributed_qty(
            self,
            destination_required_qty,
            other_branches_required_qty,
            source_stock_qty,
    ):
        destination_required_qty = max(float(destination_required_qty or 0.0), 0.0)
        other_branches_required_qty = max(float(other_branches_required_qty or 0.0), 0.0)
        source_stock_qty = max(float(source_stock_qty or 0.0), 0.0)
        if destination_required_qty <= 0.0 or source_stock_qty <= 0.0:
            return 0.0

        total_required_qty = destination_required_qty + other_branches_required_qty
        if source_stock_qty >= total_required_qty:
            return destination_required_qty

        return destination_required_qty * (source_stock_qty / total_required_qty)

    @api.model
    def _calculate_smart_integer_qty(self, qty):
        return int(max(float(qty or 0.0), 0.0))

    @api.model
    def _calculate_smart_distribution_ratio(
            self,
            qty,
            source_stock_qty,
    ):
        qty = max(float(qty or 0.0), 0.0)
        source_stock_qty = max(float(source_stock_qty or 0.0), 0.0)
        if source_stock_qty <= 0.0:
            return 0.0

        return qty / source_stock_qty

    @api.model
    def _calculate_smart_planned_qty(
            self,
            total_3_months_sales,
            smart_days,
            method=SMART_STOCK_METHOD_NORMAL,
            last_month_sales=0.0,
            previous_month_sales=0.0,
            third_month_sales=0.0,
    ):
        smart_days = float(smart_days or 0.0)
        if method == SMART_STOCK_METHOD_WEIGHTED:
            weighted_monthly_sales = (
                    (float(last_month_sales or 0.0) * SMART_WEIGHT_LAST_MONTH)
                    + (float(previous_month_sales or 0.0) * SMART_WEIGHT_PREVIOUS_MONTH)
                    + (float(third_month_sales or 0.0) * SMART_WEIGHT_THIRD_MONTH)
            )
            avg_daily_sales = weighted_monthly_sales / SMART_WEIGHTED_PERIOD_DAYS
            return avg_daily_sales * smart_days

        avg_daily_sales = float(total_3_months_sales or 0.0) / SMART_NORMAL_PERIOD_DAYS
        return avg_daily_sales * smart_days

    @api.model
    def _get_smart_stock_method_help(self, method):
        if method == SMART_STOCK_METHOD_WEIGHTED:
            return _(
                "Weighted method: last month 50%, previous month 30%, third month 20%. "
                "The weighted month is divided by 30 and multiplied by Smart Days."
            )
        return _(
            "Normal method: total sales for the last 3 months is divided by 90 and "
            "multiplied by Smart Days."
        )

    @staticmethod
    def _smart_row_text(row, index):
        try:
            value = row[index]
        except (IndexError, TypeError):
            return ""
        return str(value or "").strip()

    @staticmethod
    def _smart_row_float(row, index):
        try:
            value = row[index]
        except (IndexError, TypeError):
            return 0.0
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _smart_row_int(row, index):
        try:
            value = row[index]
        except (IndexError, TypeError):
            return 0
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _dict_float(values, key):
        try:
            return float((values or {}).get(key) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _smart_chunks(values, size):
        for index in range(0, len(values), size):
            yield values[index:index + size]

    @staticmethod
    def _smart_notification(title, message, notification_type):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notification_type,
                "sticky": False,
            },
        }
