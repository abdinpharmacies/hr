"""Reproduce competing config/file writes with real review-database transactions."""
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import api, fields
from odoo.addons.ab_tax_eta_archive.models.eta_policy import UTC, api_stamp, day_bounds


assert env.cr.dbname == 'eta_review_20261125'
day = datetime.now(UTC).date() - timedelta(days=1)
config = env['ab_tax_eta_archive_config'].create({
    'name': 'ETA concurrent file generation fixture', 'start_date': day,
    'archive_timezone': 'UTC', 'safety_delay_hours': 0,
})
exports = env['ab_tax_eta_archive_export']
cron = env.ref('ab_tax_eta_archive.cron_eta_prepare_files')
try:
    env['ab_tax_eta_archive_sync'].create([
        {'config_id': config.id, 'report_date': day, 'kind': kind, 'direction': direction,
         'state': 'done', 'utc_day': True}
        for kind in ('invoice', 'receipt') for direction in ('sent', 'received')])
    stamp = api_stamp(day_bounds(day)[0] + timedelta(hours=1))
    model = env['ab_tax_eta_archive_invoice']
    model.create(dict(model._eta_values({
        'uuid': 'concurrent-file', 'dateTimeIssued': stamp, 'dateTimeReceived': stamp,
        'total': 10,
    }, 'received', config), detail_json='{"taxes":{},"rates":{},"total":10}'))
    env.cr.commit()

    original = type(exports)._ensure_files
    injected = []
    progress = {'receipt': {'last_run': 1, 'date': str(day)}}

    def concurrent_config_update(recordset, connection, report_date, deadline=None):
        if connection.id == config.id and not injected:
            # The scheduler has already read this configuration. Simulate the
            # independent UUID worker committing progress before file creation.
            with recordset.env.registry.cursor() as cr:
                other = api.Environment(cr, recordset.env.uid, {})
                other[config._name].browse(config.id).write({'detail_queue_progress': progress})
            injected.append(True)
        return original(recordset, connection, report_date, deadline=deadline)

    with patch.object(type(exports), '_ensure_files', concurrent_config_update), \
         patch('requests.sessions.Session.request', side_effect=AssertionError('Live HTTP prohibited')):
        cron.method_direct_trigger()
    env.cr.commit()
    env.invalidate_all()
    export = exports._latest_day_files(config, day)['received_invoice']
    assert injected and export.generation_state == 'ready' and export.record_count == 1
    assert config.detail_queue_progress == progress and config.file_scan_date == day
    print('PASS file generation commits despite concurrent configuration progress update')

    export.write({'generation_requested': True, 'source_updated_at': False})
    env.cr.commit()
    with env.registry.cursor() as first_cr:
        first = api.Environment(first_cr, env.uid, {'cron_id': cron.id})
        first_export = first[exports._name].browse(export.id)
        # Fix the first transaction's repeatable-read snapshot before the competing write.
        assert first_export.generation_requested
        with env.registry.cursor() as other_cr:
            competing = api.Environment(other_cr, env.uid, {})
            competing[exports._name].browse(export.id).write({'detail_fetched_rows': 77})
        with patch('requests.sessions.Session.request', side_effect=AssertionError('Live HTTP prohibited')):
            first[exports._name]._cron_prepare_files()
            assert first_export.detail_fetched_rows == 77
            assert first_export.generation_requested, 'The unfinished file must remain queued'
            first[exports._name]._cron_prepare_files()
            assert first_export.generation_state == 'ready'
            assert not first_export.generation_requested
        first_cr.commit()
    print('PASS stale file snapshot defers and recovers without discarding concurrent progress')
finally:
    env.cr.rollback()
    env[config._name].browse(config.id).active = False
    env.cr.commit()
