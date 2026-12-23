import logging

from odoo import fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class ReplicationPurchaseLine(models.AbstractModel):
    _inherit = 'ab_eplus_replication'

    def replicate_purchase_g_returns(self, replicate_all=False, update_target=None, xrows=10000, commit=False,
                                     where_extra_and=''):
        if update_target:
            return
        last_update_date = None
        if not replicate_all:
            line = self._purchase_import_model('ab_purchase_notice_line').search(
                fields.Domain('last_update_date', '!=', False) & fields.Domain('eplus_serial_g_return', '>', 0),
                order='last_update_date DESC', limit=1)
            if line.last_update_date:
                last_update_date = line.last_update_date.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        chunks = self._get_purchase_g_return_line_from_bconnect(last_update_date, xrows, where_extra_and)
        created = 0
        for batch in self._purchase_return_batches(chunks, 'eplus_g_header_serial'):
            created += self._start_purchase_g_returns_repl(batch)
            if commit:
                self.env.cr.commit()
        _logger.info("ePlus general purchase returns: %s Pending created", created)

    def _get_purchase_g_return_line_from_bconnect(self, last_update_date, xrows, where_extra_and):
        where_condition = self._get_where_condition(last_update_date) + " " + where_extra_and
        sql = f"""
        SET TRANSACTION ISOLATION LEVEL SNAPSHOT;
        SELECT h.ibh_id as eplus_g_header_serial
                        ,h.ibh_ven_id as supplier_eplus_serial
                        ,h.sec_insert_date as doc_date
                        ,h.ibh_ven_back_conf as eplus_return_number
                        ,h.ibh_back_reason as eplus_is_exp
                        ,main.ibd_id as eplus_serial_g_return
                        ,main.ibd_itm_id as product_eplus_serial
                        ,main.ibd_qty as qty
                        ,main.ibd_pharm_price+main.ibd_tax_price as purchase_price
                        ,IIF(main.sec_update_date is NULL,main.sec_insert_date,main.sec_update_date) as last_update_date
                       FROM item_back_d main
                       join item_back_h h on h.ibh_id = main.ibd_ibh_id
                       {where_condition}
                       order by h.ibh_id, main.ibd_id
                       """
        yield from self._fetch_eplus_data(sql, last_update_date, xrows)

    def _start_purchase_g_returns_repl(self, invoices):
        existing_headers = self._purchase_import_lookup(
            'ab_purchase_notice_header', (serial for serial, _ in invoices), 'eplus_g_header_serial')
        invoices = [(serial, rows) for serial, rows in invoices if serial not in existing_headers]
        existing_lines = self._purchase_import_lookup(
            'ab_purchase_notice_line', (row['eplus_serial_g_return'] for _, rows in invoices for row in rows),
            'eplus_serial_g_return')
        suppliers = self._purchase_import_lookup('ab_supplier', (rows[0]['supplier_eplus_serial'] for _, rows in invoices))
        products = self._purchase_import_lookup('ab_product', (
            row['product_eplus_serial'] for _, rows in invoices for row in rows))
        notices = self._purchase_import_model('ab_purchase_notice_header')
        created = 0
        for serial, rows in invoices:
            if any(row['eplus_serial_g_return'] in existing_lines for row in rows):
                # Older notices may only have the external line references.
                continue
            first = rows[0]
            supplier = suppliers.get(first['supplier_eplus_serial'])
            if not supplier:
                _logger.warning("Deferred ePlus general return %s: supplier %s unavailable",
                                serial, first['supplier_eplus_serial'])
                continue

            # ePlus supplies an item reference but not the original Odoo batch.
            # Keep the source values for review and let the operator assign a batch.
            source_details = [f"ibh_id={serial} | ibh_back_reason={first['eplus_is_exp']}"]
            for row in rows:
                product = products.get(row['product_eplus_serial'])
                source_details.append(
                    f"ibd_id={row['eplus_serial_g_return']} | ibd_itm_id={row['product_eplus_serial']}"
                    f" | {product.display_name if product else ''} | ibd_qty={row['qty']}"
                    f" | purchase_price={row['purchase_price']}")
            try:
                with self.env.cr.savepoint():
                    notices.create({
                        'status': 'pending',
                        'supplier_id': supplier.id,
                        'eplus_g_header_serial': serial,
                        'doc_date': fields.Date.to_date(first['doc_date']),
                        'doc_code': '-'.join(str(first['eplus_return_number'] or serial).split()),
                        'description': '\n'.join(source_details),
                        'line_ids': [fields.Command.create({
                            'qty': row['qty'],
                            'eplus_serial_g_return': row['eplus_serial_g_return'],
                            'last_update_date': row['last_update_date'],
                        }) for row in rows],
                    })
            except ValidationError as error:
                _logger.warning("Deferred ePlus general return %s: %s", serial, error)
                continue
            created += 1
        return created

    def update_g_return_headers_and_lines(self):
        lines_chunks = self._get_purchase_g_return_line_from_bconnect(
            None, 1000, where_extra_and=" and main.sec_insert_date>'2024-05-30'")
        notice_lines = self._purchase_import_model('ab_purchase_notice_line')
        for chunk in lines_chunks:
            for line in chunk:
                header = notice_lines.search([
                    ('eplus_serial_g_return', '=', line['eplus_serial_g_return']),
                    ('header_id.eplus_g_header_serial', '=', False),
                    ('header_id.status', '=', 'pending'),
                ], limit=1).header_id
                if header:
                    header.eplus_g_header_serial = line['eplus_g_header_serial']
