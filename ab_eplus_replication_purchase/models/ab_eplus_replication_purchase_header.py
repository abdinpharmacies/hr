import logging
from collections import defaultdict

from odoo import fields, models
from odoo.exceptions import ValidationError
from odoo.tools import split_every

_logger = logging.getLogger(__name__)
_IMPORT_BATCH_SIZE = 500


class ReplicationPurchase(models.AbstractModel):
    _inherit = 'ab_eplus_replication'

    def replicate_ab_purchase_header(self, replicate_all=False, update_target=None, xrows=10000, commit=False,
                                     where_extra_and="", eplus_serials=None, **kw):
        if update_target:
            return
        last_update_date = None if replicate_all or eplus_serials else self._get_last_update_date(
            model_name='ab_purchase_header')
        purchase = self._get_purchase_from_bconnect(last_update_date, xrows, where_extra_and,
                                                    eplus_serials=eplus_serials)
        # Drain the header query before fetching its details. The ePlus connector
        # reuses one connection and a second query can discard unread rows.
        new_invoices = []
        for chunk in purchase:
            existing = self._purchase_import_lookup('ab_purchase_header', (row['eplus_serial'] for row in chunk))
            new_invoices.extend(row for row in chunk if row['eplus_serial'] not in existing)

        created = 0
        for i, invoices in enumerate(split_every(_IMPORT_BATCH_SIZE, new_invoices), 1):
            created += self._start_purchase_replication(invoices, msg=f"Replicating purchase Part {i}")
            if commit:
                self.env.cr.commit()
        _logger.info("ePlus purchase bills: %s PrePending created, %s deferred", created, len(new_invoices) - created)

    def _get_purchase_from_bconnect(self, last_update_date, xrows, where_extra_and, eplus_serials=None):
        where_condition = self._get_where_condition(last_update_date)
        where_condition += (" and main.bill_status='0' " + where_extra_and)
        if eplus_serials:
            serials_str = ','.join(str(int(serial)) for serial in eplus_serials)
            where_condition += f" and main.pth_id in ({serials_str}) "

        sql = f"""
                SET TRANSACTION ISOLATION LEVEL SNAPSHOT;
                select main.pth_id as eplus_serial,
                       main.ven_bill_no as doc_code,
                       main.sto_id as store_eplus_serial,
                       main.ven_id as supplier_eplus_serial,
                       main.pth_notice as description,
                       -- ((main.total_dis_per/100)*main.total_bill+main.total_des_mon) as total_extra_discount,
                       COALESCE(main.ven_bill_date, main.sec_insert_date) as doc_date,
                       main.total_des_mon as eplus_total_disc_on_inv,
                       (main.total_bill-(main.total_dis_per/100)*main.total_bill-main.total_des_mon) as net_invoice,
                       sum(d.qnty * d.itm_tax_price + d.bonus * d.itm_tax_price) as net_tax,
                       IIF(main.sec_update_date is NULL,main.sec_insert_date,main.sec_update_date) as last_update_date
                       from pur_trans_h main
                       join pur_trans_d d on d.pth_id = main.pth_id
                       {where_condition}
                       group by main.pth_id,main.ven_bill_no,main.sto_id,main.ven_id,main.pth_notice,main.
                                ven_bill_date,main.total_bill,main.total_dis_per,main.total_des_mon,
                                main.sec_update_date, main.sec_insert_date
                       order by last_update_date
                       """
        yield from self._fetch_eplus_data(sql, last_update_date, xrows)

    def _purchase_import_model(self, model_name):
        return self.env[model_name].sudo().with_context(active_test=False, tracking_disable=True)

    def _purchase_import_lookup(self, model_name, serials, field='eplus_serial'):
        serials = {int(serial) for serial in serials if serial}
        if not serials:
            return {}
        model = self._purchase_import_model(model_name)
        return {record[field]: record for record in model.search(fields.Domain(field, 'in', serials))}

    def _start_purchase_replication(self, invoices, msg="Replicating purchase bills"):
        header_serials = [item['eplus_serial'] for item in invoices]
        if not header_serials:
            return 0

        lines_by_header = defaultdict(list)
        for chunk in self._get_purchase_line_from_bconnect(None, 10000, header_serials=header_serials):
            for line in chunk:
                lines_by_header[line['header_eplus_serial']].append(line)

        stores = self._purchase_import_lookup('ab_store', (row['store_eplus_serial'] for row in invoices))
        suppliers = self._purchase_import_lookup('ab_supplier', (row['supplier_eplus_serial'] for row in invoices))
        products = self._purchase_import_lookup('ab_product', (
            line['product_eplus_serial'] for lines in lines_by_header.values() for line in lines))
        existing_lines = self._purchase_import_lookup('ab_purchase_line', (
            line['eplus_serial'] for lines in lines_by_header.values() for line in lines))
        model = self._purchase_import_model('ab_purchase_header')
        created = 0
        for item in self.web_progress_iter(invoices, msg=msg):
            serial = item['eplus_serial']
            store = stores.get(item['store_eplus_serial'])
            supplier = suppliers.get(item['supplier_eplus_serial'])
            lines = lines_by_header[serial]
            missing_products = {line['product_eplus_serial'] for line in lines} - products.keys()
            if not store or not supplier or not lines or missing_products:
                _logger.warning("Deferred ePlus purchase %s: store=%s supplier=%s lines=%s missing products=%s",
                                serial, bool(store), bool(supplier), len(lines), sorted(missing_products, key=str))
                continue
            if any(line['eplus_serial'] in existing_lines for line in lines):
                _logger.warning("Deferred ePlus purchase %s: an original line is attached to another bill", serial)
                continue

            values = {
                "status": "prepending",
                "eplus_serial": serial,
                "doc_code": '-'.join(str(item['doc_code'] or serial).split()) or str(serial),
                "description": item['description'],
                "eplus_total_disc_on_inv": item['eplus_total_disc_on_inv'],
                "store_id": store.id,
                "supplier_id": supplier.id,
                "doc_date": item['doc_date'],
                "net_invoice": item['net_invoice'],
                "net_tax": item['net_tax'],
                "last_update_date": item['last_update_date'],
            }
            try:
                with self.env.cr.savepoint():
                    values['line_ids'] = [
                        fields.Command.create(self._purchase_import_line_values(line, products[line['product_eplus_serial']]))
                        for line in lines
                    ]
                    model.create(values)
            except (ValidationError, ValueError, ArithmeticError) as error:
                _logger.warning("Deferred ePlus purchase %s: %s", serial, error)
                continue
            created += 1
        return created

    def get_actual_computed_diff(self):
        pur = self.env['ab_purchase_header'].search([])
        pur_list = []
        for rec in pur:
            total_cost = rec.total_cost
            net_invoice = rec.net_invoice
            eplus_serial = rec.eplus_serial
            total_tax = rec.total_tax
            net_tax = rec.net_tax
            if abs(total_cost - net_invoice) > 0.9:
                diff_line = (
                    rec.id,
                    eplus_serial,
                    f"line_count: {len(rec.line_ids)}",
                    f"total_cost: {total_cost}",
                    f"net_invoice: {net_invoice}",
                    f"total_tax: {total_tax}",
                    f"net_tax: {net_tax}",
                    f"diff: {total_cost - net_invoice}",
                )
                pur_list.append(diff_line)

    def get_purchase_header(self, eplus_serial, **kw):
        return self._get_or_replicate_record(model_name='ab_purchase_header', eplus_serial=eplus_serial, **kw)
