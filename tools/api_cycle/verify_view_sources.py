import ast
import sys
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / 'server'))

from odoo.addons.base.models.ir_ui_view import get_view_arch_from_file

module = ROOT / 'ab_branch_gateway'
manifest = ast.literal_eval((module / '__manifest__.py').read_text())
checked = 0
for filename in manifest['data']:
    if not filename.endswith('.xml'):
        continue
    path = module / filename
    document = etree.parse(str(path))
    for record in document.xpath("//record[@model='ir.ui.view'][field[@name='arch']]"):
        identifier = record.attrib['id']
        xmlid = identifier if '.' in identifier else 'ab_branch_gateway.' + identifier
        architecture = get_view_arch_from_file(str(path), xmlid)
        assert architecture and etree.fromstring(architecture.encode()) is not None, xmlid
        checked += 1
        print('PASS: Odoo file-backed view reader:', xmlid)
assert checked, 'No gateway views checked'
print('PASS:', checked, 'gateway views support XML developer mode')
