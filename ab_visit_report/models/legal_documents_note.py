from odoo import fields, models


class LegalDocumentsNote(models.Model):
    _name = "ab_visit_report_legal_documents_note"
    _description = "Legal Documents Note"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
