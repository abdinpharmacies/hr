# Dead job recovery

Current changes before commit:

- Check local workers when the queue runner starts and once a minute; release jobs whose worker has exited by marking them failed for review.
- Preserve live, inaccessible, unidentified and locked jobs, and avoid replaying business operations automatically.
- Retain job owner, company, retry count and execution timestamps; isolate failure notifications by company.
- Correct the failure notification subtype to use this module’s XML ID.
- Add Arabic recovery messages and the Jobs screen label in both Arabic catalogs.
- Add recovery, company isolation and caller permission regression coverage.

Files changed:
- `integration_queue_job/__manifest__.py`
- `integration_queue_job/changelog.d/2026-12-03-dead-job-recovery.md`
- `integration_queue_job/i18n/ar.po`
- `integration_queue_job/i18n/ar_001.po`
- `integration_queue_job/jobrunner/runner.py`
- `integration_queue_job/models/queue_job.py`
- `integration_queue_job/tests/__init__.py`
- `integration_queue_job/tests/test_dead_job_recovery.py`

## Recent commit

- Commit: `19733c65ef11148e4b9aee789e49721d0df5586a`
- Author: Alhassan Hossny
- Date: 2026-04-14T11:28:09+02:00
- Original subject: Chore: Update module icon
- Updated the module icon and changed module file permissions to executable.

Files changed:
- `integration_queue_job/README.rst`
- `integration_queue_job/__init__.py`
- `integration_queue_job/__manifest__.py`
- `integration_queue_job/controllers/__init__.py`
- `integration_queue_job/controllers/main.py`
- `integration_queue_job/data/queue_data.xml`
- `integration_queue_job/delay.py`
- `integration_queue_job/doc/index.rst`
- `integration_queue_job/exception.py`
- `integration_queue_job/fields.py`
- `integration_queue_job/i18n/de.po`
- `integration_queue_job/i18n/es.po`
- `integration_queue_job/i18n/it.po`
- `integration_queue_job/i18n/tr.po`
- `integration_queue_job/i18n/zh_CN.po`
- `integration_queue_job/job.py`
- `integration_queue_job/jobrunner/__init__.py`
- `integration_queue_job/jobrunner/__main__.py`
- `integration_queue_job/jobrunner/channels.py`
- `integration_queue_job/jobrunner/runner.py`
- `integration_queue_job/models/__init__.py`
- `integration_queue_job/models/base.py`
- `integration_queue_job/models/ir_model_fields.py`
- `integration_queue_job/models/queue_job.py`
- `integration_queue_job/models/queue_job_channel.py`
- `integration_queue_job/models/queue_job_function.py`
- `integration_queue_job/post_init_hook.py`
- `integration_queue_job/post_load.py`
- `integration_queue_job/pyproject.toml`
- `integration_queue_job/security/ir.model.access.csv`
- `integration_queue_job/security/security.xml`
- `integration_queue_job/static/description/icon.png`
- `integration_queue_job/static/description/images/banner.gif`
- `integration_queue_job/static/description/images/integration_queue_job_logo_3e750ccea9e418.png`
- `integration_queue_job/static/description/index.html`
- `integration_queue_job/tests/__init__.py`
- `integration_queue_job/tests/common.py`
- `integration_queue_job/tests/test_delayable.py`
- `integration_queue_job/tests/test_delayable_split.py`
- `integration_queue_job/tests/test_json_field.py`
- `integration_queue_job/tests/test_model_job_channel.py`
- `integration_queue_job/tests/test_model_job_function.py`
- `integration_queue_job/tests/test_queue_job_protected_write.py`
- `integration_queue_job/tests/test_runner_channels.py`
- `integration_queue_job/tests/test_runner_runner.py`
- `integration_queue_job/tests/test_wizards.py`
- `integration_queue_job/utils.py`
- `integration_queue_job/views/queue_job_channel_views.xml`
- `integration_queue_job/views/queue_job_function_views.xml`
- `integration_queue_job/views/queue_job_views.xml`
- `integration_queue_job/wizards/__init__.py`
- `integration_queue_job/wizards/queue_jobs_to_cancelled.py`
- `integration_queue_job/wizards/queue_jobs_to_cancelled_views.xml`
- `integration_queue_job/wizards/queue_jobs_to_done.py`
- `integration_queue_job/wizards/queue_jobs_to_done_views.xml`
- `integration_queue_job/wizards/queue_requeue_job.py`
- `integration_queue_job/wizards/queue_requeue_job_views.xml`
