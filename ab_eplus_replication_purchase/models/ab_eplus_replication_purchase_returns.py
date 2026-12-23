import logging
from datetime import datetime, timedelta
from itertools import chain, groupby

from odoo import models, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tools import split_every

_logger = logging.getLogger(__name__)


class AbPurchaseNoticeLine(models.Model):
    _name = 'ab_purchase_notice_line'
    _inherit = 'ab_purchase_notice_line'

    product_eplus_serial = fields.Integer(related='product_id.eplus_serial', string='Product ePlus Serial')


class ReplicationPurchaseLine(models.AbstractModel):
    _inherit = 'ab_eplus_replication'

    def replicate_purchase_returns(self, replicate_all=False, update_target=None, xrows=10000, commit=False,
                                   where_extra_and="", eplus_serials=None, **kw):
        if update_target:
            return
        last_update_date = None
        if not replicate_all and not eplus_serials:
            line = self._purchase_import_model('ab_purchase_notice_line').search(
                fields.Domain('eplus_serial', '>', 0) & fields.Domain('last_update_date', '!=', False),
                order='last_update_date DESC', limit=1)
            if line.last_update_date:
                last_update_date = line.last_update_date.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        purchase_return_line = self._get_purchase_return_line_from_bconnect(last_update_date, xrows, where_extra_and,
                                                                            eplus_serials=eplus_serials)
        created = 0
        for batch in self._purchase_return_batches(purchase_return_line, 'header_eplus_serial'):
            created += self._start_purchase_returns_repl(batch)
            if commit:
                self.env.cr.commit()
        _logger.info("ePlus linked purchase returns: %s Pending created", created)

    @staticmethod
    def _purchase_return_batches(chunks, serial_field):
        # SQL orders by document serial. Keep a whole document together even
        # when one return spans more than one fetchmany() result.
        groups = groupby(chain.from_iterable(chunks), key=lambda row: row[serial_field])
        yield from split_every(500, ((serial, list(rows)) for serial, rows in groups))

    def _get_purchase_return_line_from_bconnect(self, last_update_date, xrows, where_extra_and="", eplus_serials=None):
        where_condition = self._get_where_condition(last_update_date)

        where_condition += (" and h.bill_status='0' and abs(h.total_bill-h.total_after_back)>1 "
                            " and (main.itm_back_qty > 0 or main.itm_back_bonus > 0) " + where_extra_and)
        if eplus_serials:
            serials_str = ','.join(str(int(serial)) for serial in eplus_serials)
            where_condition += f" and main.serial in ({serials_str}) "

        sql = f"""
         SET TRANSACTION ISOLATION LEVEL SNAPSHOT;
         SELECT main.pth_id as header_eplus_serial
                        ,main.serial as eplus_serial
                        ,COALESCE(h.sec_update_date, h.sec_insert_date) as doc_date
                        ,COALESCE(main.itm_back_qty, 0) - COALESCE(main.itm_back_bonus, 0) as qty
                        ,COALESCE(main.itm_back_bonus, 0) as bonus
                        ,COALESCE(main.sec_update_date, main.sec_insert_date) as last_update_date
                       FROM pur_trans_d main
                       join pur_trans_h h on h.pth_id = main.pth_id 
                       {where_condition}
                       order by h.pth_id, main.serial
                       """
        yield from self._fetch_eplus_data(sql, last_update_date, xrows)

    def _start_purchase_returns_repl(self, invoices):
        serials = {row['eplus_serial'] for _, rows in invoices for row in rows}
        existing = self._purchase_import_lookup('ab_purchase_notice_line', serials)
        original_lines = self._purchase_import_lookup('ab_purchase_line', serials - existing.keys())
        headers = self._purchase_import_lookup('ab_purchase_header', (serial for serial, _ in invoices))
        notices = self._purchase_import_model('ab_purchase_notice_header')
        created = 0
        for header_serial, rows in invoices:
            rows = [row for row in rows if row['eplus_serial'] not in existing and row['qty'] + row['bonus'] > 0]
            if not rows:
                continue
            header = headers.get(header_serial)
            sources = [original_lines.get(row['eplus_serial']) for row in rows]
            if not header or any(not line or line.header_id != header or not line.source_id for line in sources):
                _logger.warning("Deferred ePlus linked return for purchase %s: original purchase lines unavailable",
                                header_serial)
                continue
            try:
                with self.env.cr.savepoint():
                    notices.create({
                        'status': 'pending',
                        'supplier_id': header.supplier_id.id,
                        'doc_date': fields.Date.to_date(rows[0]['doc_date']),
                        'purchase_header_id': header.id,
                        'line_ids': [fields.Command.create({
                            'source_id': line.source_id.id,
                            'qty': row['qty'],
                            'bonus': row['bonus'],
                            'eplus_serial': row['eplus_serial'],
                            'last_update_date': row['last_update_date'],
                        }) for row, line in zip(rows, sources)],
                    })
            except ValidationError as error:
                _logger.warning("Deferred ePlus linked return for purchase %s: %s", header_serial, error)
                continue
            created += 1
        return created

    def replicate_ab_purchase_confirm(self, xrows=10000, start_date=None, end_date=None, eplus_serials=None):
        self = self.with_user(2)
        extra_where = ""
        if eplus_serials:
            eplus_serials_str = ','.join(str(int(serial)) for serial in eplus_serials)
            extra_where += f" and h.pth_id in ({eplus_serials_str}) and h.sec_insert_date > '2024-06-01' "
        else:
            if not start_date:
                start_date = datetime.today() - timedelta(days=15)
            if not end_date:
                end_date = datetime.today()

            if (end_date - start_date).days > 15:
                raise UserError("difference between end date and start date must be less than 15")
            if not ((end_date - start_date).days > 0):
                raise UserError("end date must be greater than start date")

            start_date = start_date.strftime('%Y-%m-%d')
            end_date = end_date.strftime('%Y-%m-%d')
            extra_where += (f" and h.sec_insert_date between '{start_date}' and '{end_date}' "
                            " and h.sec_insert_date>'2024-06-01' ")

        self.replicate_ab_purchase_line(where_extra_and=extra_where, xrows=xrows, replicate_all=True)
        self.replicate_purchase_returns(where_extra_and=extra_where, xrows=xrows, replicate_all=True)
