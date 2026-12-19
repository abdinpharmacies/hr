"""Execute real cron transaction checks only in the dedicated review database."""
from pathlib import Path

assert env.cr.dbname == 'eta_review_20261125'
for name in ('cron_check.py', 'detail_cron_check.py', 'file_concurrency_check.py'):
    path = Path('qa/ab_tax_eta_archive') / name
    exec(compile(path.read_text(encoding='utf-8'), str(path), 'exec'))
