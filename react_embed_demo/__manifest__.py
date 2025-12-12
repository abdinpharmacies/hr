{
    "name": "React POS Embed",
    "summary": "Offline React POS demo embedded in Odoo 19.",
    "version": "19.0.1.0.0",
    "category": "Tools",
    "author": "Internal",
    "website": "https://odoo.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "web",
        "ab_product",
        "ab_customer",
        "ab_sales",
        "ab_store",
    ],
    "data": [
        "views/react_templates.xml",
        "views/react_menu.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "react_embed_demo/static/react-app/style.css",
            "react_embed_demo/static/lib/react.production.min.js",
            "react_embed_demo/static/lib/react-dom.production.min.js",
            "react_embed_demo/static/react-app/main.js",
        ],
        "web.assets_backend": [
            "react_embed_demo/static/react-app/style.css",
            "react_embed_demo/static/lib/react.production.min.js",
            "react_embed_demo/static/lib/react-dom.production.min.js",
            "react_embed_demo/static/react-app/main.js",
        ],
    },
    "installable": True,
}
