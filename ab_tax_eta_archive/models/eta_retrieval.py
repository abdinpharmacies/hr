"""Bounded, restartable retrieval. Each call saves at most one API page."""
import copy
import logging
import time
from collections import deque
from datetime import datetime, timedelta, timezone

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .eta_policy import (TICK, api_stamp, api_inclusive_end, hourly_intervals,
                         latest_submission_day, split_interval)
from .eta_document import align_eta_issue_dates, update_eta_document
from .eta_export import _financial_number
from .eta_sync import (EtaRequestDeferred, EtaSearchLimit, EtaSearchNoResult,
                       EtaHttpError, ETA_MAX_RECEIPTS_PER_SEARCH,
                       ETA_INVOICE_SEARCH_DELAY, ETA_RECEIPT_SEARCH_DAYS,
                       ETA_RECEIPT_SEARCH_DELAY, eta_failure_message, eta_task_lock,
                       eta_cron_transaction)

_logger = logging.getLogger(__name__)
INVOICE_SEGMENT_ROW_LIMIT = 1000


def _child_search_windows(left, right, parent):
    first, second = split_interval(left, right)
    # Place the cut between seconds whenever possible so the two API
    # queries address distinct seconds even if ETA rounds a filter.
    boundary = second[0].replace(microsecond=0)
    if boundary <= left:
        boundary += timedelta(seconds=1)
    if left < boundary <= right:
        first, second = (left, boundary - TICK), (boundary, right)
        replay_mode = {'whole_seconds': True} if parent.get('whole_seconds') else {}
    else:
        # Both children occupy one second. Widening them here would
        # immediately request the identical parent result set twice.
        replay_mode = {}
    return [dict(start=api_stamp(a), end=api_stamp(b), **replay_mode)
            for a, b in (first, second)]


class EtaRetrieval(models.Model):
    _inherit = 'ab_tax_eta_archive_sync'

    state = fields.Selection(selection_add=[('partial', 'Partial')],
                             ondelete={'partial': 'set default'})
    checkpoint = fields.Json(readonly=True, copy=False,
                             groups='ab_tax_eta_archive.group_eta_manager')
    manual_replay_pending = fields.Boolean(compute='_compute_manual_replay_pending',
                                           store=True, prefetch=False)
    last_error = fields.Text(readonly=True, copy=False)
    utc_day = fields.Boolean(string='UTC submission day', readonly=True, copy=False)
    coverage_timezone = fields.Char(string='Submission Coverage Timezone', readonly=True, copy=False)
    archive_timezone = fields.Selection(related='config_id.archive_timezone', readonly=True)
    coverage_current = fields.Boolean(string='Current Day Coverage', compute='_compute_coverage_current')
    hourly_submissions = fields.Json(compute='_compute_hourly_submissions')

    @api.model
    def _coverage_domain(self, config):
        domain = fields.Domain('coverage_timezone', '=', config.archive_timezone)
        if config.archive_timezone == 'UTC':
            domain |= fields.Domain('coverage_timezone', '=', False) & fields.Domain('utc_day', '=', True)
        return domain

    def _has_current_coverage(self):
        self.ensure_one()
        basis = self.coverage_timezone or ('UTC' if self.utc_day else False)
        return basis == self.config_id.archive_timezone

    @api.depends('coverage_timezone', 'utc_day', 'config_id.archive_timezone')
    def _compute_coverage_current(self):
        for run in self:
            run.coverage_current = run._has_current_coverage()

    @api.depends('config_id', 'config_id.archive_timezone', 'kind', 'direction', 'report_date', 'state',
                 'item_count', 'checkpoint', 'utc_day', 'coverage_timezone',
                 'package_ids.imported')
    def _compute_hourly_submissions(self):
        for run in self:
            config = run.config_id
            start, end = config._day_bounds(run.report_date)
            model = self.env['ab_tax_eta_archive_' + run.kind].with_context(tz='UTC')
            counts = dict(model._read_group(fields.Domain([
                ('config_id', '=', run.config_id.id), ('direction', '=', run.direction),
                ('received_at', '>=', start.replace(tzinfo=None)), ('received_at', '<', end.replace(tzinfo=None)),
            ]), ['received_at:hour'], ['__count']))
            # Only expose counts and coverage, never the manager-only pagination tokens.
            current_coverage = run._has_current_coverage()
            cp = (run.sudo().checkpoint or {}) if current_coverage else {}
            windows = cp.get('windows') or []
            horizon = cp.get('planned_until') or cp.get('covered_until') or ''
            remaining = [(w['start'], w['end']) for w in windows]
            if cp.get('hourly_packages'):
                parts = run.package_ids
                current = max(parts.mapped('retrieval_round'), default=0)
                leaves = parts.filtered(lambda p: p.retrieval_round == current and p.state != 'split')
                horizon = api_stamp(end) if leaves else ''
                remaining = [(api_stamp(p.start_at.replace(tzinfo=timezone.utc)),
                              api_stamp(p.end_at.replace(tzinfo=timezone.utc))) for p in leaves if not p.imported]
            rows = []
            for left, right in hourly_intervals(start, end):
                a, b = api_stamp(left), api_stamp(right)
                checked = (current_coverage and run.state == 'done') or (
                    (cp.get('hourly') or cp.get('hourly_packages')) and b < horizon and
                    not any(lo <= b and hi >= a for lo, hi in remaining))
                local_left = config._local_datetime(left)
                local_right = config._local_datetime(right)
                # UTC grouping matches the actual API intervals, including a
                # fractional-hour first or last interval in other timezones.
                hour = left.replace(minute=0, second=0, microsecond=0, tzinfo=None)
                rows.append({'key': a, 'start': local_left.strftime('%Y-%m-%d %H:%M:%S %z'),
                             'end': local_right.strftime('%H:%M:%S %z'),
                             'count': counts.get(hour, 0), 'checked': bool(checked)})
            run.hourly_submissions = rows
    completed_at = fields.Datetime(readonly=True, copy=False)
    next_attempt_at = fields.Datetime(readonly=True, copy=False)

    @api.depends('checkpoint')
    def _compute_manual_replay_pending(self):
        for run in self:
            run.manual_replay_pending = bool((run.checkpoint or {}).get('manual_rescan'))

    @api.model
    def _cron_sync(self, kind='invoice'):
        if kind not in ('invoice', 'receipt'):
            raise ValueError('Unsupported ETA stream')
        # Separate cursor keeps the advisory lock alive across progress commits.
        with eta_cron_transaction(self.env, f'{kind} retrieval'), \
                eta_task_lock(self.env, 10 if kind == 'invoice' else 11) as acquired:
            if not acquired:
                return
            deadline = min(time.monotonic() + 25,
                           self.env.context.get('cron_end_time', float('inf')) - 2)
            # Odoo can call us again with a fresh progress record but the same
            # nearly expired deadline. An empty return would mark the job done.
            budget = 1 + (ETA_INVOICE_SEARCH_DELAY if kind == 'invoice' else ETA_RECEIPT_SEARCH_DELAY)
            cron = self.env['ir.cron'] if self.env.context.get('cron_id') else None
            if time.monotonic() + budget >= deadline:
                if cron is not None:
                    cron._commit_progress(remaining=1)
                return
            configs = self.env['ab_tax_eta_archive_config'].search(fields.Domain('active', '=', True))
            # Newest submission dates first; rotate equally recent runs by last attempt.
            now = fields.Datetime.now()
            dates = {config.id: config._local_date(now) for config in configs}
            scopes = []
            coverage_scopes = []
            recent_scopes = []
            for config in configs:
                today = dates[config.id]
                connection = fields.Domain('config_id', '=', config.id)
                coverage = self._coverage_domain(config)
                coverage_scopes.append(connection & coverage)
                recent_scopes.append(connection & fields.Domain('report_date', '>=', today - timedelta(days=ETA_RECEIPT_SEARCH_DAYS)))
                scopes.append(connection & fields.Domain('report_date', '>=', config._fetch_start_date(kind)) &
                              fields.Domain('report_date', '<=', latest_submission_day(today)) &
                              (fields.Domain('state', '!=', 'done') | ~coverage |
                               fields.Domain('last_run_at', '=', False) |
                               (fields.Domain('report_date', '>=', today - timedelta(
                                   days=ETA_RECEIPT_SEARCH_DAYS if kind == 'receipt' else 14)) &
                                fields.Domain('last_run_at', '<', config._day_bounds(today)[0].replace(tzinfo=None))) |
                               fields.Domain('last_run_at', '<', now - timedelta(days=30))))
            if not scopes:
                return
            eligible = (
                fields.Domain.OR(scopes) & fields.Domain('kind', '=', kind) &
                (fields.Domain('next_attempt_at', '=', False) | fields.Domain('next_attempt_at', '<=', now)) &
                (fields.Domain('error_message', '=', False) | fields.Domain('last_run_at', '=', False) |
                 fields.Domain('last_run_at', '<=', now - timedelta(minutes=5))))
            order = 'report_date desc, last_run_at asc NULLS FIRST, config_id, direction'
            with requests.Session() as session:
                replay = self.browse()
                replay_advanced = False
                if kind == 'receipt':
                    replay = self.search(eligible & fields.Domain('manual_replay_pending', '=', True),
                                         order=order, limit=1)
                    if replay and time.monotonic() + 2 < deadline:
                        replay_advanced = replay.with_context(eta_request_session=session,
                                                              eta_retrieval_deadline=deadline)._attempt()
                        if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(
                                int(bool(replay_advanced)), remaining=1):
                            return
                for config in configs:
                    latest = min(latest_submission_day(dates[config.id]),
                                 config._local_date(config._retrieval_cutoff()))
                    if config._fetch_start_date(kind) <= latest and not self._ensure_run_days(config, latest, kind=kind):
                        return
                # A refresh makes a completed day partial again. Drain runnable
                # searches in that stream first, even across short cron callbacks.
                complete = fields.Domain('state', '=', 'done') & fields.Domain.OR(coverage_scopes)
                unfinished = eligible & ~complete
                runs = self.search(unfinished, order=order, limit=199)
                refresh_domain = eligible & complete
                package = self.browse()
                if kind == 'receipt':
                    # A year of historical packages can fill the entire candidate
                    # list. Reserve a turn for each API, rotating within each by
                    # last attempt so recent searches do not age out in the queue.
                    search_days = fields.Domain.OR(recent_scopes)
                    search = self.search(unfinished & search_days, order=order, limit=1)
                    package = self.search(unfinished & ~search_days, order=order, limit=1)
                    runs = search | package | runs
                    if package:
                        refresh_domain &= search_days
                busy = {(run.config_id.id, run.direction) for run in runs
                        if not run.error_message and (kind == 'invoice' or run.report_date >=
                            dates[run.config_id.id] - timedelta(days=ETA_RECEIPT_SEARCH_DAYS))}
                for config_id, direction in busy:
                    refresh_domain &= ~(fields.Domain('config_id', '=', config_id) &
                                        fields.Domain('direction', '=', direction))
                refresh = self.search(refresh_domain, order=order, limit=1)
                pending = deque(runs)
                if refresh:
                    pending.append(refresh)
                consecutive = 0
                package_work = False
                while pending:
                    if time.monotonic() + budget >= deadline:
                        if cron is not None:
                            cron._commit_progress(remaining=1)
                        return
                    run = pending.popleft()
                    advanced = run.with_context(eta_request_session=session,
                                                eta_retrieval_deadline=deadline)._attempt()
                    queue = (run.checkpoint or {}).get('windows') if advanced else None
                    if advanced and run.state == 'partial':
                        if run.next_attempt_at and run.next_attempt_at > fields.Datetime.now():
                            queue = None
                        elif (run.checkpoint or {}).get('hourly_packages'):
                            package_work = True
                        elif not queue:
                            # The safety cutoff is moving. Avoid polling the
                            # last few seconds of yesterday on every callback.
                            run.next_attempt_at = fields.Datetime.now() + timedelta(minutes=5)
                    # Read adjacent pages close together to reduce changes in
                    # ETA totals. Yield after three calls or a window change.
                    if (kind == 'receipt' and queue and queue[0].get('page', 1) > 1
                            and consecutive < 2):
                        consecutive += 1
                        pending.appendleft(run)
                    else:
                        consecutive = 0
                        if queue:
                            # Continue the newest runnable date, after giving its
                            # other directions/connections and a reserved package
                            # request a turn. Older dates follow when it finishes
                            # or defers. Completed-day refreshes stay at the end.
                            position = next((index for index, waiting in enumerate(pending)
                                             if waiting == refresh or (
                                                 waiting.report_date < run.report_date and waiting != package)),
                                            len(pending))
                            pending.insert(position, run)
                    if cron is not None:
                        if not cron._commit_progress(int(bool(advanced)), remaining=1):
                            return
            if cron is not None:
                ready = (replay_advanced and replay.manual_replay_pending and not replay.next_attempt_at
                         and not replay.error_message and bool((replay.checkpoint or {}).get('windows')))
                cron._commit_progress(remaining=int(bool(ready or package_work)))

    def _cron_attempt(self, run):
        deadline = time.monotonic() + 25
        with requests.Session() as session:
            run = run.with_context(eta_request_session=session, eta_retrieval_deadline=deadline)
            result = run._attempt()
            # Keep the synchronous form action bounded and leave the next
            # checkpoint for cron if ETA has more pages.
            for _ in range(2):
                if (not result or run.kind != 'receipt' or not (run.checkpoint or {}).get('windows')
                        or time.monotonic() + 2 >= deadline):
                    break
                result = run._attempt()
        return result is not False, result is not False

    def _saved_submission_count(self):
        self.ensure_one()
        start, end = self.config_id._day_bounds(self.report_date)
        return self.env['ab_tax_eta_archive_' + self.kind].search_count(fields.Domain([
            ('config_id', '=', self.config_id.id), ('direction', '=', self.direction),
            ('received_at', '>=', start.replace(tzinfo=None)),
            ('received_at', '<', end.replace(tzinfo=None)),
        ]))

    def _manual_result(self, message=None):
        self.ensure_one()
        labels = self.fields_get(['state', 'item_count', 'next_attempt_at'], ['string', 'selection'])
        state = dict(labels['state']['selection'])[self.state]
        lines = [message] if message else []
        lines.append(f"{state} · {labels['item_count']['string']}: {self.item_count}")
        if (self.checkpoint or {}).get('windows'):
            lines.append(self._checkpoint_label())
        if self.next_attempt_at and self.next_attempt_at > fields.Datetime.now():
            lines.append(f"{labels['next_attempt_at']['string']}: {self.config_id._format_archive_datetime(self.next_attempt_at)}")
        if self.error_message:
            lines.append(self.error_message)
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'message': '\n'.join(lines), 'type': 'warning' if self.error_message else 'info',
                           'sticky': True, 'next': {'type': 'ir.actions.client', 'tag': 'reload'}}}

    def action_fetch_day_again(self):
        self.ensure_one()
        self.check_access('write')
        if not self.try_lock_for_update():
            raise UserError(_('Retrieval is busy. Try again after the current step.'))
        self.invalidate_recordset()
        today = self.config_id._local_date()
        if (self.kind != 'receipt' or not self.config_id.active or
                not max(self.config_id._fetch_start_date('receipt'), today - timedelta(days=ETA_RECEIPT_SEARCH_DAYS))
                <= self.report_date <= latest_submission_day(today)):
            raise UserError(_('Choose a recent receipt submission day on an active connection.'))
        self._begin_archive_day()
        previous = self.checkpoint or {}
        if not previous.get('manual_rescan'):
            start, _end = self.config_id._day_bounds(self.report_date)
            self.write({'checkpoint': {'basis': 'received', 'manual_rescan': True,
                                       'hourly': True,
                                       'covered_until': api_stamp(start), 'previous': previous},
                        'search_round': self.search_round + 1,
                        'state': 'partial', 'completed_at': False, 'error_message': False,
                        'next_receipt_window_at': start.replace(tzinfo=None)})
        self.env.ref('ab_tax_eta_archive.cron_eta_sync_receipts')._trigger()
        self.item_count = self._saved_submission_count()
        return self._manual_result(_('The receipt day is queued for a full search.'))

    def action_retry(self):
        self.check_access('write')
        if any(not run.config_id.active or run.report_date < run.config_id._fetch_start_date(run.kind)
               for run in self):
            raise UserError(_('Choose an active ETA connection and a date on or after its start date.'))
        if len(self) == 1 and self.kind == 'receipt' and self.manual_replay_pending:
            # Fetch Day Again already handed this checkpoint to the receipt cron.
            self.env.ref('ab_tax_eta_archive.cron_eta_sync_receipts')._trigger(at=self.next_attempt_at or None)
            return self._manual_result(_('The receipt day is queued for a full search.'))
        for run in self:
            if len(self) == 1 and not run.try_lock_for_update():
                raise UserError(_('Retrieval is busy. Try again after the current step.'))
            self._cron_attempt(run.with_context(eta_manual_retry=len(self) == 1))
        if len(self) == 1:
            self.item_count = self._saved_submission_count()
            return self._manual_result()

    def _attempt(self, auth_cache=None):
        self.ensure_one()
        if not self.config_id.active or self.report_date < self.config_id._fetch_start_date(self.kind):
            return False
        if self.next_attempt_at and self.next_attempt_at > fields.Datetime.now():
            return False
        # Negative IDs cannot collide with the positive task locks. Manual and
        # cron requests share this lock; backend death releases it automatically.
        with eta_task_lock(self.env, -self.id) as acquired:
            if not acquired:
                if self.env.context.get('eta_manual_retry'):
                    raise UserError(_('Retrieval is busy. Try again after the current step.'))
                return False
            try:
                with self.env.cr.savepoint():
                    if not self.try_lock_for_update():
                        return False
                    self.invalidate_recordset()
                    if self.next_attempt_at and self.next_attempt_at > fields.Datetime.now():
                        return False
                    if self.next_attempt_at:
                        self.next_attempt_at = False
                    before = self._retrieval_progress()
                    result = self._retrieve()
                    if result is None:
                        self.write({'state': 'partial' if self.checkpoint or self.item_count
                                    or self.package_ids else 'pending',
                                    'last_run_at': fields.Datetime.now(), 'error_message': False,
                                    'completed_at': False})
                        if before == self._retrieval_progress():
                            return False
                    else:
                        count, _dates = result
                        self.segment_ids.filtered(lambda row: row.state == 'error').write({'state': 'resolved'})
                        self.write({'state': 'done', 'item_count': count,
                                    'last_run_at': fields.Datetime.now(),
                                    'completed_at': fields.Datetime.now(), 'error_message': False,
                                    'next_receipt_window_at': False, 'next_attempt_at': False})
            except EtaRequestDeferred as exc:
                if exc.config is not None:
                    exc.config._defer_detail_requests(exc.endpoint, exc.delay)
                if exc.delay:
                    self.next_attempt_at = fields.Datetime.now() + timedelta(seconds=exc.delay)
                self.last_run_at = fields.Datetime.now()
                return False
            except (requests.RequestException, UserError, ValueError, KeyError, TypeError) as exc:
                # Page writes and its checkpoint roll back together. Earlier pages
                # remain committed; retry starts at this exact page/window.
                message = (self._checkpoint_label() + '\n' + eta_failure_message(exc))[:2000]
                self.write({'state': 'partial' if self.checkpoint or self.item_count else 'error',
                            'last_run_at': fields.Datetime.now(), 'completed_at': False,
                            'error_message': message, 'last_error': message})
                _logger.warning('ETA retrieval failed config=%s kind=%s direction=%s day=%s '
                                'checkpoint=%s error_type=%s', self.config_id.id, self.kind,
                                self.direction, self.report_date,
                                self._checkpoint_label(), type(exc).__name__)
                return False
        self.env['ab_tax_eta_archive_export']._wake_detail_cron(self.kind)
        if result is not None:
            model = self.env['ab_tax_eta_archive_' + self.kind]
            start, end = self.config_id._day_bounds(self.report_date)
            exports = self.env['ab_tax_eta_archive_export']
            category = self.direction + '_' + self.kind
            waiting = exports.search(fields.Domain([
                ('config_id', '=', self.config_id.id), ('category', '=', category),
                ('report_date', '>=', self.report_date - timedelta(days=3)),
                ('report_date', '<=', self.report_date), ('generation_state', '=', 'waiting'),
            ]))
            if waiting:
                waiting.write({'generation_requested': True, 'generation_retry_at': False})
                exports._wake_cron('cron_eta_prepare_files')
            for issue_day, in model._read_group(fields.Domain([
                    ('config_id', '=', self.config_id.id), ('direction', '=', self.direction),
                    ('received_at', '>=', start.replace(tzinfo=None)),
                    ('received_at', '<', end.replace(tzinfo=None))]), ['report_date:day'], []):
                self.env['ab_tax_eta_archive_export']._queue_generation(
                    self.config_id, issue_day, self.kind, self.direction)
        return True

    def _retrieval_progress(self):
        # Include lifecycle timestamps and renewal state, not just page offsets.
        return (copy.deepcopy(self.checkpoint), self.item_count, self.next_attempt_at,
                self.package_ids.read(['state', 'package_id', 'import_offset', 'imported',
                                      'status_page', 'remote_status',
                                      'status_checked_at', 'request_history', 'remote_error']))

    def _checkpoint_label(self):
        queue = (self.checkpoint or {}).get('windows') or []
        if not queue:
            parts = self.package_ids
            current = max(parts.mapped('retrieval_round'), default=0)
            part = parts.filtered(lambda row: row.retrieval_round == current and
                                  row.state != 'split' and not row.imported).sorted('start_at')[:1]
            if part:
                return 'package=%s window=%s/%s imported=%s' % (
                    part.package_id or 'not-requested', self.config_id._format_archive_datetime(part.start_at),
                    self.config_id._format_archive_datetime(part.end_at), part.import_offset)
            return 'new retrieval'
        win = queue[0]
        # Tokens and document identifiers must never appear in logs.
        return '%s/%s page=%s saved=%s' % (
            self.config_id._format_archive_datetime(datetime.fromisoformat(win['start'].replace('Z', '+00:00'))),
            self.config_id._format_archive_datetime(datetime.fromisoformat(win['end'].replace('Z', '+00:00'))),
            win.get('page', 1), win.get('count', 0))

    def _repartition_receipt_window(self, checkpoint, left, right, message, observed_total=None):
        """Retain saved rows and the abandoned page checkpoint; replay child ranges."""
        win = checkpoint['windows'][0]
        # Narrow a widened hour to minutes once. If that query is unstable
        # too, split the exact interval instead of retrying the same pages.
        try_minutes = (win.get('replay_unit') == 'hour' and not win.get('minute_rejected')
                       and (left.minute != 0 or right.minute != 59))
        if try_minutes or (right - left < TICK and (
                win.get('replay_unit') or win.get('page', 1) > 1 or len(checkpoint['windows']) > 1)):
            windows = checkpoint['windows']
            retry = {key: win[key] for key in ('start', 'end', 'replay_unit', 'minute_rejected') if key in win}
            if try_minutes:
                retry['replay_unit'] = 'minute'
            due = fields.Datetime.now() + timedelta(minutes=5)
            if len(windows) > 1:
                retry['retry_after'] = fields.Datetime.to_string(due)
                checkpoint.setdefault('last_window_end', max(w['end'] for w in windows))
            windows.pop(0)
            windows.append(retry)
            windows.sort(key=lambda w: w.get('retry_after', ''))
            self.write({'checkpoint': checkpoint, 'last_error': message,
                        'next_receipt_window_at': datetime.fromisoformat(
                            windows[0]['start'].replace('Z', '+00:00')).replace(tzinfo=None),
                        'next_attempt_at': windows[0].get('retry_after') if len(windows) > 1 else due})
            return
        if right - left < TICK:
            raise ValidationError(_(
                'ETA receipt results remain inconsistent within one millisecond. Retry this retrieval after ETA stabilizes.'))
        windows = checkpoint['windows']
        parent = copy.deepcopy(windows[0])
        # Archived UUIDs remain in document rows; do not duplicate thousands of
        # IDs at every split depth in the diagnostic history.
        parent['saved_uuid_count'] = len(parent.pop('uuids', []))
        checkpoint.setdefault('repartitions', []).append({
            'checkpoint': parent, 'reason': message, 'observed_total': observed_total,
            'at': fields.Datetime.to_string(fields.Datetime.now()),
        })
        windows[:1] = _child_search_windows(left, right, parent)
        # A busy hour can split repeatedly before the next hour gets a
        # single request. Give later hours a turn after a sub-hour mismatch.
        # Keep every child and the true end even if the gap finishes last.
        hour_end = left.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        hour_start = api_stamp(hour_end - timedelta(hours=1))
        boundary = api_stamp(hour_end)
        if (right < hour_end and right + TICK - left < timedelta(hours=1)
                and any(w['start'] >= boundary and not w.get('retry_after') for w in windows)):
            checkpoint.setdefault('last_window_end', max(w['end'] for w in windows))
            due = fields.Datetime.to_string(fields.Datetime.now() + timedelta(minutes=5))
            for window in windows:
                if hour_start <= window['start'] < boundary:
                    window['retry_after'] = max(due, window.get('retry_after', ''))
            windows.sort(key=lambda w: w.get('retry_after', ''))
            checkpoint['yield_once'] = True
        # This replaces only the inconsistent window, not prior coverage or
        # other queued windows. Upserts retain UUID idempotency during replay.
        self.write({'checkpoint': checkpoint, 'last_error': message,
                    'next_receipt_window_at': datetime.fromisoformat(
                        windows[0]['start'].replace('Z', '+00:00')).replace(tzinfo=None)})
        _logger.warning('ETA receipt window repartitioned config=%s day=%s direction=%s '
                        'window=%s/%s page=%s previous_total=%s observed_total=%s saved=%s',
                        self.config_id.id, self.report_date, self.direction,
                        parent['start'], parent['end'], parent.get('page', 1),
                        parent.get('total'), observed_total, self.item_count)

    def _begin_archive_day(self):
        """Reconcile issue dates and invalidate coverage from a previous timezone."""
        if self._has_current_coverage():
            return
        config = self.config_id
        model = self.env['ab_tax_eta_archive_' + self.kind]
        scope = (fields.Domain('config_id', '=', config.id) &
                 fields.Domain('direction', '=', self.direction))
        start, end = config._day_bounds(self.report_date)
        in_day = (fields.Domain('issued_at', '>=', start.replace(tzinfo=None)) &
                  fields.Domain('issued_at', '<', end.replace(tzinfo=None)))
        stored_day = fields.Domain('report_date', '=', self.report_date)
        mismatched = model.search_fetch(scope & fields.Domain('issued_at', '!=', False) &
                                        ((stored_day & ~in_day) | (in_day & ~stored_day)),
                                        ['issued_at', 'report_date', 'direction'])
        align_eta_issue_dates(mismatched, config)
        # The old tokens and package IDs cover different instant ranges. Keep
        # their history and let the normal resumable fetch build the new day.
        values = {'utc_day': config.archive_timezone == 'UTC',
                  'coverage_timezone': config.archive_timezone, 'next_receipt_window_at': False,
                  'item_count': self._saved_submission_count()}
        if self.checkpoint:
            values['checkpoint'] = {'previous': self.checkpoint,
                                    'manual_rescan': bool(self.checkpoint.get('manual_rescan'))}
        self.write(values)

    def _retrieve(self, auth_cache=None):
        self.ensure_one()
        start, full_end = self.config_id._day_bounds(self.report_date)
        cutoff = self.config_id._retrieval_cutoff()
        end = min(full_end, cutoff)
        today = self.config_id._local_date()
        if self.report_date > latest_submission_day(today) or start >= end:
            return None
        self._begin_archive_day()
        if self.kind == 'receipt' and self.report_date < today - timedelta(days=ETA_RECEIPT_SEARCH_DAYS):
            # Do not start a historical package until its entire day is eligible.
            if full_end > cutoff:
                return None
            result = self._retrieve_historical_receipts()
            if result is not None and self.checkpoint:
                self.checkpoint = False
            return result

        checkpoint = copy.deepcopy(self.checkpoint or {})
        reorganize = not checkpoint.get('hourly') and (
            bool(checkpoint) or self.state in ('partial', 'error') or bool(self.next_receipt_window_at))
        if self.kind == 'receipt' and (reorganize or not self.search_round or
                                       (self.state == 'done' and not checkpoint)):
            self.search_round += 1
        if reorganize:
            checkpoint = {'previous': checkpoint, 'preserve_existing': True,
                          'manual_rescan': bool(checkpoint.get('manual_rescan'))}
        checkpoint['hourly'] = True
        checkpoint['basis'] = 'received'
        windows = checkpoint.setdefault('windows', [])
        covered = (datetime.fromisoformat(checkpoint['covered_until'].replace('Z', '+00:00'))
                   if checkpoint.get('covered_until') else None)
        covered = covered.replace(tzinfo=timezone.utc) if covered else start
        if not windows and covered < end:
            checkpoint['planned_until'] = api_stamp(end)
            windows.extend({'start': api_stamp(a), 'end': api_stamp(b)}
                           for a, b in hourly_intervals(covered, end))
        if not windows:
            return (self.item_count, set()) if covered >= full_end else None
        # A deferred segment may sit behind the rest of the day. Restore it
        # to chronological order as soon as its cooldown expires.
        if (self.kind == 'receipt' and not checkpoint.pop('yield_once', False)
                and any(w.get('retry_after') for w in windows)):
            now = fields.Datetime.to_string(fields.Datetime.now())
            windows.sort(key=lambda w: (
                w.get('retry_after', '') > now,
                w['retry_after'] if w.get('retry_after', '') > now else '',
                w['start']))
        win = windows[0]
        retry_after = win.pop('retry_after', None)
        if retry_after and fields.Datetime.to_datetime(retry_after) > fields.Datetime.now():
            self.next_attempt_at = retry_after
            return None
        left = datetime.fromisoformat(win['start'].replace('Z', '+00:00'))
        right = datetime.fromisoformat(win['end'].replace('Z', '+00:00'))
        # A changed safety setting must never allow an old checkpoint past cutoff.
        if right >= cutoff:
            return None
        api_url, headers = self.config_id._eta_auth_headers(
            self.kind, session=self.env.context.get('eta_request_session'))
        page_started = time.monotonic()
        try:
            if self.kind == 'invoice':
                params = {'submissionDateFrom': api_stamp(left), 'submissionDateTo': api_inclusive_end(right),
                          'direction': 'Sent' if self.direction == 'sent' else 'Received', 'pageSize': 100}
                if win.get('token'):
                    params['continuationToken'] = win['token']
                payload = self._request('GET', api_url + '/api/v1.0/documents/search',
                                        headers=headers, params=params, allow_search_limit=True)
                page, metadata = payload.get('result'), payload.get('metadata')
                if not isinstance(page, list) or not isinstance(metadata, dict):
                    raise ValidationError(_('ETA invoice search returned an invalid page.'))
                token = metadata.get('continuationToken')
                finished = token == 'EndofResultSet'
                tokens = win.setdefault('tokens', [])
                if not finished and token and token in tokens and right - left >= TICK:
                    # Retrying a cyclic continuation token cannot advance this
                    # query. Restart only this interval as two independent queries.
                    raise EtaSearchLimit()
                if not finished and (not isinstance(token, str) or not token or token in tokens):
                    raise ValidationError(_('ETA invoice pagination stopped before the final page.'))
                if (not finished and win.get('count', 0) + len(page) >= INVOICE_SEGMENT_ROW_LIMIT
                        and right - left >= TICK):
                    raise EtaSearchLimit()
                if not finished:
                    tokens.append(token)
                    win['token'] = token
            else:
                page_no = win.get('page', 1)
                page_size = win.get('size', 100)
                known_pages = win.get('total_pages')
                # Recover old checkpoints that persisted totalCount but not
                # totalPages. Ignore tiny fixture/legacy totals below one full
                # page; numeric pagination can be unstable as ETA data changes.
                if (not known_pages and win.get('total', 0) >= page_size and page_size > 0):
                    known_pages = (win['total'] + page_size - 1) // page_size
                if known_pages and page_no > known_pages:
                    self._repartition_receipt_window(
                        checkpoint, left, right,
                        _('ETA receipt checkpoint passed the reported final page.'),
                        win.get('total'))
                    return None
                # Existing paginated checkpoints were created with ascending
                # sorting. Keep their original order until that window ends.
                sort_dir = win.setdefault('sort_dir', 'Asc' if page_no > 1 else 'Desc')
                params = {'Direction': 'Submitted' if self.direction == 'sent' else 'Received',
                          'DateTimeReceivedFrom': api_stamp(left), 'DateTimeReceivedTo': api_inclusive_end(right),
                          'SortBy': 'DateTimeReceived', 'SortDir': sort_dir}
                # If ETA returned a neighbouring fraction of a boundary second,
                # replay from page one with explicit whole-second query bounds.
                query_left = left.replace(microsecond=0)
                query_end = min(right.replace(microsecond=0) + timedelta(seconds=1), cutoff)
                if win.get('replay_unit') == 'hour':
                    query_left = max(start, left.replace(minute=0, second=0, microsecond=0))
                    query_end = min(end, right.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
                elif win.get('replay_unit') == 'minute':
                    query_left = max(start, left.replace(second=0, microsecond=0))
                    query_end = min(end, right.replace(second=0, microsecond=0) + timedelta(minutes=1))
                if win.get('whole_seconds') or win.get('replay_unit'):
                    params.update(DateTimeReceivedFrom=api_stamp(query_left),
                                  DateTimeReceivedTo=api_inclusive_end(query_end - TICK))
                try:
                    payload, size = self._request_receipt_page(
                        api_url, headers, params, page_no, page_size)
                except EtaHttpError as exc:
                    # Very old checkpoints may lack both total and totalPages.
                    # A late-page 400 only near the documented configurable
                    # result ceiling is enough evidence to retry narrower ranges;
                    # keep ETA's sanitized endpoint/code/correlation diagnostic.
                    near_result_cap = win.get('count', 0) >= (
                        ETA_MAX_RECEIPTS_PER_SEARCH - page_size)
                    if exc.status_code != 400 or page_no <= 1 or not near_result_cap:
                        raise
                    self._repartition_receipt_window(
                        checkpoint, left, right,
                        _('ETA rejected a later receipt page near the result limit. '
                          'Retrying narrower time ranges. Original error: %s') % str(exc),
                        win.get('total'))
                    return None
                page, metadata = self._receipt_page_and_metadata(payload)
                total = metadata.get('totalCount')
                if type(total) is not int or total < 0:
                    raise ValidationError(_('ETA receipt search returned invalid pagination metadata.'))
                total_pages = metadata.get('totalPages')
                if total_pages is not None and (type(total_pages) is not int or total_pages < 0):
                    raise ValidationError(_('ETA receipt search returned invalid pagination metadata.'))
                if total >= ETA_MAX_RECEIPTS_PER_SEARCH:
                    raise EtaSearchLimit()
                if (win.get('total', total) != total or
                        ('total_pages' in win and total_pages is not None and
                         win['total_pages'] != total_pages)):
                    self._repartition_receipt_window(
                        checkpoint, left, right,
                        _('ETA receipt count changed while reading the result pages.'), total)
                    return None
                win.update(total=total, size=size)
                if total_pages is not None:
                    win['total_pages'] = total_pages
                count = win.get('count', 0) + len(page)
                if count > total or (not page and count != total):
                    self._repartition_receipt_window(
                        checkpoint, left, right,
                        _('ETA receipt page count does not match the reported total.'), total)
                    return None
                if (total_pages and
                        ((page_no >= total_pages and count != total) or
                         (page_no < total_pages and count == total))):
                    self._repartition_receipt_window(
                        checkpoint, left, right,
                        _('ETA receipt page count does not match the reported final page.'), total)
                    return None
                finished = count == total
        except EtaSearchNoResult:
            if win.get('page', 1) != 1:
                self._repartition_receipt_window(
                    checkpoint, left, right,
                    _('ETA receipt count changed while reading the result pages.'), 0)
                return None
            page, finished = [], True
        except EtaSearchLimit:
            if win.get('replay_unit'):
                # The enclosing hour is too large. Replay the smallest whole-minute
                # range containing the logical interval before trying finer splits.
                if win['replay_unit'] == 'hour' and not win.get('minute_rejected'):
                    windows[0] = {'start': win['start'], 'end': win['end'],
                                  'replay_unit': 'minute'}
                    self.checkpoint = checkpoint
                    return None
                # Fall back to narrower child searches on the original range.
            windows[:1] = _child_search_windows(left, right, win)
            self.checkpoint = checkpoint
            return None

        model = self.env['ab_tax_eta_archive_' + self.kind]
        values_by_uuid = {}
        seen = set(win.get('uuids', []))
        for item in page:
            values = model._eta_values(item, self.direction, self.config_id)
            timestamp = datetime.fromisoformat(item['dateTimeReceived'].replace('Z', '+00:00'))
            inside = left <= timestamp < right + TICK
            if not inside and (self.kind != 'receipt' or not query_left <= timestamp < query_end):
                _logger.warning('ETA %s search returned received_at=%s outside window=%s/%s',
                                self.kind, timestamp.isoformat(), win['start'], win['end'])
                hour_start = left.replace(minute=0, second=0, microsecond=0)
                if (self.kind == 'receipt' and win.get('replay_unit') != 'hour'
                        and right < hour_start + timedelta(hours=1)
                        and start <= timestamp < end):
                    windows[0] = {'start': win['start'], 'end': win['end'], 'replay_unit': 'hour'}
                    if win.get('replay_unit') == 'minute':
                        windows[0]['minute_rejected'] = True
                    self.checkpoint = checkpoint
                    return None
                raise ValidationError('%s received_at=%s' % (
                    _('ETA returned a document outside the requested interval.'),
                    self.config_id._format_archive_datetime(timestamp)))
            if not inside and not (win.get('whole_seconds') or win.get('replay_unit')):
                windows[0] = {'start': win['start'], 'end': win['end'], 'whole_seconds': True}
                self.checkpoint = checkpoint
                return None
            uuid = values['uuid']
            if uuid in seen:
                if self.kind == 'receipt':
                    self._repartition_receipt_window(
                        checkpoint, left, right,
                        _('ETA returned duplicate document UUIDs for one retrieval.'))
                    return None
                if right - left >= TICK:
                    windows[:1] = _child_search_windows(left, right, win)
                    self.checkpoint = checkpoint
                    return None
                raise ValidationError(_('ETA returned duplicate document UUIDs for one retrieval.'))
            seen.add(uuid)
            if inside:
                # A missing or malformed search total must not become a saved zero.
                amount_key = 'total' if self.kind == 'invoice' else 'totalAmount'
                values['total'] = _financial_number(item.get(amount_key))
                values_by_uuid[uuid] = values
        existing = model.search(fields.Domain([('config_id', '=', self.config_id.id),
                                 ('direction', '=', self.direction),
                                 ('uuid', 'in', list(values_by_uuid))])) if values_by_uuid else model
        by_uuid = {row.uuid: row for row in existing}
        creates = []
        for uuid, values in values_by_uuid.items():
            row = by_uuid.get(uuid)
            if not row:
                creates.append(values)
            elif not (checkpoint.get('manual_rescan') or checkpoint.get('preserve_existing')):
                # Fetch Day Again fills archive gaps. A search summary may
                # omit fields already saved from a previous fetch or package.
                update_eta_document(row, values)
            elif row.report_date != values['report_date']:
                align_eta_issue_dates(row, self.config_id)
        if creates:
            model.create(creates)
        win['count'] = win.get('count', 0) + len(page)
        win['page'] = win.get('page', 1) + 1
        win['uuids'] = sorted(seen)
        if self.kind == 'receipt':
            win['spill'] = win.get('spill', 0) + len(page) - len(values_by_uuid)
        if finished:
            if self.kind == 'receipt':
                self._record_receipt_segment_done(left, right, win['count'] - win['spill'], False, False)
            windows.pop(0)
            covered_end = right + TICK
            if checkpoint.get('last_window_end'):
                covered_end = datetime.fromisoformat(
                    checkpoint['last_window_end'].replace('Z', '+00:00')) + TICK
            checkpoint['covered_until'] = min(w['start'] for w in windows) if windows else api_stamp(covered_end)
            if not windows:
                checkpoint.pop('last_window_end', None)
        if self.kind == 'receipt':
            self.next_receipt_window_at = (
                datetime.fromisoformat(windows[0]['start'].replace('Z', '+00:00'))
                if windows else covered_end).replace(tzinfo=None)
        # Existing UUIDs are updates or replayed rows. Recount on the first
        # page and at completion, keeping intermediate counts in the same
        # transaction as the inserts and pagination checkpoint.
        if not windows or not checkpoint.get('count_initialized'):
            saved = self._saved_submission_count()
            checkpoint['count_initialized'] = True
        else:
            saved = self.item_count + len(creates)
        self.write({'checkpoint': checkpoint, 'item_count': saved})
        _logger.info('ETA page saved config=%s kind=%s direction=%s day=%s window=%s/%s '
                     'page=%s rows=%s saved=%s finished=%s elapsed=%.3fs', self.config_id.id, self.kind,
                     self.direction, self.report_date, win['start'], win['end'],
                     win['page'] - 1, len(page), self.item_count, finished,
                     time.monotonic() - page_started)
        if not windows and covered_end >= full_end:
            # A later explicit retry starts a fresh idempotent reconciliation.
            self.checkpoint = False
            return self.item_count, set()
        return None
