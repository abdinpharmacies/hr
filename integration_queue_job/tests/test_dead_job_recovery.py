import os
from datetime import timedelta, timezone
from unittest.mock import Mock, patch

import psutil

from odoo import exceptions, fields
from odoo.tests.common import TransactionCase

from ..jobrunner.runner import QueueJobRunner


class TestDeadJobRecovery(TransactionCase):
    def setUp(self):
        super().setUp()
        self.jobs = self.env["queue.job"].sudo()
        delayed = self.env["res.partner"].with_delay().search_count([])
        self.job = delayed.db_record()
        self.job.write({
            "state": "started",
            "worker_pid": os.getpid(),
            "date_started": fields.Datetime.now() - timedelta(days=1),
        })
        self.process = Mock()
        self.process.is_running.return_value = True
        self.process.status.return_value = psutil.STATUS_RUNNING
        self.process.create_time.return_value = (
            self.job.date_started.replace(tzinfo=timezone.utc).timestamp() - 10
        )

    def test_missing_worker_releases_slot_without_replaying(self):
        original = self.job.read(["user_id", "company_id", "retry", "args", "kwargs"])
        with patch("psutil.Process", side_effect=psutil.NoSuchProcess(self.job.worker_pid)):
            self.assertEqual(self.jobs._fail_dead_jobs(), [self.job.uuid])
        self.assertEqual(self.job.state, "failed")
        self.assertEqual(self.job.exc_name, "JobFoundDead")
        self.assertEqual(self.job.read(["user_id", "company_id", "retry", "args", "kwargs"]), original)
        self.assertTrue(self.job.date_started)
        self.assertTrue(self.job.message_ids)

    def test_long_running_worker_is_kept(self):
        with patch("psutil.Process", return_value=self.process):
            self.assertFalse(self.jobs._fail_dead_jobs())
        self.assertEqual(self.job.state, "started")

    def test_reused_pid_is_not_the_original_worker(self):
        self.process.create_time.return_value = (
            self.job.date_started.replace(tzinfo=timezone.utc).timestamp() + 30
        )
        with patch("psutil.Process", return_value=self.process):
            self.assertEqual(self.jobs._fail_dead_jobs(), [self.job.uuid])
        self.assertEqual(self.job.state, "failed")

    def test_inaccessible_worker_is_kept(self):
        with patch("psutil.Process", side_effect=psutil.AccessDenied(self.job.worker_pid)):
            self.assertFalse(self.jobs._fail_dead_jobs())
        self.assertEqual(self.job.state, "started")

    def test_zombie_worker_releases_slot(self):
        self.process.status.return_value = psutil.STATUS_ZOMBIE
        with patch("psutil.Process", return_value=self.process):
            self.assertEqual(self.jobs._fail_dead_jobs(), [self.job.uuid])

    def test_missing_worker_identity_is_kept(self):
        for values in (
            {"worker_pid": 0},
            {"worker_pid": -1},
            {"worker_pid": os.getpid(), "date_started": False},
        ):
            self.job.write(values)
            with patch("psutil.Process") as process:
                self.assertFalse(self.jobs._fail_dead_jobs())
                process.assert_not_called()
        self.assertEqual(self.job.state, "started")

    def test_waiting_and_failed_jobs_are_kept(self):
        for state in ("pending", "enqueued", "failed", "done", "cancelled", "wait_dependencies"):
            self.job.state = state
            with patch("psutil.Process") as process:
                self.assertFalse(self.jobs._fail_dead_jobs())
                process.assert_not_called()
            self.assertEqual(self.job.state, state)

    def test_recovery_requires_superuser(self):
        user = self.env["res.users"].create({"name": "Queue reviewer", "login": "queue-recovery-reviewer"})
        with self.assertRaises(exceptions.AccessError):
            self.jobs.with_user(user)._fail_dead_jobs()

    def test_recovery_keeps_failure_notifications_company_scoped(self):
        company = self.env["res.company"].create({"name": "Recovery company"})
        other = self.env["res.partner"].with_company(company).with_delay().search_count([]).db_record()
        other.write({"state": "started", "worker_pid": os.getpid(), "date_started": self.job.date_started})
        notification_companies = []
        model = type(self.jobs)
        original = model._message_post_on_failure

        def record_companies(records):
            notification_companies.append(records.company_id.ids)
            return original(records)

        with patch.object(model, "_message_post_on_failure", record_companies):
            with patch("psutil.Process", side_effect=psutil.NoSuchProcess(os.getpid())):
                self.assertCountEqual(self.jobs._fail_dead_jobs(), [self.job.uuid, other.uuid])
        self.assertEqual(len(notification_companies), 2)
        self.assertTrue(all(len(companies) == 1 for companies in notification_companies))
        self.assertEqual(other.company_id, company)

    def test_runner_checks_at_start_and_every_minute(self):
        runner = QueueJobRunner(host="127.0.0.1")
        self.addCleanup(os.close, runner._stop_pipe[0])
        self.addCleanup(os.close, runner._stop_pipe[1])
        database = Mock()
        runner.db_by_name = {"test": database}
        with patch("time.monotonic", side_effect=[100, 159, 160]):
            runner.recover_dead_jobs()
            runner.recover_dead_jobs()
            self.assertEqual(database.fail_dead_jobs.call_count, 1)
            runner.recover_dead_jobs()
        self.assertEqual(database.fail_dead_jobs.call_count, 2)

    def test_runner_skips_remote_workers(self):
        runner = QueueJobRunner(host="remote-worker.example")
        self.addCleanup(os.close, runner._stop_pipe[0])
        self.addCleanup(os.close, runner._stop_pipe[1])
        database = Mock()
        runner.db_by_name = {"test": database}
        runner.recover_dead_jobs()
        database.fail_dead_jobs.assert_not_called()
