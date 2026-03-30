from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AbHrJobPost(models.Model):
    _name = 'ab_hr_job_post'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Abdin HR Job Post'
    _order = 'status asc, registration_start desc, sequence asc, id desc'

    name = fields.Char(string='Title', compute='_compute_name', store=True, tracking=True)
    job_id = fields.Many2one('ab_required_job', string='Job', required=True, ondelete='restrict', tracking=True)
    city_id = fields.Many2one('ab_city', string='City', tracking=True)

    registration_start = fields.Datetime(string='Registration Start', required=True, tracking=True)
    registration_end = fields.Datetime(string='Registration End', required=True, tracking=True)

    status = fields.Selection([
        ('upcoming', 'Upcoming'),
        ('available', 'Available'),
        ('ended', 'Ended'),
    ], string='status', compute='_compute_status', store=True, index=True, tracking=True)

    website_published = fields.Boolean(string='Published on Website', default=True, tracking=True)
    description = fields.Html(string='Description', tracking=True)
    sequence = fields.Integer(default=10, tracking=True)
    application_ids = fields.Many2many(
        'ab_hr_application',
        string='Applications',
        compute='_compute_application_ids',
        readonly=True,
    )

    @api.depends('job_id', 'city_id')
    def _compute_name(self):
        for rec in self:
            job_name = rec.job_id.name or 'Job'
            city_name = rec.city_id.name if rec.city_id else ''
            rec.name = f"{job_name} - {city_name}" if city_name else job_name

    @api.depends('registration_start', 'registration_end')
    def _compute_status(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.registration_start and now < rec.registration_start:
                rec.status = 'upcoming'
            elif rec.registration_end and now > rec.registration_end:
                rec.status = 'ended'
            else:
                rec.status = 'available'

    @api.depends('job_id', 'city_id', 'registration_start', 'registration_end')
    def _compute_application_ids(self):
        Application = self.env['ab_hr_application']
        for rec in self:
            if not (rec.job_id and rec.registration_start and rec.registration_end):
                rec.application_ids = Application.browse()
                continue

            domain = [
                ('required_job_id', '=', rec.job_id.id),
                ('city_id', '=', rec.city_id.id if rec.city_id else False),
                ('write_date', '>=', rec.registration_start),
                ('write_date', '<=', rec.registration_end),
            ]
            rec.application_ids = Application.search(domain, order='write_date desc, id desc')
