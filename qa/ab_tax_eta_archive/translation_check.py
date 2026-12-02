"""Run inside the isolated Odoo shell, using its installed dependencies."""
import ast
import runpy
from pathlib import Path
from lxml import etree

assert env.cr.dbname == 'eta_review_20261125'
runpy.run_path('qa/ab_tax_eta_archive/update_translations.py', run_name='__main__')
for path in Path('ab_tax_eta_archive').rglob('*.py'):
    ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
for path in Path('ab_tax_eta_archive').rglob('*.xml'):
    etree.parse(str(path))
progress = env['ir.module.module'].search([('name', '=', 'web_progress')], limit=1)
print('web_progress installed:', bool(progress and progress.state == 'installed'))
print('PASS Python AST and XML parsing')
try:
    exec(compile(Path('qa/ab_tax_eta_archive/upgrade_check.py').read_text(encoding='utf-8'),
                 'upgrade_check.py', 'exec'))
except AssertionError:
    raise
