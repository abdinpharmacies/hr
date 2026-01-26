# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
from datetime import datetime, date
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


ALLOWED_FIELDS = {
    'name', 'national_identity', 'military_status', 'birth_date',
    'governorate_id', 'city_id', 'address', 'religion',
    'mobile', 'telephone', 'email', 'gender', 'qualification',
    'nationality', 'graduate_date', 'marital_status',
    'type_of_form', 'required_job', 'expected_salary',
    'bconnect_experience', 'morning', 'evening', 'after_midnight',
}


class AbHrWebsiteApplication(http.Controller):

    @http.route('/jobs/apply', type='http', auth='user', website=True, csrf=True)
    def apply_form(self, **kw):
        env = request.env
        jobs = env['ab_hr_job'].sudo().search([])
        egypt = env['res.country'].sudo().search([('code', '=', 'EG')], limit=1)
        govs = env['res.country.state'].sudo().search([('country_id', '=', egypt.id)])
        max_birth_date = (date.today() - relativedelta(years=18)).isoformat()
        selected_job_id = False
        if kw.get('job_id'):
            try:
                selected_job_id = int(kw.get('job_id'))
            except Exception:
                selected_job_id = False

        return request.render('ab_hr_applicant.website_apply_form', {
            'jobs': jobs,
            'govs': govs,
            'egypt': egypt,
            'error': kw.get('error'),
            'post': kw,
            'max_birth_date': max_birth_date,
            'selected_job_id': selected_job_id,
        })

    @http.route('/jobs/cities_http', type='http', auth='user', website=True, methods=['GET'])
    def get_cities_http(self, governorate_id=None, **kw):
        try:
            gid = int(governorate_id or 0)
        except Exception:
            gid = 0

        cities = request.env['ab_city'].sudo().search([('state_id', '=', gid)])
        data = [{'id': c.id, 'name': c.name} for c in cities]
        return request.make_json_response(data)

    @http.route('/jobs/apply/submit', type='http', auth='user', methods=['POST'], website=True, csrf=True)
    def apply_submit(self, **post):
        env = request.env

        vals = {}
        for k in ALLOWED_FIELDS:
            if k in post:
                vals[k] = post.get(k)

        int_fields = ['governorate_id', 'city_id', 'nationality', 'required_job', 'expected_salary']
        for f in int_fields:
            if vals.get(f):
                try:
                    vals[f] = int(vals[f])
                except Exception:
                    vals[f] = False

        bool_fields = ['bconnect_experience', 'morning', 'evening', 'after_midnight']
        for f in bool_fields:
            vals[f] = True if post.get(f) in ('on', 'true', 'True', '1') else False

        if not vals.get('nationality'):
            egypt = env['res.country'].sudo().search([('code', '=', 'EG')], limit=1)
            vals['nationality'] = egypt.id if egypt else False

        required_fields = [
            'name', 'national_identity', 'birth_date', 'gender',
            'governorate_id', 'city_id', 'address', 'religion',
            'mobile', 'qualification', 'graduate_date', 'marital_status',
            'type_of_form', 'required_job', 'expected_salary', 'nationality'
        ]
        for rf in required_fields:
            if not vals.get(rf):
                return request.redirect('/jobs/apply?error=Missing%20required%20field:%20' + rf)

        if vals.get('gender') == 'male' and not vals.get('military_status'):
            return request.redirect('/jobs/apply?error=Missing%20required%20field:%20military_status')

        if vals.get('gender') == 'female' and not vals.get('military_status'):
            vals['military_status'] = 'unrequired'

        exp_commands = []
        exp_company = request.httprequest.form.getlist('exp_company[]')
        exp_title = request.httprequest.form.getlist('exp_title[]')
        exp_from = request.httprequest.form.getlist('exp_from[]')
        exp_to = request.httprequest.form.getlist('exp_to[]')
        exp_reason = request.httprequest.form.getlist('exp_reason[]')
        exp_salary = request.httprequest.form.getlist('exp_salary[]')

        for i in range(len(exp_company)):
            if (exp_company[i] or '').strip():
                exp_commands.append((0, 0, {
                    'company_name': exp_company[i],
                    'job_title': exp_title[i] if i < len(exp_title) else False,
                    'starting_date': exp_from[i] if i < len(exp_from) else False,
                    'ending_date': exp_to[i] if i < len(exp_to) else False,
                    'reason_for_leaving': exp_reason[i] if i < len(exp_reason) else False,
                    'salary': exp_salary[i] if i < len(exp_salary) else False,
                }))

        course_commands = []
        c_spec = request.httprequest.form.getlist('course_specialty[]')
        c_org = request.httprequest.form.getlist('course_org[]')
        c_period = request.httprequest.form.getlist('course_period[]')
        c_grade = request.httprequest.form.getlist('course_grade[]')

        for i in range(len(c_spec)):
            if (c_spec[i] or '').strip():
                course_commands.append((0, 0, {
                    'specialty': c_spec[i],
                    'organization': c_org[i] if i < len(c_org) else False,
                    'time_period': c_period[i] if i < len(c_period) else False,
                    'grade': c_grade[i] if i < len(c_grade) else False,
                }))

        vals['experience_ids'] = exp_commands
        vals['trainingcourses_ids'] = course_commands

        Application = env['ab_hr_application'].sudo()
        jobs = env['ab_hr_job'].sudo().search([])

        egypt = env['res.country'].sudo().search([('code', '=', 'EG')], limit=1)
        govs = env['res.country.state'].sudo().search([('country_id', '=', egypt.id)])

        cities = env['ab_city'].sudo().browse()
        if vals.get('governorate_id'):
            cities = env['ab_city'].sudo().search([
                ('state_id', '=', vals.get('governorate_id'))
            ])
        try:

            existing = Application.search([
                ('national_identity', '=', vals.get('national_identity')),
                ('required_job', '=', vals.get('required_job')),
            ], limit=1)

            if existing:
                existing.write(vals)

                existing.experience_ids.unlink()
                if vals.get('experience_ids'):
                    existing.write({'experience_ids': vals['experience_ids']})
                existing.trainingcourses_ids.unlink()
                if vals.get('trainingcourses_ids'):
                    existing.write({'trainingcourses_ids': vals['trainingcourses_ids']})
            else:
                Application.create(vals)
        except ValidationError as e:
            return request.render(
                'ab_hr_applicant.website_apply_form',
                {
                    'error': str(e),
                    'post': post,
                    'jobs': jobs,
                    'govs': govs,
                    'cities': cities,
                    'egypt': egypt,
                }
            )

        return request.redirect('/jobs/apply/thanks')

    @http.route('/jobs/apply/thanks', type='http', auth='user', website=True)
    def apply_thanks(self, **kw):
        return request.render('ab_hr_applicant.website_apply_thanks', {})
