/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";

class AbWhatsAppDashboardAction extends Component {
    static template = "ab_whatsapp_api.WhatsAppDashboardAction";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.fileInputRef = useRef("fileInput");

        this.state = useState({
            loading: true,
            contacts: [],
            activeWaId: null,
            messages: [],
            showContactModal: false,
            newContactName: "",
            newContactWaId: "",
            composeMessage: "",
            sendingText: false,
            sendingFile: false,
            health: {
                token_configured: false,
                verify_token: "",
            },
            lastUpdated: "",
        });

        this._pollTimer = null;

        onWillStart(async () => {
            await this.loadInitial();
        });

        onMounted(() => {
            this._pollTimer = setInterval(() => {
                this.safe(async () => {
                    await this.pollRefresh();
                });
            }, 4000);
        });

        onWillUnmount(() => {
            if (this._pollTimer) {
                clearInterval(this._pollTimer);
                this._pollTimer = null;
            }
        });
    }

    get activeContact() {
        return this.state.contacts.find((item) => item.wa_id === this.state.activeWaId) || null;
    }

    get activeContactLabel() {
        const contact = this.activeContact;
        if (!contact) {
            return "No contact selected";
        }
        return (contact.name || "").trim() || contact.wa_id;
    }

    tokenPillClass() {
        return this.state.health?.token_configured ? "abwa-pill ok" : "abwa-pill warn";
    }

    tokenPillLabel() {
        return this.state.health?.token_configured ? "Token Ready" : "Token Missing";
    }

    contactButtonClass(contact) {
        const isActive = contact?.wa_id === this.state.activeWaId;
        return isActive ? "abwa-contact active" : "abwa-contact";
    }

    bubbleWrapClass(message) {
        return this.isOutgoing(message) ? "abwa-bubble-wrap outgoing" : "abwa-bubble-wrap incoming";
    }

    bubbleClass(message) {
        return this.isOutgoing(message) ? "abwa-bubble outgoing" : "abwa-bubble incoming";
    }

    isOutgoing(message) {
        return (message?.direction || "").toLowerCase() === "outgoing";
    }

    showOutgoingStatus(message) {
        return this.isOutgoing(message);
    }

    statusBadgeClass(message) {
        return `abwa-status ${this.statusClass(message)}`;
    }

    sendFileButtonLabel() {
        return this.state.sendingFile ? "Sending..." : "Send File";
    }

    sendTextButtonLabel() {
        return this.state.sendingText ? "Sending..." : "Send Text";
    }

    modalClass() {
        return this.state.showContactModal ? "abwa-modal" : "abwa-modal hidden";
    }

    async safe(fn) {
        try {
            await fn();
        } catch (error) {
            const message = error?.message || "Unexpected error.";
            this.notification.add(message, { type: "danger" });
        }
    }

    async loadInitial() {
        this.state.loading = true;
        try {
            await this.refreshHealth();
            await this.loadContacts();
            if (this.state.activeWaId) {
                await this.loadConversation();
            }
        } finally {
            this.state.loading = false;
        }
    }

    async pollRefresh() {
        await this.loadContacts();
        if (this.state.activeWaId) {
            await this.loadConversation();
        }
    }

    async refreshHealth() {
        this.state.health = await this.orm.call("ab.whatsapp.service", "api_health", []);
    }

    async loadContacts() {
        const contacts = await this.orm.call("ab.whatsapp.service", "api_list_contacts", [], { limit: 500 });
        this.state.contacts = contacts || [];

        if (!this.state.activeWaId && this.state.contacts.length) {
            this.state.activeWaId = this.state.contacts[0].wa_id;
        } else if (
            this.state.activeWaId &&
            !this.state.contacts.some((item) => item.wa_id === this.state.activeWaId)
        ) {
            this.state.activeWaId = this.state.contacts[0]?.wa_id || null;
        }
        this.setUpdatedNow();
    }

    async loadConversation() {
        if (!this.state.activeWaId) {
            this.state.messages = [];
            return;
        }
        const messages = await this.orm.call(
            "ab.whatsapp.service",
            "api_list_conversation",
            [],
            { wa_id: this.state.activeWaId, limit: 350 }
        );
        this.state.messages = messages || [];
        this.setUpdatedNow();
    }

    async selectContact(waId) {
        if (!waId) {
            return;
        }
        this.state.activeWaId = waId;
        await this.loadConversation();
    }

    openContactModal() {
        this.state.newContactName = "";
        this.state.newContactWaId = "";
        this.state.showContactModal = true;
    }

    closeContactModal() {
        this.state.showContactModal = false;
    }

    onModalBackdropClick() {
        this.closeContactModal();
    }

    noop() {}

    async onRefreshClick() {
        await this.safe(async () => {
            await this.pollRefresh();
        });
    }

    async onContactClick(ev) {
        const waId = ev?.currentTarget?.dataset?.waId || "";
        await this.safe(async () => {
            await this.selectContact(waId);
        });
    }

    async onSendTextClick() {
        await this.safe(async () => {
            await this.sendText();
        });
    }

    async onSendFileClick() {
        await this.safe(async () => {
            await this.sendFile();
        });
    }

    async onSaveContactClick() {
        await this.safe(async () => {
            await this.saveContact();
        });
    }

    async saveContact() {
        const waId = (this.state.newContactWaId || "").trim();
        if (!waId) {
            this.notification.add("WhatsApp number is required.", { type: "warning" });
            return;
        }
        const name = (this.state.newContactName || "").trim();
        const contact = await this.orm.call(
            "ab.whatsapp.service",
            "api_upsert_contact",
            [],
            {
                wa_id: waId,
                name: name || null,
            }
        );
        this.closeContactModal();
        this.notification.add("Contact saved.", { type: "success" });
        await this.loadContacts();
        if (contact?.wa_id) {
            await this.selectContact(contact.wa_id);
        }
    }

    async sendText() {
        if (!this.state.activeWaId) {
            this.notification.add("Select a contact first.", { type: "warning" });
            return;
        }

        const body = (this.state.composeMessage || "").trim();
        if (!body) {
            this.notification.add("Write a message first.", { type: "warning" });
            return;
        }

        this.state.sendingText = true;
        try {
            await this.orm.call(
                "ab.whatsapp.service",
                "api_send_text",
                [],
                {
                    to: this.state.activeWaId,
                    message: body,
                    contact_name: this.activeContact?.name || null,
                }
            );
            this.state.composeMessage = "";
            this.notification.add("Message sent.", { type: "success" });
            await this.loadContacts();
            await this.loadConversation();
        } finally {
            this.state.sendingText = false;
        }
    }

    async sendFile() {
        if (!this.state.activeWaId) {
            this.notification.add("Select a contact first.", { type: "warning" });
            return;
        }

        const file = this.fileInputRef.el?.files?.[0];
        if (!file) {
            this.notification.add("Choose a file first.", { type: "warning" });
            return;
        }

        this.state.sendingFile = true;
        try {
            const dataBase64 = await this.fileToBase64(file);
            await this.orm.call(
                "ab.whatsapp.service",
                "api_send_media_base64",
                [],
                {
                    to: this.state.activeWaId,
                    filename: file.name,
                    content_type: file.type || "application/octet-stream",
                    data_base64: dataBase64,
                    caption: (this.state.composeMessage || "").trim() || null,
                    contact_name: this.activeContact?.name || null,
                }
            );

            this.state.composeMessage = "";
            if (this.fileInputRef.el) {
                this.fileInputRef.el.value = "";
            }
            this.notification.add("File sent.", { type: "success" });
            await this.loadContacts();
            await this.loadConversation();
        } finally {
            this.state.sendingFile = false;
        }
    }

    fileToBase64(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
                const result = reader.result || "";
                const marker = "base64,";
                const index = result.indexOf(marker);
                if (index < 0) {
                    reject(new Error("Invalid file payload."));
                    return;
                }
                resolve(result.slice(index + marker.length));
            };
            reader.onerror = () => reject(new Error("Unable to read file."));
            reader.readAsDataURL(file);
        });
    }

    contactPreview(contact) {
        if (contact.last_text_content) {
            return contact.last_text_content;
        }
        if (contact.last_message_type) {
            return `[${contact.last_message_type}]`;
        }
        return "No messages yet.";
    }

    formatTime(value) {
        if (!value) {
            return "";
        }
        const parsed = new Date(value.replace(" ", "T"));
        if (Number.isNaN(parsed.getTime())) {
            return value;
        }
        return parsed.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }

    setUpdatedNow() {
        this.state.lastUpdated = new Date().toLocaleTimeString();
    }

    statusClass(message) {
        const status = (message?.status || "sent").toLowerCase();
        if (["sent", "delivered", "read", "failed"].includes(status)) {
            return status;
        }
        return "sent";
    }

    statusSymbol(message) {
        const status = this.statusClass(message);
        if (status === "read" || status === "delivered") {
            return "\u2713\u2713";
        }
        if (status === "failed") {
            return "!";
        }
        return "\u2713";
    }
}

registry.category("actions").add("ab_whatsapp_api.dashboard", AbWhatsAppDashboardAction);
