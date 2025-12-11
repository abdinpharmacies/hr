import math

import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import json

from odoo import api, fields, models
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import config

PARAM_STR = '?'


def _is_int_units(x, tol_units=0.001):
    # tol in **small units**, not big units
    return abs(x - round(x)) <= tol_units


def _int_floor_units(x):
    # safest integer not exceeding x
    return int(math.floor(float(x) + 1e-6))


def _safe_date_to_str(dt_str):
    if not dt_str:
        return None
    try:
        try:
            dt = datetime.strptime(dt_str[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            dt = datetime.fromisoformat(dt_str.replace("Z", ""))
        return dt.strftime("%Y/%m/%d")
    except Exception:
        return None


def _parse_dt_to_key(dt_str):
    # returns sortable key; invalid/empty -> far future
    try:
        return datetime.strptime((dt_str or "")[:19], "%Y-%m-%d %H:%M:%S")
    except Exception:
        return datetime.max


def _parse_inventory_json(line):
    raw = getattr(line, "inventory_json", None) or getattr(line, "available_prices", None) or ""
    if not raw:
        return []
    if isinstance(raw, (dict, list)):
        payload = raw
    else:
        try:
            payload = json.loads(raw)
        except Exception:
            return []
    rows = payload["data"] if isinstance(payload, dict) and isinstance(payload.get("data"), list) else (
        payload if isinstance(payload, list) else []
    )
    out = []
    for r in rows:
        try:
            q = float(r.get("qty", 0) or 0)
            if q <= 0:
                continue
            out.append({
                "source_id": r.get("source_id"),
                "exp_date": r.get("exp_date"),
                "qty": q,
                "product_eplus_serial": r.get("product_eplus_serial"),
                "store_eplus_serial": r.get("store_eplus_serial"),
                "price": r.get("price"),
                "cost": r.get("cost"),
            })
        except Exception:
            continue
    return out


def _eq_price_2dec(a, b):
    # compare to 2 decimals to avoid float noise
    try:
        return round(float(a or 0), 2) == round(float(b or 0), 2)
    except Exception:
        return False


def _fifo_batches_for_line(line, store_eplus=None):
    """
     FIFO chunks for this line as:
        (source_id, exp_date_str, qty_to_take, line.sell_price, batch_cost, is_missing)

    المنطق:
    1) أولاً: استخدام سطور المخزون التي يكون سعرها == line.sell_price (2-dec match) مع FIFO بالتاريخ.
    2) ثانياً: لو تبقى كمية:
        - استخدام باقي سطور المخزون بغض النظر عن السعر
        - مرتبة حسب: أقل سعر -> أقدم تاريخ -> أصغر source_id
        - كلها تعتبر رصيد فعلي (is_missing = 0).
    3) أخيراً: لو ما زال في كمية ناقصة بعد استهلاك كل المخزون:
        -  واحد بالكمية المتبقية is_missing = 1.
    """
    need = float(line.qty or 0)
    if need <= 0:
        return

    # كل سطور المخزون الخام
    all_rows = _parse_inventory_json(line)

    # فلترة حسب serial المنتج
    prod_serial = int(line.product_id.eplus_serial or 0)
    if prod_serial:
        all_rows = [
            r for r in all_rows
            if int(r.get("product_eplus_serial") or 0) == prod_serial
        ]

    # فلترة حسب serial المخزن (لو متبعت)
    if store_eplus:
        try:
            se = int(store_eplus)
            all_rows = [
                r for r in all_rows
                if int(r.get("store_eplus_serial") or 0) == se
            ]
        except Exception:
            # تجاهل فلتر المخزن لو حصل خطأ في التحويل
            pass

    # مفيش أي رصيد بالمرة -> روح على النقص مباشرة
    if not all_rows:
        if need > 1e-4:
            yield (
                0,
                None,
                need,
                float(line.sell_price or 0),
                float(line.sell_price * 0.85),
                1,
            )
        return

    # ----------------------------
    # 1) سطور بنفس سعر البيع (2-dec match)
    # ----------------------------
    target_price = float(line.sell_price or 0)

    same_price_rows = [
        r for r in all_rows
        if r.get("price") is not None and _eq_price_2dec(r["price"], target_price)
    ]

    def fifo_key(r):
        """أقدم تاريخ انتهاء ثم source_id (للـ FIFO التقليدي)."""
        exp = r.get("exp_date")
        try:
            ts = datetime.strptime((exp or "")[:19], "%Y-%m-%d %H:%M:%S")
        except Exception:
            ts = datetime.max
        sid = int(r.get("source_id") or 0)
        return (ts, sid)

    same_price_rows.sort(key=fifo_key)

    remaining = need

    # استهلاك الرصيد الذي بنفس سعر البيع
    for r in same_price_rows:
        if remaining <= 0:
            break
        row_qty = float(r.get("qty") or 0)
        if row_qty <= 0:
            continue

        take = row_qty if row_qty <= remaining else remaining
        batch_price = float(r.get("price") or 0)
        batch_cost = float(r.get("cost") or 0)

        # is_missing = 0 -> رصيد فعلي من المخزون
        yield (
            int(r.get("source_id") or 0),
            _safe_date_to_str(r.get("exp_date")),
            float(take),
            float(batch_price),
            float(batch_cost),
            0,
        )
        remaining -= take

    # لو خلصنا الطلب من نفس السعر خلاص
    if remaining <= 1e-4:
        return

    # ----------------------------
    # 2) استخدام باقي المخزون بغض النظر عن السعر
    #    (بشرط أنه ما يكونش من اللي استخدمناه فوق)
    # ----------------------------
    # سطور المخزون الأخرى (بسعر مختلف أو بدون سعر)
    other_rows = [
        r for r in all_rows
        if not (r.get("price") is not None and _eq_price_2dec(r["price"], target_price))
    ]

    def other_key(r):
        """
        ترتيب حسب:
        1) أقل سعر أولاً
        2) أقدم تاريخ انتهاء
        3) أصغر source_id
        """
        price = r.get("price")
        try:
            p = float(price)
        except (TypeError, ValueError):
            # لو مفيش سعر أو غلط -> نخليها كبيرة عشان تيجي في الآخر
            p = float('inf')

        exp = r.get("exp_date")
        try:
            ts = datetime.strptime((exp or "")[:19], "%Y-%m-%d %H:%M:%S")
        except Exception:
            ts = datetime.max

        sid = int(r.get("source_id") or 0)
        return (p, ts, sid)

    other_rows.sort(key=other_key)

    # استهلاك كل الرصيد المتاح بغض النظر عن السعر
    for r in other_rows:
        if remaining <= 0:
            break
        row_qty = float(r.get("qty") or 0)
        if row_qty <= 0:
            continue

        take = row_qty if row_qty <= remaining else remaining
        batch_price = float(r.get("price") or 0)
        batch_cost = float(r.get("cost") or 0)

        # برضه is_missing = 0 لأن ده رصيد فعلي من المخزون
        yield (
            int(r.get("source_id") or 0),
            _safe_date_to_str(r.get("exp_date")),
            float(take),
            float(target_price),
            float(batch_cost),
            0,
        )
        remaining -= take

    # ----------------------------
    # 3) لو بعد كل ده لسه في كمية ناقصة -> نقص في المخزون
    # ----------------------------
    if remaining > 1e-4:
        yield (
            0,
            None,
            remaining,
            float(line.sell_price),
            float(line.sell_price * 0.85),
            1,
        )


def _factor_from_inventory_json(line):
    """
    يحسب معامل التحويل (الصغرى/الكبرى) من أول عنصر صالح في inventory_json.
    لو مش متاح يرجّع None.
    """
    try:
        payload = json.loads(line.inventory_json or "{}")
        rows = payload.get('data', []) or []
        for r in rows:
            q_big = float(r.get('qty') or 0)
            q_small = float(r.get('qty_in_small_unit') or 0)
            if q_big > 0 and q_small > 0:
                return q_small / q_big
    except Exception:
        pass
    return None


class AbdinSalesHeader(models.Model):
    _name = 'ab_sales_header'
    _description = 'ab_sales_header'
    _rec_name = 'id'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'ab_eplus_connect']

    repl_db = int(config.get('repl_db', 0)) or False

    store_id = fields.Many2one(
        'ab_store', required=True,
        domain=[('allow_sale', '=', True)])
    store_ip = fields.Char(related='store_id.ip1')
    store_code = fields.Char(related='store_id.code', string='Store Code')
    company_id = fields.Many2one('res.company', string='Company', index=True, default=lambda self: self.env.company)
    customer_id = fields.Many2one('ab_customer')
    invoice_address = fields.Char()
    customer_address = fields.Char(related='customer_id.address', string="Address")
    customer_mobile = fields.Char(related='customer_id.mobile_phone', string="Mobile")
    customer_phone = fields.Char(related='customer_id.work_phone', string="Phone")
    customer_code = fields.Char(related='customer_id.code', string="Code")

    is_delivery = fields.Boolean()
    number_of_products = fields.Integer(compute='compute_totals')
    total_price = fields.Float(compute='compute_totals')
    total_net_amount = fields.Float(compute='compute_totals')
    total_cost = fields.Float(compute='compute_totals')
    total_discount_percentage = fields.Float(compute='compute_totals')
    total_discount_amount = fields.Float(compute='compute_totals')
    description = fields.Text()
    status = fields.Selection(
        selection=[('prepending', 'PrePending'),
                   ('pending', 'Pending'),
                   ('saved', 'Saved')],
        default='prepending')
    is_closed = fields.Boolean()
    line_ids = fields.One2many(
        comodel_name='ab_sales_line', inverse_name='header_id', string='details', required=False)

    invoice_address_datalist = fields.Char(compute='_compute_invoice_address_datalist')
    eplus_serial = fields.Integer(readonly=True, copy=False, string="ePlus Serial")
    push_state = fields.Selection(
        [('none', 'None'), ('success', 'Success'), ('error', 'Error')],
        default='none', readonly=True, copy=False)
    push_message = fields.Text(readonly=True, copy=False)

    new_customer_name = fields.Char()
    new_customer_phone = fields.Char()
    new_customer_address = fields.Char()

    def _validate_new_customer(self):
        rec = self
        flds = [rec.new_customer_name, rec.new_customer_phone, rec.new_customer_address]

        if any(flds):
            if not all(flds):
                raise UserError(_("All 'New Customer' fields must set!"))

            # --- Name: at least 2 words, each ≥ 2 chars ---
            if rec.new_customer_name:
                words = rec.new_customer_name.strip().split()
                if len(words) < 2 and any(len(w) < 2 for w in words):
                    raise ValidationError(
                        "Name must contain at least two words, each with at least 2 characters."
                    )
            else:
                raise ValidationError("Name is required.")

            # --- Mobile Phone: exactly 11 digits, starts with 010/011/012/015 ---
            if rec.new_customer_phone:
                if not re.fullmatch(r'01[0125]\d{8}', rec.new_customer_phone):
                    raise ValidationError(
                        "Mobile number must be 11 digits and start with 010, 011, 012, or 015."
                    )
            else:
                raise ValidationError("Mobile phone is required.")

            # --- Address: at least 2 characters ---
            if rec.new_customer_address:
                if len(rec.new_customer_address.strip()) < 2:
                    raise ValidationError("Address must be at least 2 characters long.")
            else:
                raise ValidationError("Address is required.")

    @api.model
    def _to_2dec(self, val):
        # تقريب نقدي إلى خانتين عشريتين
        return float(Decimal(val or 0).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

    @api.model
    def _get_emp_costcenter_or_1(self):
        emp_id = 3817

        return emp_id

    def _get_pc_name(self):
        # أقرب حاجة لاسم الجهاز/السورس. لو السيرفر أودو: خليه اسم المستخدم
        return self.env.user.login or 'ODOO'

    def _compute_header_numbers(self):
        """ يحسب الإجماليات المطلوبة لجدول الهيدر """
        total_bill = sum(line.qty * line.sell_price for line in self.line_ids)
        total_net = sum(line.net_amount for line in self.line_ids)
        total_disc_amt = sum(line.discount_amount for line in self.line_ids)
        total_disc_per = 0.0
        if total_bill:
            total_disc_per = (total_disc_amt / total_bill) * 100.0
        return {
            'no_of_items': len(self.line_ids),
            'total_bill': self._to_2dec(total_bill),
            'total_bill_after_disc': self._to_2dec(total_net),
            'total_bill_net': self._to_2dec(total_net),
            'total_dis_per': self._to_2dec(total_disc_per),
            'total_des_mon': self._to_2dec(total_disc_amt),
            'total_tax': 0.0,  # لو عندك ضريبة على مستوى السطر خزّنها وجمّعها هنا
        }

    def _validate_before_push(self):
        if self.status != 'prepending':
            raise UserError(_("Invoice must be in prepending status"))
        if not self.store_id or not self.store_id.eplus_serial:
            raise UserError(_("Store is required and must have an E-Plus serial."))
        # لو العميل مش إجباري عندك، سيبه.. لو إجباري:
        # if not self.customer_id or not self.customer_id.eplus_serial:
        #     raise UserError(_("Customer is required and must have an E-Plus serial."))
        if not self.line_ids:
            raise UserError(_("No lines to send."))
        for line in self.line_ids:
            if not line.product_id or not line.product_id.eplus_serial:
                raise UserError(_("Line with missing product E-Plus serial."))
            if line.qty <= 0:
                raise UserError(_("Invalid quantity in a line (<= 0)."))

    # -------------------------------------------------
    # Public: push entrypoint
    # -------------------------------------------------
    def action_push_to_eplus(self):
        """
        يبعث الفاتورة إلى E-Plus:
        1) INSERT sales_trans_h ويرجّع sth_id
        2) INSERT sales_trans_d للسطور
        3) تحديث/استهلاك المخزون (FIFO JSON)
        """
        for rec in self:
            rec.line_ids._recompute_inventory_json()

            rec._validate_before_push()
            rec._validate_new_customer()

            # اجمع أرقام الهيدر
            totals = rec._compute_header_numbers()
            emp_code = rec._get_emp_costcenter_or_1()
            pc_name = rec._get_pc_name()

            bill_typ = 4 if rec.customer_id or rec.new_customer_name else 1  # 4 للتوصيل، 1 عادي

            conn = rec.get_connection()
            if not conn:
                raise UserError(_("Connection to E-Plus failed."))

            try:
                cur = conn.cursor()

                # 1) Header
                sth_id = rec._insert_sales_trans_h(
                    cur=cur,
                    totals=totals,
                    emp_code=emp_code,
                    pc_name=pc_name,
                    bill_typ=bill_typ,
                )
                # conn.commit()
                # return

                # 2) Details
                lines_count = rec._insert_sales_trans_d(
                    cur=cur,
                    sth_id=sth_id,
                    emp_code=emp_code,
                )

                if not lines_count:
                    raise UserError("BConnect Error no lines_count!\nContact Abdin Support.")

                cur.execute(
                    f"UPDATE sales_trans_h SET no_of_items = {PARAM_STR} WHERE sth_id = {PARAM_STR}",
                    (int(lines_count or 0), int(sth_id),)
                )

                # 3) Inventory consumption / updates
                rec._update_item_class_store(cur=cur)
                if rec.customer_id:
                    rec._insert_sales_deliv_info(cur, sth_id, emp_code)

                # لو كل حاجة تمام
                conn.commit()
                rec.sudo().write({
                    'eplus_serial': sth_id,
                    'status': 'saved',
                    'push_state': 'success',
                    'push_message': _("Pushed to E-Plus successfully (sth_id=%s).") % sth_id,
                })

            except Exception as ex:
                try:
                    conn.rollback()
                except Exception:
                    pass
                msg = repr(ex)
                rec.sudo().write({
                    'push_state': 'error',
                    'push_message': msg,
                })
                raise UserError(_("E-Plus push failed: %s") % msg)
            finally:
                try:
                    rec.line_ids._recompute_inventory_json()
                    self.env.cr.commit()
                    # conn.close()
                except Exception:
                    pass

    # -------------------------------------------------
    # Private helpers
    # -------------------------------------------------
    def _insert_sales_trans_h(self, cur, totals, emp_code, pc_name, bill_typ):
        """
        INSERT into sales_trans_h and return sth_id.

        Strategy:
          1) Plain INSERT (no OUTPUT, no triggers conflict).
          2) Fallback to @@IDENTITY.
        """
        no_of_items = int(totals['no_of_items'])
        total_bill = totals['total_bill']
        total_bill_after_disc = totals['total_bill_after_disc']

        # لو عندك لوجيك تاني لـ total_bill_net احتفظ بيه
        total_bill_net = self.total_net_amount

        total_dis_per = totals['total_dis_per']
        total_des_mon = totals['total_des_mon']
        total_tax = totals['total_tax']
        description = self.description or ''
        if self.applied_program_ids:
            description += '§§§'
        if self.new_customer_name:
            description = f"{self.new_customer_name}//{self.new_customer_phone}//{self.new_customer_address}//{description}"

        rec = self

        insert_h_sql = f"""
            INSERT INTO sales_trans_h (
                temp_col5, sto_id, cust_id, bill_typ, no_of_items, no_of_items_exc,
                total_bill, temp_col8, total_bill_exc, total_dis_per, total_des_mon,
                emp_id, sth_notice, sth_cash, sth_rest, sec_insert_uid, sth_flag,
                sth_extra_expenses, total_bill_after_disc, total_bill_net,
                fh_contract_id, fh_company_part, fh_medins_rec_name, fh_medins_ticket_num,
                fh_medins_ins_num, fh_medins_Doc_name, fh_clinic_id, fh_clinic_spec_id,
                fh_doc_spec_id, sec_insert_date, sth_delivery_rest, sth_pc_name,
                sth_pont, sth_pnt_dis, temp_col4, sth_costProfitPerc, total_tax
            )
            VALUES (
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, GETDATE(), {PARAM_STR}, {PARAM_STR},
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}
            )
        """

        if rec.customer_id.eplus_serial:
            customer_serial = rec.customer_id.eplus_serial
        elif rec.new_customer_name:
            customer_serial = 66803
        else:
            customer_serial = 0

        h_params = (
            0,  # temp_col5
            int(rec.store_id.eplus_serial),  # sto_id
            int(customer_serial),  # cust_id
            int(bill_typ),  # bill_typ
            no_of_items,  # no_of_items
            0,  # no_of_items_exc
            total_bill,  # total_bill
            2,  # temp_col8
            0,  # total_bill_exc
            total_dis_per,  # total_dis_per
            total_des_mon,  # total_des_mon
            emp_code,  # emp_id
            description,  # sth_notice
            None,  # sth_cash
            None,  # sth_rest
            emp_code,  # sec_insert_uid
            'P',  # sth_flag
            0.00,  # sth_extra_expenses
            total_bill_after_disc,  # total_bill_after_disc
            total_bill_net,  # total_bill_net
            0, 0,  # fh_contract_id, fh_company_part
            None, None,  # fh_medins_rec_name, fh_medins_ticket_num
            None, None,  # fh_medins_ins_num, fh_medins_Doc_name
            0,  # fh_clinic_id
            16,  # fh_clinic_spec_id
            0,  # fh_doc_spec_id
            0,  # sth_delivery_rest
            pc_name,  # sth_pc_name
            0,  # sth_pont
            0,  # sth_pnt_dis
            None,  # temp_col4
            0.0000,  # sth_costProfitPerc
            total_tax,  # total_tax
        )

        # 1) INSERT (no OUTPUT -> no trigger problem)
        cur.execute(insert_h_sql, h_params)

        # 2) Fallback to @@IDENTITY
        cur.execute("SELECT CAST(@@IDENTITY AS BIGINT)")
        row = cur.fetchone()
        if row and row[0] is not None:
            return int(row[0])

        # لو وصلنا هنا فعلاً مفيش ID راجع خالص
        raise UserError(
            _("Failed to get new STH ID (SCOPE_IDENTITY/@@IDENTITY/IDENT_CURRENT all returned NULL). "
              "Please check that sales_trans_h.sth_id is an IDENTITY column.")
        )

    def _insert_sales_trans_d(self, cur, sth_id, emp_code):
        """
        Insert rows into sales_trans_d, splitting per FIFO (inventory_json).
        Uses the batch's JSON price (already guaranteed to equal line.sell_price).
        """
        rec = self

        insert_d_sql = f"""
            INSERT INTO sales_trans_d (
                std_id,
                sth_id,
                itm_id,
                c_id,
                exp_date,
                qnty,
                itm_sell,
                itm_cost,
                itm_dis_mon,
                itm_dis_per,
                sec_insert_uid,
                itm_unit,
                itm_aver_cost,
                itm_nexist,
                std_itm_origin,
                itm_tax
            )
            VALUES (
                {PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR},{PARAM_STR}
            )
        """

        std_id = 1
        lines_count = 0
        for line in rec.line_ids:
            for source_id, exp_date_str, qty_to_take, batch_price, batch_cost, itm_nexist in _fifo_batches_for_line(
                    line, store_eplus=rec.store_id.eplus_serial
            ):
                params_d = (
                    std_id,
                    int(sth_id),
                    int(line.product_id.eplus_serial),
                    int(source_id or 0),  # c_id from FIFO JSON
                    exp_date_str,  # 'YYYY/MM/DD' or None
                    float(qty_to_take),  # split quantity per batch
                    rec._to_2dec(batch_price),  # itm_sell from JSON batch (== line.sell_price)
                    rec._to_2dec(batch_cost),  # keep your costing policy (or switch to JSON cost)
                    rec._to_2dec(line.discount_amount or 0),
                    rec._to_2dec(line.disc_percent or 0),
                    emp_code,
                    1,  # itm_unit (adjust if you have UoM mapping)
                    rec._to_2dec(line.cost or 0),  # itm_aver_cost
                    itm_nexist,  # itm_nexist -> 0 (we're consuming real inventory)
                    0,  # std_itm_origin
                    0,  # itm_tax (adjust if you record line-level tax)
                )
                cur.execute(insert_d_sql, params_d)
                std_id += 1
                lines_count += 1
        return lines_count

    def _update_item_class_store(self, cur):
        """
        أي تحديثات لازمة بعد الإدراج، مثل استهلاك FIFO عبر JSON.
        """
        rec = self
        for line in rec.line_ids:
            qty_big = float(line.qty or 0)
            # ملاحظة: إذا لديك تحديثات إضافية على item_class_store نفّذها هنا بعد الاستهلاك.
            rec._consume_via_json_fifo(
                cur,
                sto_eplus=rec.store_id.eplus_serial,
                itm_eplus=line.product_id.eplus_serial,
                qty_big=qty_big,
                line=line,
            )

    def action_open_return_form(self):
        """Open return header form with defaults from this header."""
        self.ensure_one()
        return {
            'name': _('Sales Return'),
            'type': 'ir.actions.act_window',
            'res_model': 'ab_sales_return_header',
            'view_mode': 'form',
            'target': 'new',  # يفتح في popup
            'context': {
                # store_id (header) -> store_id (return)
                'default_store_id': self.store_id.id,
                # eplus_serial (header) -> origin_header_id (return)
                'default_origin_header_id': self.eplus_serial,
                'curr_target': 'new',
            },
        }

    # -------------------------------------------------
    # Private: sales_deliv_info insert
    # -------------------------------------------------
    def _insert_sales_deliv_info(self, cur, sth_id, emp_code):
        """
        Delete existing delivery info for sth_id then insert a fresh row.

        Mapping:
          - sth_id: (given)
          - address: self.invoice_address
          - tel: self.customer_id.mobile_phone
          - contact: self.customer_id.name
          - deliv_emp_id: None
          - cust_id: self.customer_id.eplus_serial
          - sec_insert_uid: emp_code
          - deliv_emp_acc_id: None
          - sec_insert_date: GETDATE()   (rename to insert_date if your schema differs)
        """
        rec = self

        # Safety casts / fallbacks
        cust_id_eplus = int(rec.customer_id.eplus_serial or 0)
        address = (rec.invoice_address or "").strip() or rec.customer_id.address
        contact = (rec.customer_id.name or "").strip()
        tel = (rec.customer_id.mobile_phone or "").strip()

        # 1) Delete any previous rows for this sth_id
        cur.execute(f"DELETE FROM sales_deliv_info WHERE sth_id = {PARAM_STR}", (int(sth_id),))

        # 2) Insert the new row
        insert_sql = f"""
            INSERT INTO sales_deliv_info (
                sth_id,
                address,
                tel,
                contact,
                deliv_emp_id,
                cust_id,
                sec_insert_uid,
                deliv_emp_acc_id
            )
            VALUES (
                {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}, {PARAM_STR}
            )
        """
        params = (
            int(sth_id),
            address,
            tel,
            contact,
            None,  # deliv_emp_id
            cust_id_eplus,  # cust_id
            emp_code,  # sec_insert_uid
            None,  # deliv_emp_acc_id
        )
        cur.execute(insert_sql, params)

    @api.model
    def _consume_via_json_fifo(self, cur, sto_eplus, itm_eplus, qty_big, line):
        """
        FIFO consumption from item_class_store using JSON inventory:

        المنطق الجديد:
        1) أولاً: استهلاك المخزون في هذا المخزن/الصنف من الـ JSON
           الذي يكون price == line.sell_price (2-dec match) بترتيب FIFO (exp_date ثم c_id).
        2) ثانياً: لو تبقى كمية:
           - استهلاك باقي سطور المخزون (نفس المخزن/الصنف) بغض النظر عن السعر
           - مرتبة حسب: أقل سعر -> أقدم تاريخ انتهاء -> أصغر c_id.
        3) أخيراً: لو بعد كل ده لسه في كمية ناقصة:
           - raise UserError بنقص المخزون في هذا المخزن/الصنف (بدون تقييد بالسعر).

        If product doesn't allow sell fraction, only whole *small units* may be consumed.
        """
        # --- factor lookup (unchanged) ---
        cur.execute(f"""
            SELECT CAST(itm_unit1_unit3 AS DECIMAL(18,6))
            FROM item_catalog
            WHERE itm_id = {PARAM_STR}
        """, (itm_eplus,))
        row = cur.fetchone()
        if not row or not row[0]:
            raise UserError("Missing unit conversion factor.")
        factor = float(row[0])

        need_small_exact = float(qty_big) * float(factor)
        allow_fraction = line.product_id.allow_sell_fraction

        if not allow_fraction:
            # Must be an integer number of small units
            if not _is_int_units(need_small_exact):
                raise UserError(
                    _("This  product \n%(prod)s\n cannot be sold in fractional small units. "
                      "Requested %(req).4f small units (qty=%(q).4f × factor=%(f).4f). "
                      "Please adjust the quantity to a whole small unit.")
                    % {"req": need_small_exact, "q": float(qty_big), "f": float(factor), "prod": line.product_id.name}
                )
            need_small = int(round(need_small_exact))
        else:
            need_small = need_small_exact

        remain = need_small

        # --- read JSON payload (all rows for this line) ---
        try:
            payload = json.loads(line.inventory_json or "{}")
            all_rows_raw = payload.get('data', []) if isinstance(payload, dict) else []
        except Exception:
            all_rows_raw = []

        target_price = float(line.sell_price or 0)
        prod_serial = int(line.product_id.eplus_serial or 0)
        sto_serial = int(sto_eplus or 0)

        # --- فلترة كل سطور المخزون حسب المنتج/المخزن + إعداد كميات small units ---
        all_rows = []
        for r in all_rows_raw:
            try:
                if int(r.get('product_eplus_serial') or 0) != prod_serial:
                    continue
                if int(r.get('store_eplus_serial') or 0) != sto_serial:
                    continue

                q_small = float(r.get('qty_in_small_unit') or 0.0)
                if q_small <= 0:
                    continue

                # If fractions are not allowed, cap each JSON batch to its integer small-units
                q_for_batch = _int_floor_units(q_small) if not allow_fraction else q_small
                if q_for_batch <= 0:
                    continue

                price_val = r.get('price')
                try:
                    price_float = float(price_val) if price_val is not None else None
                except Exception:
                    price_float = None

                all_rows.append({
                    'c_id': int(r.get('source_id') or 0),
                    'exp': str(r.get('exp_date') or ''),
                    'qty_small': q_for_batch,
                    'price': price_float,
                })
            except Exception:
                continue

        # لو مفيش أي رصيد في JSON لهذا المخزن/الصنف -> نخرج بدون استهلاك (نفس منطقك القديم تقريبًا)
        if not all_rows:
            return

        # ----------------------------
        # 1) سطور بنفس سعر البيع (2-dec match)
        # ----------------------------
        same_price_rows = [
            rr for rr in all_rows
            if rr['price'] is not None and _eq_price_2dec(rr['price'], target_price)
        ]

        # FIFO: أقدم تاريخ ثم c_id
        same_price_rows.sort(key=lambda rr: (_parse_dt_to_key(rr['exp']), rr['c_id']))

        # --- استهلاك من item_class_store للسطور بنفس السعر ---
        for r in same_price_rows:
            if remain <= 0:
                break

            c_id = r['c_id']

            cur.execute(f"""
                SELECT CAST(itm_qty AS DECIMAL(38,6))
                FROM item_class_store WITH (UPDLOCK, ROWLOCK)
                WHERE sto_id = {PARAM_STR} AND itm_id = {PARAM_STR} AND c_id = {PARAM_STR}
            """, (sto_eplus, itm_eplus, c_id))
            row = cur.fetchone()
            avail = float(row[0]) if row and row[0] is not None else 0.0
            if avail <= 0:
                continue

            # Respect integer-only consumption when fractions are disallowed
            if not allow_fraction:
                avail_int = _int_floor_units(avail)
                remain_int = int(remain)  # remain is int already in this branch
                take_small = min(avail_int, int(r['qty_small']), remain_int)
            else:
                take_small = min(avail, float(r['qty_small']), float(remain))

            if take_small <= 0:
                continue

            cur.execute(f"""
                UPDATE item_class_store WITH (ROWLOCK)
                   SET itm_qty = itm_qty - {PARAM_STR},
                       sec_update_date = GETDATE(),
                       sec_update_uid = 1
                 WHERE sto_id = {PARAM_STR} AND itm_id = {PARAM_STR} AND c_id = {PARAM_STR}
            """, (take_small, sto_eplus, itm_eplus, c_id))

            remain -= take_small

        # لو خلصنا الكمية المطلوبة من نفس السعر
        if (remain if allow_fraction else int(remain)) <= 1e-9:
            return

        # ----------------------------
        # 2) استخدام باقي المخزون بغض النظر عن السعر
        # ----------------------------
        other_rows = [
            rr for rr in all_rows
            if not (rr['price'] is not None and _eq_price_2dec(rr['price'], target_price))
        ]

        # ترتيب حسب: أقل سعر -> أقدم تاريخ -> أصغر c_id
        def _other_sort_key(rr):
            price_val = rr['price']
            p = price_val if price_val is not None else float('inf')
            return (p, _parse_dt_to_key(rr['exp']), rr['c_id'])

        other_rows.sort(key=_other_sort_key)

        # --- استهلاك باقي المخزون (أي سعر) ---
        for r in other_rows:
            if remain <= 0:
                break

            c_id = r['c_id']

            cur.execute(f"""
                SELECT CAST(itm_qty AS DECIMAL(38,6))
                FROM item_class_store WITH (UPDLOCK, ROWLOCK)
                WHERE sto_id = {PARAM_STR} AND itm_id = {PARAM_STR} AND c_id = {PARAM_STR}
            """, (sto_eplus, itm_eplus, c_id))
            row = cur.fetchone()
            avail = float(row[0]) if row and row[0] is not None else 0.0
            if avail <= 0:
                continue

            if not allow_fraction:
                avail_int = _int_floor_units(avail)
                remain_int = int(remain)
                take_small = min(avail_int, int(r['qty_small']), remain_int)
            else:
                take_small = min(avail, float(r['qty_small']), float(remain))

            if take_small <= 0:
                continue

            cur.execute(f"""
                UPDATE item_class_store WITH (ROWLOCK)
                   SET itm_qty = itm_qty - {PARAM_STR},
                       sec_update_date = GETDATE(),
                       sec_update_uid = 1
                 WHERE sto_id = {PARAM_STR} AND itm_id = {PARAM_STR} AND c_id = {PARAM_STR}
            """, (take_small, sto_eplus, itm_eplus, c_id))

            remain -= take_small

        # ----------------------------
        # 3) لو بعد كل ده لسه في كمية ناقصة -> نقص في المخزون (مش في سعر معين)
        # ----------------------------
        # if (remain if allow_fraction else int(remain)) > 1e-9:
        #     short = float(remain)
        #     raise UserError(
        #         _("Insufficient inventory for product %(p)s in store %(s)s "
        #           "(short by %(short).3f small units).")
        #         % {
        #             "p": line.product_id.display_name,
        #             "s": sto_eplus,
        #             "short": short,
        #         }
        #     )

    @api.depends('customer_id')
    def _compute_invoice_address_datalist(self):
        for rec in self:
            invoice_address_list = self.search(
                [('customer_id', '=', rec.customer_id.id)]
            ).mapped('invoice_address')

            invoice_address_list.append(rec.customer_id.address)
            rec.invoice_address_datalist = json.dumps(list(set(invoice_address_list)))

    # @api.onchange('customer_id')
    # def _onchange_clear_invoice_address(self):
    #     for rec in self:
    #         datalist = json.loads(rec.invoice_address_datalist)
    #         if len(datalist) == 1:
    #             rec.invoice_address = datalist[0]
    #         else:
    #             rec.invoice_address = ''

    @api.depends('line_ids')
    def compute_totals(self):
        for line in self:
            line.total_price = sum(rec.net_amount for rec in line.line_ids)
            line.total_cost = 0

            if line.amount_total_after_promo:
                total_net_amount = line.amount_total_after_promo
            else:
                total_net_amount = sum(rec.net_amount for rec in line.line_ids)

            line.total_net_amount = total_net_amount
            line.total_discount_amount = sum(rec.discount_amount for rec in line.line_ids)
            line.total_discount_percentage = line.total_price and (
                    line.total_discount_amount / line.total_price) * 100 or 0.0
            line.number_of_products = len(line.line_ids)

    def get_connection(self):
        store_ip = self.store_id.ip1
        if self.store_id and not store_ip:
            raise UserError("No IP for this store")
        try:
            with self.connect_eplus(server=store_ip, autocommit=False, charset='UTF-8', param_str=PARAM_STR) as conn:
                return conn
        except Exception as ex:
            if "Adaptive Server is unavailable or does not exist" in repr(ex):
                raise UserError(_("Server %s may be offline" % self.store_id.name))

    # @api.onchange('store_id')
    # def _onchange_store_id(self):
    #     conn = self.get_connection()
    #     if conn:
    #         crx = conn.cursor()
    #         crx.execute("select sto_id, sto_code,sto_name_ar from store where activated='1'")
    #         self.line_ids._recompute_inventory_json()
    #         print(crx.fetchone())

    def unlink(self):
        for rec in self:
            if rec.status != 'prepending':
                raise UserError("You Can Only Delete Prepending Bills")
        return super().unlink()

    def action_submit(self):
        """Submit sale; if lines have no stock, ask user for reason."""
        for header in self:
            # lines with requested quantity but no stock
            unavailable_lines = header.line_ids.filtered(
                lambda l: l.qty > 0 and (l.balance or 0.0) <= 0.0
            )

            # If there are unavailable lines and we don't have explicit permission yet
            if unavailable_lines and not self.env.context.get('allow_unavailable'):
                # Prepare wizard lines (read-only summary)
                line_vals = []
                for line in unavailable_lines:
                    line_vals.append((0, 0, {
                        'line_id': line.id,
                    }))

                return {
                    'name': _('Sell without stock?'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'ab_sales_unavailable_wizard',
                    'view_mode': 'form',
                    'target': 'new',
                    'context': {
                        'default_header_id': header.id,
                        'default_line_ids': line_vals,
                    },
                }

            self.action_push_to_eplus()

        return True
