# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class AbHrJobPostWebsite(http.Controller):

    @http.route(['/jobs'], type='http', auth='public', website=True, sitemap=True)
    def job_list(self, **kw):
        job_post_model = request.env['ab_hr_job_post'].sudo()
        search_q = (kw.get('q') or '').strip()
        domain = [
            ('website_published', '=', True),
            ('status', '=', 'available'),
        ]
        if search_q:
            domain.append(('job_id.name', 'ilike', search_q))
        posts = job_post_model.search(domain, order="registration_start desc, sequence asc, id desc")

        return request.render('ab_hr_applicant.ab_hr_job_post_website_list', {
            'posts': posts,
            'search_q': search_q,
        })

    @http.route(['/jobs/apply?<int:post_id>'], type='http', auth='public', website=True, sitemap=False)
    def job_apply(self, post_id, **kw):
        post = request.env['ab_hr_job_post'].sudo().browse(post_id)
        apply_url = f"/jobs/apply_form?post_id={post.id}"
        return request.redirect(apply_url)
