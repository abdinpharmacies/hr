"""Real targeted upgrade: fail if upgrade invokes the detail-state compute."""
from unittest.mock import patch

from odoo.addons.ab_tax_eta_archive.models import eta_document

assert env.cr.dbname == 'eta_review_20261125'
for kind in ('invoice', 'receipt'):
    assert not env['ab_tax_eta_archive_' + kind]._fields['detail_state'].store

def forbidden_backfill(records):
    raise AssertionError('Upgrade must not recompute archive detail-state badges')

with patch.object(eta_document.EtaInvoice, '_compute_detail_state', forbidden_backfill), \
     patch.object(eta_document.EtaReceipt, '_compute_detail_state', forbidden_backfill), \
     patch('requests.sessions.Session.request', side_effect=AssertionError('Live HTTP prohibited')):
    module = env['ir.module.module'].search([('name', '=', 'ab_tax_eta_archive')])
    module.button_immediate_upgrade()

print('PASS real targeted upgrade without detail-state backfill or outbound HTTP')
