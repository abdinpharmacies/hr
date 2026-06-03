# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class AbTransferReceiveHeader(models.Model):
    _name = "ab_transfer_receive_header"
    _inherit = ["ab_eplus_connect"]
    _description = "Transfer Receive Queue"
    _order = "sec_insert_date desc, stnh_id desc"
    _rec_name = "display_name"

    display_name = fields.Char(
        string="Transfer",
        compute="_compute_display_name",
        store=True,
    )

    stnh_id = fields.Integer(
        string="EPlus Transfer Number",
        required=True,
        index=True,
        readonly=True,
    )
    from_store_sql_id = fields.Integer(
        string="From Store EPlus ID",
        required=True,
        readonly=True,
    )
    to_store_sql_id = fields.Integer(
        string="To Store EPlus ID",
        required=True,
        readonly=True,
    )
    from_store_id = fields.Many2one(
        "ab_store",
        string="From Store",
        readonly=True,
    )
    to_store_id = fields.Many2one(
        "ab_store",
        string="To Store",
        readonly=True,
    )
    from_store_name = fields.Char(
        string="From Store Name",
        readonly=True,
    )
    to_store_name = fields.Char(
        string="To Store Name",
        readonly=True,
    )
    items_count = fields.Integer(
        string="Items Count",
        readonly=True,
    )
    sec_insert_date = fields.Datetime(
        string="Transfer Date",
        readonly=True,
    )
    stnh_toh_id = fields.Integer(
        string="TOH ID",
        readonly=True,
    )
    employee_name = fields.Char(
        string="Employee",
        readonly=True,
    )
    notes = fields.Char(
        string="Notes",
        readonly=True,
    )
    total_sell_value = fields.Float(
        string="Total Sale",
        digits=(16, 3),
        readonly=True,
    )
    total_cost_value = fields.Float(
        string="Total Cost",
        digits=(16, 3),
        readonly=True,
    )
    destination_activated = fields.Boolean(
        string="Destination Active",
        readonly=True,
    )
    eplus_state_label = fields.Char(
        string="EPlus State",
        readonly=True,
    )
    line_ids = fields.One2many(
        "ab_transfer_receive_line",
        "header_id",
        string="Items",
        readonly=True,
    )
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("received", "Received"),
        ],
        string="Receive Status",
        default="pending",
        required=True,
        readonly=True,
        index=True,
    )
    received_at = fields.Datetime(
        string="Received At",
        readonly=True,
        copy=False,
    )
    eplus_error_message = fields.Text(
        string="EPlus Error",
        readonly=True,
        copy=False,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
        readonly=True,
    )

    _uniq_eplus_transfer_receive = models.Constraint(
        "UNIQUE(stnh_id, from_store_sql_id, to_store_sql_id)",
        "EPlus transfer already exists in the receive queue.",
    )

    @api.depends("stnh_id", "from_store_name", "to_store_name")
    def _compute_display_name(self):
        for rec in self:
            if rec.stnh_id:
                rec.display_name = _("Receive %s") % rec.stnh_id
            else:
                rec.display_name = _("Transfer Receive")

    @api.model
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        self._sync_pending_from_eplus()
        return super().web_search_read(domain, specification, offset=offset, limit=limit, order=order, count_limit=count_limit)

    @api.model
    def web_read_group(self, domain, groupby, aggregates=(), limit=None, offset=0, order=None, **kwargs):
        self._sync_pending_from_eplus()
        return super().web_read_group(
            domain,
            groupby,
            aggregates=aggregates,
            limit=limit,
            offset=offset,
            order=order,
            **kwargs,
        )

    def web_read(self, specification):
        self._check_current_branch_access()
        pending = self.filtered(lambda rec: rec.state == "pending")
        if pending:
            pending._sync_lines_from_eplus()
        return super().web_read(specification)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("receive_sync"):
            raise UserError(_("Transfer receive records are loaded from EPlus. Manual creation is not allowed."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("receive_sync"):
            raise UserError(_("Transfer receive records are managed from EPlus and cannot be edited manually."))
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get("receive_sync"):
            raise UserError(_("Transfer receive records cannot be deleted manually."))
        return super().unlink()

    @api.model
    def _get_current_branch_store(self):
        Header = self.env["ab_transfer_header"].sudo()
        store = Header._get_default_source_store()
        if not store:
            allowed_store_ids = Header._get_allowed_source_store_ids()
            if len(allowed_store_ids) == 1:
                store = self.env["ab_store"].sudo().browse(allowed_store_ids[0]).exists()
        if not store:
            raise UserError(
                _(
                    "Current branch store could not be determined from Transfer From Store criteria. "
                    "Set a default source store or leave one allowed source store."
                )
            )
        if not store.eplus_serial:
            raise UserError(_("Current branch store has no EPlus serial."))
        if not (store.ip1 or store.ip2):
            raise UserError(_("Current branch store MSSQL server IP is missing."))
        return store

    @api.model
    def _get_branch_sql_connection(self):
        store = self._get_current_branch_store()
        return self.connect_eplus(
            server=store.ip1 or store.ip2,
            param_str="?",
            autocommit=False,
            propagate_error=True,
        )

    @api.model
    def _get_current_branch_sql_id(self):
        return int(self._get_current_branch_store().eplus_serial)

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None, **kwargs):
        if not self.env.context.get("skip_receive_branch_filter"):
            domain = fields.Domain.AND([
                domain if domain is not None else [],
                [("to_store_sql_id", "=", self._get_current_branch_sql_id())],
            ])
        return super()._search(domain, offset=offset, limit=limit, order=order, **kwargs)

    def _check_current_branch_access(self):
        if self.env.context.get("skip_receive_branch_filter"):
            return True
        branch_sql_id = self._get_current_branch_sql_id()
        forbidden = self.filtered(
            lambda rec: rec.to_store_sql_id and rec.to_store_sql_id != branch_sql_id
        )
        if forbidden:
            raise UserError(_("You can only access transfers assigned to the current branch."))
        return True

    @api.model
    def _sync_pending_from_eplus(self):
        if self.env.context.get("skip_receive_sync"):
            return True
        branch_sql_id = self._get_current_branch_sql_id()
        pending_keys = set()

        with self._get_branch_sql_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT stnh_id, stnh_f_Sto_id, stnh_t_Sto_id,
                           s1.sto_name_ar s1Name,
                           s2.sto_name_ar s2Name,
                           stnh_no_items,
                           sth.sec_insert_date,
                           ISNULL(stnh_toh_id,0) stnh_toh_id,
                           e_name,
                           stnh_notes,
                           stnh_tot_sell_value,
                           stnh_tot_cost_value,
                           s2.activated,
                           CASE stnh_flag
                                WHEN 'S' THEN 'لم يستلم'
                                WHEN 'R' THEN 'تم إستلامه'
                           END dState
                    FROM Store_Trans_h sth
                    JOIN store s1 ON s1.sto_id = stnh_f_Sto_id
                    JOIN store s2 ON s2.sto_id = stnh_t_Sto_id
                    LEFT JOIN employee e ON e.e_id = sth.sec_insert_uid
                    WHERE stnh_flag = 'S'
                      AND stnh_t_Sto_id = ?
                    """,
                    (branch_sql_id,),
                )
                rows = cursor.fetchall() or []

        sync_model = self.with_context(receive_sync=True, skip_receive_sync=True).sudo()
        stores_by_serial = self._get_stores_by_eplus_serial(rows)
        existing = sync_model.search([
            ("to_store_sql_id", "=", branch_sql_id),
        ])
        existing_by_key = {
            (rec.stnh_id, rec.from_store_sql_id, rec.to_store_sql_id): rec
            for rec in existing
        }

        for row in rows:
            values = self._pending_row_to_values(row, stores_by_serial)
            key = (values["stnh_id"], values["from_store_sql_id"], values["to_store_sql_id"])
            pending_keys.add(key)
            record = existing_by_key.get(key)
            if record:
                record.write(values)
            else:
                sync_model.create(values)

        stale = existing.filtered(
            lambda rec: rec.state == "pending"
            and (rec.stnh_id, rec.from_store_sql_id, rec.to_store_sql_id) not in pending_keys
        )
        if stale:
            stale.write({"state": "received"})
        return True

    @api.model
    def _get_stores_by_eplus_serial(self, rows):
        serials = set()
        for row in rows:
            serials.add(int(row[1] or 0))
            serials.add(int(row[2] or 0))
        serials.discard(0)
        if not serials:
            return {}
        stores = self.env["ab_store"].sudo().search([("eplus_serial", "in", list(serials))])
        return {
            int(store.eplus_serial): store.id
            for store in stores
            if store.eplus_serial
        }

    @api.model
    def _pending_row_to_values(self, row, stores_by_serial):
        from_store_sql_id = int(row[1] or 0)
        to_store_sql_id = int(row[2] or 0)
        return {
            "stnh_id": int(row[0] or 0),
            "from_store_sql_id": from_store_sql_id,
            "to_store_sql_id": to_store_sql_id,
            "from_store_id": stores_by_serial.get(from_store_sql_id) or False,
            "to_store_id": stores_by_serial.get(to_store_sql_id) or False,
            "from_store_name": row[3] or "",
            "to_store_name": row[4] or "",
            "items_count": int(row[5] or 0),
            "sec_insert_date": row[6] or False,
            "stnh_toh_id": int(row[7] or 0),
            "employee_name": row[8] or "",
            "notes": row[9] or "",
            "total_sell_value": float(row[10] or 0.0),
            "total_cost_value": float(row[11] or 0.0),
            "destination_activated": bool(row[12]),
            "eplus_state_label": row[13] or "",
            "state": "pending",
            "company_id": self.env.company.id,
        }

    def _sync_lines_from_eplus(self):
        sync_line = self.env["ab_transfer_receive_line"].with_context(receive_sync=True).sudo()
        products_by_serial = {}
        with self._get_branch_sql_connection() as conn:
            with conn.cursor() as cursor:
                for rec in self:
                    if rec.state != "pending":
                        continue
                    cursor.execute(
                        """
                        SELECT stnh_f_Sto_id,
                               stnh_t_Sto_id,
                               s1.sto_name_ar s1Name,
                               s2.sto_name_ar s2Name,
                               st.stnh_id,
                               st.st_itm_id,
                               st.st_itm_quantity,
                               st.st_itm_pharm_price,
                               st.st_itm_received_qty,
                               st.st_c_id,
                               ic.itm_code,
                               ic.itm_name_ar
                        FROM Store_Trans st
                        JOIN Store_Trans_h sth
                            ON st.stnh_id = sth.stnh_id
                           AND st.st_from_store = sth.stnh_f_Sto_id
                           AND st.st_to_store = sth.stnh_t_Sto_id
                        JOIN store s1 ON s1.sto_id = stnh_f_Sto_id
                        JOIN store s2 ON s2.sto_id = stnh_t_Sto_id
                        JOIN Item_Catalog ic ON ic.itm_id = st.st_itm_id
                        WHERE stnh_flag = 'S'
                          AND st.stnh_id = ?
                          AND st.st_from_store = ?
                          AND st.st_to_store = ?
                        """,
                        (rec.stnh_id, rec.from_store_sql_id, rec.to_store_sql_id),
                    )
                    rows = cursor.fetchall() or []
                    if not rows:
                        rec.line_ids.with_context(receive_sync=True).sudo().unlink()
                        rec.with_context(receive_sync=True).sudo().write({"state": "received"})
                        continue
                    products_by_serial.update(self._get_products_by_eplus_serial(rows))
                    rec.line_ids.with_context(receive_sync=True).sudo().unlink()
                    sync_line.create([
                        rec._line_row_to_values(row, products_by_serial)
                        for row in rows
                    ])
        return True

    @api.model
    def _get_products_by_eplus_serial(self, rows):
        serials = {int(row[5] or 0) for row in rows if row[5]}
        if not serials:
            return {}
        products = self.env["ab_product"].sudo().search([("eplus_serial", "in", list(serials))])
        return {
            int(product.eplus_serial): product.id
            for product in products
            if product.eplus_serial
        }

    def _line_row_to_values(self, row, products_by_serial):
        self.ensure_one()
        product_sql_id = int(row[5] or 0)
        transferred_qty = float(row[6] or 0.0)
        received_qty = float(row[8] or 0.0)
        return {
            "header_id": self.id,
            "stnh_id": int(row[4] or 0),
            "from_store_sql_id": int(row[0] or 0),
            "to_store_sql_id": int(row[1] or 0),
            "from_store_name": row[2] or "",
            "to_store_name": row[3] or "",
            "product_sql_id": product_sql_id,
            "product_id": products_by_serial.get(product_sql_id) or False,
            "product_code": row[10] or "",
            "product_name": row[11] or "",
            "class_id": int(row[9] or 0),
            "transferred_qty": transferred_qty,
            "pharm_price": float(row[7] or 0.0),
            "eplus_received_qty": received_qty,
            "receive_qty": max(transferred_qty - received_qty, 0.0),
            "company_id": self.env.company.id,
        }

    def action_post_receive(self):
        self.ensure_one()
        self._check_current_branch_access()
        if self.state != "pending":
            raise UserError(_("Only pending transfers can be received."))
        self._sync_lines_from_eplus()
        self.invalidate_recordset(["state", "line_ids"])
        if self.state != "pending":
            raise UserError(_("This transfer is no longer pending in EPlus."))
        if not self.line_ids:
            raise UserError(_("No pending lines were found for this transfer."))
        self._validate_receive_lines_before_post()
        received_item_count = len(self.line_ids.filtered(lambda line: line.receive_qty > 0))

        try:
            with self._get_branch_sql_connection() as conn:
                cursor = conn.cursor()
                try:
                    self._post_receive_to_eplus(cursor)
                    self.with_context(receive_sync=True).sudo().write({
                        "state": "received",
                        "received_at": fields.Datetime.now(),
                        "eplus_error_message": False,
                    })
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    cursor.close()
            _logger.info(
                "Transfer received: stnh_id=%s source_store=%s/%s destination_store=%s/%s received_item_count=%s user=%s",
                self.stnh_id,
                self.from_store_sql_id,
                self.from_store_name,
                self.to_store_sql_id,
                self.to_store_name,
                received_item_count,
                self.env.user.display_name,
            )
            return {"type": "ir.actions.client", "tag": "reload"}
        except Exception as exc:
            error_message = str(exc)
            _logger.exception("EPlus transfer receive failed for stnh_id %s", self.stnh_id)
            self.with_context(receive_sync=True).sudo().write({"eplus_error_message": error_message})
            raise ValidationError(_("Failed to receive transfer:\n%s") % error_message)

    def _validate_receive_lines_before_post(self):
        self.ensure_one()
        missing_product_lines = self.line_ids.filtered(lambda line: not line.product_id)
        if missing_product_lines:
            missing_items = []
            for line in missing_product_lines[:10]:
                missing_items.append(
                    "%s%s" % (
                        line.product_sql_id,
                        " - %s" % (line.product_name or line.product_code) if (line.product_name or line.product_code) else "",
                    )
                )
            extra_count = len(missing_product_lines) - len(missing_items)
            if extra_count > 0:
                missing_items.append(_("and %s more") % extra_count)
            raise ValidationError(
                _(
                    "Some EPlus items do not exist in Odoo products. "
                    "Create/link products by EPlus serial (itm_id) before receiving: %s"
                )
                % ", ".join(missing_items)
            )

    def _post_receive_to_eplus(self, cursor):
        self.ensure_one()
        branch_sql_id = self._get_current_branch_sql_id()
        if self.to_store_sql_id != branch_sql_id:
            raise ValidationError(
                _("Destination store does not match the current branch store.")
            )
        update_user_sql_id = self._get_receive_user_sql_id()
        cursor.execute(
            """
            SELECT stnh_flag
            FROM Store_Trans_h WITH (UPDLOCK, HOLDLOCK)
            WHERE stnh_id = ?
              AND stnh_f_Sto_id = ?
              AND stnh_t_Sto_id = ?
            """,
            (self.stnh_id, self.from_store_sql_id, self.to_store_sql_id),
        )
        row = cursor.fetchone()
        if not row:
            raise ValidationError(_("EPlus transfer header was not found."))
        if row[0] != "S":
            raise ValidationError(_("This transfer was already received in EPlus."))

        for line in self.line_ids.filtered(lambda item: item.receive_qty > 0):
            class_id = int(line.class_id or 0)
            product_sql_id = int(line.product_sql_id or 0)
            self._ensure_destination_stock_row(
                cursor,
                class_id,
                self.to_store_sql_id,
                product_sql_id,
            )
            cursor.execute(
                """
                UPDATE Item_Class_Store
                SET itm_qty = ISNULL(itm_qty, 0) + ?,
                    sec_update_uid = ?,
                    sec_update_date = GETDATE()
                WHERE c_id = ?
                  AND sto_id = ?
                  AND itm_id = ?
                """,
                (
                    float(line.receive_qty or 0.0),
                    str(update_user_sql_id),
                    class_id,
                    self.to_store_sql_id,
                    product_sql_id,
                ),
            )
            if cursor.rowcount == 0:
                raise ValidationError(
                    _("Failed to update destination stock row for product %s.")
                    % (line.product_display_name or line.product_sql_id)
                )

        cursor.execute(
            """
            UPDATE Store_Trans_h
            SET stnh_flag = 'R'
            WHERE stnh_id = ?
              AND stnh_f_Sto_id = ?
              AND stnh_t_Sto_id = ?
              AND stnh_flag = 'S'
            """,
            (self.stnh_id, self.from_store_sql_id, self.to_store_sql_id),
        )
        if cursor.rowcount == 0:
            raise ValidationError(_("EPlus transfer header was not found for receive flag update."))

    def _ensure_destination_stock_row(self, cursor, class_id, store_sql_id, product_sql_id):
        cursor.execute(
            """
            SELECT 1
            FROM Item_Class_Store WITH (UPDLOCK, HOLDLOCK)
            WHERE c_id = ?
              AND sto_id = ?
              AND itm_id = ?
            """,
            (class_id, store_sql_id, product_sql_id),
        )
        if cursor.fetchone():
            return

        cursor.execute(
            """
            INSERT INTO Item_Class_Store (c_id, sto_id, itm_id, itm_qty)
            VALUES (?, ?, ?, 0)
            """,
            (class_id, store_sql_id, product_sql_id),
        )

    def _get_receive_user_sql_id(self):
        Header = self.env["ab_transfer_header"]
        user_id = Header._default_user_id()
        if not user_id:
            raise UserError(_("Current user has no linked EPlus cost center."))
        user = self.env["ab_costcenter"].browse(user_id).exists()
        return Header.new({})._get_ref_id(user, _("Receive User"))


class AbTransferReceiveLine(models.Model):
    _name = "ab_transfer_receive_line"
    _description = "Transfer Receive Queue Line"
    _order = "id"

    header_id = fields.Many2one(
        "ab_transfer_receive_header",
        string="Receive Header",
        required=True,
        ondelete="cascade",
    )
    stnh_id = fields.Integer(
        string="EPlus Transfer Number",
        required=True,
        readonly=True,
    )
    from_store_sql_id = fields.Integer(
        string="From Store EPlus ID",
        readonly=True,
    )
    to_store_sql_id = fields.Integer(
        string="To Store EPlus ID",
        readonly=True,
    )
    from_store_name = fields.Char(
        string="From Store Name",
        readonly=True,
    )
    to_store_name = fields.Char(
        string="To Store Name",
        readonly=True,
    )
    product_sql_id = fields.Integer(
        string="Product EPlus ID",
        required=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        "ab_product",
        string="Product",
        readonly=True,
    )
    product_code = fields.Char(
        string="Product Code",
        readonly=True,
    )
    product_name = fields.Char(
        string="Product Name",
        readonly=True,
    )
    product_display_name = fields.Char(
        string="Product",
        compute="_compute_product_display_name",
        store=True,
    )
    class_id = fields.Integer(
        string="Class ID",
        required=True,
        readonly=True,
    )
    transferred_qty = fields.Float(
        string="Transferred Qty",
        digits=(16, 3),
        readonly=True,
    )
    pharm_price = fields.Float(
        string="Pharm Price",
        digits=(16, 3),
        readonly=True,
    )
    eplus_received_qty = fields.Float(
        string="EPlus Received Qty",
        digits=(16, 3),
        readonly=True,
    )
    receive_qty = fields.Float(
        string="Receive Qty",
        digits=(16, 3),
        readonly=True,
    )
    state = fields.Selection(
        related="header_id.state",
        readonly=True,
        store=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
        readonly=True,
    )

    @api.depends("product_id", "product_code", "product_name", "product_sql_id")
    def _compute_product_display_name(self):
        for rec in self:
            if rec.product_id:
                rec.product_display_name = rec.product_id.display_name
            else:
                rec.product_display_name = "[%s] %s" % (
                    rec.product_code or rec.product_sql_id or "",
                    rec.product_name or "",
                )

    def web_read(self, specification):
        self._check_current_branch_access()
        return super().web_read(specification)

    @api.model
    def _search(self, domain, offset=0, limit=None, order=None, **kwargs):
        if not self.env.context.get("skip_receive_branch_filter"):
            branch_sql_id = self.env["ab_transfer_receive_header"]._get_current_branch_sql_id()
            domain = fields.Domain.AND([
                domain if domain is not None else [],
                [("to_store_sql_id", "=", branch_sql_id)],
            ])
        return super()._search(domain, offset=offset, limit=limit, order=order, **kwargs)

    def _check_current_branch_access(self):
        if self.env.context.get("skip_receive_branch_filter"):
            return True
        branch_sql_id = self.env["ab_transfer_receive_header"]._get_current_branch_sql_id()
        forbidden = self.filtered(
            lambda rec: rec.to_store_sql_id and rec.to_store_sql_id != branch_sql_id
        )
        if forbidden:
            raise UserError(_("You can only access transfer receive lines assigned to the current branch."))
        return True

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("receive_sync"):
            raise UserError(_("Transfer receive lines are loaded from EPlus. Manual creation is not allowed."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("receive_sync"):
            raise UserError(_("Transfer receive lines cannot be edited manually."))
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get("receive_sync"):
            raise UserError(_("Transfer receive lines cannot be deleted manually."))
        return super().unlink()
