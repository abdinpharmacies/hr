"""Integration checks executed in an isolated Odoo shell; HTTP is always mocked.

See REVIEW.md for invocation. Keep this suite outside the production addon.
"""
import base64
import copy
import io
import json
import time
import unittest
import zipfile
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch, Mock
from uuid import uuid4

import requests
from odoo import fields
from odoo.exceptions import UserError
from odoo.addons.ab_tax_eta_archive.models.eta_policy import (
    UTC, TICK, api_stamp, api_inclusive_end, day_bounds, retrieval_cutoff, split_interval)
from odoo.addons.ab_tax_eta_archive.models.eta_sync import eta_task_lock, EtaRequestDeferred


class EtaArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert env.cr.dbname in ('eta_review_20261125', 'eta_review_20261202',
                                'eta_review_clean_20261202'), \
            'Use an isolated review database only'
        cls.env = env  # supplied by odoo-bin shell
        cls.sync = env['ab_tax_eta_archive_sync']
        cls.exports = env['ab_tax_eta_archive_export']
        cls.configs = env['ab_tax_eta_archive_config']
        cls.today = datetime.now(UTC).date()
        progress = env['ir.module.module'].search([('name', '=', 'web_progress')], limit=1)
        installed = bool(progress and progress.state == 'installed')
        if env.cr.dbname == 'eta_review_clean_20261202':
            assert not installed
        print('DATABASE', env.cr.dbname, 'web_progress installed:', installed)

    def setUp(self):
        self.savepoint = self.env.cr.savepoint()
        self.savepoint.__enter__()
        self.config = self.configs.create({'name': 'ETA isolated test',
            'start_date': self.today - timedelta(days=90), 'safety_delay_hours': 0,
            'archive_timezone': 'UTC',
            'invoice_client_id': 'qa-erp-' + uuid4().hex, 'invoice_client_secret': 'synthetic'})
        self.auth = patch.object(type(self.config), '_eta_auth_headers',
                                 return_value=('https://eta.invalid', {'Authorization': 'test'}))
        self.auth.start()
        self.network = patch('requests.sessions.Session.request',
                             side_effect=AssertionError('Unmocked outbound HTTP is forbidden'))
        self.network.start()

    def tearDown(self):
        self.network.stop()
        self.auth.stop()
        # Every test fixture is rolled back. Nothing is deleted from an archive.
        self.savepoint.__exit__(RuntimeError, RuntimeError('test rollback'), None)

    def run_day(self, kind='invoice', age=3, direction='sent'):
        return self.sync.create({'config_id': self.config.id, 'report_date': self.today-timedelta(days=age),
                                 'kind': kind, 'direction': direction, 'utc_day': True})

    def finish_empty_hours(self, run):
        page = self.receipt_page([], 0) if run.kind == 'receipt' else self.invoice_page([])
        with patch.object(type(run), '_request', return_value=page):
            for _ in range(25):
                if run.state == 'done':
                    return
                self.assertTrue(run._attempt())
        self.assertEqual(run.state, 'done')

    def first_package(self, run):
        parts = run.package_ids.sorted('start_at')
        parts[1:].write({'imported': True, 'state': 'done'})
        return parts[:1]

    def item(self, run, number, stamp=None):
        stamp = stamp or api_stamp(day_bounds(run.report_date)[0] + timedelta(minutes=10))
        return {'uuid': str(number), 'dateTimeIssued': stamp, 'dateTimeReceived': stamp,
                'currency': 'EGP', 'total': 10, 'totalAmount': 10, 'receiptNumber': str(number)}

    def invoice_page(self, items, token='EndofResultSet'):
        return {'result': items, 'metadata': {'continuationToken': token}}

    def receipt_page(self, items, total, total_pages=None):
        metadata = {'totalCount': total}
        if total_pages is not None:
            metadata['totalPages'] = total_pages
        return {'receipts': items, 'metadata': metadata}

    def test_invoice_partial_failure_resume_and_idempotency(self):
        run = self.run_day()
        first = self.invoice_page([self.item(run, 1)], 'next')
        last = self.invoice_page([self.item(run, 2)])
        with patch.object(type(run), '_request', side_effect=[first, UserError('transient'), last]) as request:
            self.assertTrue(run._attempt())
            self.assertEqual(run.state, 'partial')
            checkpoint = copy.deepcopy(run.checkpoint)
            self.assertFalse(run._attempt())
            self.assertEqual(run.checkpoint, checkpoint)
            self.assertEqual(run.item_count, 1)
            self.assertIn('transient', run.last_error)
            self.assertTrue(run._attempt())
            self.assertEqual(request.call_args.kwargs['params']['continuationToken'], 'next')
        self.finish_empty_hours(run)
        self.assertEqual(run.state, 'done')
        self.assertEqual(run.item_count, 2)
        self.assertTrue(run.completed_at)
        with patch.object(type(run), '_request', side_effect=[first, last]):
            run._attempt(); run._attempt()
        self.assertEqual(run.item_count, 2)

    def test_invoice_more_than_twenty_pages_no_restarts(self):
        run = self.run_day()
        pages = [self.invoice_page([self.item(run, n)], str(n+1)) for n in range(24)]
        pages.append(self.invoice_page([self.item(run, 24)]))
        with patch.object(type(run), '_request', side_effect=pages) as request:
            for _ in pages:
                run._attempt()
        self.assertEqual(request.call_count, 25)
        self.finish_empty_hours(run)
        self.assertEqual(run.state, 'done')
        self.assertEqual(run.item_count, 25)

    def test_manual_full_receipt_day_replays_and_adds_missing_uuid(self):
        run = self.run_day('receipt')
        first, extra = self.item(run, 'existing'), self.item(run, 'missing')
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([first], 2), self.receipt_page([first, extra], 2)]):
            run._attempt()
            previous = copy.deepcopy(run.checkpoint)
            run.action_fetch_day_again()
            self.assertEqual(run.checkpoint['previous'], previous)
            run.action_fetch_day_again()
            self.assertEqual(run.checkpoint['previous'], previous)
            run._attempt()
        self.finish_empty_hours(run)
        self.assertEqual((run.state, run.item_count), ('done', 2))

    def test_manual_search_retains_saved_receipts_and_details_after_failure(self):
        run = self.run_day('receipt')
        model = self.env['ab_tax_eta_archive_receipt']
        original = dict(self.item(run, 'existing'), issuerName='Archived issuer')
        absent = self.item(run, 'absent-from-replay')
        saved = model.create([model._eta_values(item, 'sent', self.config)
                              for item in (original, absent)])
        saved.write({'detail_json': '{"total":10,"taxes":{}}',
                     'detail_raw_json': '{"receipt":{"totalAmount":10}}'})
        columns = ['raw_json', 'detail_json', 'detail_raw_json', 'issuer_name', 'write_date']
        before = saved.read(columns)
        run.action_fetch_day_again()
        pages = [self.receipt_page([self.item(run, 'existing')], 2),
                 UserError('temporary failure'), self.receipt_page([self.item(run, 'new')], 2)]
        with patch.object(type(run), '_request', side_effect=pages) as request:
            self.assertTrue(run._attempt())
            checkpoint = copy.deepcopy(run.checkpoint)
            self.assertFalse(run._attempt())
            run.action_fetch_day_again()
            self.assertEqual(run.checkpoint, checkpoint)
            self.assertTrue(run._attempt())
        self.assertEqual([c.kwargs['params']['PageNo'] for c in request.call_args_list], [1, 2, 2])
        self.assertEqual(saved.read(columns), before)
        self.finish_empty_hours(run)
        self.assertEqual((run.state, run.item_count), ('done', 3))

    def test_manual_receipt_replay_advances_before_backlog_setup(self):
        self.run_day('receipt', age=14)
        run = self.run_day('receipt', age=12)
        run.action_fetch_day_again()
        with patch.object(type(self.sync), '_ensure_run_days', return_value=False), \
             patch.object(type(self.sync), '_request', return_value=self.receipt_page(
                 [self.item(run, 'priority-receipt')], 1)) as request:
            self.sync._cron_sync('receipt')
        self.assertEqual(request.call_count, 1)
        self.assertEqual((run.state, run.item_count, run.manual_replay_pending), ('partial', 1, True))

    def test_manual_buttons_recount_saved_rows_and_report_page_progress(self):
        run = self.run_day('receipt')
        model = self.env['ab_tax_eta_archive_receipt']
        saved = self.item(run, 'saved')
        model.create([model._eta_values(saved, 'sent', self.config),
                      model._eta_values(saved, 'received', self.config)])
        run.item_count = 19
        action = run.action_fetch_day_again()
        self.assertEqual(run.item_count, 1)
        self.assertIn('Item Count: 1', action['params']['message'])
        items = [saved] + [self.item(run, str(n)) for n in range(300)]
        pages = [self.receipt_page(items[offset:offset + 100], 301, 4)
                 for offset in (0, 100, 200, 300)] + [self.receipt_page([], 0)] * 2
        with patch.object(type(run), '_request', side_effect=pages) as request:
            action = run.action_retry()
            self.assertFalse(request.called)
            self.assertIn('queued', action['params']['message'])
            for _step in range(3):
                self.assertTrue(run._attempt())
            self.assertEqual(run.item_count, 300)
            run.action_retry()
            self.assertEqual(request.call_count, 3)
            self.assertTrue(run._attempt())
        self.finish_empty_hours(run)
        self.assertEqual((run.item_count, run.state), (301, 'done'))

    def test_upgraded_partial_day_fills_early_and_late_gaps_in_its_own_segments(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        missing_early = self.item(run, 'early', api_stamp(start))
        original = self.item(run, 'existing', api_stamp(start))
        missing_late = self.item(run, 'late', api_stamp(end - TICK))
        model = self.env['ab_tax_eta_archive_receipt']
        row = model.create(model._eta_values(original, 'sent', self.config))
        row.detail_json = '{"total":10,"taxes":{}}'
        run._record_receipt_segment_done(start, start + timedelta(hours=1) - TICK, 1, False, False)
        old = run.segment_ids
        run.write({'state': 'partial', 'last_run_at': fields.Datetime.now(),
                   'checkpoint': {'covered_until': api_stamp(start + timedelta(hours=2))}})
        ranges = []

        def search_page(method, url, **kwargs):
            params = kwargs['params']
            left = datetime.fromisoformat(params['DateTimeReceivedFrom'].replace('Z', '+00:00'))
            right = min(left + timedelta(hours=1), end)
            self.assertEqual(params['DateTimeReceivedTo'], api_inclusive_end(right - TICK))
            ranges.append(left)
            items = ([original, missing_early] if left == start else
                     [missing_late] if right == end else [])
            return self.receipt_page(items, len(items))

        with patch.object(type(run), '_request', side_effect=search_page):
            for hour in range(int((end - start).total_seconds() // 3600)):
                self.assertNotEqual(run.state, 'done')
                self.assertTrue(run._attempt())
                self.assertEqual(ranges[-1], start + timedelta(hours=hour))
        self.assertEqual((run.state, run.item_count), ('done', 3))
        self.assertEqual(row.detail_json, '{"total":10,"taxes":{}}')
        self.assertNotIn(old, run.segment_ids)
        self.assertIn(old, run.segment_history_ids)
        self.assertEqual(len(run.segment_ids), len(ranges))

    def test_receipt_pages_resume_without_probe(self):
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([self.item(run, 1), self.item(run, 2)], 3),
                UserError('unavailable'), self.receipt_page([self.item(run, 3)], 3)]) as request:
            run._attempt()
            self.assertEqual(run.state, 'partial')
            run._attempt(); run._attempt()
            self.assertEqual(request.call_args.kwargs['params']['PageNo'], 2)
        self.finish_empty_hours(run)
        self.assertEqual(run.state, 'done')
        self.assertEqual(run.item_count, 3)

    def test_receipt_count_change_never_done(self):
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([self.item(run, 1)], 2),
                self.receipt_page([self.item(run, 2)], 3)]):
            run._attempt(); run._attempt()
        self.assertEqual(run.state, 'partial')
        self.assertEqual(run.item_count, 1)
        self.assertFalse(run.error_message)
        self.assertIn('count changed', run.last_error)
        self.assertEqual(len(run.checkpoint['windows']), 25)
        parent = run.checkpoint['repartitions'][0]['checkpoint']
        self.assertEqual((parent['page'], parent['count'], parent['total']), (2, 1, 2))

    def test_receipt_legacy_page_31_checkpoint_repartitions_before_request(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        run.checkpoint = {'hourly': True, 'basis': 'received', 'covered_until': api_stamp(start), 'windows': [{
            'start': api_stamp(start), 'end': api_stamp(end - TICK),
            'page': 31, 'count': 2929, 'total': 2941, 'size': 100,
        }]}
        self.env['ab_tax_eta_archive_receipt'].create({
            'config_id': self.config.id, 'uuid': 'page-31-existing-row', 'direction': 'sent',
            'received_at': start.replace(tzinfo=None), 'report_date': run.report_date,
        })
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([], 0), self.receipt_page([], 0)]) as request:
            run._attempt()
            parent = copy.deepcopy(run.checkpoint['repartitions'][0]['checkpoint'])
            run._attempt()
            self.assertEqual(run.item_count, 1)
            run._attempt()
        self.assertEqual(request.call_count, 2)
        self.assertEqual(run.state, 'done')
        self.assertFalse(run.checkpoint)
        self.assertTrue(run.completed_at)
        self.assertFalse(run.error_message)
        self.assertEqual(run.item_count, 1)
        self.assertEqual(self.env['ab_tax_eta_archive_receipt'].search_count([
            ('config_id', '=', self.config.id), ('uuid', '=', 'page-31-existing-row')]), 1)
        self.assertEqual((parent['page'], parent['count'], parent['total']), (31, 2929, 2941))
        self.assertIn('passed the reported final page', run.last_error)

    def test_receipt_page_31_without_legacy_totals_recovers_and_keeps_diagnostic(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaHttpError
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        run.checkpoint = {'hourly': True, 'basis': 'received', 'covered_until': api_stamp(start), 'windows': [{
            'start': api_stamp(start), 'end': api_stamp(end - TICK),
            'page': 31, 'count': 2929, 'size': 100,
        }]}
        self.env['ab_tax_eta_archive_receipt'].create({
            'config_id': self.config.id, 'uuid': 'legacy-page-31-row', 'direction': 'sent',
            'received_at': start.replace(tzinfo=None), 'report_date': run.report_date,
        })
        diagnostic = 'ETA request failed (HTTP 400): GET eta.invalid/search (correlationId: qa-123)'
        with patch.object(type(run), '_request', side_effect=[
                EtaHttpError(diagnostic, 400), self.receipt_page([], 0),
                self.receipt_page([], 0)]) as request:
            run._attempt()
            parent = copy.deepcopy(run.checkpoint['repartitions'][0]['checkpoint'])
            self.assertIn('correlationId: qa-123', run.last_error)
            run._attempt()
            run._attempt()
        self.assertEqual(request.call_count, 3)
        self.assertEqual(run.state, 'done')
        self.assertEqual(run.item_count, 1)
        self.assertEqual(self.env['ab_tax_eta_archive_receipt'].search_count([
            ('config_id', '=', self.config.id), ('uuid', '=', 'legacy-page-31-row')]), 1)
        self.assertEqual((parent['page'], parent['count']), (31, 2929))

    def test_short_final_receipt_page_never_marks_range_complete(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        run.checkpoint = {'hourly': True, 'basis': 'received', 'covered_until': api_stamp(start), 'windows': [{
            'start': api_stamp(start), 'end': api_stamp(end - TICK),
            'page': 2, 'count': 10, 'total': 15, 'size': 10, 'total_pages': 2,
        }]}
        with patch.object(type(run), '_request', return_value=self.receipt_page(
                [self.item(run, 'short-final')], 15, total_pages=2)):
            run._attempt()
        self.assertEqual(run.state, 'partial')
        self.assertFalse(run.completed_at)
        self.assertEqual(len(run.checkpoint['windows']), 2)
        self.assertIn('reported final page', run.last_error)

    def test_receipt_http_400_on_first_page_stays_visible(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaHttpError
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', side_effect=EtaHttpError('bad search parameters', 400)):
            run._attempt()
        self.assertEqual(run.state, 'error')
        self.assertIn('bad search parameters', run.error_message)

    def test_duplicate_receipt_page_rolls_back(self):
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([self.item(run, 1)], 2),
                self.receipt_page([self.item(run, 1)], 2)]):
            run._attempt(); run._attempt()
        self.assertNotEqual(run.state, 'done')
        self.assertEqual(run.item_count, 1)
        self.assertEqual(len(run.checkpoint['windows']), 25)

    def test_changed_receipt_count_recovers_without_losing_saved_rows(self):
        run = self.run_day('receipt')
        first = self.item(run, 'already-saved')
        new_left = self.item(run, 'late-left')
        new_right = self.item(run, 'late-right',
                              api_stamp(day_bounds(run.report_date)[0] + timedelta(minutes=45)))
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([first], 2), self.receipt_page([new_left], 3),
                self.receipt_page([first, new_left], 2), self.receipt_page([new_right], 1)]):
            run._attempt()
            original = self.env['ab_tax_eta_archive_receipt'].search([
                ('config_id', '=', self.config.id), ('uuid', '=', 'already-saved')])
            run._attempt()
            self.assertEqual(run.state, 'partial')
            self.assertFalse(run.completed_at)
            run._attempt()
            self.assertEqual(run.state, 'partial')
            run._attempt()
        self.finish_empty_hours(run)
        self.assertEqual((run.state, run.item_count), ('done', 3))
        self.assertEqual(original.id, self.env['ab_tax_eta_archive_receipt'].search([
            ('config_id', '=', self.config.id), ('uuid', '=', 'already-saved')]).id)

    def test_receipt_repartition_preserves_other_windows_and_coverage(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        middle = start + timedelta(hours=12)
        later = {'start': api_stamp(middle), 'end': api_stamp(end - TICK)}
        run.checkpoint = {'hourly': True, 'basis': 'received', 'covered_until': api_stamp(start), 'windows': [
            {'start': api_stamp(start), 'end': api_stamp(middle - TICK),
             'page': 2, 'count': 100, 'total': 200}, later]}
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 201)):
            run._attempt()
        self.assertEqual(run.checkpoint['covered_until'], api_stamp(start))
        self.assertEqual(run.checkpoint['windows'][-1], later)
        self.assertEqual(len(run.checkpoint['windows']), 3)
        a, b, _later = run.checkpoint['windows']
        self.assertEqual(datetime.fromisoformat(a['end'].replace('Z', '+00:00')) + TICK,
                         datetime.fromisoformat(b['start'].replace('Z', '+00:00')))

    def test_receipt_no_results_on_page_two_repartitions_instead_of_completing(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaSearchNoResult
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([self.item(run, 'saved')], 2), EtaSearchNoResult()]):
            run._attempt(); run._attempt()
        self.assertEqual((run.state, run.item_count), ('partial', 1))
        self.assertEqual(len(run.checkpoint['windows']), 25)
        self.assertFalse(run.completed_at)

    def test_inconsistent_millisecond_restarts_pagination_after_backoff(self):
        run = self.run_day('receipt')
        stamp = api_stamp(day_bounds(run.report_date)[0])
        original = {'hourly': True, 'basis': 'received', 'windows': [
            {'start': stamp, 'end': stamp, 'page': 2, 'count': 1, 'total': 2}]}
        run.checkpoint = original
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 3)):
            self.assertTrue(run._attempt())
        self.assertEqual(run.checkpoint['windows'], [{'start': stamp, 'end': stamp}])
        self.assertGreater(run.next_attempt_at, fields.Datetime.now())
        self.assertNotEqual(run.state, 'done')
        run.next_attempt_at = False
        with patch.object(type(run), '_request', return_value=self.receipt_page(
                [self.item(run, n, stamp) for n in range(3)], 3)) as request:
            self.assertTrue(run._attempt())
        self.assertEqual(request.call_args.kwargs['params']['PageNo'], 1)
        self.assertEqual(run.item_count, 3)

    def test_count_change_after_whole_second_replay(self):
        run = self.run_day('receipt')
        day = run.report_date.isoformat()
        left, right = day + 'T14:58:07.500Z', day + 'T15:03:44.999Z'
        run.checkpoint = {'hourly': True, 'windows': [{'start': left, 'end': right, 'whole_seconds': True,
                                      'page': 2, 'count': 100, 'total': 150}]}
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 151)):
            self.assertTrue(run._attempt())
        first, second = run.checkpoint['windows']
        self.assertTrue(first['whole_seconds'] and second['whole_seconds'])
        self.assertTrue(second['start'].endswith('.000Z'))
        self.assertTrue(first['end'].endswith('.999Z'))
        self.assertEqual((first['start'], second['end']), (left, right))

    def test_early_replay_cooldown_allows_late_receipts_before_closing_day(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        split = start + timedelta(hours=2, minutes=3)
        run.checkpoint = {'hourly': True, 'covered_until': api_stamp(start), 'windows': [
            {'start': api_stamp(start), 'end': api_stamp(split - TICK), 'page': 2,
             'total': 200, 'count': 100, 'replay_unit': 'hour'},
            {'start': api_stamp(split), 'end': api_stamp(end - TICK)}]}
        last = self.item(run, 'late', api_stamp(end - TICK))
        first = self.item(run, 'early', api_stamp(start))
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([], 199), self.receipt_page([last], 1),
                self.receipt_page([first], 1)]) as request:
            self.assertTrue(run._attempt())
            self.assertFalse(run.next_attempt_at)
            self.assertTrue(run._attempt())
            self.assertEqual((run.state, run.item_count), ('partial', 1))
            self.assertEqual(run.checkpoint['covered_until'], api_stamp(start))
            due = fields.Datetime.to_datetime(run.checkpoint['windows'][0]['retry_after'])
            with patch.object(fields.Datetime, 'now', return_value=due + timedelta(seconds=1)):
                self.assertTrue(run._attempt())
            self.assertEqual(request.call_count, 3)
        self.assertEqual((run.state, run.item_count), ('done', 2))

    def test_due_receipt_gap_runs_before_remaining_hour(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        gap = start + timedelta(hours=1, minutes=3, seconds=45)
        following = gap + timedelta(seconds=28)
        run.checkpoint = {'hourly': True, 'windows': [
            {'start': api_stamp(gap), 'end': api_stamp(following - TICK),
             'replay_unit': 'hour', 'page': 2, 'count': 100, 'total': 150},
            {'start': api_stamp(following), 'end': api_stamp(end - TICK)}]}
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([], 151), self.receipt_page([self.item(run, 'gap', api_stamp(gap))], 1),
                self.receipt_page([], 0)]) as request:
            self.assertTrue(run._attempt())
            retry = run.checkpoint['windows'][-1]
            self.assertEqual(retry['replay_unit'], 'minute')
            with patch.object(fields.Datetime, 'now', return_value=fields.Datetime.to_datetime(retry['retry_after'])):
                self.assertTrue(run._attempt())
            params = request.call_args.kwargs['params']
            self.assertEqual(params['DateTimeReceivedFrom'], api_stamp(gap.replace(second=0)))
            self.assertEqual(params['PageNo'], 1)
            self.assertEqual(run.checkpoint['covered_until'], api_stamp(following))
            self.assertTrue(run._attempt())
        self.assertEqual((run.state, run.item_count), ('done', 1))

    def test_last_fifteen_sent_receipt_days_recover_existing_page_two_checkpoints(self):
        model = self.env['ab_tax_eta_archive_receipt']
        for age in range(1, 16):
            run = self.run_day('receipt', age=age)
            start, end = day_bounds(run.report_date)
            old = [self.item(run, f'day-{age}-{n}') for n in range(100)]
            model.create([model._eta_values(item, 'sent', self.config) for item in old])
            run.write({'state': 'partial', 'item_count': 100,
                       'error_message': 'ETA receipt count changed while reading the result pages.',
                       'checkpoint': {'basis': 'received', 'windows': [{
                           'start': api_stamp(start), 'end': api_stamp(end - TICK),
                           'page': 2, 'size': 100, 'count': 100, 'total': 200,
                           'uuids': [item['uuid'] for item in old]}]}})
            late = [self.item(run, f'day-{age}-{n}', api_stamp(start + timedelta(hours=13)))
                    for n in range(100, 201)]
            with patch.object(type(run), '_request', side_effect=[
                    self.receipt_page(old, 100), *[self.receipt_page([], 0)] * 12,
                    self.receipt_page(late[:100], 101), self.receipt_page(late[100:], 101)]):
                for _step in range(15):
                    run._attempt()
            self.finish_empty_hours(run)
            self.assertEqual((run.state, run.item_count), ('done', 201), run.report_date)
        self.assertEqual(model.search_count([('config_id', '=', self.config.id)]), 15 * 201)

    def test_split_window_boundaries_and_independent_progress(self):
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 3000)):
            run._attempt()
        a, b = run.checkpoint['windows'][:2]
        self.assertEqual(datetime.fromisoformat(a['end'].replace('Z','+00:00')) + TICK,
                         datetime.fromisoformat(b['start'].replace('Z','+00:00')))
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 0)):
            run._attempt()
        self.assertEqual(len(run.checkpoint['windows']), 24)
        with patch.object(type(run), '_request', side_effect=UserError('failed right window')):
            run._attempt()
        self.assertEqual(run.checkpoint['windows'][0]['start'], b['start'])
        self.assertEqual(len(run.segment_ids), 1)

    def test_subhour_count_drift_yields_to_later_hours_without_closing_gap(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        gap = start + timedelta(hours=1, minutes=5, seconds=37)
        following = start + timedelta(hours=2)
        run.checkpoint = {'hourly': True, 'planned_until': api_stamp(end),
                          'covered_until': api_stamp(gap), 'windows': [
            {'start': api_stamp(gap), 'end': api_stamp(gap + timedelta(minutes=1) - TICK),
             'page': 2, 'count': 100, 'total': 150},
            {'start': api_stamp(gap + timedelta(minutes=1)), 'end': api_stamp(following - TICK)},
            {'start': api_stamp(following), 'end': api_stamp(end - TICK)}]}
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 151)):
            self.assertTrue(run._attempt())
        self.assertEqual(run.next_receipt_window_at, following.replace(tzinfo=None))
        due = fields.Datetime.now() + timedelta(minutes=6)
        late = self.item(run, 'later', api_stamp(following))
        with patch.object(fields.Datetime, 'now', return_value=due), \
             patch.object(type(run), '_request', return_value=self.receipt_page([late], 1)) as request:
            self.assertTrue(run._attempt())
            self.assertEqual(request.call_args.kwargs['params']['DateTimeReceivedFrom'], api_stamp(following))
        self.assertEqual(run.state, 'partial')
        self.assertEqual(run.checkpoint['covered_until'], api_stamp(gap))
        self.assertEqual(len(run.checkpoint['windows']), 3)
        with patch.object(fields.Datetime, 'now', return_value=due):
            self.finish_empty_hours(run)
        self.assertEqual((run.state, run.item_count), ('done', 1))

    def test_receipt_cron_finishes_two_search_pages_in_one_slice(self):
        run = self.run_day('receipt')
        pages = [self.receipt_page([self.item(run, n) for n in range(100)], 101, 2),
                 self.receipt_page([self.item(run, 100)], 101, 2)] + [self.receipt_page([], 0)] * 23
        with patch.object(type(self.sync), '_ensure_run_days', return_value=True), \
             patch.object(type(self.sync), '_request', side_effect=pages) as request:
            self.sync._cron_sync('receipt')
        self.assertEqual([call.kwargs['params']['PageNo'] for call in request.call_args_list], [1, 2] + [1] * 23)
        self.assertEqual(run.item_count, 101)
        self.assertEqual(run.state, 'done')

    def test_current_day_no_manual_or_scheduled_request(self):
        run = self.run_day(age=0)
        with patch.object(type(run), '_request') as request:
            run.action_retry()
            self.assertFalse(request.called)
        with patch.object(type(self.sync), '_ensure_run_days', return_value=True) as ensure:
            self.sync._cron_sync('invoice')
            self.assertLess(ensure.call_args.args[1], self.today)

    def test_yesterday_receipts_finish_and_generate_excel_without_today(self):
        run = self.run_day('receipt', age=1)
        first = self.receipt_page([self.item(run, 'yesterday')], 1)
        with patch.object(type(run), '_request', return_value=first):
            self.assertTrue(run._attempt())
        self.assertFalse(self.exports._day_complete(self.config, run.report_date, 'receipt', 'sent'))
        self.finish_empty_hours(run)
        row = self.env['ab_tax_eta_archive_receipt'].search([
            ('config_id', '=', self.config.id), ('uuid', '=', 'yesterday')])
        row.detail_json = '{"taxes":{},"total":10}'
        self.exports._ensure_files(self.config, run.report_date)
        report = self.exports._latest_day_files(self.config, run.report_date)['sent_receipt']
        self.assertEqual(report.generation_state, 'ready')
        self.assertEqual(report.checked_through, run.report_date)
        self.assertTrue(report._valid_file_content(1))

    def test_only_one_completed_receipt_day_reopened_per_slice(self):
        runs = self.run_day('receipt', age=3) | self.run_day('receipt', age=4)
        runs.write({'state': 'done', 'last_run_at': fields.Datetime.now() - timedelta(days=2)})
        with patch.object(type(runs), '_ensure_run_days', return_value=True), \
             patch.object(type(runs), '_request', return_value=self.receipt_page([], 0)):
            self.sync._cron_sync('receipt')
        self.assertEqual(len(runs.filtered('search_round')), 1)

    def test_short_callbacks_finish_open_days_before_rechecking_completed_days(self):
        for kind, page in [('receipt', self.receipt_page([], 0)), ('invoice', self.invoice_page([]))]:
            run = self.run_day(kind, age=4)
            old = self.run_day(kind, age=5)
            old.write({'state': 'done', 'last_run_at': fields.Datetime.now() - timedelta(days=2)})
            with patch.object(type(run), '_ensure_run_days', return_value=True), \
                 patch.object(type(run), '_request', return_value=page) as request:
                for _turn in range(12):
                    limit = request.call_count + 2
                    clock = lambda: 0 if request.call_count < limit else 30
                    with patch('odoo.addons.ab_tax_eta_archive.models.eta_retrieval.time.monotonic', clock):
                        self.sync._cron_sync(kind)
                    self.assertEqual(old.state, 'done')
                self.assertEqual(run.state, 'done')
                self.assertEqual(request.call_count, 24)

    def test_exhausted_cron_callback_preserves_pending_work(self):
        for kind in ('receipt', 'invoice'):
            ctx = {'cron_id': 1, 'cron_end_time': time.monotonic() + 2.5}
            with patch.object(type(self.env['ir.cron']), '_commit_progress') as progress, \
                 patch.object(type(self.sync), '_request') as request:
                self.sync.with_context(**ctx)._cron_sync(kind)
                progress.assert_called_once_with(remaining=1)
                progress.reset_mock()
                self.exports.with_context(**ctx)._fetch_details_batch(kind)
                progress.assert_called_once_with(remaining=1)
                request.assert_not_called()

    def test_utc_hourly_counts_do_not_duplicate_split_segments(self):
        run = self.run_day('receipt')
        start, end = day_bounds(run.report_date)
        middle = start + timedelta(minutes=30)
        following = start + timedelta(hours=1)
        run.checkpoint = {'hourly': True, 'planned_until': api_stamp(end), 'windows': [
            {'start': api_stamp(start), 'end': api_stamp(middle - TICK)},
            {'start': api_stamp(middle), 'end': api_stamp(following - TICK)},
            {'start': api_stamp(following), 'end': api_stamp(end - TICK)}]}
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([self.item(run, 'early')], 1),
                self.receipt_page([self.item(run, 'late', api_stamp(middle))], 1)]):
            run._attempt()
            run._attempt()
        hours = run.with_context(tz='Asia/Riyadh').hourly_submissions
        self.assertEqual(hours[0]['start'], start.strftime('%Y-%m-%d %H:%M:%S %z'))
        self.assertEqual(len(hours), len(set(row['start'] for row in hours)))
        self.assertEqual(sum(row['count'] for row in hours), 2)
        self.assertEqual(hours[0]['count'], 2)
        self.assertTrue(hours[0]['checked'])
        self.assertFalse(hours[1]['checked'])
        self.assertEqual(len(run.segment_ids), 2)

    def test_unstable_minute_replay_resumes_exact_ranges_then_generates(self):
        run = self.run_day('receipt', age=1)
        _start, end = day_bounds(run.report_date)
        gap = end - timedelta(minutes=1)
        run.write({'state': 'partial', 'checkpoint': {'hourly': True, 'windows': [
            {'start': api_stamp(gap), 'end': api_stamp(end - TICK), 'replay_unit': 'minute',
             'page': 2, 'count': 100, 'total': 150}]}})
        self.exports._ensure_files(self.config, run.report_date)
        report = self.exports._latest_day_files(self.config, run.report_date)['sent_receipt']
        self.assertEqual(report.generation_state, 'waiting')
        item = self.item(run, 'saved', api_stamp(gap))
        with patch.object(type(run), '_request', side_effect=[
                self.receipt_page([], 151), self.receipt_page([item], 1), self.receipt_page([], 0)]):
            self.assertTrue(run._attempt())
            self.assertEqual(len(run.checkpoint['windows']), 2)
            self.assertTrue(run._attempt())
            self.assertEqual(run.state, 'partial')
            self.assertTrue(run._attempt())
        self.assertEqual(run.state, 'done')
        self.exports._ensure_files(self.config, run.report_date)
        self.assertEqual(report.generation_state, 'details')
        with patch.object(type(run), '_request', return_value={'receipt': {
                'uuid': 'saved', 'seller': {}, 'documentType': {}, 'itemData': [], 'totalAmount': 10}}):
            report.action_fetch_details()
        self.assertEqual(report.generation_state, 'ready')
        self.assertTrue(report._valid_file_content(1))

    def test_cyclic_invoice_token_splits_only_unfinished_hour(self):
        run = self.run_day()
        item = self.item(run, 'invoice')
        with patch.object(type(run), '_request', side_effect=[
                self.invoice_page([item], 'loop'), self.invoice_page([], 'loop'),
                self.invoice_page([item]), self.invoice_page([])]) as request:
            run._attempt()
            run._attempt()
            self.assertEqual(len(run.checkpoint['windows']), 25)
            run._attempt()
            self.assertNotIn('continuationToken', request.call_args.kwargs['params'])
            run._attempt()
        self.finish_empty_hours(run)
        self.assertEqual(run.item_count, 1)

    def test_safety_cutoff_partial_then_resume(self):
        run = self.run_day(age=1)
        start, end = day_bounds(run.report_date)
        with patch.object(type(self.config), '_retrieval_cutoff', return_value=start+timedelta(hours=12)), \
             patch.object(type(run), '_request', return_value=self.invoice_page([])) as request:
            for _ in range(12):
                run._attempt()
            self.assertEqual(request.call_args.kwargs['params']['submissionDateTo'],
                             api_inclusive_end(start+timedelta(hours=12)-TICK))
        self.assertEqual(run.state, 'partial')
        with patch.object(type(self.config), '_retrieval_cutoff', return_value=end), \
             patch.object(type(run), '_request', return_value=self.invoice_page([])) as request:
            run._attempt()
            self.assertEqual(request.call_args.kwargs['params']['submissionDateFrom'],
                             api_stamp(start+timedelta(hours=12)))
        self.finish_empty_hours(run)
        self.assertEqual(run.state, 'done')

    def test_cutoff_utc_delay_dst_and_milliseconds(self):
        now = datetime(2026, 11, 25, 4, tzinfo=timezone.utc)
        self.assertEqual(retrieval_cutoff(12, now), now-timedelta(hours=12))
        self.assertEqual(retrieval_cutoff(0, now), day_bounds(date(2026,11,25))[0])
        self.assertLess(retrieval_cutoff(12, now), day_bounds(date(2026,11,25))[0])
        lengths = [(day_bounds(date(2026,4,day))[1]-day_bounds(date(2026,4,day))[0]).total_seconds()/3600
                   for day in range(23,26)]
        self.assertEqual(lengths, [24, 24, 24])
        start = datetime(2026,1,1,tzinfo=timezone.utc)
        (a,b),(c,d)=split_interval(start,start+timedelta(milliseconds=2))
        self.assertEqual(b+TICK,c)
        self.assertEqual(d,start+timedelta(milliseconds=2))

    def test_archive_timezone_defaults_from_odoo_and_handles_local_midnight(self):
        config = self.configs.with_context(tz='Asia/Riyadh').create({'name': 'Odoo timezone default'})
        self.assertEqual(config.archive_timezone, 'Asia/Riyadh')
        day = date(2026, 12, 18)
        start, end = config.with_context(tz='Africa/Cairo')._day_bounds(day)
        self.assertEqual(start, datetime(2026, 12, 17, 21, tzinfo=UTC))
        self.assertEqual(end, datetime(2026, 12, 18, 21, tzinfo=UTC))
        self.assertEqual(config._local_date(start), day)
        before, after = day_bounds(date(2026, 4, 24), 'Africa/Cairo')
        self.assertEqual(after - before, timedelta(hours=23))
        before, after = day_bounds(date(2026, 10, 29), 'Africa/Cairo')
        self.assertEqual(after - before, timedelta(hours=25))
        now = datetime(2026, 12, 18, 1, tzinfo=UTC)
        self.assertEqual(retrieval_cutoff(0, now, zone='Asia/Riyadh'), start)
        self.assertEqual(retrieval_cutoff(12, now, zone='Asia/Riyadh'), now - timedelta(hours=12))

    def test_local_archive_day_is_used_for_both_search_apis_and_hourly_view(self):
        self.config.archive_timezone = 'Asia/Riyadh'
        for kind in ('invoice', 'receipt'):
            run = self.run_day(kind)
            start, _end = self.config._day_bounds(run.report_date)
            stamp = start + timedelta(minutes=10)
            item = self.item(run, 'local-' + kind, api_stamp(stamp))
            page = self.invoice_page([item]) if kind == 'invoice' else self.receipt_page([item], 1)
            with patch.object(type(run), '_request', return_value=page) as request:
                self.assertTrue(run.with_context(tz='Africa/Cairo')._attempt())
            params = request.call_args.kwargs['params']
            self.assertEqual(params.get('submissionDateFrom') or params.get('DateTimeReceivedFrom'), api_stamp(start))
            self.assertEqual(run.coverage_timezone, 'Asia/Riyadh')
            row = self.env['ab_tax_eta_archive_' + kind].search([('config_id', '=', self.config.id)])
            self.assertEqual(row.issued_at, stamp.replace(tzinfo=None))
            self.assertEqual(row.report_date, run.report_date)
            self.assertEqual(run.hourly_submissions[0]['start'], f'{run.report_date} 00:00:00 +0300')
            self.assertEqual(run.hourly_submissions[0]['count'], 1)

    def test_scheduled_fetch_and_completion_follow_local_midnight(self):
        self.config.archive_timezone = 'Asia/Riyadh'
        day = self.today - timedelta(days=3)
        self.config.invoice_start_date = day
        _start, end = self.config._day_bounds(day)
        now = end + timedelta(minutes=30)
        with patch.object(fields.Datetime, 'now', return_value=now.replace(tzinfo=None)), \
             patch.object(type(self.config), '_retrieval_cutoff', return_value=end), \
             patch.object(type(self.sync), '_request', return_value=self.invoice_page([])):
            self.sync._cron_sync('invoice')
            runs = self.sync.search([('config_id', '=', self.config.id), ('kind', '=', 'invoice')])
            self.assertEqual(len(runs), 2)
            self.assertEqual(set(runs.mapped('report_date')), {day})
            self.assertEqual(set(runs.mapped('state')), {'done'})
            self.assertTrue(self.exports._day_complete(self.config, day, 'invoice', 'sent'))

    def test_timezone_change_rechecks_old_coverage_and_preserves_archived_details(self):
        run = self.run_day('invoice', age=4)
        old_start, old_end = day_bounds(run.report_date)
        item = self.item(run, 'previous-day', api_stamp(old_start - timedelta(hours=2)))
        model = self.env['ab_tax_eta_archive_invoice']
        detail = '{"taxes":{}, "rates":{}, "total":10}'
        row = model.create(dict(model._eta_values(item, 'sent', self.config), detail_json=detail))
        self.assertEqual(row.report_date, run.report_date - timedelta(days=1))
        old_checkpoint = {'hourly': True, 'windows': [{
            'start': api_stamp(old_start), 'end': api_stamp(old_end - TICK), 'token': 'old-token', 'page': 2}]}
        run.write({'state': 'done', 'checkpoint': old_checkpoint})
        self.config.archive_timezone = 'Asia/Riyadh'
        self.assertFalse(run._has_current_coverage())
        self.assertFalse(run.coverage_current)
        dashboard = self.sync.get_dashboard_data(str(run.report_date), str(run.report_date), self.config.id)
        self.assertEqual((dashboard['retrievals']['done'], dashboard['retrievals']['pending']), (0, 1))
        self.assertFalse(self.exports._day_complete(self.config, run.report_date, 'invoice', 'sent'))
        local_start, _end = self.config._day_bounds(run.report_date)
        with patch.object(type(run), '_request', return_value=self.invoice_page([])) as request:
            self.assertTrue(run._attempt())
        self.assertEqual(request.call_args.kwargs['params']['submissionDateFrom'], api_stamp(local_start))
        self.assertNotIn('continuationToken', request.call_args.kwargs['params'])
        self.assertEqual(row.report_date, run.report_date)
        self.assertEqual(row.detail_json, detail)
        self.assertEqual(run.state, 'partial')
        self.assertTrue(run._has_current_coverage())
        self.assertTrue(run.coverage_current)
        self.assertIn('old-token', json.dumps(run.checkpoint['previous']))

    def test_historical_packages_use_archive_timezone_and_keep_old_round(self):
        run = self.run_day('receipt', age=45)
        self.assertTrue(run._attempt())
        old_parts = run.package_ids
        self.config.archive_timezone = 'Asia/Riyadh'
        self.assertTrue(run._attempt())
        fresh = (run.package_ids - old_parts).sorted('start_at')
        start, end = self.config._day_bounds(run.report_date)
        self.assertEqual((fresh[0].start_at, fresh[-1].end_at + TICK),
                         (start.replace(tzinfo=None), end.replace(tzinfo=None)))
        self.assertEqual(len(fresh), 24)
        self.assertEqual(fresh[0].retrieval_round, 2)
        self.assertTrue(old_parts.exists())

    def test_timezone_reclassifies_late_issued_document_without_refetching_details(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_document import update_eta_document
        run = self.run_day('invoice', age=3)
        item = self.item(run, 'late-timezone')
        issue_day = run.report_date - timedelta(days=10)
        item['dateTimeIssued'] = f'{issue_day}T22:00:00Z'
        model = self.env['ab_tax_eta_archive_invoice']
        detail = '{"taxes":{}, "rates":{}, "total":10}'
        row = model.create(dict(model._eta_values(item, 'sent', self.config), detail_json=detail))
        self.config.archive_timezone = 'Asia/Riyadh'
        update_eta_document(row, model._eta_values(item, 'sent', self.config))
        self.assertEqual(row.report_date, issue_day + timedelta(days=1))
        self.assertEqual(row.detail_json, detail)

    def test_excel_dates_follow_archive_timezone(self):
        from openpyxl import load_workbook
        self.config.archive_timezone = 'Asia/Riyadh'
        day = self.today - timedelta(days=3)
        start, _end = self.config._day_bounds(day)
        for kind in ('invoice', 'receipt'):
            run = self.run_day(kind)
            model = self.env['ab_tax_eta_archive_' + kind]
            item = self.item(run, 'local-excel', api_stamp(start + timedelta(hours=1)))
            values = model._eta_values(item, 'sent', self.config)
            model.create(dict(values, detail_json='{"taxes":{}, "rates":{}, "total":10}'))
            report = self.exports._prepare(self.config, day, 'sent_' + kind, kind, 'sent')
            book = load_workbook(io.BytesIO(base64.b64decode(report.file_data)), read_only=True)
            try:
                cells = list(book.active.rows)[1]
                column = 4 if kind == 'receipt' else 5
                self.assertEqual(cells[column].value, datetime.combine(day, datetime.min.time()) + timedelta(hours=1))
                self.assertEqual(cells[column].number_format, 'yyyy-mm-dd hh:mm:ss')
            finally:
                book.close()

    def test_repeated_invoice_uuid_on_next_page_replays_only_affected_slot(self):
        run = self.run_day()
        start, _end = day_bounds(run.report_date)
        first = self.item(run, 'already-saved')
        second = self.item(run, 'missing', api_stamp(start + timedelta(minutes=45)))
        pages = [self.invoice_page([first], 'next'), self.invoice_page([first]),
                 self.invoice_page([first]), self.invoice_page([second])]
        with patch.object(type(run), '_request', side_effect=pages) as request:
            for page in pages:
                self.assertTrue(run._attempt())
        self.assertEqual(run.item_count, 2)
        self.assertEqual(run.state, 'partial')
        self.assertNotIn('continuationToken', request.call_args_list[2].kwargs['params'])
        self.assertEqual(run.checkpoint['covered_until'], api_stamp(start + timedelta(hours=1)))

    def test_invoice_search_and_source_document_preserve_five_decimals(self):
        run = self.run_day()
        summary = dict(self.item(run, 'invoice-uuid'), total=123.45678, internalId='INV-1')
        with patch.object(type(run), '_request', return_value=self.invoice_page([summary])) as request:
            self.assertTrue(run._attempt())
        self.assertTrue(request.call_args.args[1].endswith('/api/v1.0/documents/search'))
        body = {'issuer': {}, 'receiver': {}, 'invoiceLines': [
            {'unitValue': {'currencySold': 'USD'}}], 'totalAmount': 123.45678,
            'taxTotals': [{'taxType': 'T1', 'amount': 1.23456}]}
        source = {'uuid': 'invoice-uuid', 'document': json.dumps(body)}
        with patch.object(type(run), '_request', return_value=source) as request:
            self.assertEqual(self.exports._enrich_details(
                self.config, 'invoice', run.report_date, 'sent'), 1)
        self.assertTrue(request.call_args.args[1].endswith('/api/v1.0/documents/invoice-uuid/raw'))
        row = self.env['ab_tax_eta_archive_invoice'].search([('config_id', '=', self.config.id)])
        self.env.invalidate_all()
        self.assertEqual((row.total, row.detail_total, row.detail_currency, row.vat_amount),
                         (123.45678, 123.45678, 'EGP', 1.23456))
        self.assertEqual(json.loads(row.detail_raw_json), source)

    def test_received_xml_invoice_recovers_failed_details_and_generates_excel(self):
        from openpyxl import load_workbook
        day = self.ready_day()
        row = self.detail_row(day, 'xml-invoice', kind='invoice', direction='received',
                              error='ETA invoice: document contains invalid JSON text')
        source = {'uuid': row.uuid, 'longId': 'shared-id', 'document': '\ufeff' + '''
            <?xml version="1.0" encoding="UTF-16"?>
            <Document xmlns="urn:eta:invoice">
                <Issuer><Name>Supplier</Name><Address><BuildingNumber>17</BuildingNumber>
                    <Street>Main Street</Street><Country>EG</Country></Address></Issuer>
                <Receiver><Name>Buyer</Name></Receiver>
                <DocumentTypeVersion>1.0</DocumentTypeVersion>
                <InvoiceLines>
                    <InvoiceLine><TaxableItems><TaxableItem><TaxType>T1</TaxType>
                        <Amount>14.12345</Amount><Rate>14</Rate></TaxableItem></TaxableItems></InvoiceLine>
                    <InvoiceLine><TaxableItems><TaxableItem><TaxType>T4</TaxType>
                        <Amount>1.23456</Amount><Rate>1</Rate></TaxableItem></TaxableItems></InvoiceLine>
                </InvoiceLines>
                <TotalSalesAmount>100</TotalSalesAmount><NetAmount>99</NetAmount>
                <TotalDiscountAmount>1</TotalDiscountAmount><ExtraDiscountAmount>0</ExtraDiscountAmount>
                <TaxTotals><TaxTotal><TaxType>T1</TaxType><Amount>14.12345</Amount></TaxTotal>
                    <TaxTotal><TaxType>T4</TaxType><Amount>1.23456</Amount></TaxTotal></TaxTotals>
                <TotalAmount>111.88889</TotalAmount>
                <PurchaseOrderReference>PO-1</PurchaseOrderReference>
                <Delivery><Approach>Ground</Approach></Delivery>
                <Signatures><Signature><SignerName>Test signer</SignerName></Signature></Signatures>
            </Document>'''.strip()}
        # The normal retry queue picks up the previously failed UUID.
        row.detail_attempt_at = fields.Datetime.now() - timedelta(minutes=6)
        with patch.object(type(self.sync), '_request', return_value=source) as request:
            self.assertEqual(self.exports._enrich_details(self.config, 'invoice', day, 'received'), 1)
        self.assertEqual(request.call_count, 1)
        self.assertFalse(row.detail_error)
        self.assertEqual(json.loads(row.detail_raw_json), source)
        detail = json.loads(row.detail_json)
        self.assertEqual(detail['issuer_address'], '17 Main Street EG')
        self.assertEqual(detail['total'], 111.88889)
        self.assertEqual(detail['taxes']['T4'], 1.23456)
        self.assertEqual(detail['rates']['T1'], 14)
        self.assertEqual(detail['purchase_ref'], 'PO-1')
        self.assertEqual(detail['signature'], 'Test signer')
        self.exports._ensure_files(self.config, day)
        export = self.exports._latest_day_files(self.config, day)['received_invoice']
        self.assertEqual((export.generation_state, export.record_count), ('ready', 1))
        workbook = load_workbook(io.BytesIO(base64.b64decode(export.file_data)), read_only=True)
        try:
            cells = list(workbook.active.values)[1]
            self.assertEqual(cells[10], 14.12345)
            self.assertEqual(cells[14], 1.23456)
            self.assertEqual(cells[20], 111.88889)
            self.assertIn(row.uuid, cells)
        finally:
            workbook.close()

    def test_invoice_xml_rejects_malformed_unsafe_and_mismatched_documents(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_export import _detail_values
        valid = ('<document><uuid>expected</uuid><issuer><name>Seller</name></issuer>'
                 '<receiver><name>Buyer</name></receiver>'
                 '<invoiceLines><invoiceLine><description>Item</description></invoiceLine></invoiceLines>'
                 '<taxTotals/><totalAmount>10</totalAmount></document>')
        self.assertEqual(_detail_values({'document': valid}, 'invoice', 'expected')['total'], 10)
        for source in (valid[:-1], valid.replace('expected', 'other'),
                       valid.replace('>10<', '>NaN<'),
                       valid.replace('<taxTotals/>', '<taxTotals>invalid</taxTotals>'),
                       valid.replace('<taxTotals/>', '<taxTotals><invalid/></taxTotals>'),
                       '<!DOCTYPE document [<!ENTITY x "10">]>' + valid.replace('>10<', '>&x;<')):
            with self.subTest(source=source), self.assertRaises(ValueError):
                _detail_values({'document': source}, 'invoice', 'expected')

    def test_missing_search_amount_does_not_create_zero_total(self):
        for kind, key in [('invoice', 'total'), ('receipt', 'totalAmount')]:
            run = self.run_day(kind)
            item = self.item(run, 'missing-amount')
            del item[key]
            page = self.invoice_page([item]) if kind == 'invoice' else self.receipt_page([item], 1)
            with patch.object(type(run), '_request', return_value=page):
                self.assertFalse(run._attempt())
            self.assertEqual(run.item_count, 0)
            self.assertIn('amount', run.error_message)

    def test_reorganized_invoice_day_splits_busy_hour_then_covers_remaining_slots(self):
        run = self.run_day()
        start, end = day_bounds(run.report_date)
        run.write({'state': 'partial', 'checkpoint': {'windows': [{
            'start': api_stamp(start), 'end': api_stamp(end - TICK), 'token': 'obsolete'}]}})
        first = self.item(run, 'first', api_stamp(start))
        last = self.item(run, 'last', api_stamp(start + timedelta(hours=1) - TICK))
        responses = [self.invoice_page([first], 'next'), self.invoice_page([first]),
                     self.invoice_page([last])] + [self.invoice_page([])] * 23
        with patch('odoo.addons.ab_tax_eta_archive.models.eta_retrieval.INVOICE_SEGMENT_ROW_LIMIT', 1), \
             patch.object(type(run), '_request', side_effect=responses) as request:
            for _ in responses:
                self.assertNotEqual(run.state, 'done')
                self.assertTrue(run._attempt())
        queries = [c.kwargs['params'] for c in request.call_args_list]
        self.assertNotIn('continuationToken', queries[0])
        self.assertEqual(queries[0]['submissionDateTo'], api_inclusive_end(start + timedelta(hours=1) - TICK))
        cursor = start
        for query in queries[1:]:
            self.assertEqual(query['submissionDateFrom'], api_stamp(cursor))
            cursor = datetime.fromisoformat(query['submissionDateTo'].replace('Z', '+00:00')) + timedelta(microseconds=1)
        self.assertEqual(cursor, end)
        self.assertEqual((run.state, run.item_count), ('done', 2))

    def test_hourly_slots_remain_utc_across_dst_and_partial_hour_cutoff(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_policy import hourly_intervals
        for report_date in (date(2026, 3, 15), date(2026, 4, 24), date(2026, 10, 29)):
            start, end = day_bounds(report_date)
            slots = list(hourly_intervals(start, end))
            self.assertEqual(len(slots), 24)
            self.assertEqual(api_stamp(start), f'{report_date}T00:00:00.000Z')
            self.assertEqual(api_inclusive_end(slots[-1][1]), f'{report_date}T23:59:59.9999999Z')
            self.assertEqual((slots[0][0], slots[-1][1] + TICK), (start, end))
            for previous, following in zip(slots, slots[1:]):
                self.assertEqual(previous[1] + TICK, following[0])
            resumed = list(hourly_intervals(start + timedelta(minutes=37), end))
            self.assertEqual(resumed[0][1], start + timedelta(hours=1) - TICK)

    def test_march_package_replaces_cairo_window_without_losing_history(self):
        day = date(2026, 3, 15)
        self.config.start_date = day
        run = self.sync.create({'config_id': self.config.id, 'report_date': day, 'kind': 'receipt',
                                'direction': 'sent', 'state': 'partial', 'checkpoint': {'hourly_packages': True}})
        old = self.env['ab_tax_eta_archive_package'].create({
            'sync_id': run.id, 'start_at': datetime(2026, 3, 14, 22), 'end_at': datetime(2026, 3, 14, 23) - TICK,
            'package_id': 'old-package', 'imported': True, 'state': 'done', 'payload_json': '[]'})
        self.assertTrue(run._attempt())
        self.assertTrue(run.utc_day)
        self.assertEqual(old.payload_json, '[]')
        parts = (run.package_ids - old).sorted('start_at')
        self.assertEqual(len(parts), 24)
        self.assertEqual(parts[0].retrieval_round, 2)
        self.assertEqual(parts[0].start_at, datetime(2026, 3, 15))
        self.assertEqual(parts[-1].end_at + TICK, datetime(2026, 3, 16))
        self.assertEqual(run.hourly_submissions[0]['start'], '2026-03-15 00:00:00 +0000')
        self.assertEqual(run.hourly_submissions[-1]['end'], '23:59:59 +0000')
        with patch.object(type(run), '_request', return_value={'packageId': 'fresh'}) as request:
            self.assertTrue(run._attempt())
        query = request.call_args.kwargs['json']['queryParameters']
        self.assertEqual(query['dateFrom'], '2026-03-15T00:00:00.000+00:00')
        self.assertEqual(query['dateTo'], '2026-03-15T00:59:59.9999999Z')
        parts[:-1].write({'state': 'done', 'imported': True})
        with patch.object(type(run), '_request', return_value={'packageId': 'last'}) as request:
            self.assertTrue(run._attempt())
        query = request.call_args.kwargs['json']['queryParameters']
        self.assertEqual(query['dateFrom'], '2026-03-15T23:00:00.000+00:00')
        self.assertEqual(query['dateTo'], '2026-03-15T23:59:59.9999999Z')

    def test_cron_rechecks_completed_non_utc_day_before_refresh(self):
        run = self.run_day('invoice', age=45)
        run.write({'state': 'done', 'utc_day': False, 'last_run_at': fields.Datetime.now()})
        with patch.object(type(run), '_ensure_run_days', return_value=True), \
             patch.object(type(run), '_request', return_value=self.invoice_page([])) as request:
            self.sync._cron_sync('invoice')
        self.assertEqual(request.call_count, 24)
        self.assertTrue(run.utc_day)
        self.assertEqual(run.state, 'done')

    def test_utc_search_restarts_old_tokens_and_rechecks_completed_days(self):
        for kind in ('receipt', 'invoice'):
            run = self.run_day(kind, age=1)
            run.write({'state': 'done', 'utc_day': False, 'last_run_at': fields.Datetime.now()})
            self.assertFalse(self.exports._day_complete(self.config, run.report_date, kind, 'sent'))
            self.assertIn('archive timezone', self.exports._retrieval_reason(self.config, run.report_date, kind, 'sent'))
            start, end = day_bounds(run.report_date)
            run.write({'state': 'partial', 'checkpoint': {'hourly': True, 'windows': [
                {'start': api_stamp(start - timedelta(hours=2)), 'end': api_stamp(start - TICK),
                 'token': 'old', 'page': 2}]}})
            page = self.invoice_page([]) if kind == 'invoice' else self.receipt_page([], 0)
            with patch.object(type(run), '_request', return_value=page) as request:
                self.assertTrue(run._attempt())
                first = request.call_args.kwargs['params']
                self.assertEqual(first.get('submissionDateFrom') or first.get('DateTimeReceivedFrom'), api_stamp(start))
                self.assertEqual(first.get('PageNo', 1), 1)
                self.assertNotIn('continuationToken', first)
                for _hour in range(23):
                    self.assertTrue(run._attempt())
                last = request.call_args.kwargs['params']
                self.assertEqual(last.get('submissionDateTo') or last.get('DateTimeReceivedTo'),
                                 api_inclusive_end(end - TICK))
            self.assertTrue(self.exports._day_complete(self.config, run.report_date, kind, 'sent'))

    def test_excel_utc_issue_boundary_and_existing_details(self):
        from openpyxl import load_workbook
        day = self.ready_day()
        following = day + timedelta(days=1)
        for kind in ('invoice', 'receipt'):
            run = self.sync.search([('config_id', '=', self.config.id), ('kind', '=', kind),
                                    ('direction', '=', 'sent'), ('report_date', '=', day)])
            model = self.env['ab_tax_eta_archive_' + kind]
            item = self.item(run, 'evening', f'{following}T00:05:00Z')
            item['dateTimeIssued'] = f'{following}T01:45:00+02:00'
            vals = model._eta_values(item, 'sent', self.config)
            self.assertEqual(vals['report_date'], day)
            detail = '{"taxes":{}, "rates":{}, "total":10}'
            row = model.create(dict(vals, report_date=following, detail_json=detail))
            other = model.create(dict(vals, report_date=following, direction='received', detail_json=detail))
            run.utc_day = False
            with patch.object(type(run), '_request', return_value=(
                    self.receipt_page([], 0) if kind == 'receipt' else self.invoice_page([]))):
                run._attempt()
            self.finish_empty_hours(run)
            self.assertEqual((row.report_date, row.detail_json), (day, detail))
            self.assertEqual(other.report_date, following)
            self.exports._ensure_files(self.config, day)
            report = self.exports._latest_day_files(self.config, day)['sent_' + kind]
            book = load_workbook(io.BytesIO(base64.b64decode(report.file_data)), read_only=True)
            cells = list(book.active.rows)[1]
            column = 4 if kind == 'receipt' else 5
            self.assertEqual(cells[column].value, datetime.combine(day, datetime.min.time()) + timedelta(hours=23, minutes=45))
            self.assertEqual(cells[column + 1].value, datetime.combine(following, datetime.min.time()) + timedelta(minutes=5))
            self.assertEqual(cells[column].number_format, 'yyyy-mm-dd hh:mm:ss')
            book.close()

    def test_operation_lock_overlap_and_exception_recovery(self):
        run = self.run_day()
        with eta_task_lock(self.env, -run.id) as acquired:
            self.assertTrue(acquired)
            with patch.object(type(run), '_retrieve') as retrieve:
                self.assertFalse(run._attempt())
                self.assertFalse(retrieve.called)
        try:
            with eta_task_lock(self.env, -run.id):
                raise RuntimeError('worker exit')
        except RuntimeError:
            pass
        with eta_task_lock(self.env, -run.id) as acquired:
            self.assertTrue(acquired)

    def test_long_range_creates_daily_windows_beyond_29_days(self):
        self.config.start_date = self.today-timedelta(days=90)
        self.assertTrue(self.sync._ensure_run_days(self.config,self.today-timedelta(days=1),kind='receipt'))
        runs=self.sync.search([('config_id','=',self.config.id)])
        self.assertEqual(len(runs),180)
        historical=runs.sorted('report_date')[0]
        historical._attempt()
        self.assertEqual(historical.state,'partial')
        self.assertEqual(len(historical.package_ids),24)

    def test_independent_start_dates_create_only_configured_stream_days(self):
        legacy_start = self.config.start_date
        self.assertEqual(self.config.invoice_start_date, legacy_start)
        self.assertEqual(self.config.receipt_start_date, legacy_start)
        invoice_start = self.today - timedelta(days=5)
        receipt_start = self.today - timedelta(days=2)
        self.config.invoice_start_date = invoice_start
        self.config.receipt_start_date = receipt_start
        self.assertEqual(self.config._fetch_start_date('invoice'), invoice_start)
        self.assertEqual(self.config._fetch_start_date('receipt'), receipt_start)
        duplicate = self.config.copy({'name': 'Independent range copy'})
        self.assertEqual(duplicate.invoice_start_date, invoice_start)
        self.assertEqual(duplicate.receipt_start_date, receipt_start)
        created = self.configs.create({'name': 'New independent ranges', 'invoice_start_date': invoice_start,
                                       'receipt_start_date': receipt_start})
        self.assertEqual(created.invoice_start_date, invoice_start)
        self.assertEqual(created.receipt_start_date, receipt_start)
        from odoo.exceptions import ValidationError
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.config.receipt_start_date = self.today + timedelta(days=1)

        self.assertTrue(self.sync._ensure_run_days(self.config, self.today - timedelta(days=1)))
        runs = self.sync.search([('config_id', '=', self.config.id)], order='id')
        self.assertEqual(len(runs.filtered(lambda run: run.kind == 'invoice')), 10)
        self.assertEqual(len(runs.filtered(lambda run: run.kind == 'receipt')), 4)
        self.assertEqual(runs.mapped('report_date'), sorted(runs.mapped('report_date'), reverse=True))

        excluded = self.run_day('receipt', age=4)
        with patch.object(type(excluded), '_retrieve') as retrieve:
            self.assertFalse(excluded._attempt())
            retrieve.assert_not_called()
        with self.assertRaises(UserError):
            excluded.action_retry()
        runs.filtered(lambda run: run.kind == 'invoice').write({'state': 'done', 'utc_day': True})
        self.exports._ensure_files(self.config, invoice_start)
        self.assertEqual(set(self.exports._latest_day_files(self.config, invoice_start)),
                         {'sent_invoice', 'received_invoice'})
        self.assertTrue(self.exports._generation_complete(self.config, invoice_start))
        self.assertFalse(self.exports._day_complete(self.config, invoice_start, 'receipt', 'sent'))
        self.detail_row(invoice_start, 'eligible-invoice', kind='invoice')
        self.detail_row(invoice_start, 'excluded-receipt')
        with patch.object(type(self.exports), '_enrich_details', return_value=0) as enrich:
            self.exports._fetch_details_batch('receipt')
            enrich.assert_not_called()
            self.exports._fetch_details_batch('invoice')
            self.assertEqual(enrich.call_args.args[1:3], ('invoice', invoice_start))

    def test_dashboard_counts_missing_runs_using_each_fetch_start_date(self):
        invoice_start = self.today - timedelta(days=5)
        receipt_start = self.today - timedelta(days=2)
        self.config.write({'invoice_start_date': invoice_start, 'receipt_start_date': receipt_start})
        self.run_day('invoice', age=5)
        self.run_day('receipt', age=4)  # Existing row outside the revised receipt range.
        dashboard = self.sync.get_dashboard_data(str(invoice_start), str(self.today - timedelta(days=1)),
                                                 self.config.id)
        self.assertEqual(dashboard['retrievals']['not_started'], 13)
        self.assertEqual(dashboard['retrievals']['pending'], 1)

    def test_receipt_search_uses_descending_pages_and_preserves_legacy_page_order(self):
        run = self.run_day('receipt')
        with patch.object(type(run), '_request', return_value=self.receipt_page([], 0)) as request:
            run._attempt()
        self.assertEqual(request.call_args.kwargs['params']['SortDir'], 'Desc')
        self.assertEqual(request.call_args.kwargs['params']['SortBy'], 'DateTimeReceived')

        start, _end = day_bounds(run.report_date)
        run.checkpoint = {'hourly': True, 'basis': 'received', 'windows': [{
            'start': api_stamp(start), 'end': api_stamp(start + timedelta(hours=1) - TICK),
            'page': 2, 'count': 100, 'total': 101, 'size': 100}]}
        with patch.object(type(run), '_request', return_value=self.receipt_page([self.item(run, 'legacy')], 101)) as request:
            run._attempt()
        self.assertEqual(request.call_args.kwargs['params']['SortDir'], 'Asc')

    def test_package_not_done_until_import_complete(self):
        run=self.run_day('receipt', age=45)
        run._attempt()
        part=self.first_package(run)
        stamp=api_stamp(day_bounds(run.report_date)[0]+timedelta(minutes=10))
        items=[]
        for n in range(201):
            receipt={'uuid':str(n),'dateTimeIssued':stamp,'seller':{},'documentType':{},'itemData':[], 'totalAmount':10}
            items.append({'receipt':receipt,'dateTimeReceived':stamp})
        part.write({'payload_json':json.dumps(items),'full_details':True,'state':'ready'})
        run._attempt()
        self.assertEqual(part.import_offset,200)
        self.assertEqual(part.state,'importing')
        self.assertEqual(run.state,'partial')
        run._attempt()
        self.assertTrue(part.imported)
        self.assertNotEqual(run.state,'done')
        run._attempt()
        self.assertEqual(run.state,'done')
        self.assertEqual(run.item_count,201)

    def test_completed_historical_day_requests_fresh_package_round(self):
        run = self.run_day('receipt', age=45)
        run._attempt()
        original = run.package_ids
        original.write({'imported': True, 'state': 'done', 'payload_json': '[]'})
        run._attempt()
        self.assertEqual(run.state, 'done')
        self.assertTrue(run._attempt())
        self.assertEqual(run.state, 'partial')
        fresh = run.package_ids - original
        self.assertEqual((fresh[0].retrieval_round, fresh[0].start_at, fresh[0].end_at),
                         (2, original[0].start_at, original[0].end_at))
        self.assertEqual(original[0].payload_json, '[]')
        self.assertEqual(len(fresh), 24)
        self.assertFalse(any(fresh.mapped('imported')))

    def test_package_split_and_end_not_extended(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaSearchLimit
        run=self.run_day('receipt',age=45); run._attempt()
        parent=self.first_package(run)
        with patch.object(type(run),'_request',side_effect=EtaSearchLimit()) as request:
            run._attempt()
        query=request.call_args.kwargs['json']['queryParameters']
        self.assertEqual(query['dateTo'],api_inclusive_end(parent.end_at.replace(tzinfo=timezone.utc)))
        children=run.package_ids.filtered(lambda p:p.state!='split' and not p.imported).sorted('start_at')
        self.assertEqual(len(children),2)
        self.assertEqual(children[0].end_at+TICK,children[1].start_at)

    def test_package_204_defers_polling_and_reuses_session(self):
        run=self.run_day('receipt',age=45); run._attempt()
        part = self.first_package(run)
        part.package_id='pending-package'
        part.write({'remote_status':'2','status_checked_at':fields.Datetime.now()})
        response=requests.Response(); response.status_code=204; response.raw=io.BytesIO()
        with patch.object(type(run),'_request',return_value=response) as request:
            self.assertTrue(run._attempt())
            self.assertFalse(run._attempt())
            self.assertEqual(request.call_count,1)
        self.assertGreater(run.next_attempt_at,fields.Datetime.now())
        self.assertNotEqual(run.state,'done')

    def test_real_request_keeps_zip_response_and_imports_package(self):
        run=self.run_day('receipt',age=45); run._attempt()
        part=self.first_package(run)
        part.write({'package_id': '205882', 'remote_status': '2',
                    'status_checked_at': fields.Datetime.now() - timedelta(hours=8)})
        stamp=api_stamp(day_bounds(run.report_date)[0]+timedelta(minutes=10))
        items=[{'receipt':{'uuid':'zip-receipt','dateTimeIssued':stamp,'seller':{},
                            'documentType':{},'itemData':[], 'totalAmount':10},'dateTimeReceived':stamp}]
        content=io.BytesIO()
        with zipfile.ZipFile(content,'w') as archive:
            archive.writestr('receipts.json',json.dumps(items))
        response=requests.Response(); response.status_code=200
        response._content=content.getvalue(); response._content_consumed=True
        response.url='https://eta.invalid/api/v1.0/receiptpackages/205882'
        session=Mock(); session.request.return_value=response
        run.with_context(eta_request_session=session)._attempt()
        self.assertEqual(session.request.call_args.kwargs['headers']['Accept'],'application/octet-stream')
        self.assertEqual(part.state,'ready')
        self.assertEqual(json.loads(part.payload_json),items)
        run._attempt(); run._attempt()
        self.assertEqual(run.state,'done')
        self.assertEqual(run.item_count,1)
        self.sync.create([{'config_id': self.config.id, 'report_date': run.report_date + timedelta(days=offset),
                           'direction': 'sent', 'kind': 'receipt', 'utc_day': True, 'state': 'done'}
                          for offset in (1, 2, 3)])
        self.exports._ensure_files(self.config, run.report_date)
        report = self.exports._latest_day_files(self.config, run.report_date)['sent_receipt']
        self.assertEqual((report.generation_state, report.details_pending, report.file_verified_rows),
                         ('ready', 0, 1))
        self.assertTrue(report._file_source_ready())
        self.assertEqual(session.request.call_count, 1)

    def test_real_request_returns_empty_204_without_json_parse(self):
        run=self.run_day('receipt')
        response=requests.Response(); response.status_code=204
        response.url='https://eta.invalid/package'; response.raw=io.BytesIO()
        session=Mock(); session.request.return_value=response
        result=run._request('GET',response.url,raw_response=True,request_session=session)
        self.assertIs(result,response)
        result.close()

    def test_flat_and_nested_http_diagnostics_preserve_codes_not_payload(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaHttpError
        run=self.run_day('receipt')
        for payload in ({'code':'BadArgument','target':'rid','message':'secret receipt contents'},
                        {'error':{'code':'BadArgument','target':'rid','message':'secret receipt contents'}}):
            response=requests.Response(); response.status_code=400
            response._content=json.dumps(payload).encode(); response._content_consumed=True
            response.url='https://eta.invalid/package'; response.headers['correlationId']='qa-correlation'
            session=Mock(); session.request.return_value=response
            with self.assertRaises(EtaHttpError) as caught:
                run._request('GET',response.url,raw_response=True,request_session=session)
            self.assertIn('code=BadArgument',str(caught.exception))
            self.assertIn('target=rid',str(caught.exception))
            self.assertIn('qa-correlation',str(caught.exception))
            self.assertNotIn('secret receipt contents',str(caught.exception))

    def test_package_status_pagination_and_no_download_before_ready(self):
        run=self.run_day('receipt',age=45); run._attempt()
        part=self.first_package(run); part.package_id='205882'
        with patch.object(type(run),'_request',side_effect=[
                {'result':[{'packageId':'other','status':2}],'metadata':{'totalPages':2}},
                {'result':[{'packageId':'205882','status':2}],'metadata':{'totalPages':2}}]) as request:
            run._attempt()
            self.assertEqual(part.status_page,1)
            run._attempt()
            self.assertEqual(request.call_count,2)
            self.assertTrue(all(c.args[1].endswith('/requests') for c in request.call_args_list))
        self.assertEqual(part.remote_status,'2')
        self.assertEqual(run.state,'partial')

    def test_package_failed_missing_never_mark_done_or_replace_id(self):
        for remote in (3,None):
            run=self.run_day('receipt',age=45+int(remote or 0)); run._attempt()
            part=self.first_package(run); part.package_id='205882'
            rows=[] if remote is None else [{'packageId':'205882','status':remote}]
            with patch.object(type(run),'_request',return_value={
                    'result':rows,'metadata':{'totalPages':1}}) as request:
                run._attempt(); run._attempt()
            self.assertEqual(request.call_count,1)
            self.assertTrue(run.error_message)
            self.assertNotEqual(run.state,'done')
            self.assertEqual(part.package_id,'205882')

    def test_confirmed_expired_package_renews_with_history_and_bounded_attempts(self):
        run=self.run_day('receipt',age=45); run._attempt()
        part=self.first_package(run); part.package_id='205882'
        with patch.object(type(run),'_request',return_value={
                'result':[{'packageId':'205882','status':4}], 'metadata':{'totalPages':1}}):
            run._attempt(); run._attempt()
        self.assertFalse(part.package_id)
        self.assertEqual(part.request_history[0]['package_id'],'205882')
        self.assertFalse(part.imported)
        self.assertNotEqual(run.state,'done')
        self.assertGreater(run.next_attempt_at,fields.Datetime.now())
        run.next_attempt_at=False
        part.write({'package_id':'expired-again','remote_status':'4',
                    'status_checked_at':fields.Datetime.now(), 'remote_error':'expired',
                    'request_history':[{'package_id':'old-one'},{'package_id':'old-two'}]})
        with patch.object(type(run),'_request') as request:
            run._attempt()
        self.assertFalse(request.called)
        self.assertIn('renewal limit',run.error_message)
        self.assertEqual(part.package_id,'expired-again')

    def test_package_400_rechecks_preparing_status_and_defers(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaHttpError
        run=self.run_day('receipt',age=45); run._attempt()
        part=self.first_package(run)
        part.write({'package_id':'205882','remote_status':'2','status_checked_at':fields.Datetime.now()})
        with patch.object(type(run),'_request',side_effect=[EtaHttpError('HTTP 400 correlation qa',400),
                {'result':[{'packageId':'205882','status':1}],'metadata':{'totalPages':1}}]):
            run._attempt()
        self.assertEqual(part.remote_status,'1')
        self.assertGreater(run.next_attempt_at,fields.Datetime.now())
        self.assertNotEqual(run.state,'done')
        self.assertIn('correlation qa',run.last_error)

    def test_cutoff_checkpoint_wait_does_not_spin(self):
        run=self.run_day(age=1)
        start,end=day_bounds(run.report_date)
        with patch.object(type(self.config),'_retrieval_cutoff',return_value=start+timedelta(hours=1)), \
             patch.object(type(run),'_request',return_value=self.invoice_page([])) as request:
            self.assertTrue(run._attempt())
            self.assertFalse(run._attempt())
            self.assertEqual(request.call_count,1)

    def test_package_throttle_preserves_retry_after(self):
        run=self.run_day('receipt',age=45); run._attempt()
        with patch.object(type(run),'_request',side_effect=EtaRequestDeferred(delay=600)):
            self.assertFalse(run._attempt())
        self.assertGreaterEqual(run.next_attempt_at,fields.Datetime.now()+timedelta(seconds=590))
        self.assertNotEqual(run.state,'done')

    def test_legacy_receipt_checkpoint_restarts_from_midnight(self):
        run=self.run_day('receipt')
        start,end=day_bounds(run.report_date)
        resume=start+timedelta(hours=10)
        run.write({'next_receipt_window_at':resume.replace(tzinfo=None),
                   'receipt_issue_dates_json':json.dumps({'basis':'received','issue_dates':[]})})
        with patch.object(type(run),'_request',return_value=self.receipt_page([],0)) as request:
            run._attempt()
        self.assertEqual(request.call_args.kwargs['params']['DateTimeReceivedFrom'],api_stamp(start))

    def test_old_issue_checkpoint_is_preserved_but_not_used_as_submission_checkpoint(self):
        run=self.run_day('receipt')
        start,end=day_bounds(run.report_date)
        legacy=json.dumps({'basis':'issued','issue_dates':[]})
        run.write({'next_receipt_window_at':(start+timedelta(hours=10)).replace(tzinfo=None),
                   'receipt_issue_dates_json':legacy})
        with patch.object(type(run),'_request',return_value=self.receipt_page([],0)) as request:
            run._attempt()
        self.assertEqual(request.call_args.kwargs['params']['DateTimeReceivedFrom'],api_stamp(start))
        self.assertEqual(run.receipt_issue_dates_json,legacy)

    def test_late_receipt_uses_submission_day_and_keeps_issue_day(self):
        run=self.run_day('receipt')
        item=self.item(run,1)
        issue_day=run.report_date-timedelta(days=45)
        item['dateTimeIssued']=api_stamp(day_bounds(issue_day)[0]+timedelta(hours=1))
        with patch.object(type(run),'_request',return_value=self.receipt_page([item],1)):
            run._attempt()
        self.finish_empty_hours(run)
        self.assertEqual(run.state,'done')
        self.assertEqual(run.item_count,1)
        row=self.env['ab_tax_eta_archive_receipt'].search([('config_id','=',self.config.id)])
        self.assertEqual(row.report_date,issue_day)

    def test_submillisecond_document_at_split_boundary(self):
        run=self.run_day('receipt')
        start,end=day_bounds(run.report_date)
        first,second=split_interval(start,end-TICK)
        run.checkpoint={'hourly': True, 'windows':[{'start':api_stamp(first[0]),'end':api_stamp(first[1])},
                                    {'start':api_stamp(second[0]),'end':api_stamp(second[1])}]}
        stamp=(first[1]+timedelta(microseconds=500)).isoformat().replace('+00:00','Z')
        with patch.object(type(run),'_request',return_value=self.receipt_page([self.item(run,1,stamp)],1)):
            run._attempt()
        self.assertFalse(run.error_message)
        self.assertEqual(run.item_count,1)

    def test_receipt_search_boundary_second_replay(self):
        run = self.run_day('receipt')
        prefix = run.report_date.isoformat()
        left = prefix + 'T14:58:07.500Z'
        right = prefix + 'T15:03:44.999Z'
        run.checkpoint = {'hourly': True, 'windows': [{'start': left, 'end': right}]}
        spill = self.item(run, 'neighbour', prefix + 'T14:58:07.250Z')
        wanted = self.item(run, 'wanted', left)
        pages = [self.receipt_page([spill], 1), self.receipt_page([spill, wanted], 2)]
        with patch.object(type(run), '_request', side_effect=pages) as request:
            self.assertTrue(run._attempt())
            self.assertTrue(run.checkpoint['windows'][0]['whole_seconds'])
            self.assertTrue(run._attempt())
        self.assertEqual(request.call_args.kwargs['params']['DateTimeReceivedFrom'],
                         prefix + 'T14:58:07.000Z')
        self.assertEqual(run.item_count, 1)
        self.assertEqual(run.checkpoint['covered_until'], prefix + 'T15:03:45.000Z')
        rows = self.env['ab_tax_eta_archive_receipt'].search([('config_id', '=', self.config.id)])
        self.assertEqual(rows.uuid, 'wanted')

    def test_whole_second_window_recovers_using_enclosing_hour(self):
        run = self.run_day('receipt')
        day = run.report_date.isoformat()
        left, right = day + 'T15:02:51.000Z', day + 'T15:03:01.999Z'
        run.checkpoint = {'hourly': True, 'manual_rescan': True, 'windows': [{'start': left, 'end': right}]}
        spill = self.item(run, 'outside', day + 'T15:11:00.000Z')
        inside = self.item(run, 'inside', left)
        pages = [self.receipt_page([spill], 1), self.receipt_page([inside], 2, 2),
                 self.receipt_page([spill], 2, 2)]
        with patch.object(type(run), '_request', side_effect=pages) as request:
            self.assertTrue(run._attempt())
            self.assertEqual(run.checkpoint['windows'][0]['replay_unit'], 'hour')
            self.assertTrue(run._attempt())
            self.assertTrue(run._attempt())
        params = request.call_args.kwargs['params']
        self.assertEqual(params['DateTimeReceivedFrom'], day + 'T15:00:00.000Z')
        self.assertEqual(params['DateTimeReceivedTo'], day + 'T15:59:59.9999999Z')
        self.assertEqual(params['PageNo'], 2)
        self.assertEqual(run.checkpoint['covered_until'], day + 'T15:03:02.000Z')
        self.assertEqual((run.item_count, run.segment_ids.item_count), (1, 1))
        self.assertFalse(run.error_message)

    def test_search_lock_shared_between_connections(self):
        run=self.run_day('receipt')
        other_config=self.config.copy({'name':'Same credentials'})
        other=self.sync.create({'config_id':other_config.id,'kind':'receipt','direction':'sent',
                                'report_date':run.report_date})
        session=Mock()
        def send(*args,**kwargs):
            with self.assertRaises(EtaRequestDeferred):
                other._request('GET','https://eta.invalid/api/v1/receipts/search',request_session=Mock())
            response=requests.Response(); response.status_code=200
            response._content=b'{}'; response.url='https://eta.invalid/api/v1/receipts/search'
            return response
        session.request.side_effect=send
        with patch('odoo.addons.ab_tax_eta_archive.models.eta_sync.time.sleep'):
            run._request('GET','https://eta.invalid/api/v1/receipts/search',request_session=session)

    def test_receipt_page_size_fallback(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import EtaPageSizeError
        run=self.run_day('receipt')
        with patch.object(type(run),'_request',side_effect=[EtaPageSizeError(),self.receipt_page([],0)]) as request:
            run._attempt()
        self.assertEqual(request.call_args.kwargs['params']['PageSize'],50)
        self.finish_empty_hours(run)
        self.assertEqual(run.state,'done')

    def test_runtime_arabic_translation(self):
        if (self.env.cr.dbname != 'eta_review_20261125' and
                not self.env['res.lang'].search([('code', '=', 'ar_001')])):
            self.skipTest('Arabic is not installed in this fresh database')
        self.env['res.lang']._activate_lang('ar_001')
        self.env['ir.module.module'].search([('name','=','ab_tax_eta_archive')])._update_translations(
            filter_lang=['ar_001'],overwrite=True)
        action=self.env.ref('ab_tax_eta_archive.action_eta_sync')
        self.assertNotEqual(action.with_context(lang='ar_001').name,action.with_context(lang='en_US').name)
        view = self.env.ref('ab_tax_eta_archive.view_eta_sync_form')
        self.assertIn('Hourly submissions', view.with_context(lang='en_US').arch_db)
        self.assertIn('التقديمات بالساعة', view.with_context(lang='ar_001').arch_db)
        for label in ('البحث', 'الحزمة'):
            self.assertIn(f'string="{label}"', view.with_context(lang='ar_001').arch_db)
        descriptions=self.config.with_context(lang='ar_001').fields_get(['safety_delay_hours'])
        self.assertEqual(descriptions['safety_delay_hours']['string'],'مهلة الأمان بالساعات')
        profile_labels = self.config.with_context(lang='ar_001').fields_get(['receipt_auth_mode'])
        self.assertEqual(dict(profile_labels['receipt_auth_mode']['selection'])['separate_taxpayer'],
                         'نظام ERP مستقل للإيصالات')
        date_labels = self.config.with_context(lang='ar_001').fields_get(['invoice_start_date', 'receipt_start_date', 'archive_timezone'])
        self.assertEqual(date_labels['invoice_start_date']['string'], 'تاريخ بدء جلب الفواتير')
        self.assertEqual(date_labels['receipt_start_date']['string'], 'تاريخ بدء جلب الإيصالات')
        self.assertEqual(date_labels['archive_timezone']['string'], 'المنطقة الزمنية للأرشيف')
        config_view = self.env.ref('ab_tax_eta_archive.view_eta_config_form')
        self.assertIn('Test Receipt Authentication', config_view.with_context(lang='en_US').arch_db)
        self.assertIn('اختبار مصادقة الإيصالات', config_view.with_context(lang='ar_001').arch_db)
        file_labels=self.exports.with_context(lang='ar_001').fields_get(['file_verified_rows'])
        self.assertEqual(file_labels['file_verified_rows']['string'],'صفوف الملف')
        detail_labels=self.exports.with_context(lang='ar_001').fields_get(['details_pending'])
        self.assertEqual(detail_labels['details_pending']['string'],'التفاصيل المعلقة')
        generation_labels = self.exports.with_context(lang='ar_001').fields_get(['generation_message'])
        self.assertEqual(generation_labels['generation_message']['string'], 'تفاصيل إنشاء الملف')

    def ready_day(self):
        day=self.today-timedelta(days=3)
        self.sync.create([{'config_id':self.config.id,'report_date':covered,'kind':kind,
                          'direction':direction,'state':'done','utc_day':True}
                         for covered in (day, day + timedelta(days=1), day + timedelta(days=2))
                         for kind in ('invoice','receipt') for direction in ('sent','received')])
        return day

    def test_missing_invoice_files_rebuilt_independently_and_reused(self):
        day=self.ready_day()
        for kind in ('receipt','invoice'):
            for direction in ('sent','received'):
                run=self.sync.search([('config_id','=',self.config.id),('report_date','=',day),('kind','=',kind),
                                      ('direction','=',direction)])
                model=self.env['ab_tax_eta_archive_'+kind]
                values=model._eta_values(self.item(run,kind+direction),direction,self.config)
                values['detail_json']=json.dumps({'taxes':{'T1':1.4},'rates':{'T1':14},
                                                   'total':10,'currency':'EGP'})
                model.create(values)
        original=self.exports._prepare(self.config,day,'sent_receipt','receipt','sent')
        original_data=original.file_data
        self.exports._ensure_files(self.config,day)
        latest=self.exports._latest_day_files(self.config,day)
        self.assertEqual(len(latest),4)
        self.assertTrue(all(r.generation_state=='ready' for r in latest.values()))
        from openpyxl import load_workbook
        for category,export in latest.items():
            workbook=load_workbook(io.BytesIO(base64.b64decode(export.file_data)),read_only=True)
            rows=list(workbook.active.values)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[1][11 if category.endswith('receipt') else 10],1.4)
            self.assertIn(category.replace('sent_','').replace('received_','')+
                          ('sent' if category.startswith('sent_') else 'received'),rows[1])
            workbook.close()
        self.assertEqual(original.file_data,original_data)
        self.assertTrue(self.exports._generation_complete(self.config,day))
        with patch.object(type(self.exports),'_prepare') as prepare:
            self.exports._ensure_files(self.config,day)
        self.assertFalse(prepare.called)

    def test_ready_files_are_queued_ahead_of_an_older_scan_cursor(self):
        day=self.ready_day()
        self.config.start_date=day-timedelta(days=15)
        old_cursor=day-timedelta(days=10)
        self.config.file_scan_date=old_cursor
        run=self.sync.search([('config_id','=',self.config.id),('report_date','=',day),('kind','=','invoice'),('direction','=','sent')])
        self.env['ab_tax_eta_archive_invoice'].create(dict(
            self.env['ab_tax_eta_archive_invoice']._eta_values(self.item(run,'priority'),'sent',self.config),
            detail_json=json.dumps({'taxes':{},'rates':{},'total':10,'currency':'EGP'})))
        self.exports._queue_generation(self.config,day,'invoice','sent')
        export=self.exports._latest_day_files(self.config,day)['sent_invoice']
        self.assertTrue(export.generation_requested)
        self.assertEqual(self.config.file_scan_date,old_cursor)
        self.exports._prepare_files_batch()
        self.assertTrue(export.file_data)
        self.assertEqual(export.generation_state,'ready')
        self.assertFalse(export.generation_requested)

    def test_header_only_done_file_is_detected_and_rebuilt_without_new_data_event(self):
        from openpyxl import Workbook, load_workbook
        day=self.ready_day()
        self.config.start_date=day-timedelta(days=15)
        self.config.file_scan_date=day-timedelta(days=10)
        run=self.sync.search([('config_id','=',self.config.id),('report_date','=',day),('kind','=','invoice'),('direction','=','sent')])
        self.env['ab_tax_eta_archive_invoice'].create([dict(
            self.env['ab_tax_eta_archive_invoice']._eta_values(self.item(run,'must-be-in-file-'+str(n)),'sent',self.config),
            detail_json=json.dumps({'taxes':{},'rates':{},'total':10,'currency':'EGP'})) for n in range(3)])
        export=self.exports._prepare(self.config,day,'sent_invoice','invoice','sent')
        workbook=Workbook(); workbook.active.append(['Header only'])
        workbook.active.cell(2,1).number_format='0.00'  # Styled blank row is not data.
        output=io.BytesIO(); workbook.save(output)
        export.write({'file_data':base64.b64encode(output.getvalue()),'generation_state':'ready',
                      'file_content_digest':False,'file_verified_rows':0})
        self.assertFalse(export._valid_file_content(3))
        self.exports._prepare_files_batch()
        workbook=load_workbook(io.BytesIO(base64.b64decode(export.file_data)),read_only=True)
        rows=list(workbook.active.values); workbook.close()
        self.assertEqual(len(rows),4)
        self.assertEqual({row[15] for row in rows[1:]},{'must-be-in-file-'+str(n) for n in range(3)})
        self.assertEqual(export.file_verified_rows,3)
        self.assertTrue(export._valid_file_content(3))

    def test_valid_sent_file_is_verified_without_rebuild_or_duplicate_revision(self):
        day=self.ready_day()
        run=self.sync.search([('config_id','=',self.config.id),('report_date','=',day),('kind','=','invoice'),('direction','=','sent')])
        self.env['ab_tax_eta_archive_invoice'].create(dict(
            self.env['ab_tax_eta_archive_invoice']._eta_values(self.item(run,'keep-file'),'sent',self.config),
            detail_json=json.dumps({'taxes':{},'rates':{},'total':10,'currency':'EGP'})))
        export=self.exports._prepare(self.config,day,'sent_invoice','invoice','sent')
        original=export.file_data
        export.write({'telegram_sent_at':fields.Datetime.now(),'file_content_digest':False,'file_verified_rows':0})
        with patch.object(type(self.exports),'_prepare') as prepare:
            self.exports._ensure_files(self.config,day)
        self.assertFalse(prepare.called)
        self.assertEqual(export.file_data,original)
        self.assertEqual(export.revision,1)
        self.assertEqual(export.file_verified_rows,1)

    def test_file_generation_failure_is_queued_and_manual_retry_is_safe(self):
        day=self.ready_day()
        run=self.sync.search([('config_id','=',self.config.id),('report_date','=',day),('kind','=','invoice'),('direction','=','sent')])
        self.env['ab_tax_eta_archive_invoice'].create(dict(
            self.env['ab_tax_eta_archive_invoice']._eta_values(self.item(run,'retry'),'sent',self.config),
            detail_json=json.dumps({'taxes':{},'rates':{},'total':10,'currency':'EGP'})))
        with patch.object(type(self.exports),'_prepare',side_effect=ValueError('test failure')):
            self.exports._ensure_files(self.config,day)
        export=self.exports._latest_day_files(self.config,day)['sent_invoice']
        self.assertTrue(export.generation_requested)
        self.assertGreater(export.generation_retry_at,fields.Datetime.now())
        with patch.object(type(self.exports),'_prepare') as prepare:
            self.exports.with_context(eta_generation_scheduled=True)._ensure_files(self.config,day)
        self.assertFalse(prepare.called)
        export.action_generate_files()
        self.assertEqual(export.generation_state,'ready')
        first=export.file_data
        export.action_generate_files()
        self.assertEqual(export.file_data,first)

    def test_empty_waiting_and_failed_files_are_distinct_and_retryable(self):
        day=self.ready_day()
        self.exports._ensure_files(self.config,day)
        latest=self.exports._latest_day_files(self.config,day)
        self.assertTrue(all(r.generation_state=='empty' for r in latest.values()))
        run=self.sync.search([('config_id','=',self.config.id),('report_date','=',day),('kind','=','invoice'),('direction','=','sent')])
        row=self.env['ab_tax_eta_archive_invoice'].create(dict(
            self.env['ab_tax_eta_archive_invoice']._eta_values(self.item(run,1),'sent',self.config),
            detail_json=json.dumps({'taxes':{},'rates':{},'total':10,'currency':'EGP'})))
        with patch.object(type(self.exports),'_prepare',side_effect=ValueError('bad file')):
            self.exports._ensure_files(self.config,day)
        self.assertEqual(latest['sent_invoice'].generation_state,'error')
        self.assertFalse(self.exports._generation_complete(self.config,day))
        self.exports._ensure_files(self.config,day)
        self.assertEqual(latest['sent_invoice'].generation_state,'ready')
        run.state='partial'
        self.exports._ensure_files(self.config,day)
        self.assertEqual(latest['sent_invoice'].generation_state,'waiting')
        self.assertTrue(latest['sent_invoice'].file_data)

    def test_transient_http_backoff_retry_after_and_single_refresh(self):
        run=self.run_day()
        def response(status,payload=None,headers=None):
            result=requests.Response(); result.status_code=status
            result.raw=io.BytesIO()
            result._content=json.dumps(payload or {}).encode(); result.url='https://eta.invalid/test'
            result.headers.update(headers or {})
            return result
        session=Mock()
        session.request.side_effect=[response(502),response(503),response(200,{'ok':True})]
        with patch('odoo.addons.ab_tax_eta_archive.models.eta_sync.time.sleep') as sleep:
            self.assertTrue(run._request('GET','https://eta.invalid/test',request_session=session)['ok'])
            self.assertEqual(sleep.call_count,2)
        session.request.side_effect=[response(401),response(401)]
        refresh=Mock(return_value={'Authorization':'refreshed'})
        with self.assertRaises(UserError):
            run._request('GET','https://eta.invalid/test',headers={},request_session=session,refresh_auth=refresh)
        self.assertEqual(refresh.call_count,1)
        session.request.side_effect=[response(429,headers={'Retry-After':'120'})]
        with self.assertRaises(EtaRequestDeferred):
            run._request('GET','https://eta.invalid/api/v1.0/documents/search',request_session=session)

    def detail_row(self, day, uuid, kind='receipt', direction='sent', detail=False, error=False):
        run=Mock(report_date=day)
        values=self.env['ab_tax_eta_archive_'+kind]._eta_values(self.item(run,uuid),direction,self.config)
        values.update(detail_json=detail,detail_error=error,
                      detail_attempt_at=fields.Datetime.now() if error else False)
        return self.env['ab_tax_eta_archive_'+kind].create(values)

    def detail_response(self, uuid='detail'):
        response=requests.Response(); response.status_code=200; response._content_consumed=True
        response.url='https://eta.invalid/api/v1/receipts/'+uuid+'/raw'
        response._content=json.dumps({'receipt':{'uuid':uuid,'seller':{},'buyer':{},
            'documentType':{'receiptType':'s'},'itemData':[], 'currency':'EGP','totalAmount':10,
            'taxTotals':[{'taxType':'T1','amount':1.4}]}}).encode()
        return response

    def test_detail_counts_explain_zero_exported_rows_and_errors(self):
        day=self.ready_day()
        self.detail_row(day,'ready',detail='{"taxes":{},"total":10}')
        self.detail_row(day,'pending')
        self.detail_row(day,'failed',error='HTTP 403 code=Forbidden')
        self.detail_row(day,'other-direction',direction='received')
        self.exports._ensure_files(self.config,day)
        export=self.exports._latest_day_files(self.config,day)['sent_receipt']
        self.assertEqual(export.generation_state,'details')
        self.assertEqual(export.record_count,0)
        self.assertEqual((export.archived_count,export.details_ready,export.details_pending,export.details_failed),
                         (3,1,2,1))
        self.assertIn('Forbidden',export.last_detail_error)
        self.assertFalse(export.file_data)

    def test_receipts_fetch_even_when_newer_invoices_remain_pending(self):
        older=self.today-timedelta(days=3); newer=self.today-timedelta(days=1)
        self.detail_row(older,'receipt-22')
        self.detail_row(newer,'invoice-24',kind='invoice')
        with patch.object(type(self.exports),'_enrich_details',return_value=0) as enrich:
            self.exports._fetch_details_batch('receipt')
        self.assertEqual(enrich.call_count,1)
        self.assertEqual(enrich.call_args.args[1:3],('receipt',older))

    def test_detail_dates_fetch_newest_eligible_day_first(self):
        older=self.today-timedelta(days=3); newer=self.today-timedelta(days=1)
        self.detail_row(older,'receipt-old'); newest = self.detail_row(newer,'receipt-new')
        with patch.object(type(self.exports),'_enrich_details',return_value=0) as enrich:
            self.exports._fetch_details_batch('receipt')
            self.exports._fetch_details_batch('receipt')
            newest.detail_json = '{"taxes":{},"total":10}'
            self.exports._fetch_details_batch('receipt')
        self.assertEqual([call.args[2] for call in enrich.call_args_list],[newer,newer,older])

    def test_receipt_workers_are_exclusive_and_invoice_queue_is_independent(self):
        with eta_task_lock(self.env,self.exports._detail_task('receipt')) as acquired:
            self.assertTrue(acquired)
            with patch.object(type(self.exports),'_fetch_details_batch') as fetch:
                self.exports._cron_fetch_details('receipt')
                self.assertFalse(fetch.called)
                self.exports._cron_fetch_details('invoice')
                self.assertEqual(fetch.call_args.args,('invoice',))

    def test_targeted_receipt_details_fetch_generates_file_and_reports_progress(self):
        day=self.ready_day()
        target=self.detail_row(day,'target',error='previous failure')
        other=self.detail_row(day,'other',direction='received')
        self.exports._ensure_files(self.config,day)
        export=self.exports._latest_day_files(self.config,day)['sent_receipt']
        self.assertEqual(export.details_pending,1)
        with patch('requests.sessions.Session.request',return_value=self.detail_response('target')) as request, \
             patch.object(type(self.exports),'web_progress_percent',create=True) as progress:
            export.action_fetch_details()
        self.assertEqual(request.call_count,1)
        self.assertIn('/receipts/target/raw',request.call_args.args[1])
        self.assertFalse(progress.called)
        self.assertTrue(target.detail_json)
        self.assertFalse(other.detail_json)
        self.assertTrue(export.file_data)
        self.assertEqual(export.generation_state,'ready')
        self.assertEqual((export.details_ready,export.details_pending,export.details_failed),(1,0,0))
        self.assertEqual(export.detail_fetched_rows,1)
        self.assertTrue(export.last_detail_fetch_at)
        self.assertGreaterEqual(export.detail_rows_per_minute,0)

    def test_targeted_fetch_respects_running_receipt_worker_and_provider_cooldown(self):
        day=self.ready_day(); self.detail_row(day,'limited')
        self.exports._ensure_files(self.config,day)
        export=self.exports._latest_day_files(self.config,day)['sent_receipt']
        with eta_task_lock(self.env,self.exports._detail_task('receipt')):
            with patch.object(type(self.exports),'_enrich_details') as enrich:
                export.action_fetch_details()
            self.assertFalse(enrich.called)
        response=requests.Response(); response.status_code=429
        response.url='https://eta.invalid/api/v1/receipts/limited/raw'
        response._content=b'{}'; response._content_consumed=True
        response.headers['Retry-After']='120'
        with patch('requests.sessions.Session.request',return_value=response) as request:
            export.action_fetch_details()
            export.action_fetch_details()
        self.assertEqual(request.call_count,1)
        self.assertEqual(export.details_pending,1)
        self.assertFalse(export.file_data)

    def test_manual_work_wakes_scheduled_details_without_cron_context(self):
        cron=self.env.ref('ab_tax_eta_archive.cron_eta_receipt_uuid_details')
        self.assertFalse(self.env.context.get('cron_id'))
        triggers=self.env['ir.cron.trigger']
        with patch.object(type(triggers),'search',return_value=triggers.browse()), \
             patch.object(type(cron),'_trigger') as wake:
            self.exports._wake_detail_cron('receipt')
        self.assertTrue(wake.called)

    def test_throttled_details_schedule_retry_after_provider_cooldown(self):
        day=self.ready_day(); self.detail_row(day,'wait-for-provider')
        self.exports._ensure_files(self.config,day)
        export=self.exports._latest_day_files(self.config,day)['sent_receipt']
        response=requests.Response(); response.status_code=429
        response.url='https://eta.invalid/api/v1/receipts/wait-for-provider/raw'
        response._content=b'{}'; response._content_consumed=True
        response.headers['Retry-After']='120'
        with patch('requests.sessions.Session.request',return_value=response), \
             patch.object(type(self.exports),'_wake_detail_cron') as wake:
            self.exports._enrich_details(self.config,'receipt',day,'sent',deadline=time.monotonic()+25)
        retry_at=wake.call_args.kwargs['at']
        self.assertGreaterEqual(retry_at,fields.Datetime.now()+timedelta(seconds=119))
        self.assertFalse(export.file_data)

    def test_current_cron_trigger_does_not_suppress_future_retry(self):
        cron=self.env.ref('ab_tax_eta_archive.cron_eta_receipt_uuid_details')
        triggers=self.env['ir.cron.trigger'].sudo()
        future=fields.Datetime.now()+timedelta(seconds=120)
        triggers.create({'cron_id':cron.id,'call_at':fields.Datetime.now()-timedelta(seconds=1)})
        self.exports.with_context(cron_id=cron.id)._wake_detail_cron('receipt',at=future)
        self.assertTrue(triggers.search([('cron_id','=',cron.id),('call_at','=',future)],limit=1))

    def test_file_reports_disabled_scheduler_without_claiming_a_next_run(self):
        cron=self.env.ref('ab_tax_eta_archive.cron_eta_receipt_uuid_details')
        export=self.exports.create({'config_id':self.config.id,'report_date':self.today-timedelta(days=3),
                                    'category':'sent_receipt','filename':'scheduler-check.xlsx'})
        self.assertTrue(export.detail_job_active)
        self.exports._wake_detail_cron('receipt',at=fields.Datetime.now()+timedelta(seconds=30))
        self.assertTrue(export.detail_job_nextcall)
        cron.active=False
        export.invalidate_recordset(['detail_job_active','detail_job_nextcall','detail_job_lastcall'])
        self.assertFalse(export.detail_job_active)
        self.assertFalse(export.detail_job_nextcall)

    def delivery_fixture(self, count=4):
        from odoo.addons.ab_tax_eta_archive.models.eta_export import CATEGORIES
        day = self.today - timedelta(days=5)
        self.config.write({'telegram_start_date': day, 'telegram_bot_token': 'mock-token',
                           'telegram_chat_id': '-123'})
        self.sync.create([{'config_id': self.config.id, 'report_date': day + timedelta(days=offset),
                           'kind': kind, 'direction': direction, 'state': 'done', 'utc_day': True}
                          for offset in range(4) for kind in ('invoice', 'receipt')
                          for direction in ('sent', 'received')])
        for category, _label, kind, direction in CATEGORIES[:count]:
            self.detail_row(day, category, kind=kind, direction=direction,
                            detail='{"taxes":{"T1":1.4},"rates":{},"total":10}')
        return day

    def deliver_mocked(self):
        response = Mock(ok=True)
        response.json.return_value = {'ok': True, 'result': {'message_id': 123}}
        with patch('requests.post', return_value=response) as send:
            self.exports._deliver_files_batch()
        return send.call_count

    def test_four_daily_categories_eventually_delivered(self):
        day = self.delivery_fixture()
        self.exports._ensure_files(self.config, day)
        self.assertEqual(self.deliver_mocked(), 4)
        latest = self.exports._latest_day_files(self.config, day)
        self.assertTrue(all(row.telegram_sent_at for row in latest.values()))
        self.assertEqual(self.deliver_mocked(), 0)

    def test_three_files_and_one_explicitly_empty(self):
        day = self.delivery_fixture(3)
        self.exports._ensure_files(self.config, day)
        self.assertEqual(self.deliver_mocked(), 3)
        empty = self.exports._latest_day_files(self.config, day)['received_receipt']
        self.assertEqual(empty.generation_state, 'empty')
        self.assertFalse(empty.file_data)
        self.assertTrue(self.exports._generation_complete(self.config, day))

    def test_category_failure_does_not_block_other_files_and_recovers(self):
        day = self.delivery_fixture()
        run = self.sync.search([('config_id', '=', self.config.id), ('report_date', '=', day),
                                ('kind', '=', 'receipt'), ('direction', '=', 'sent')])
        run.write({'state': 'error', 'error_message': 'temporary'})
        self.exports._ensure_files(self.config, day)
        self.assertFalse(self.exports._generation_complete(self.config, day))
        self.assertEqual(self.deliver_mocked(), 3)
        run.write({'state': 'done', 'error_message': False})
        self.exports._ensure_files(self.config, day)
        self.assertEqual(self.deliver_mocked(), 1)

    def test_issue_date_requires_following_submission_day_coverage(self):
        day = self.delivery_fixture(0)
        later = self.sync.search([('config_id', '=', self.config.id),
                                 ('report_date', '=', day + timedelta(days=2)),
                                 ('kind', '=', 'invoice'), ('direction', '=', 'sent')])
        later.state = 'pending'
        self.assertFalse(self.exports._day_complete(self.config, day, 'invoice', 'sent'))
        self.assertTrue(self.exports._day_complete(self.config, day, 'receipt', 'sent'))

    def test_waiting_file_shows_current_retrieval_retry_and_local_safety_time(self):
        from odoo.tools.misc import format_datetime
        day = self.ready_day()
        later_day = day + timedelta(days=1)
        self.config.safety_delay_hours = 12
        later = self.sync.search([('config_id', '=', self.config.id), ('kind', '=', 'invoice'),
                                  ('direction', '=', 'received'), ('report_date', '=', later_day)])
        start, end = self.config._day_bounds(later_day)
        now = fields.Datetime.now()
        retry = now - timedelta(minutes=5)
        later.write({'state': 'partial', 'item_count': 7, 'next_attempt_at': retry})
        item = dict(self.item(later, 'late-invoice'),
                    dateTimeIssued=api_stamp(self.config._day_bounds(day)[0]),
                    dateTimeReceived=api_stamp(start + timedelta(hours=1)))
        model = self.env['ab_tax_eta_archive_invoice']
        model.create(dict(model._eta_values(item, 'received', self.config),
                          detail_json='{"taxes":{},"rates":{},"total":10}'))
        with patch.object(type(self.config), '_retrieval_cutoff', return_value=start + timedelta(hours=6)):
            self.exports._ensure_files(self.config, day)
            export = self.exports._latest_day_files(self.config, day)['received_invoice']
            self.assertEqual(export.generation_state, 'waiting')
            display = export.with_context(lang='en_US', tz='Africa/Cairo')
            message = display.generation_message
            self.assertIn(str(later_day), message)
            self.assertIn('Saved submissions: 7', message)
            self.assertIn('Retry due since ' + format_datetime(display.env, retry, tz='Africa/Cairo'), message)
            eligible_at = (end + timedelta(hours=12)).replace(tzinfo=None)
            self.assertIn('Full submission day eligible at ' + format_datetime(
                display.env, eligible_at, tz='Africa/Cairo'), message)
            self.assertFalse(self.exports._day_complete(self.config, day, 'invoice', 'received'))
            later.write({'item_count': 8, 'next_attempt_at': now + timedelta(minutes=5)})
            display.invalidate_recordset(['generation_message'])
            self.assertIn('Saved submissions: 8', display.generation_message)
            self.assertIn('Next retry:', display.generation_message)
            self.assertNotIn('Saved submissions: 8', export.generation_error)
        later.write({'state': 'done', 'next_attempt_at': False})
        with patch.object(type(self.config), '_retrieval_cutoff', return_value=end):
            display.invalidate_recordset(['generation_message'])
            self.assertIn('Retrieval complete.', display.generation_message)
            self.exports._ensure_files(self.config, day)
            self.assertEqual(export.generation_state, 'ready')

    def test_summary_change_invalidates_details_and_queues_both_dates(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_document import update_eta_document
        day = self.ready_day()
        row = self.detail_row(day, 'changed', detail='{"taxes":{},"total":10}')
        values = json.loads(row.raw_json)
        values['dateTimeIssued'] = api_stamp(day_bounds(day - timedelta(days=1))[0])
        values['status'] = 'cancelled'
        update_eta_document(row, row._eta_values(values, 'sent', self.config))
        self.assertFalse(row.detail_json)
        self.assertFalse(row.detail_attempt_at)
        queued = self.exports.search([('config_id', '=', self.config.id),
                                      ('generation_requested', '=', True)])
        self.assertEqual(set(queued.mapped('report_date')), {day, day - timedelta(days=1)})

    def test_content_change_same_count_creates_revision_and_delivers_latest(self):
        day = self.delivery_fixture(1)
        self.exports._ensure_files(self.config, day)
        self.assertEqual(self.deliver_mocked(), 1)
        row = self.env['ab_tax_eta_archive_invoice'].search([('config_id', '=', self.config.id)])
        row.detail_json = '{"taxes":{"T1":2},"rates":{},"total":20}'
        self.exports._queue_generation(self.config, day, 'invoice', 'received')
        self.exports._ensure_files(self.config, day)
        latest = self.exports._latest_day_files(self.config, day)['received_invoice']
        self.assertEqual(latest.revision, 2)
        self.assertFalse(latest.supersedes_id.generation_requested)
        self.assertFalse(latest.supersedes_id.generation_retry_at)
        dashboard = self.sync.get_dashboard_data(str(day), str(day), self.config.id)
        self.assertEqual(dashboard['files']['sent'], 0)
        self.assertEqual(dashboard['files']['generated'], 1)
        self.assertEqual(self.deliver_mocked(), 1)

    def test_repeated_detail_failures_are_retryable_and_never_complete(self):
        day = self.ready_day()
        row = self.detail_row(day, 'fails')
        with patch.object(type(self.sync), '_request', side_effect=UserError('HTTP 503')):
            for _attempt in range(2):
                self.exports.with_context(eta_force_detail_retry=True)._enrich_details(
                    self.config, 'receipt', day, 'sent', deadline=time.monotonic() + 25)
        self.exports._ensure_files(self.config, day)
        latest = self.exports._latest_day_files(self.config, day)['sent_receipt']
        self.assertEqual(latest.generation_state, 'details')
        self.assertTrue(row.detail_error)
        self.assertFalse(latest.file_data)

    def test_detail_uuid_mismatch_is_rejected(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_export import _detail_values
        with self.assertRaises(ValueError):
            _detail_values(self.detail_response('other').json(), 'receipt', 'requested')

    def test_invalid_financial_values_fail_and_excel_text_is_not_a_formula(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_export import _detail_values, _excel_cell
        for value in ('not-a-number', 'NaN', float('inf'), True):
            payload = self.detail_response().json()
            payload['receipt']['totalAmount'] = value
            with self.assertRaises(ValueError):
                _detail_values(payload, 'receipt')
        payload = self.detail_response().json()
        payload['receipt']['taxTotals'][0].pop('amount')
        with self.assertRaises(ValueError):
            _detail_values(payload, 'receipt')
        self.assertEqual(_excel_cell('=HYPERLINK("evil")'), '\'=HYPERLINK("evil")')

    def test_package_duplicates_are_unique_and_corrupt_zip_rejected(self):
        from odoo.addons.ab_tax_eta_archive.models.eta_package import package_items
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w') as archive:
            archive.writestr('a.json', json.dumps([{'uuid': 'same'}, {'uuid': 'same'}]))
        self.assertEqual(len(package_items(output.getvalue())), 1)
        with self.assertRaises(zipfile.BadZipFile):
            package_items(b'not a zip')

    def test_reader_cannot_trigger_remote_retrieval(self):
        from odoo.exceptions import AccessError
        reader = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'ETA QA Reader', 'login': 'eta-qa-reader',
            'group_ids': [(6, 0, [self.env.ref('ab_tax_eta_archive.group_eta_user').id])]})
        run = self.run_day()
        with patch.object(type(run), '_cron_attempt') as attempt:
            with self.assertRaises(AccessError):
                run.with_user(reader).action_retry()
        attempt.assert_not_called()
        with self.assertRaises(AccessError):
            self.config.with_user(reader).read(['invoice_client_secret'])
        with self.assertRaises(AccessError):
            self.config.with_user(reader).action_test_receipt_authentication()
        with self.assertRaises(AccessError):
            self.env['ab_tax_eta_archive_connection_state'].with_user(reader).search([])
        dashboard = self.sync.with_user(reader).get_dashboard_data(
            str(run.report_date), str(run.report_date), self.config.id)
        self.assertEqual(dashboard['categories']['sent_receipt']['count'], 0)

    def test_detail_state_and_dashboard_do_not_fetch_archived_json(self):
        day = self.today - timedelta(days=6)
        for kind in ('invoice', 'receipt'):
            model = self.env['ab_tax_eta_archive_' + kind]
            self.assertFalse(model._fields['detail_state'].store)
            payload = json.dumps({'taxes': {}, 'total': 10, 'padding': 'x' * 131072})
            rows = model.browse()
            for number in range(24):
                rows |= self.detail_row(day, kind + '-large-' + str(number), kind=kind,
                                        detail=payload if number % 3 == 0 else False,
                                        error='retry' if number % 3 == 1 else False)
            self.env.flush_all()
            rows.invalidate_recordset()
            original_fetch = type(model)._fetch_query

            def guard_fetch(records, query, fields_to_fetch):
                names = {field.name for field in fields_to_fetch}
                self.assertFalse(names & {'detail_json', 'raw_json', 'detail_raw_json'}, names)
                return original_fetch(records, query, fields_to_fetch)

            with patch.object(type(model), '_fetch_query', guard_fetch):
                states = rows.read(['detail_state'])
                dashboard = self.sync.get_dashboard_data(str(day), str(day), self.config.id)
            self.assertEqual([row['detail_state'] for row in states],
                             ['ready', 'error', 'pending'] * 8)
            amount = next(row for row in dashboard['amounts']
                          if row['kind'] == kind and row['direction'] == 'sent')
            self.assertEqual((amount['ready'], amount['count']), (8, 24))

    def test_reader_readiness_counts_preserve_record_rules(self):
        day = self.today - timedelta(days=6)
        visible = self.detail_row(day, 'reader-visible', detail='{"taxes":{},"total":10}')
        hidden = self.detail_row(day, 'reader-hidden', detail='{"taxes":{},"total":10}')
        reader = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'ETA scoped QA Reader', 'login': 'eta-scoped-qa-reader',
            'group_ids': [(6, 0, [self.env.ref('ab_tax_eta_archive.group_eta_user').id])]})
        self.env['ir.rule'].create({
            'name': 'Isolated QA visibility rule',
            'model_id': self.env['ir.model']._get_id(visible._name),
            'domain_force': repr([('id', '!=', hidden.id)])})
        data = self.sync.with_user(reader).get_dashboard_data(str(day), str(day), self.config.id)
        amount = next(row for row in data['amounts'] if row['kind'] == 'receipt')
        self.assertEqual((amount['ready'], amount['count']), (1, 1))
        self.assertEqual(visible.with_user(reader).detail_state, 'ready')
        run = self.run_day('receipt', age=6)
        self.exports._queue_generation(self.config, day, 'receipt', 'sent')
        report = self.exports._latest_day_files(self.config, day)['sent_receipt']
        self.assertEqual((run.issue_day_rows, report.archived_count), (2, 2))
        run, report = run.with_user(reader), report.with_user(reader)
        self.assertEqual((run.issue_day_rows, run.issue_day_uuid_ready), (1, 1))
        self.assertEqual((report.archived_count, report.details_ready), (1, 1))
        hidden.write({'detail_json': False, 'detail_error': 'private diagnostic'})
        self.env.invalidate_all()
        self.assertFalse(report.last_detail_error)
        self.assertEqual((report.details_pending, report.details_failed), (0, 0))

    def test_detail_state_cache_changes_after_same_second_writes(self):
        day = self.today - timedelta(days=6)
        for kind in ('invoice', 'receipt'):
            row = self.detail_row(day, 'badge-' + kind, kind=kind)
            self.assertEqual(row.detail_state, 'pending')
            row.detail_json = '{"taxes":{},"total":10}'
            self.assertEqual(row.detail_state, 'ready')
            row.write({'detail_json': False, 'detail_error': 'retry'})
            self.assertEqual(row.detail_state, 'error')

    def test_no_optional_progress_api_is_called(self):
        from pathlib import Path
        for path in Path('ab_tax_eta_archive').rglob('*.py'):
            self.assertNotIn('web_progress', path.read_text(encoding='utf-8'))
            self.assertNotIn('with_progress', path.read_text(encoding='utf-8'))

    def test_retrieval_prioritizes_newest_dates_across_connections_and_directions(self):
        other = self.config.copy({'name': 'Second backlog connection'})
        runs = self.sync.create([
            {'config_id': config.id, 'report_date': self.today - timedelta(days=age),
             'kind': 'invoice', 'direction': direction}
            for config in (self.config, other) for age in (2, 10)
            for direction in ('sent', 'received')])
        attempted = []

        def retrieve(run):
            attempted.append(run.id)
            run.utc_day = True
            return 0, set()

        # Two useful steps per callback. Every newer run must precede older runs.
        with patch.object(type(self.sync), '_ensure_run_days', return_value=True), \
             patch.object(type(self.sync), '_retrieve', retrieve):
            for turn in range(4):
                target = len(attempted) + 2
                clock = lambda: 0 if len(attempted) < target else 100
                with patch('odoo.addons.ab_tax_eta_archive.models.eta_retrieval.time.monotonic', clock):
                    self.sync._cron_sync('invoice')
        self.assertEqual(set(attempted), set(runs.ids))
        self.assertEqual(len(attempted), 8)
        dates = self.sync.browse(attempted).mapped('report_date')
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_retrieval_continues_newest_date_before_older_eligible_day(self):
        newer = self.run_day('invoice', age=2)
        older = self.run_day('invoice', age=10)
        attempted = []

        def retrieve(run):
            attempted.append(run.id)
            if run == newer and attempted.count(newer.id) == 1:
                run.checkpoint = {'windows': [{'page': 2}]}
                return None
            run.checkpoint = False
            return 0, set()

        with patch.object(type(self.sync), '_ensure_run_days', return_value=True), \
             patch.object(type(self.sync), '_retrieve', retrieve):
            self.sync._cron_sync('invoice')
        self.assertEqual(attempted, [newer.id, newer.id, older.id])

    def test_detail_batch_does_not_repeatedly_choose_same_head(self):
        day = self.ready_day()
        first = self.detail_row(day, 'unattempted-first')
        second = self.detail_row(day, 'unattempted-second')
        with patch.object(type(self.sync), '_request', side_effect=UserError('retry later')):
            self.exports._enrich_details(self.config, 'receipt', day, 'sent', batch_size=1)
            first.detail_attempt_at = fields.Datetime.now() - timedelta(minutes=10)
            self.exports._enrich_details(self.config, 'receipt', day, 'sent', batch_size=1)
        self.assertTrue(first.detail_error)
        self.assertTrue(second.detail_error)

    def test_late_partial_submission_cannot_send_an_incomplete_correction(self):
        day = self.delivery_fixture(1)
        row = self.env['ab_tax_eta_archive_invoice'].search([('config_id', '=', self.config.id)])
        later = self.today - timedelta(days=1)
        row.received_at = day_bounds(later)[0].replace(tzinfo=None) + timedelta(hours=1)
        self.sync.create({'config_id': self.config.id, 'report_date': later,
                          'kind': 'invoice', 'direction': 'received', 'state': 'partial'})
        self.assertFalse(self.exports._day_complete(self.config, day, 'invoice', 'received'))

    def test_http_date_retry_after_and_timeout_are_bounded(self):
        from email.utils import format_datetime
        from odoo.addons.ab_tax_eta_archive.models.eta_sync import eta_retry_delay
        header = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=120))
        self.assertGreater(eta_retry_delay(header), 118)
        session = Mock()
        session.request.side_effect = requests.Timeout('mock timeout')
        with self.assertRaises(requests.Timeout):
            self.sync._request('GET', 'https://eta.invalid/test',
                               request_session=session, request_attempts=1)
        self.assertEqual(session.request.call_count, 1)

    def test_package_status_timestamp_and_retry_are_real_progress(self):
        run = self.run_day('receipt', age=40)
        part = self.env['ab_tax_eta_archive_package'].create({
            'sync_id': run.id, 'start_at': day_bounds(run.report_date)[0].replace(tzinfo=None),
            'end_at': (day_bounds(run.report_date)[1] - TICK).replace(tzinfo=None),
            'package_id': 'progress', 'remote_status': '2'})
        before = run._retrieval_progress()
        part.status_checked_at = fields.Datetime.now()
        self.assertNotEqual(before, run._retrieval_progress())
        before = run._retrieval_progress()
        run.next_attempt_at = fields.Datetime.now() + timedelta(minutes=5)
        self.assertNotEqual(before, run._retrieval_progress())

    def test_telegram_throttle_retains_retry_and_other_categories_deliver(self):
        day = self.delivery_fixture()
        self.exports._ensure_files(self.config, day)
        throttled = Mock(ok=False, status_code=429, reason='Too Many Requests')
        throttled.json.return_value = {'ok': False, 'description': 'mock cooldown',
                                      'parameters': {'retry_after': 3600}}
        success = Mock(ok=True)
        success.json.return_value = {'ok': True, 'result': {'message_id': 1}}
        with patch('requests.post', side_effect=[throttled, success, success, success]) as send:
            self.exports._deliver_files_batch()
        self.assertEqual(send.call_count, 4)
        latest = list(self.exports._latest_day_files(self.config, day).values())
        failed = [row for row in latest if row.telegram_error]
        self.assertEqual(len(failed), 1)
        self.assertGreater(failed[0].telegram_retry_at,
                           fields.Datetime.now() + timedelta(minutes=59))
        self.assertEqual(self.deliver_mocked(), 0)
        failed[0].telegram_retry_at = fields.Datetime.now() - timedelta(seconds=1)
        self.assertEqual(self.deliver_mocked(), 1)

    def test_delayed_package_poll_can_download_or_renew(self):
        stale = fields.Datetime.now() - timedelta(hours=8)
        for age, status, notice, cursor in [(45, '2', False, 0), (46, '1', stale, 0),
                                             (47, False, False, 2), (48, '4', stale, 0)]:
            run = self.run_day('receipt', age=age)
            run._attempt()
            part = self.first_package(run)
            part.write({'package_id': 'saved-id', 'remote_status': status, 'status_checked_at': stale,
                        'notified_at': notice, 'status_page': cursor})
            response = requests.Response()
            response.status_code = 204
            response.raw = io.BytesIO()
            with patch.object(type(run), '_request', return_value=response) as request:
                self.assertTrue(run._attempt())
                if status == '4':
                    request.assert_not_called()
                    self.assertFalse(part.package_id)
                    self.assertEqual(part.request_history[0]['package_id'], 'saved-id')
                else:
                    self.assertTrue(request.call_args.args[1].endswith('/receiptpackages/saved-id'))
                    self.assertEqual(part.remote_status, '1')
                    self.assertEqual(part.package_id, 'saved-id')
                self.assertFalse(part.notified_at)
                self.assertEqual(run.state, 'partial')
                self.assertGreater(run.next_attempt_at, fields.Datetime.now())

    def test_recent_search_has_a_turn_with_hundreds_of_older_packages(self):
        self.config.start_date = self.today - timedelta(days=260)
        recent = self.run_day('receipt', age=5)
        recent.last_run_at = fields.Datetime.now() - timedelta(hours=1)
        self.sync.create([{'config_id': self.config.id, 'report_date': self.today - timedelta(days=day),
                           'kind': 'receipt', 'direction': 'received'} for day in range(35, 245)])
        attempted = []

        def step(run):
            attempted.append(run.report_date)
            run.checkpoint = {'page': 1}

        with patch.object(type(self.sync), '_ensure_run_days', return_value=True), \
             patch.object(type(self.sync), '_retrieve', step), \
             patch('odoo.addons.ab_tax_eta_archive.models.eta_retrieval.time.monotonic',
                   lambda: 0 if len(attempted) < 2 else 100):
            self.sync._cron_sync('receipt')
        self.assertEqual(attempted, [recent.report_date, self.today - timedelta(days=35)])

    def test_malformed_package_is_never_imported_as_zero(self):
        run = self.run_day('receipt', age=45)
        run._attempt()
        part = self.first_package(run)
        item = dict(self.item(run, 'broken'), seller={}, documentType={}, itemData=[])
        item.pop('totalAmount')
        for bad in (item, dict(item, seller=['invalid']), dict(item, dateTimeReceived=1), None):
            part.payload_json = json.dumps([bad])
            self.assertFalse(run._attempt())
            self.assertTrue(run.error_message)
            self.assertFalse(part.imported)
            self.assertEqual((part.import_offset, run.item_count), (0, 0))

    def test_detail_errors_are_isolated_and_block_only_their_file(self):
        day = self.ready_day()
        rows = [self.detail_row(day, 'bad-' + str(index)) for index in range(5)]
        valid = self.detail_row(day, 'valid')
        self.detail_row(day, 'invoice', kind='invoice', detail='{"taxes":{},"rates":{},"total":10}')
        payloads = [self.detail_response(row.uuid).json() for row in rows]
        payloads[0]['receipt'].pop('totalAmount')
        payloads[1]['receipt']['itemData'] = 'invalid'
        payloads[2]['receipt']['taxTotals'] = [None]
        payloads[3] = {'uuid': 'other', 'result': payloads[3]}
        payloads[4]['receipt']['seller'] = []
        payloads.append(self.detail_response(valid.uuid).json())
        with patch.object(type(self.sync), '_request', side_effect=payloads):
            self.assertEqual(self.exports._enrich_details(self.config, 'receipt', day, 'sent'), 6)
        self.assertTrue(all(row.detail_error and not row.detail_json for row in rows))
        self.assertTrue(valid.detail_json)
        self.exports._ensure_files(self.config, day)
        latest = self.exports._latest_day_files(self.config, day)
        self.assertEqual(latest['sent_receipt'].generation_state, 'details')
        self.assertEqual(latest['sent_invoice'].generation_state, 'ready')
        from odoo.addons.ab_tax_eta_archive.models.eta_export import _detail_values
        with self.assertRaises(ValueError):
            _detail_values({'document': {'issuer': {}, 'receiver': {}, 'invoiceLines': []}}, 'invoice')

    def test_direction_timestamp_and_transport_errors_do_not_save_wrong_rows(self):
        run = self.run_day('receipt')
        for item in (dict(self.item(run, 1), direction='Received'),
                     dict(self.item(run, 2), dateTimeIssued=999),
                     dict(self.item(run, 3), uuid=[])):
            with patch.object(type(run), '_request', return_value=self.receipt_page([item], 1)):
                self.assertFalse(run._attempt())
            self.assertEqual(run.item_count, 0)
            self.assertTrue(run.error_message)
        with patch.object(type(run), '_request', side_effect=requests.Timeout('continuationToken=secret')):
            self.assertFalse(run._attempt())
        self.assertNotIn('secret', run.error_message)
        self.assertIn('Timeout', run.error_message)

    def test_equal_row_count_cannot_replace_file_and_queue_stale_delivery(self):
        from openpyxl import load_workbook
        day = self.delivery_fixture(2)
        self.exports._ensure_files(self.config, day)
        files = self.exports._latest_day_files(self.config, day)
        sent, other = files['sent_invoice'], files['received_invoice']
        book = load_workbook(io.BytesIO(base64.b64decode(sent.file_data)))
        book.active['N2'] = 999
        modified = io.BytesIO()
        book.save(modified)
        book.close()
        digest = sent.file_content_digest
        sent.file_data = base64.b64encode(modified.getvalue())
        self.assertFalse(sent._valid_file_content(1))
        self.assertEqual(sent.file_content_digest, digest)
        with self.assertRaises(UserError):
            sent.action_send_telegram()
        self.assertFalse(sent.telegram_send_requested)
        self.assertEqual(self.deliver_mocked(), 1)
        self.assertTrue(other.telegram_sent_at)
        self.assertTrue(sent.generation_requested)
        self.exports._ensure_files(self.config, day)
        self.assertTrue(sent._file_source_ready())
        book = load_workbook(io.BytesIO(base64.b64decode(sent.file_data)), read_only=True)
        self.assertEqual(book.active['N2'].value, 10)
        book.close()
        sent.action_send_telegram()
        self.assertTrue(sent.telegram_send_requested)
        self.assertEqual(self.deliver_mocked(), 1)

    def test_malformed_delivery_acknowledgement_keeps_file_unsent(self):
        day = self.delivery_fixture(1)
        self.exports._ensure_files(self.config, day)
        report = self.exports._latest_day_files(self.config, day)['received_invoice']
        response = Mock(ok=True, status_code=200, reason='OK')
        response.json.return_value = {'ok': True, 'result': None}
        with patch('requests.post', return_value=response):
            self.exports._deliver_files_batch()
        self.assertFalse(report.telegram_sent_at)
        self.assertTrue(report.telegram_error)
        self.assertTrue(report.telegram_retry_at)

    def test_dashboard_partial_failure_is_counted_once(self):
        run = self.run_day('receipt')
        run.write({'state': 'partial', 'error_message': 'failed'})
        self.run_day('invoice').state = 'error'
        data = self.sync.get_dashboard_data(str(run.report_date), str(run.report_date), self.config.id)
        self.assertEqual(data['config_id'], self.config.id)
        self.assertEqual(data['retrievals']['partial'], 0)
        self.assertEqual(data['retrievals']['error'], 2)
        self.assertEqual(len(data['errors']), 2)

    def test_archived_connection_rejects_manual_network_actions(self):
        run = self.run_day('receipt')
        self.exports._queue_generation(self.config, run.report_date, 'receipt', 'sent')
        report = self.exports._latest_day_files(self.config, run.report_date)['sent_receipt']
        self.config.active = False
        for action in (run.action_retry, report.action_fetch_details):
            with self.assertRaises(UserError):
                action()

    def test_old_invalid_detail_cache_recovers_without_losing_source(self):
        day = self.ready_day()
        good = self.detail_row(day, 'good', detail='{"total":10,"taxes":{}}')
        bad = self.detail_row(day, 'repair', detail='{"taxes":{}}')
        bad.detail_raw_json = '{"receipt":{"uuid":"repair"}}'
        self.exports._ensure_files(self.config, day)
        report = self.exports._latest_day_files(self.config, day)['sent_receipt']
        self.assertEqual((report.generation_state, report.details_pending), ('details', 1))
        self.assertFalse(report.file_data)
        self.assertFalse(bad.detail_json)
        self.assertEqual(bad.detail_raw_json, '{"receipt":{"uuid":"repair"}}')
        self.assertTrue(good.detail_json)
        with patch.object(type(self.sync), '_request', return_value=self.detail_response('repair').json()) as request:
            self.assertEqual(self.exports._enrich_details(self.config, 'receipt', day, 'sent'), 1)
        self.assertTrue(request.call_args.args[1].endswith('/repair/raw'))
        self.exports._ensure_files(self.config, day)
        self.assertEqual((report.generation_state, report.file_verified_rows), ('ready', 2))

    def test_callback_is_authenticated_scoped_and_idempotent(self):
        from odoo.addons.ab_tax_eta_archive.controllers import callback
        other = self.config.copy({'name': 'Other callback configuration'})
        self.config.callback_key = 'qa-callback'
        run = self.run_day('receipt', age=40)
        run._attempt()
        part = self.first_package(run)
        part.package_id = 'shared-id'
        other_run = self.sync.create({'config_id': other.id, 'report_date': run.report_date,
                                      'direction': 'sent', 'kind': 'receipt', 'utc_day': True})
        other_part = self.env['ab_tax_eta_archive_package'].create({
            'sync_id': other_run.id, 'start_at': part.start_at, 'end_at': part.end_at,
            'package_id': part.package_id})
        req = Mock(env=self.env)
        req.httprequest.content_length = 160
        req.httprequest.path = '/notifications/receiptpackages'
        req.httprequest.headers = {}
        req.make_json_response.side_effect = lambda body, status=200: callback.http.Response(
            json.dumps(body), status=status, content_type='application/json')
        msg = {'PackageId': 'shared-id', 'type': 'invalid'}
        req.httprequest.get_json.return_value = {'type': 'ReceiptPackageDownloadReady',
                                                 'message': [msg], 'count': 1}
        handler = callback.EtaCallback()
        with patch.object(callback, 'request', req):
            self.assertEqual(handler.receive(self.config.id).status_code, 401)
            req.httprequest.headers = {'Authorization': 'ApiKey qa-callback'}
            self.assertEqual(handler.receive(self.config.id).status_code, 400)
            self.assertFalse(part.notified_at)
            msg['type'] = 'receipt-package-ready'
            self.assertEqual(handler.receive(self.config.id).status_code, 200)
            self.assertTrue(part.notified_at)
            self.assertFalse(other_part.notified_at)
            part.notified_at = fields.Datetime.now() - timedelta(hours=1)
            original = part.notified_at
            self.assertEqual(handler.receive(self.config.id).status_code, 200)
            self.assertEqual(part.notified_at, original)
            self.assertFalse(part.imported)
            self.assertFalse(part.payload_json)

    def test_package_diagnostic_names_first_unfinished_part_of_latest_round(self):
        run = self.run_day('receipt', age=45)
        run._attempt()
        old = run.package_ids.sorted('start_at')
        old[0].package_id = 'obsolete'
        run.checkpoint = False
        run._attempt()
        parts = (run.package_ids - old).sorted('start_at')
        parts[0].imported = True
        parts[1].package_id = 'current'
        self.assertIn('package=current ', run._checkpoint_label())

    def test_auth_contracts_and_invalid_lifetime(self):
        self.auth.stop()
        try:
            invoice_id = self.config.invoice_client_id
            receipt_id = 'qa-pos-' + uuid4().hex
            self.config.write({'environment': 'preproduction', 'invoice_client_id': invoice_id,
                               'invoice_client_secret': 'erp-secret', 'receipt_auth_mode': 'pos',
                               'receipt_client_id': receipt_id, 'receipt_client_secret': 'pos-secret',
                               'pos_serial': 'qa-serial', 'pos_os_version': '1',
                               'pos_model_framework': '2', 'pos_preshared_key': 'shared'})
            with patch.object(type(self.sync), '_request', return_value={
                    'access_token': 'qa-token', 'expires_in': 3600}) as issue:
                self.config._eta_auth_headers('invoice')
                self.assertEqual(issue.call_args.kwargs['auth'], (invoice_id, 'erp-secret'))
                self.config._eta_auth_headers('invoice')
                self.assertEqual(issue.call_count, 1)
                self.config._eta_auth_headers('receipt')
                self.assertEqual(issue.call_args.kwargs['headers']['posserial'], 'qa-serial')
                self.assertEqual(issue.call_args.kwargs['data']['client_id'], receipt_id)
                issue.return_value = {'access_token': 'invalid', 'expires_in': ['bad']}
                with self.assertRaises(UserError):
                    self.config._eta_auth_headers('invoice', force_refresh=True)
        finally:
            self.auth.start()

    def test_dedicated_erp_profiles_authenticate_independently(self):
        self.auth.stop()
        try:
            invoice_id = self.config.invoice_client_id
            receipt_id = 'qa-receipts-' + uuid4().hex
            self.config.write({'receipt_auth_mode': 'separate_taxpayer',
                               'receipt_client_id': receipt_id, 'receipt_client_secret': 'receipt-secret'})
            self.assertEqual(self.config._receipt_package_auth_kind(), 'receipt')
            invoice_state = self.config._detail_rate_owner('invoice')
            receipt_state = self.config._detail_rate_owner('receipt')
            self.assertNotEqual(invoice_state._state_key('authentication'),
                                receipt_state._state_key('authentication'))

            def issue(method, url, **kwargs):
                client_id, _secret = kwargs['auth']
                self.assertNotIn('headers', kwargs)
                if client_id == invoice_id:
                    # Simulate the receipt worker authenticating while the invoice
                    # worker holds its authentication lock and waits for ETA.
                    self.assertEqual(self.config._eta_auth_headers('receipt')[1]['Authorization'],
                                     'Bearer ' + receipt_id)
                return {'access_token': client_id, 'expires_in': 3600, 'token_type': 'Bearer'}

            with patch.object(type(self.sync), '_request', side_effect=issue) as request:
                headers = self.config._eta_auth_headers('invoice')[1]
                self.assertEqual(headers['Authorization'], 'Bearer ' + invoice_id)
                self.assertEqual(request.call_count, 2)
                self.config._eta_auth_headers('invoice')
                self.config._eta_auth_headers('receipt')
                self.assertEqual(request.call_count, 2)
                self.config._eta_auth_headers('invoice', force_refresh=True,
                                              rejected_authorization='Bearer older-token')
                self.assertEqual(request.call_count, 2)
                # A second archive with the same credentials uses the same cache.
                duplicate = self.config.copy({'name': 'Duplicate credential test'})
                duplicate._eta_auth_headers('receipt')
                self.assertEqual(request.call_count, 2)

            receipt_state._defer_detail_requests('receipt_raw', 120)
            self.assertGreater(receipt_state._next_request_at('receipt_raw'), time.time() + 119)
            self.assertEqual(invoice_state._next_request_at('receipt_raw'), 0)
            self.config.receipt_auth_mode = 'taxpayer'
            self.assertEqual(self.config._receipt_package_auth_kind(), 'invoice')
            self.assertEqual(self.config._detail_rate_owner('receipt')._state_key('authentication'),
                             invoice_state._state_key('authentication'))
        finally:
            self.auth.start()

    def test_authentication_cooldown_survives_business_rollback(self):
        self.auth.stop()
        try:
            response = requests.Response()
            response.status_code = 429
            response.url = 'https://id.eta.gov.eg/connect/token'
            response._content = b'{}'
            response._content_consumed = True
            response.headers['Retry-After'] = '120'
            with patch('requests.sessions.Session.request', return_value=response) as request:
                with self.assertRaises(EtaRequestDeferred):
                    with self.env.cr.savepoint():
                        self.config._eta_auth_headers('invoice')
                with self.assertRaises(EtaRequestDeferred) as deferred:
                    self.config._eta_auth_headers('invoice')
                self.assertGreater(deferred.exception.delay, 119)
                self.assertEqual(request.call_count, 1)
        finally:
            self.auth.start()

    def test_failed_credentials_are_cached_until_changed_or_tested(self):
        self.auth.stop()
        try:
            with patch.object(type(self.sync), '_request', side_effect=UserError('invalid_client')) as issue:
                for _attempt in range(2):
                    with self.assertRaises(UserError):
                        self.config._eta_auth_headers('invoice')
                self.assertEqual(issue.call_count, 1)
                with self.assertRaises(UserError):
                    self.config.action_test_invoice_authentication()
                self.assertEqual(issue.call_count, 2)
                self.config.invoice_client_secret = 'rotated-secret'
                issue.side_effect = None
                issue.return_value = {'access_token': 'rotated-token', 'expires_in': 3600}
                self.assertEqual(self.config._eta_auth_headers('invoice')[1]['Authorization'],
                                 'Bearer rotated-token')
                self.assertEqual(issue.call_count, 3)
        finally:
            self.auth.start()

    def test_historical_receipt_packages_use_dedicated_erp_profile(self):
        self.config.receipt_auth_mode = 'separate_taxpayer'
        run = self.run_day('receipt', age=45)
        run._attempt()
        with patch.object(type(self.config), '_eta_auth_headers',
                          return_value=('https://eta.invalid', {})) as auth:
            with patch.object(type(run), '_request', return_value={'packageId': 'qa-dedicated-package'}):
                run._attempt()
            self.assertEqual(auth.call_args.args[0], 'receipt')
            self.assertEqual(run.package_ids.sorted('start_at')[0].package_id, 'qa-dedicated-package')
            self.config.receipt_auth_mode = 'pos'
            with patch.object(type(run), '_request', return_value={'result': [], 'metadata': {'totalPages': 1}}):
                run._attempt()
            self.assertEqual(auth.call_args.args[0], 'invoice')

    def test_synthetic_6431_receipts_recover_details_and_xlsx(self):
        """Reproduce the reported saved/ready counts with synthetic identifiers only."""
        from openpyxl import load_workbook
        from odoo.addons.ab_tax_eta_archive.models.eta_export import _detail_values
        day = self.ready_day()
        run = self.sync.search([('config_id', '=', self.config.id), ('report_date', '=', day),
                                ('kind', '=', 'receipt'), ('direction', '=', 'sent')])
        run.write({'state': 'partial', 'item_count': 6431})
        model = self.env['ab_tax_eta_archive_receipt']
        ready = json.dumps(_detail_values(self.detail_response('synthetic').json(), 'receipt'))
        for start in range(0, 6431, 500):
            batch = []
            for number in range(start, min(start + 500, 6431)):
                vals = model._eta_values(self.item(run, f'qa-{number}'), 'sent', self.config)
                if number < 2915:
                    vals['detail_json'] = ready
                batch.append(vals)
            model.create(batch)

        self.exports._ensure_files(self.config, day)
        report = self.exports._latest_day_files(self.config, day)['sent_receipt']
        self.assertEqual((report.generation_state, report.archived_count,
                          report.details_ready, report.details_pending), ('waiting', 6431, 2915, 3516))
        self.assertFalse(report.file_data)
        run.state = 'done'
        self.exports._ensure_files(self.config, day)
        self.assertEqual(report.generation_state, 'details')
        self.assertFalse(report.file_data)

        def fetch(method, url, **kwargs):
            return self.detail_response(url.split('/')[-2]).json()

        with patch.object(type(self.sync), '_request', side_effect=fetch) as raw:
            for _batch in range(44):
                self.exports._enrich_details(self.config, 'receipt', day, 'sent', batch_size=80)
            self.assertEqual(raw.call_count, 3516)
        self.exports._ensure_files(self.config, day)
        self.assertEqual((report.generation_state, report.details_ready, report.details_pending,
                          report.file_verified_rows), ('ready', 6431, 0, 6431))
        self.assertTrue(report._file_source_ready())
        book = load_workbook(io.BytesIO(base64.b64decode(report.file_data)), read_only=True)
        try:
            ids = [row[15] for row in book.active.iter_rows(min_row=2, values_only=True)]
            self.assertEqual(len(ids), 6431)
            self.assertEqual(set(ids), {f'qa-{number}' for number in range(6431)})
        finally:
            book.close()

    def test_sparse_receipt_request_count_benchmark(self):
        run=self.run_day('receipt')
        with patch.object(type(run),'_request',return_value=self.receipt_page([],0)) as request:
            for _ in range(24):
                run._attempt()
        self.assertEqual(request.call_count, 24)
        self.assertEqual(run.state, 'done')


result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EtaArchiveTests))
env.cr.rollback()
if not result.wasSuccessful():
    raise RuntimeError('ETA validation failed')
