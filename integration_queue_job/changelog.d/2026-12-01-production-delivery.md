# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 3db5d596 | emadco88 | 2026-07-28 | INIT commit pos19

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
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
