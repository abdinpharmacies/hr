{
    'name': 'ab_odoo_connect',
    'version': '19.0.2.3.1',
    'license': 'LGPL-3',
    'category': 'AbdinSupplyChain',
    'application': True,
    'depends': ['base', ],
    'data': [
    ],
    # 'assets': {
    #     'web.assets_backend': [
    #         '/ab_sales/static/src/js/read_barcode.js']}

    'installable': True,
    'external_dependencies': {'python': ['requests', 'cryptography']},
}
