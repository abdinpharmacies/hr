/** @odoo-module **/

import {_t} from "@web/core/l10n/translation";

export async function printTransferSlip(fetchHtml, notification) {
    const popup = window.open("", "_blank", "width=1050,height=760");
    if (!popup) {
        notification.add(_t("Popup blocked. Allow popups to print."), {type: "warning"});
        return;
    }
    try {
        popup.opener = null;
        const html = await fetchHtml();
        if (popup.closed) return;
        popup.document.open();
        popup.document.write(html);
        popup.document.close();
        await popup.document.fonts?.ready;
        if (!popup.closed) {
            popup.focus();
            popup.print();
        }
    } catch (error) {
        popup.close();
        throw error;
    }
}
