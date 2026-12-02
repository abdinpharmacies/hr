"""Refresh the changed profile switch label and help on upgrade."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    field = env.ref(
        "ab_odoo_sync_mapping.field_ab_odoo_sync_apply_profile__auto_apply",
        raise_if_not_found=False,
    )
    arabic = {
        code: False for code, _name in env["res.lang"].get_installed()
        if code in {"ar", "ar_001"}
    }
    if field and arabic:
        # The normal translation import follows this step and preserves existing values by default.
        field.update_field_translations("field_description", arabic)
        field.update_field_translations("help", arabic)
