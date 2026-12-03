"""Configure the report profiles without replaying historical uploads."""

from odoo import SUPERUSER_ID, api
from odoo.addons.ab_odoo_sync_mapping.models.payload_domain import DEFAULT_MAP_WHEN


def migrate(cr, version):
    profiles = api.Environment(cr, SUPERUSER_ID, {"active_test": False})["ab_odoo_sync_apply_profile"]
    profiles.search([("allow_placeholder_creation", "=", True)]).write({"allow_placeholder_creation": False})
    for model_name, domain in DEFAULT_MAP_WHEN.items():
        profiles.search([
            ("source_model_name", "=", model_name),
            ("map_when_domain", "=", False),
        ]).write({"map_when_domain": domain})
