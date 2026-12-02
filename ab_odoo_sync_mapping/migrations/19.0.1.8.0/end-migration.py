"""Retire legacy mapping jobs without replaying any stored uploads."""

from odoo import SUPERUSER_ID, api, fields
from odoo.fields import Domain

_FEEDER_CRON_XMLID = "ab_odoo_sync_mapping.ir_cron_ab_odoo_sync_queue_upload_apply"


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    cron = env.ref(_FEEDER_CRON_XMLID, raise_if_not_found=False)
    if cron:
        cron.unlink()
    action = env.ref(f"{_FEEDER_CRON_XMLID}_ir_actions_server", raise_if_not_found=False)
    if action and not env["ir.cron"].search_count([("ir_actions_server_id", "=", action.id)]):
        action.unlink()

    uploads = env["ab_odoo_sync_upload_record"]
    uploads.search([("status", "=", "queued")]).write({"status": "pending"})

    # Optional, upgrade-only cleanup on databases that still have the old runner.
    jobs = env.get("queue.job")
    if jobs is not None:
        mapping_jobs = (
            Domain("model_name", "=", "ab_odoo_sync_upload_record")
            & Domain("method_name", "=", "job_apply_to_target")
        ) | (
            Domain("model_name", "=", "ab_odoo_sync_service")
            & Domain("method_name", "=", "job_queue_upload_apply_records")
        )
        jobs.with_context(tracking_disable=True).search(
            mapping_jobs & Domain("state", "in", ["wait_dependencies", "pending", "enqueued", "started"])
        ).write({"state": "cancelled", "date_cancelled": fields.Datetime.now()})
