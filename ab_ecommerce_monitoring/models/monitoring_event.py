import math
import uuid

from odoo import fields, models


class MonitoringEvent(models.Model):
    _name = 'ab_ecommerce_monitoring_event'
    _description = 'Monitoring Event'
    _order = 'occurred_at desc, id desc'
    _rec_name = 'title'
    _check_company_auto = True

    title = fields.Char(required=True, translate=True)
    summary = fields.Text(required=True, translate=True)
    details = fields.Text(translate=True)
    occurred_at = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    kind = fields.Selection([
        ('incident', 'Incident'),
        ('diagnosis', 'Diagnosis'),
        ('protection', 'Traffic protection'),
        ('recovery', 'Service recovery'),
        ('verification', 'Verification'),
        ('note', 'Operator note'),
    ], required=True, default='note', index=True)
    severity = fields.Selection([
        ('info', 'Information'),
        ('success', 'Successful'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ], required=True, default='info')
    hostname = fields.Char(string='Website hostname')
    reference = fields.Char(required=True, default=lambda self: str(uuid.uuid4()), copy=False)
    incident_reference = fields.Char(index=True)
    backup_reference = fields.Char()
    evidence = fields.Json()
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        ondelete='restrict', index=True,
    )

    _reference_unique = models.Constraint(
        'UNIQUE(company_id, reference)', 'The event reference must be unique within its company.',
    )

    def _measurement_summary(self):
        self.ensure_one()
        data = self.evidence if isinstance(self.evidence, dict) else {}

        def number(value):
            return float(value) if type(value) in (int, float) and 0 <= value <= 1e9 and math.isfinite(value) else None

        labels = {
            'english_shop': self.env._('English shop'),
            'arabic_shop': self.env._('Arabic shop'),
            'product': self.env._('Product page'),
        }
        pages = []
        source_pages = data.get('pages', [])
        for page in source_pages[:3] if isinstance(source_pages, list) else []:
            if not isinstance(page, dict) or page.get('name') not in ('english_shop', 'arabic_shop', 'product'):
                continue
            before, after = number(page.get('before')), number(page.get('after'))
            if before is None or after is None:
                continue
            pages.append({
                'label': labels[page['name']], 'before': before, 'after': after,
                'before_width': 100, 'after_width': min(100, max(2, after / before * 100)) if before else 100,
            })
        traffic = data.get('traffic') if isinstance(data.get('traffic'), dict) else {}
        return {
            'pages': pages,
            'traffic': {key: number(traffic.get(key)) for key in (
                'window_seconds', 'blocked', 'rate_limited', 'errors_before', 'errors_after',
            )},
        }
