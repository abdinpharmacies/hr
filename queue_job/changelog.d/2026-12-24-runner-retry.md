3db5d596c | emadco88 | 2026-07-28 | INIT commit pos19

Current changes before commit:

- Keep postponed jobs pending without returning HTTP 500 from the runner.
- Only successful jobs proceed to release dependent jobs.

Files changed:

- `queue_job/controllers/main.py`
- `queue_job/changelog.d/2026-12-24-runner-retry.md`
