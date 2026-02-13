from odoo import http
from odoo.http import request
from odoo.tools import config


class AbWhatsAppWebhookController(http.Controller):
    @http.route(
        "/ab_whatsapp_api/webhook",
        type="http",
        auth="public",
        methods=["GET"],
        csrf=False,
    )
    def webhook_verify(self, **kwargs):
        mode = request.params.get("hub.mode")
        challenge = request.params.get("hub.challenge")
        verify_token = request.params.get("hub.verify_token")
        expected_verify_token = (
            config.get("whatsapp_verify_token", "local-dev-verify-token")
            or "local-dev-verify-token"
        ).strip()

        if mode == "subscribe" and challenge and verify_token == expected_verify_token:
            return request.make_response(
                challenge,
                headers=[("Content-Type", "text/plain; charset=utf-8")],
            )
        return request.make_response("Webhook verification failed.", status=403)

    @http.route(
        "/ab_whatsapp_api/webhook",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def webhook_receive(self, **kwargs):
        payload = request.httprequest.get_json(silent=True) or {}
        result = request.env["ab.whatsapp.service"].sudo().process_webhook_payload(payload)
        return request.make_json_response(
            {
                "ok": True,
                "created": len(result.get("created", [])),
                "updated": len(result.get("updated", [])),
            }
        )

