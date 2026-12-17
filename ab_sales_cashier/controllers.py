from odoo import http
from odoo.http import content_disposition, request


class CashierHandoverReceipt(http.Controller):
    @http.route('/ab_sales_cashier/handover/pdf', type='http', auth='user', methods=['POST'])
    def handover_pdf(self, store_id, session_token, reference, **kwargs):
        receipt = request.env['ab_sales_cashier_api'].cashier_confirm_handover(
            store_id, session_token, reference,
        )
        pdf, _ = request.env['ir.actions.report']._render_qweb_pdf(
            'ab_sales_cashier.action_report_handover_receipt', data={'receipt': receipt},
        )
        return request.make_response(pdf, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition',
             content_disposition(f"Handover-{receipt['store_id']}-{receipt['number']}.pdf")),
            ('Cache-Control', 'no-store'),
        ])
