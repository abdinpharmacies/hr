# -*- coding: utf-8 -*-

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request


ALLOWED_PRINT_GROUPS = (
    "ab_hr.group_ab_hr_manager",
    "ab_hr.group_ab_hr_co",
    "ab_hr.group_ab_hr_recruiter",
    "ab_hr.group_ab_hr_secretary",
    "ab_hr.group_ab_hr_admin",
)


class AbHrApplicationDirectPrint(http.Controller):

    @http.route('/ab_hr_applicant/application/<int:application_id>/direct_print', type='http', auth='user', methods=['GET'], csrf=False)
    def direct_print_application(self, application_id, **kw):
        if not any(request.env.user.has_group(group_xmlid) for group_xmlid in ALLOWED_PRINT_GROUPS):
            raise AccessError("You do not have access to print applications.")

        application = request.env['ab_hr_application'].browse(application_id)
        if not application.exists():
            return request.not_found()

        application.check_access_rights('read')
        application.check_access_rule('read')

        # Keep applicant access checks on current user, then render with sudo so
        # related readonly records (city, governorate, etc.) do not block printing.
        report_docs = application.sudo().with_context(lang='ar_001', direct_print=True)
        html = request.env['ir.ui.view'].sudo().with_context(direct_print=True)._render_template(
            'ab_hr_applicant.report_ab_hr_application',
            {'docs': report_docs},
        )
        html_body = f"{str(html)}<script>window.addEventListener('load', function () {{ setTimeout(function () {{ window.print(); }}, 250); }});</script>"
        return request.make_response(
            html_body,
            headers=[('Content-Type', 'text/html; charset=utf-8')],
        )
