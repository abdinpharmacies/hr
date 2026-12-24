{
    "name": "Abdin Website Product Replication",
    "summary": "Allow administrators to maintain website sync status on product replicas",
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "category": "Website/eCommerce",
    "author": "Abdin Pharmacies",
    "developer": "Mohamed Fawzy",
    "depends": ["ab_website_sale_product", "ab_odoo_replication", "ab_store", "integration_queue_job"],
    "data": ["security/website_sync_rule.xml"],
    "auto_install": True,
    "installable": True,
    "application": False,
}
