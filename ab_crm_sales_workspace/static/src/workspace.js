import {restoreSharedDrafts, restoreDraftMedia} from "./shared_drafts";
import {traceTiming} from "./timing";
import {useChatterFeedback, useChatterNotice, feedbackError} from "./feedback";
/** @odoo-module **/

import {Component, onMounted, onWillStart, onWillUnmount, onWillPatch, onPatched, useRef, useState, useExternalListener, useEffect} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {LocationDialog} from "./composer";
import {SavedReplies} from "./templates";
import {ChatterContacts} from "./contacts";
import {LocationCard} from "./location";
import {ChatterLoginDialog} from "./login";
import {useBus} from "@web/core/utils/hooks";
import {useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {user} from "@web/core/user";
import {MessageQuote, MessagePreview, MessageActions, MessageMedia, messageDate, compactUpdateTime, visibleMessageId, mediaBlob} from "./message";
import {localization} from "@web/core/l10n/localization";

export class SalesWorkspace extends Component {
    static template = "ab_crm_sales_workspace.Workspace";
    static props = ["*"];
    static components = {MessageQuote, MessageActions, MessageMedia, LocationCard};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.chatterLabel = _t("Sales Chatter");
        this.noMessagesLabel = _t("No messages yet.");
        this.dialog = useService("dialog");
        this.chatterSession = useService("ab_chatter_session");
        this.loginClose = null;
        useBus(this.env.bus, "AB_CHATTER_SESSION", ({detail}) => {
            if (!detail || this.state.loggedIn && detail.token !== this.state.token) {
                this.navigationVersion++;
                this.state.navigating = false;
                if (this.previewClose) this.previewClose();
                this.stopRecording(true);
                this.rememberDraft();
                if (this.employeeId) this.employeeDrafts.set(`employee:${this.employeeId}`, {messages: this.drafts, mediaUrls: this.mediaUrls, streams: this.selectedStreams, selection: {conversationId: this.state.detail?.id, websiteTarget: this.state.detail?.website_target, contactId: this.state.contact?.id}});
                this.state.token = "";
                this.state.loggedIn = false;
                this.state.inbox = [];
                this.state.contacts = [];
                this.contactsLoaded = false;
                this.state.contact = null;
                this.state.detail = null;
                this.state.mobileChat = false;
                this.state.panelMenuOpen = false;
                this.clearSearch();
                this.state.searchOpen = false;
                this.state.firstUnread = false;
                this.state.historyContext = false;
                this.state.emoji = false;
                this.state.attachmentMenu = false;
                this.emojiCaret = null;
                this.drafts = new Map();
                if (detail) this.run(() => this.restoreSession());
                else this.showLogin();
            }
        });
        useBus(this.env.bus, "AB_CHATTER_UNREAD", ({detail}) => {
            if (this.state.loggedIn) this.refresh(detail).catch(error => { this.state.error = feedbackError(this, error); });
        });
        this.workspaceRef = useRef("workspace");
        const updateViewport = () => {
            const element = this.workspaceRef.el;
            if (!element) return;
            const viewport = window.visualViewport;
            const bottom = (viewport?.height || window.innerHeight) + (viewport?.offsetTop || 0);
            element.style.setProperty("--ab-mobile-height", `${Math.max(0, bottom - element.getBoundingClientRect().top)}px`);
        };
        useExternalListener(window, "resize", updateViewport);
        if (window.visualViewport) {
            useExternalListener(window.visualViewport, "resize", updateViewport);
            useExternalListener(window.visualViewport, "scroll", updateViewport);
        }
        onMounted(updateViewport);
        this.messagesRef = useRef("messages");
        this.filesRef = useRef("files");
        this.attachToggleRef = useRef("attachToggle");
        this.replyRef = useRef("reply");
        this.searchInputRef = useRef("searchInput");
        this.searchToggleRef = useRef("searchToggle");
        this.panelMenuRef = useRef("panelMenu");
        this.panelMenuToggleRef = useRef("panelMenuToggle");
        useExternalListener(document, "pointerdown", event => {
            if (!event.target.closest(".ab_inbox_menu, .ab_inbox_menu_toggle")) this.state.panelMenuOpen = false;
            if (!event.target.closest(".ab_channel_group")) this.state.channelChooser = "";
            if (!event.target.closest(".ab_attachment_control")) this.state.attachmentMenu = false;
            if (!event.target.closest(".ab_emoji_panel, .ab_emoji_toggle")) this.state.emoji = false;
            if (this.state.searchOpen && !event.target.closest(".ab_message_search, .ab_search_field, .ab_search_toggle")) this.closeSearch(false);
        });
        useExternalListener(document, "keydown", event => {
            if (event.key === "Escape" && this.state.panelMenuOpen) this.closePanelMenu();
            if (event.key === "Escape" && this.state.channelChooser) this.closeChannelChooser();
            if (event.key === "Escape" && this.state.attachmentMenu) { this.state.attachmentMenu = false; this.attachToggleRef.el?.focus(); }
            if (event.key === "Escape" && this.state.searchOpen) this.closeSearch();
            if (event.key === "Escape" && this.state.emoji) { this.state.emoji = false; this.replyRef.el?.focus(); }
        });
        this.sendLabel = _t("Send message");
        this.mediaUrls = new Set();
        this.drafts = new Map();
        this.employeeDrafts = this.chatterSession.workspaceDrafts;
        useEffect(() => {
            if (!this.state.loggedIn || !this.employeeId) return;
            this.rememberDraft();
            this.employeeDrafts.set(`employee:${this.employeeId}`, {messages: this.drafts, streams: this.selectedStreams, mediaUrls: this.mediaUrls});
            const timer = setTimeout(() => this.chatterSession.saveDrafts().catch(() => {
                this.state.error = _t("Browser draft storage is unavailable. Keep this page open until your draft is sent.");
            }), 300);
            return () => clearTimeout(timer);
        }, () => [this.state.loggedIn, this.state.reply, this.state.reason, this.state.replyTo,
            JSON.stringify(this.state.attachments.map(item => [item.name, item.size, item.url]))]);
        this.scrollState = null;
        this.prepending = false;
        onWillPatch(() => {
            const element = this.messagesRef.el;
            if (element) this.scrollState = {top: element.scrollTop, height: element.scrollHeight, bottom: element.scrollHeight - element.scrollTop - element.clientHeight < 40};
        });
        const restoreScroll = () => {
            const element = this.messagesRef.el;
            if (element && this.resetScroll) {
                element.scrollTop = element.scrollHeight;
                this.resetScroll = false;
                this.preservedSearchScroll = null;
            } else if (element && this.preservedSearchScroll != null) {
                element.scrollTop = this.preservedSearchScroll;
                this.preservedSearchScroll = null;
            } else if (element && this.scrollState) {
                element.scrollTop = this.scrollState.bottom && !this.prepending && !this.state.historyContext ? element.scrollHeight : this.scrollState.top + (this.prepending ? element.scrollHeight - this.scrollState.height : 0);
                this.prepending = false;
            }
            if (this.focusPanelMenu && this.panelMenuRef.el) {
                this.panelMenuRef.el.querySelector("button:not(:disabled)")?.focus({preventScroll: true});
                this.focusPanelMenu = false;
            }
            this.focusPendingQuote();
            this.restoreComposerCaret();
            if (this.focusSearch && this.searchInputRef.el) { this.searchInputRef.el.focus({preventScroll: true}); this.focusSearch = false; }
            this.updateScroll();
            if (this.visibleHistoryRoot !== this.messagesRef.el) {
                this.visibleHistoryRoot?.removeEventListener('scroll', this.visibleHistoryListener);
                this.visibleHistoryRoot = this.messagesRef.el;
                this.visibleHistoryRoot?.addEventListener('scroll', this.visibleHistoryListener);
            }
            if (this.pendingQueueAcknowledgement) {
                traceTiming('queued_ack_rendered', [this.pendingQueueAcknowledgement]);
                this.pendingQueueAcknowledgement = null;
            }
            const measuredMessages = (this.state.detail?.messages || []).slice(-50);
            traceTiming('rendered', measuredMessages.map(message => message.correlation_id).filter(Boolean));
            for (const status of new Set(measuredMessages.map(message => message.status).filter(Boolean))) {
                traceTiming(`rendered_status:${status}`, measuredMessages.filter(message => message.status === status)
                    .map(message => message.correlation_id).filter(Boolean));
            }
        };
        onMounted(restoreScroll);
        onPatched(restoreScroll);
        this.direction = localization.direction;
        this.state = useState({panelMenuOpen: false, mobileChat: !!(this.props.action?.context?.chatter_conversation_id || this.props.action?.context?.chatter_alert), inbox: [], contacts: [], contact: null, detail: null, reply: "", phone: "",
             inboxQuery: "", inboxHasMore: false, candidates: [], customer: "", confirmed: false, query: "", products: [], reason: "",
            firstUnread: false, away: false, historyContext: false, searchOpen: false, searchQuery: "", searchResults: [], searchOlder: false, searchBusy: false, searchSubmitted: false, searchError: "", preparing: 0, attachments: [], replyTo: null, recording: false, attachmentMenu: false, emoji: false, error: "", busy: false, token: "", employee: "", loggedIn: false});
        this.feedback = useChatterFeedback(this);
        useChatterNotice(() => this.state.detail && !this.state.detail.can_send ? {message: this.state.detail.send_reason} : null,
            () => [this.state.detail?.id, this.state.detail?.can_send, this.state.detail?.send_reason]);
        useChatterNotice(() => this.state.detail?.can_send && !this.state.busy && !this.state.preparing && this.composerHint ? {message: this.composerHint} : null,
            () => [this.state.detail?.id, this.state.busy, this.state.preparing, this.composerHint]);

        this.destroyed = false;
        this.refreshing = false;
        this.navigationVersion = 0;
        this.acknowledged = new Map();
        this.readTimer = setInterval(() => this.acknowledgeVisible(), 1000);
        this.visibleHistoryListener = () => {
            clearTimeout(this.visibleHistoryTimer);
            this.visibleHistoryTimer = setTimeout(() => {
                const signature = SalesWorkspace.prototype.visibleMessageIds.call(this).join(',');
                if (signature !== this.visibleHistorySignature && this.state.loggedIn) {
                    this.visibleHistorySignature = signature;
                    SalesWorkspace.prototype.refreshActive.call(this).catch(error => { this.state.error = feedbackError(this, error); });
                }
            }, 150);
        };
        onWillUnmount(() => { clearTimeout(this.visibleHistoryTimer); this.visibleHistoryRoot?.removeEventListener('scroll', this.visibleHistoryListener); });
        this.focusHandler = (item, token) => this.focusAlert(item, token);
        onMounted(() => {
            this.chatterSession.focusHandler = this.focusHandler;
            const item = this.props?.action?.context?.chatter_alert;
            if (item && this.state.loggedIn) this.focusAlert(item, this.state.token).catch(error => { this.state.error = feedbackError(this, error); });
        });
        onWillStart(async () => {
            await this.run(() => this.restoreSession());
            this.timer = setInterval(() => {
                if (!this.state.loggedIn && this.chatterSession.current && !this.loginClose && !this.state.busy) {
                    this.run(() => this.restoreSession());
                } else if (this.state.loggedIn && !this.state.busy && !this.refreshing) {
                    const refresh = this.chatterSession.liveUpdates
                        ? SalesWorkspace.prototype.refreshActive.call(this) : this.refresh();
                    refresh.catch(error => {
                        this.state.error = feedbackError(this, error);
                        if (this.chatterSession.liveUpdates && error.data?.name === 'odoo.exceptions.AccessError') {
                            this.refresh().catch(failure => { this.state.error = feedbackError(this, failure); });
                        }
                    });
                }
            }, 5000);
        });
        onWillUnmount(() => { if (this.chatterSession.focusHandler === this.focusHandler) this.chatterSession.focusHandler = null; this.destroyed = true; clearInterval(this.readTimer); if (this.previewClose) this.previewClose(); this.stopRecording(true); this.rememberDraft(); if (this.state.loggedIn && this.employeeId) this.employeeDrafts.set(`employee:${this.employeeId}`, {messages: this.drafts, mediaUrls: this.mediaUrls, streams: this.selectedStreams, selection: {conversationId: this.state.detail?.id, websiteTarget: this.state.detail?.website_target, contactId: this.state.contact?.id}}); clearInterval(this.timer); if (this.loginClose) this.loginClose(); });
    }

    get emojis() { return ["😀", "😂", "😍", "👍", "🙏", "🔥", "✅", "🎉", "❤️", "😢", "😮", "👏"]; }
    context() { return {ab_chatter_session_token: this.state.token, ab_chatter_inbox_only: true}; }
    call(model, method, args = [], kwargs = {}) {
        return this.feedback.call(this.orm, model, method, args, {...kwargs, context: this.context()});
    }
    async run(action) {
        if (this.state.busy || this.state.navigating) return;
        this.state.busy = true;
        this.state.error = "";
        try { await action(); }
        catch (error) { this.state.error = feedbackError(this, error); }
        finally { this.state.busy = false; }
    }
    async showLogin(employees) {
        if (this.loginClose || this.destroyed) return;
        try {
            if (!employees) {
                const bootstrap = await this.call("ab_crm_chatter_api", "bootstrap");
                employees = bootstrap.employees;
            }
            if (this.loginClose || this.destroyed) return;
            this.loginClose = this.dialog.add(ChatterLoginDialog, {
                employees, onLogin: (profileId, pin) => this.login(profileId, pin),
            }, {onClose: () => { this.loginClose = null; }});
        } catch (error) { this.state.error = feedbackError(this, error); }
    }
    async login(profileId, pin) {
        let device = sessionStorage.getItem(`ab_chatter_device_${user.userId}`);
        if (!device) { device = crypto.randomUUID(); sessionStorage.setItem(`ab_chatter_device_${user.userId}`, device); }
        const result = await this.call("ab_crm_chatter_api", "employee_login", [], {profile_id: profileId, pin, device_uid: device});
        if (result.error) throw new Error(result.error);
        this.restoreEmployeeDrafts(result.employee_id);
        this.state.token = result.token;
        this.state.employee = result.employee;
        this.chatterSession.set(result);
        this.state.loggedIn = true;
        this.state.error = "";
        try { await this.refresh(); }
        catch (error) { this.state.error = feedbackError(this, error); }
    }
    async restoreSession() {
        const cached = this.chatterSession.current;
        const bootstrap = await this.call("ab_crm_chatter_api", "bootstrap", [], {token: cached?.token || false});
        if (this.destroyed) return;
        if (bootstrap.session) {
            this.restoreEmployeeDrafts(bootstrap.session.employee_id);
            this.state.token = cached.token;
            this.state.employee = bootstrap.session.employee;
            this.state.loggedIn = true;
            await this.refresh();
        } else {
            this.chatterSession.clear();
            await this.showLogin(bootstrap.employees);
        }
    }
    restoreEmployeeDrafts(employeeId) {
        this.employeeId = employeeId;
        const preserved = restoreDraftMedia(restoreSharedDrafts(this.employeeDrafts, employeeId));
        this.drafts = preserved?.messages || new Map();
        this.selectedStreams = preserved?.streams || new Map();
        this.mediaUrls = preserved?.mediaUrls || new Set();
        this.initialSelection = preserved?.selection;
    }
    async logout() {
        this.stopRecording(true);
        await this.run(async () => {
            await this.call("ab_crm_chatter_api", "logout", [], {token: this.state.token});
            this.chatterSession.clear();
        });
    }
    async refresh(invalidation = null) {
        if (this.destroyed || this.state.navigating) return;
        const ids = invalidation?.conversation_ids;
        if (invalidation?.categories?.includes('resync') && this.state.detail?.api_version === 2) {
            this.state.detail.revision_cursor = null;
        }
        const statusOnly = invalidation?.categories?.length && invalidation.categories.every(category => category === 'status');
        const active = !Array.isArray(ids) || ids.includes(this.state.detail?.id)
            ? SalesWorkspace.prototype.refreshActive.call(this) : Promise.resolve();
        if (!statusOnly) SalesWorkspace.prototype.queueInboxRefresh.call(this, invalidation);
        const inbox = statusOnly ? Promise.resolve() : SalesWorkspace.prototype.refreshResource.call(this, 'inbox', async valid => {
            if (!valid() || !this.inboxRefreshScope) return;
            if (!this.inboxRefreshScope.full && Number.isFinite(this.inboxRefreshCompletedAt)) {
                const delay = Math.max(0, 1000 - (performance.now() - this.inboxRefreshCompletedAt));
                if (delay) await new Promise(resolve => setTimeout(resolve, delay));
            }
            if (!valid() || !this.inboxRefreshScope) return;
            const navigationVersion = this.navigationVersion;
            const scope = this.inboxRefreshScope;
            this.inboxRefreshScope = null;
            const inbox = await SalesWorkspace.prototype.loadInvalidatedInbox.call(this,
                scope && !scope.full ? [...scope.ids] : null);
            if (!valid() || navigationVersion !== this.navigationVersion) return;
            this.inboxRefreshCompletedAt = performance.now();
            this.state.inbox = inbox.items;
            this.state.inboxHasMore = inbox.has_more;
            const restoreContact = this.props?.action?.context?.chatter_contact_id || this.initialSelection?.contactId;
            let restoreConversation = this.props?.action?.context?.chatter_conversation_id || this.initialSelection?.conversationId;
            if (!this.restoredContact && !this.state.detail && restoreContact && !restoreConversation) {
                this.restoredContact = true;
                const restored = await this.call("ab_crm_chatter_api", "contact_open", [], {token: this.state.token, contact_id: restoreContact});
                if (!valid()) return;
                if (restored.conversation_id) restoreConversation = restored.conversation_id;
                else this.state.contact = restored.contact;
            }
            if (!this.state.detail && !this.state.contact && (this.state.inbox.length || restoreConversation)) {
                const selected = restoreConversation || this.preferredStream(this.state.inbox[0]);
                const websiteTarget = this.props?.action?.context?.chatter_website_target || this.initialSelection?.websiteTarget;
                const initial = await this.call("ab_crm_conversation", "workspace_detail", [[selected]], websiteTarget ? {target: websiteTarget} : {});
                if (this.destroyed || !valid()) return;
                this.resetScroll = true;
                this.state.detail = initial;
                this.state.firstUnread = initial.first_unread_message_id;
                this.state.historyContext = false;
                this.clearSearch();
                this.state.searchOpen = false;
                const draft = this.drafts.get(this.draftKey(selected));
                this.state.reply = draft?.reply || "";
                this.state.attachments = draft?.attachments || [];
                this.state.replyTo = draft?.replyTo || null;
                return;
            }
        });
        const contacts = invalidation?.categories?.includes('contacts') || !this.contactsLoaded
            ? this.refreshContacts() : Promise.resolve();
        const results = await Promise.allSettled([active, inbox, contacts]);
        const failed = results.find(result => result.status === 'rejected');
        if (failed) throw failed.reason;
    }
    refreshResource(resource, action) {
        this.refreshResources ||= new Map();
        const context = () => resource === 'inbox' ? JSON.stringify([this.state.inboxQuery, this.inboxPages || 1]) : '';
        const requestContext = context();
        const resourceKey = `${resource}:${this.state.token}:${this.navigationVersion}:${requestContext}`;
        const existing = this.refreshResources.get(resourceKey);
        if (existing) { existing.pending = true; return existing.promise; }
        const request = {pending: false};
        const token = this.state.token;
        const version = this.navigationVersion;
        const valid = () => !this.destroyed && token === this.state.token
            && version === this.navigationVersion && requestContext === context();
        request.promise = (async () => {
            try {
                await action(valid);
            } finally {
                this.refreshResources.delete(resourceKey);
                if (request.pending && valid()) {
                    queueMicrotask(() => {
                        if (!valid()) return;
                        SalesWorkspace.prototype.refreshResource.call(this, resource, action).catch(error => {
                            if (valid()) this.state.error = feedbackError(this, error);
                        });
                    });
                }
            }
        })();
        this.refreshResources.set(resourceKey, request);
        return request.promise;
    }
    visibleMessageIds() {
        const root = this.messagesRef?.el;
        if (!root) return (this.state.detail?.messages || []).filter(item => item.id > 0).slice(-50).map(item => item.id);
        const bounds = root.getBoundingClientRect();
        return [...root.querySelectorAll('[data-message-id]')].filter(element => {
            const rect = element.getBoundingClientRect();
            return rect.bottom >= bounds.top && rect.top <= bounds.bottom;
        }).map(element => Number(element.dataset.messageId)).filter(id => id > 0).slice(0, 50);
    }
    refreshActive() {
        if (!this.state.detail || this.destroyed || this.state.navigating) return Promise.resolve();
        return SalesWorkspace.prototype.refreshResource.call(this, 'active', async valid => {
            const current = this.state.detail;
            if (!current) return;
            const id = current.id;
            const target = JSON.stringify(current.website_target || null);
            const same = () => valid() && this.state.detail?.id === id
                && JSON.stringify(this.state.detail.website_target || null) === target;
            const readVersion = this.readVersion || 0;
            let cursor = current.message_cursor === false ? 0
                : current.message_cursor ?? Math.max(0, ...current.messages.map(message => message.id));
            let more;
            this.refreshing = true;
            try {
                do {
                    const versioned = this.state.detail.api_version === 2;
                    let detail = await this.call('ab_crm_conversation', versioned ? 'workspace_changes_v2' : 'workspace_updates', [[id]], {
                        ...(versioned ? {cursor: this.state.detail.revision_cursor} : {after_id: cursor}),
                        visible_ids: SalesWorkspace.prototype.visibleMessageIds.call(this),
                        ...(current.website_target ? {target: current.website_target} : {}),
                    });
                    if (detail.resync_required && same()) {
                        detail = await this.call('ab_crm_conversation', 'workspace_open_v2', [[id]], {
                            ...(current.website_target ? {target: current.website_target} : {}),
                        });
                        if (!same() || detail.id !== id || JSON.stringify(detail.website_target || null) !== target) return;
                        this.state.detail = {...this.state.detail, ...detail, revision_cursor: detail.revision_cursor || null,
                            api_version: detail.api_version || 1};
                    }
                    if (!same() || detail.id !== id || JSON.stringify(detail.website_target || null) !== target) return;
                    const messages = new Map(this.state.detail.messages.map(message => [message.id, message]));
                    for (const removed of detail.removed_ids || []) messages.delete(removed);
                    for (const status of [...(detail.status_changes || []), ...(detail.message_permissions || [])]) {
                        if (messages.has(status.id)) messages.set(status.id, {...messages.get(status.id), ...status});
                    }
                    for (const message of [...(detail.messages || []), ...(detail.changed_messages || [])]) messages.set(message.id, message);
                    const next = detail.message_cursor ?? cursor;
                    more = versioned ? Boolean(detail.has_more) : detail.has_more_updates && next > cursor;
                    cursor = next;
                    this.state.detail = {...this.state.detail, ...detail, has_older: this.state.detail.has_older,
                        messages: [...messages.values()].sort((a, b) => (a.timestamp || '').localeCompare(b.timestamp || '')
                            || Number(a.item_type === 'information') - Number(b.item_type === 'information') || a.id - b.id)};
                    if (readVersion === (this.readVersion || 0)) this.state.firstUnread = detail.first_unread_message_id;
                    if (!detail.owned) this.stopRecording(true);
                    if (detail.candidates?.length) this.state.candidates = detail.candidates;
                    if (!this.state.phone && detail.phone) this.state.phone = detail.phone;
                    if (more) await new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve, 0)));
                } while (more && same());
            } finally { this.refreshing = false; }
        });
    }
    draftKey(id) { return id; }
    rememberDraft() {
        if (this.state.detail) {
            this.drafts.set(this.draftKey(this.state.detail.id), {reply: this.state.reply, reason: this.state.reason, attachments: [...this.state.attachments], replyTo: this.state.replyTo});
            this.lastChannelStreams ||= new Map();
            this.lastChannelStreams.set(this.state.detail.provider, this.state.detail.id);
        }
    }
    async select(id, channel = false, focusedDetail = null) {
        if (this.state.busy) return;
        const version = ++this.navigationVersion;
        const token = this.state.token;
        this.state.navigating = true;
        this.state.error = "";
        try {
            this.stopRecording(true);
            this.rememberDraft();
            this.state.contact = null;
            const source = this.state.detail?.id;
            const detail = focusedDetail || await this.call("ab_crm_conversation", channel ? "workspace_channel" : "workspace_detail", channel ? [[source], id] : [[id]]);
            if (this.destroyed || version !== this.navigationVersion || token !== this.state.token) return;
            if (this.previewClose) this.previewClose();
            this.resetScroll = true;
            this.state.detail = detail;
            this.state.mobileChat = true;
            this.state.panelMenuOpen = false;
            this.lastChannelStreams ||= new Map();
            this.lastChannelStreams.set(detail.provider, detail.id);
            this.state.channelChooser = "";
            this.selectedStreams ||= new Map();
            const group = this.state.inbox?.find(item => item.streams?.some(stream => stream.id === id));
            if (group) {
                const key = `${this.employeeId}:${group.group_key}`;
                this.selectedStreams.set(key, id);
                try { localStorage.setItem(`ab_chatter_stream:${key}`, String(id)); } catch {}
            }
            this.state.firstUnread = detail.first_unread_message_id;
            this.state.historyContext = false;
            this.clearSearch();
            this.state.searchOpen = false;
            this.state.attachmentMenu = false;
            this.state.emoji = false;
            this.state.phone = this.state.detail.phone;
            this.state.reason = this.drafts.get(this.draftKey(id))?.reason || "";
            this.state.candidates = this.state.detail.candidates || [];
            this.state.attachments = this.drafts.get(this.draftKey(id))?.attachments || [];
            this.state.replyTo = this.drafts.get(this.draftKey(id))?.replyTo || null;
            this.state.customer = "";
            this.state.confirmed = false;
            this.state.products = [];
            this.state.reply = this.drafts.get(this.draftKey(id))?.reply || "";
        } catch (error) {
            if (version === this.navigationVersion && token === this.state.token) this.state.error = feedbackError(this, error);
        } finally {
            if (version === this.navigationVersion) this.state.navigating = false;
        }
    }
    togglePanelMenu() {
        this.state.panelMenuOpen = !this.state.panelMenuOpen;
        this.focusPanelMenu = this.state.panelMenuOpen;
    }
    closePanelMenu() {
        this.state.panelMenuOpen = false;
        this.focusPanelMenu = false;
        this.panelMenuToggleRef.el?.focus({preventScroll: true});
    }
    runPanelAction(action) {
        this.state.panelMenuOpen = false;
        this.focusPanelMenu = false;
        return action();
    }
    panelMenuKeydown(event) {
        if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            this.closePanelMenu();
            return;
        }
        if (event.key === "Tab") {
            this.state.panelMenuOpen = false;
            return;
        }
        if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const buttons = [...this.panelMenuRef.el.querySelectorAll("button:not(:disabled)")];
        if (!buttons.length) return;
        const current = buttons.indexOf(document.activeElement);
        const index = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1
            : (current + (event.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length;
        buttons[index].focus();
    }
    showInbox() {
        if (this.state.busy || this.state.navigating) return;
        this.stopRecording(true);
        this.rememberDraft();
        this.state.mobileChat = false;
        this.state.searchOpen = false;
        this.state.channelChooser = "";
        this.state.attachmentMenu = false;
        this.state.emoji = false;
    }
    preferredStream(item) {
        const key = `${this.employeeId}:${item.group_key}`;
        let selected = this.selectedStreams?.get(key);
        if (!selected) {
            try { selected = Number(localStorage.getItem(`ab_chatter_stream:${key}`)); } catch {}
        }
        const streams = item.streams || [];
        const current = streams.find(stream => stream.id === selected);
        if (current?.unread) return current.id;
        const unread = streams.find(stream => stream.unread);
        if (unread) return unread.id;
        return current ? current.id : item.id;
    }
    selectedStream(item) {
        return (item.streams || []).find(stream => stream.id === this.state.detail?.id) || null;
    }
    selectedProvider(item) {
        return this.selectedStream(item)?.provider || item.provider;
    }
    unreadStreams(item) {
        return (item.streams || []).filter(stream => stream.unread);
    }
    get contactHeaderName() {
        const detail = this.state.detail;
        const name = detail?.name || "";
        if (!(detail?.contact?.display_phone || detail?.display_phone)) return name;
        const separator = name.lastIndexOf(" · ");
        if (separator <= 0) return name;
        const normalize = value => String(value || "").replace(/[\s()+.\-]/g, "");
        const suffix = normalize(name.slice(separator + 3));
        const phones = [detail.contact?.display_phone, detail.display_phone, detail.contact?.phone, detail.phone];
        return suffix && phones.some(phone => normalize(phone) === suffix) ? name.slice(0, separator) : name;
    }
    get channelGroups() {
        const groups = new Map();
        for (const stream of this.state.detail?.streams || []) {
            if (!groups.has(stream.provider)) groups.set(stream.provider, {provider: stream.provider, streams: [], unread: 0});
            const group = groups.get(stream.provider);
            group.streams.push(stream); group.unread += stream.unread || 0;
        }
        return [...groups.values()];
    }
    openChannel(group) {
        if (group.provider !== this.state.detail?.provider && group.streams.length &&
            group.streams.every(stream => stream.shared_timeline)) {
            const remembered = group.streams.find(stream => stream.id === this.lastChannelStreams?.get(group.provider));
            const target = remembered || [...group.streams].sort((left, right) => right.id - left.id)[0];
            return this.select(target.id, true);
        }
        if (group.streams.length === 1) return this.select(group.streams[0].id, true);
        this.state.channelChooser = this.state.channelChooser === group.provider ? "" : group.provider;
        requestAnimationFrame(() => document.querySelector(".ab_channel_chooser button.active, .ab_channel_chooser button")?.focus());
    }
    closeChannelChooser() {
        const provider = this.state.channelChooser;
        this.state.channelChooser = "";
        document.querySelector(`.ab_channel_button[data-channel="${provider}"]`)?.focus();
    }
    channelKeydown(event) {
        const buttons = [...event.currentTarget.querySelectorAll("button")];
        let index = buttons.indexOf(event.target);
        if (event.key === "ArrowDown") index = (index + 1) % buttons.length;
        else if (event.key === "ArrowUp") index = (index - 1 + buttons.length) % buttons.length;
        else if (event.key === "Home") index = 0;
        else if (event.key === "End") index = buttons.length - 1;
        else return;
        event.preventDefault(); buttons[index]?.focus();
    }
    selectCustomer(item) { return this.select(this.preferredStream(item)); }
    queueInboxRefresh(invalidation) {
        const key = JSON.stringify([this.state.token, this.navigationVersion,
            this.state.inboxQuery, this.inboxPages || 1]);
        if (this.inboxRefreshScope?.key !== key) this.inboxRefreshScope = {key, ids: new Set(), full: false};
        const scope = this.inboxRefreshScope;
        const ids = invalidation?.conversation_ids;
        if (!Array.isArray(ids) || !ids.length || invalidation?.overflow || invalidation?.categories?.includes('contacts')) scope.full = true;
        else for (const id of ids) scope.ids.add(id);
        if (scope.ids.size > 50) scope.full = true;
    }
    async loadInvalidatedInbox(conversationIds) {
        const previous = this.state.inbox;
        if (!Array.isArray(conversationIds) || !conversationIds.length || this.state.inboxQuery
            || (this.inboxPages || 1) !== 1
            || conversationIds.some(id => !previous.some(item => item.id === id))) return this.loadCustomerInbox();
        const selected = new Set(conversationIds);
        const expected = previous.filter(item => selected.has(item.id));
        const result = await this.call('ab_crm_conversation', 'workspace_customer_inbox', [], {conversation_ids: conversationIds});
        const changed = new Map(result.items.map(item => [item.group_key, item]));
        const compare = (left, right) => {
            for (let index = 0; index < 3; index++) {
                if (left[index] !== right[index]) return left[index] > right[index] ? 1 : -1;
            }
            return 0;
        };
        if (result.has_more || changed.size !== result.items.length || changed.size !== expected.length
            || expected.some(item => !changed.has(item.group_key)
                || compare(changed.get(item.group_key).activity_cursor, item.activity_cursor) < 0)) {
            return this.loadCustomerInbox();
        }
        const items = previous.map(item => changed.get(item.group_key) || item);
        items.sort((left, right) => compare(right.activity_cursor, left.activity_cursor));
        return {items, has_more: this.state.inboxHasMore};
    }
    async loadCustomerInbox(pages = this.inboxPages || 1) {
        const items = [];
        let result;
        for (let page = 0; page < pages; page++) {
            result = await this.call("ab_crm_conversation", "workspace_customer_inbox", [], {query: this.state.inboxQuery, offset: page * 50});
            items.push(...result.items);
            if (!result.has_more) break;
        }
        return {items, has_more: result.has_more};
    }
    searchInbox() {
        return this.run(async () => {
            this.inboxPages = 1;
            const result = await this.loadCustomerInbox();
            this.state.inbox = result.items;
            this.state.inboxHasMore = result.has_more;
            await this.refreshContacts();
        });
    }
    olderConversations() {
        return this.run(async () => {
            this.inboxPages = (this.inboxPages || 1) + 1;
            const result = await this.loadCustomerInbox();
            this.state.inbox = result.items;
            this.state.inboxHasMore = result.has_more;
        });
    }
    olderMessages() {
        if (this.state.navigating || this.state.busy) return;
        const version = ++this.navigationVersion;
        return this.run(async () => {
            const detail = await this.call("ab_crm_conversation", "workspace_detail", [[this.state.detail.id]], {before_id: this.state.detail.messages[0]?.id});
            if (this.destroyed || version !== this.navigationVersion || this.state.detail?.id !== detail.id) return;
            this.prepending = true;
            this.state.historyContext = true;
            this.state.detail = {...this.state.detail, has_older: detail.has_older, messages: [...detail.messages, ...this.state.detail.messages]};
        });
    }
    channelLabel(provider) { return {telegram: _t("Telegram"), whatsapp: _t("WhatsApp"), website: _t("Website"), application: _t("Application")}[provider] || provider; }
    icon(provider) { return {telegram: "fa-telegram", whatsapp: "fa-whatsapp", website: "fa-comments", application: "fa-mobile"}[provider] || "fa-phone"; }
    stateLabel(value) {
        return {draft: _t("Draft"), accepted: _t("Accepted"), closed: _t("Closed"), cancelled: _t("Cancelled"),
            queued: _t("Queued"), leased: _t("Queued"), received: _t("Queued"), delivered: _t("Delivered"), read: _t("Read"), review: _t("Delivery review"), sent: _t("Sent"), approved: _t("Approved"), unknown: _t("Sending / review"), failed: _t("Failed")}[value] || value;
    }
    mediaStateLabel(value) { return {pending: _t("Pending download"), ready: _t("Ready"), failed: _t("Download failed")}[value] || value; }
    messageStateLabel(value) {
        return {waiting: _t("Waiting to send"), sending: _t("Sending…"), sent: _t("Sent"), delivered: _t("Delivered"), read: _t("Read"), failed: _t("Not sent"), retrying: _t("Retrying…"), retry_failed: _t("Retry failed"), uncertain: _t("Couldn’t confirm sending"), received: _t("Received")}[value] || "";
    }
    retryLabel(message) { return message.retry_operation_id ? _t("Retry sending") : message.explanation || this.messageStateLabel(message.status); }
    compactTime(value) { return compactUpdateTime(value); }
    get composerHint() { return this.state.reply.trim() || this.state.attachments.length || this.state.preparing || this.state.recording ? this.sendDisabledReason : ""; }
    retry(message) {
        if (!message.retry_operation_id) return;
        return this.run(async () => {
            await this.call("ab_crm_messaging_operation", "action_retry", [[message.retry_operation_id]]);
            await this.refreshMessage(message.target_message_id || message.id);
            await this.refresh();
        });
    }
    async refreshMessage(id) {
        const version = this.navigationVersion;
        const conversation = this.state.detail.id;
        const detail = await this.call("ab_crm_conversation", "workspace_detail", [[conversation]], {message_ids: [id]});
        if (this.destroyed || version !== this.navigationVersion || this.state.detail?.id !== conversation) return;
        const updated = new Map(detail.messages.map(message => [message.id, message]));
        this.state.detail.messages = this.state.detail.messages.map(message => updated.get(message.id) || message);
    }
    refreshContacts() {
        return SalesWorkspace.prototype.refreshResource.call(this, 'contacts', async valid => {
            const query = this.state.inboxQuery;
            const result = await this.call('ab_crm_chatter_api', 'contact_search', [], {token: this.state.token, query});
            if (valid() && query === this.state.inboxQuery) {
                this.state.contacts = result.contacts;
                this.contactsLoaded = true;
            }
        });
    }
    contacts(mode, initial = null, offerLink = false) {
        if (mode === "link") return;
        this.refreshContacts().catch(error => { this.state.error = feedbackError(this, error); });
        const conversationId = this.state.detail?.id;
        const channel = this.state.detail?.provider;
        initial ||= ["edit", "delete"].includes(mode) ? this.state.detail?.contact || this.state.contact : null;
        this.dialog.add(ChatterContacts, {mode, initial, channel, conversationId, call: this.call.bind(this), token: this.state.token, onSaved: async contact => {
            await this.refreshContacts();
            if (conversationId && this.state.detail?.id === conversationId) {
                await this.refresh();

            } else if (contact) await this.openContact(contact);
            else { this.state.contact = null; await this.refresh(); }
        }});
    }
    async unlinkCustomer() {
        const detail = this.state.detail;
        if (!detail?.contact || detail.streams.length < 2) return;
        const id = detail.id;
        const customerId = detail.contact.id;
        const preview = await this.call("ab_crm_conversation", "action_preview_customer_unlink", [[id], customerId]);
        if (this.state.detail?.id !== id || this.state.detail?.contact?.id !== customerId) return;
        this.rememberDraft();
        await this.call("ab_crm_conversation", "action_unlink_customer", [[id], customerId, preview.fingerprint]);
        this.state.channelChooser = null;
        await this.refresh();
        this.chatterSession?.unreadChanged(true, [this.state.detail.id]);
    }
    async createConversationContact() {
        const id = this.state.detail.id;
        const result = await this.call("ab_crm_conversation", "action_customer_link_candidates", [[id]]);
        if (this.state.detail?.id !== id) return;
        if (result.contacts.length) { this.contacts("link"); return; }
        this.contacts("add", {name: this.state.detail.name, phone: result.phone, display_phone: result.display_phone}, true);
    }
    saveContactCard(card) {
        const address = card.addresses?.[0];
        this.contacts("add", {name: card.name?.formatted_name || "", phone: card.phones?.[0]?.phone || "",
            address: address ? [address.street, address.city, address.state, address.country].filter(Boolean).join(", ") : "",
            });
    }
    async openContact(contact) {
        if (this.state.navigating) return;
        const version = this.navigationVersion;
        const token = this.state.token;
        const result = await this.call("ab_crm_chatter_api", "contact_open", [], {token: this.state.token, contact_id: contact.id});
        if (this.destroyed || version !== this.navigationVersion || token !== this.state.token) return;
        if (result.conversation_id) return this.select(result.conversation_id);
        this.stopRecording(true); this.rememberDraft();
        this.state.detail = null; this.state.contact = result.contact;
        this.state.mobileChat = true;
    }
    async focusAlert(item, token) {
        if (token !== this.state.token || !this.state.loggedIn) throw new Error(_t("Sign in to Sales Chatter with your employee and PIN."));
        if (this.state.navigating || this.state.busy) throw new Error(_t("Couldn’t open the conversation. Try again."));
        const version = ++this.navigationVersion;
        this.focusingAlert = version;
        try {
            this.rememberDraft();
            const detail = await this.call("ab_crm_conversation", "workspace_focus", [[item.conversation_id], item.latest_message_id], item.website_target ? {target: item.website_target} : {});
            if (this.destroyed || token !== this.state.token || version !== this.navigationVersion) return;
            if (this.state.busy) throw new Error(_t("Couldn’t open the conversation. Try again."));
            await this.select(detail.id, false, detail);
            const selectedVersion = this.navigationVersion;
            if (this.state.detail?.id !== detail.id) throw new Error(_t("Couldn’t open the conversation. Try again."));
            this.state.historyContext = true;
            this.resetScroll = false;
            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            const target = this.messagesRef.el?.querySelector(`[data-message-id="${item.latest_message_id}"]`);
            if (!target || this.destroyed) throw new Error(_t("Couldn’t open the conversation. Try again."));
            await Promise.all([...this.messagesRef.el.querySelectorAll("img")].map(img => img.decode().catch(() => {})));
            if (this.destroyed || selectedVersion !== this.navigationVersion || token !== this.state.token) return;
            target.scrollIntoView({block: "center"});
            this.messagesRef.el.querySelectorAll(".ab_message_focus").forEach(element => element.classList.remove("ab_message_focus"));
            target.classList.add("ab_message_focus");
            target.focus({preventScroll: true});
            try { await this.acknowledgeRead(item.latest_message_id); } catch (error) { this.feedback?.report(error); }
            await this.chatterSession.acknowledge(item, token);
        } finally {
            if (this.focusingAlert === version) this.focusingAlert = false;
        }
    }

    async conversationAction(method, args = []) {
        await this.run(async () => {
            await this.call("ab_crm_conversation", method, [[this.state.detail.id], ...args]);
            await this.refresh();
        });
    }
    requestContact() { return this.conversationAction("action_request_contact"); }
    get replyDestinationKwargs() { return {}; }
    get replyMethod() { return "workspace_send_reply"; }
    replySelection() {
        return {token: this.state.token, version: this.navigationVersion,
            conversation: this.state.detail?.id, target: JSON.stringify(this.state.detail?.website_target || null)};
    }
    replySelectionMatches(selection) {
        return !this.destroyed && selection.token === this.state.token
            && selection.version === this.navigationVersion && selection.conversation === this.state.detail?.id
            && selection.target === JSON.stringify(this.state.detail?.website_target || null);
    }
    async refreshCommittedReply(messageIds, selection, correlation = null) {
        if (!this.replySelectionMatches(selection)) return false;
        const supplied = messageIds?.detail ? messageIds : null;
        const queuedIds = supplied ? supplied.message_ids : messageIds;
        const ids = (Array.isArray(queuedIds) ? queuedIds : [queuedIds]).filter(id => Number.isInteger(id) && id > 0);
        if (!ids.length) {
            await this.refreshActive();
            return this.replySelectionMatches(selection);
        }
        const detail = supplied?.detail || await this.call('ab_crm_conversation', 'workspace_detail', [[selection.conversation]], {
            message_ids: ids, ...(selection.target !== 'null' ? {target: JSON.parse(selection.target)} : {}),
        });
        if (!this.replySelectionMatches(selection) || detail.id !== selection.conversation
            || JSON.stringify(detail.website_target || null) !== selection.target) return false;
        const confirmed = detail.messages.filter(message => ids.includes(message.id));
        if (new Set(confirmed.map(message => message.id)).size !== new Set(ids).size) return false;
        const cursor = this.state.detail.message_cursor ?? Math.max(0, ...this.state.detail.messages.map(message => message.id));
        const messages = new Map(this.state.detail.messages.map(message => [message.id, message]));
        for (const message of confirmed) if (!messages.has(message.id)) messages.set(message.id, message);
        if (correlation) this.pendingQueueAcknowledgement = correlation;
        this.state.detail = {...this.state.detail, message_cursor: cursor, messages: [...messages.values()].sort((a, b) =>
            (a.timestamp || '').localeCompare(b.timestamp || '')
            || Number(a.item_type === 'information') - Number(b.item_type === 'information') || a.id - b.id)};
        return true;
    }
    refreshReplyInBackground(selection) {
        if (!this.replySelectionMatches(selection)) return;
        this.refresh({conversation_ids: [selection.conversation], categories: ['messages']}).catch(error => {
            if (this.replySelectionMatches(selection)) this.state.error = feedbackError(this, error);
        });
    }
    async send() {
        if (this.sendDisabledReason) return;
        await this.run(async () => {
            const selection = this.replySelection();
            const token = this.state.token;
                const version = this.navigationVersion;
            const conversation = this.state.detail.id;
            const target = JSON.stringify(this.state.detail.website_target || null);
            const correlation = crypto.randomUUID();
            traceTiming('reply_submission', [correlation]);
            if (this.readPromise) {
                let readWaitTimer;
                try {
                    await Promise.race([this.readPromise.catch(() => false), new Promise(resolve => {
                        readWaitTimer = setTimeout(resolve, 250);
                    })]);
                } finally { clearTimeout(readWaitTimer); }
            }
            if (this.destroyed || token !== this.state.token
                || version !== this.navigationVersion || conversation !== this.state.detail?.id
                || target !== JSON.stringify(this.state.detail?.website_target || null)) return;
            const queuedIds = await this.call("ab_crm_conversation", this.replyMethod, [[this.state.detail.id], this.state.reply], {...this.replyDestinationKwargs, attachments: this.state.attachments.map(({url, ...attachment}) => attachment), reply_id: this.state.replyTo?.id || false});
            if (this.destroyed || token !== this.state.token || version !== this.navigationVersion
                || conversation !== this.state.detail?.id || target !== JSON.stringify(this.state.detail?.website_target || null)) return;
            traceTiming('queued_acknowledgement', [correlation]);
            this.clearAttachments();
            this.state.replyTo = null;
            this.state.reply = "";
            await this.refreshCommittedReply(queuedIds, selection, correlation);
            this.refreshReplyInBackground(selection);
        });
    }
    get sendDisabledReason() {
        if (!this.state.detail?.can_send) return this.state.detail?.send_reason || _t("Select a conversation to begin.");
        if (this.state.busy || this.state.navigating || this.state.preparing) return _t("Preparing message…");
        if (this.state.recording) return _t("Stop or cancel recording before sending.");
        if (!this.state.reply.trim() && !this.state.attachments.length) return _t("Write a message or attach a file.");
        if (this.state.attachments.length && this.state.reply.length > 1024) return _t("Media captions must not exceed 1024 characters.");
        return "";
    }
    composerKeydown(event) {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            this.send();
        }
        if (event.key === "Escape") { this.state.emoji = false; this.state.replyTo = null; }
    }
    insertEmoji(emoji) {
        const input = this.replyRef.el;
        const start = input?.selectionStart ?? this.state.reply.length;
        const end = input?.selectionEnd ?? start;
        this.state.reply = this.state.reply.slice(0, start) + emoji + this.state.reply.slice(end);
        this.emojiCaret = {position: start + emoji.length, text: this.state.reply, conversation: this.state.detail?.id};
        this.state.emoji = false;
    }
    restoreComposerCaret() {
        const caret = this.emojiCaret;
        if (!caret) return;
        this.emojiCaret = null;
        const input = this.replyRef.el;
        if (!input?.isConnected || caret.text !== this.state.reply || caret.conversation !== this.state.detail?.id) return;
        input.focus({preventScroll: true});
        input.setSelectionRange(caret.position, caret.position);
    }
    clearAttachments() {
        for (const attachment of this.state.attachments) { URL.revokeObjectURL(attachment.url); this.mediaUrls.delete(attachment.url); }
        this.state.attachments = [];
    }
    removeAttachment(index) {
        const [attachment] = this.state.attachments.splice(index, 1);
        URL.revokeObjectURL(attachment.url);
        this.mediaUrls.delete(attachment.url);
    }
    openAttachments() {
        if (this.state.detail?.owned && !this.state.busy && !this.state.recording && !this.state.preparing) this.state.attachmentMenu = true;
    }
    toggleAttachments(event) {
        this.state.attachmentMenu = event.detail === 0 ? !this.state.attachmentMenu : true;
    }
    leaveAttachments(event) {
        if (!event.currentTarget.contains(document.activeElement)) this.state.attachmentMenu = false;
    }
    leaveAttachmentFocus(event) {
        if (!event.currentTarget.contains(event.relatedTarget)) this.state.attachmentMenu = false;
    }
    chooseAttachment(category) {
        const input = this.filesRef.el;
        this.fileConversationId = this.state.detail.id;
        input.accept = {
            media: "image/jpeg,image/png,image/webp,image/gif,.gif,video/mp4",
            document: this.state.detail.provider === "whatsapp" ? ".pdf,.doc,.docx,.txt,.xls,.xlsx,.ppt,.pptx" : ".pdf,.doc,.docx",
            music: this.state.detail.provider === "whatsapp" ? "audio/mpeg,audio/mp4,audio/ogg" : "audio/mpeg,audio/mp4",
        }[category];
        this.state.attachmentMenu = false;
        input.click();
    }
    attachmentTemplates() { this.state.attachmentMenu = false; this.templates(); }
    location() {
        this.state.attachmentMenu = false;
        const conversation = this.state.detail.id;
        const version = this.navigationVersion;
        this.dialog.add(LocationDialog, {
            call: this.call.bind(this), conversationId: conversation,
            valid: () => !this.destroyed && this.state.detail?.id === conversation && this.navigationVersion === version && this.state.detail.owned,
            sent: () => { if (!this.destroyed && this.state.detail?.id === conversation && this.navigationVersion === version) this.refresh(); },
        }, {onClose: () => { if (!this.destroyed && this.state.detail?.id === conversation && this.navigationVersion === version) this.attachToggleRef?.el?.focus(); }});
    }

    async attachFiles(files, kind = false, duration = 0) {
        const conversationId = this.state.detail?.id;
        this.state.preparing++;
        try {
        for (const file of files) {
            const mime = file.type.split(";")[0] || (/\.gif$/i.test(file.name) ? "image/gif" : "");
            const image = mime.startsWith("image/");
            const video = mime === "video/mp4";
            const limit = image ? (this.state.detail.provider === "whatsapp" && mime !== "image/gif" ? 5 : 10) : video || (this.state.detail.provider === "whatsapp" && mime.startsWith("audio/")) ? 16 : 20;
            if (this.state.attachments.length >= 4 || file.size > limit * 1024 * 1024) {
                this.state.error = feedbackError(this, _t("Attach up to four files. GIFs: 10 MB; other images: 10 MB (WhatsApp: 5 MB); videos: 16 MB; other files: 20 MB (WhatsApp audio: 16 MB)."));
                return;
            }
            const data = await new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result.split(",")[1]); reader.onerror = reject; reader.readAsDataURL(file); });
            if (this.destroyed || this.state.navigating || this.state.detail?.id !== conversationId || !this.state.detail?.owned) return;
            if (this.state.attachments.length >= 4) {
                this.state.error = feedbackError(this, _t("Attach up to four files. GIFs: 10 MB; other images: 10 MB (WhatsApp: 5 MB); videos: 16 MB; other files: 20 MB (WhatsApp audio: 16 MB)."));
                return;
            }
            const url = URL.createObjectURL(file);
            this.mediaUrls.add(url);
            this.state.attachments.push({name: file.name, mimetype: mime, size: file.size, duration, kind: kind || (image ? "image" : video ? "video" : mime.startsWith("audio/") ? "audio" : "document"), data, url});
        }
        } catch (error) { this.state.error = feedbackError(this, error); }
        finally { this.state.preparing--; }
    }
    async filesChanged(event) {
        if (!this.fileConversationId || this.fileConversationId === this.state.detail?.id) await this.attachFiles(event.target.files);
        event.target.value = "";
        this.fileConversationId = null;
    }
    async paste(event) {
        const files = [...event.clipboardData.items].filter(item => item.kind === "file").map(item => item.getAsFile());
        if (files.length) { event.preventDefault(); await this.attachFiles(files); }
    }
    async record() {
        if (!this.state.detail?.owned || this.state.preparing) return;
        await this.run(async () => {
            const epoch = (this.recordEpoch || 0) + 1;
            this.recordEpoch = epoch;
            const stream = await navigator.mediaDevices.getUserMedia({audio: true});
            if (this.destroyed || this.recordEpoch !== epoch) { stream.getTracks().forEach(track => track.stop()); return; }
            this.stream = stream;
            try { this.recorder = new MediaRecorder(stream); }
            catch (error) { stream.getTracks().forEach(track => track.stop()); throw error; }
            const chunks = [];
            const recording = {cancelled: false};
            this.activeRecording = recording;
            const started = Date.now();
            this.recorder.ondataavailable = event => chunks.push(event.data);
            this.recorder.onstop = async () => {
                stream.getTracks().forEach(track => track.stop());
                try {
                    if (!recording.cancelled && !this.destroyed) {
                        const blob = new Blob(chunks, {type: chunks[0]?.type || "audio/webm"});
                        await this.attachFiles([new File([blob], "voice.webm", {type: blob.type})], "voice", Math.min(300, (Date.now() - started) / 1000));
                    }
                } catch (error) { this.state.error = feedbackError(this, error); }
                finally { if (recording.preparing) this.state.preparing--; }
            };
            this.recorder.start();
            this.state.recording = true;
            this.recordTimer = setTimeout(() => this.stopRecording(), 300000);
        });
    }
    stopRecording(cancel = false) {
        this.recordEpoch = (this.recordEpoch || 0) + 1;
        if (this.activeRecording) this.activeRecording.cancelled = cancel;
        clearTimeout(this.recordTimer);
        if (this.recorder?.state === "recording") {
            if (!cancel) { this.activeRecording.preparing = true; this.state.preparing++; }
            this.recorder.stop();
        }
        this.stream?.getTracks().forEach(track => track.stop());
        this.state.recording = false;
    }
    templates() { this.dialog.add(SavedReplies, {call: this.call.bind(this), conversation: this.state.detail, insert: text => { this.state.reply = text; }}); }
    async preview(media, download = false) {
        const version = this.navigationVersion;
        await this.run(async () => {
            try {
                const result = await this.call("ab_crm_message_media", "download", [[media.id]]);
                if (this.destroyed || version !== this.navigationVersion) return;
                const url = URL.createObjectURL(mediaBlob(result));
                if (download) {
                    try {
                        const link = document.createElement("a");
                        link.href = url; link.download = result.name; link.click();
                    } finally { setTimeout(() => URL.revokeObjectURL(url), 1000); }
                } else {
                    try {
                        this.previewClose = this.dialog.add(MessagePreview, {url, media, provider: this.state.detail?.provider || "telegram"}, {onClose: () => { this.previewClose = null; }});
                    } catch (error) { URL.revokeObjectURL(url); throw error; }
                }
            } catch (error) { throw new Error(download ? _t("Couldn’t download the attachment. Try again.") : _t("Couldn’t preview the attachment. Try again.")); }
        });
    }
    async copy(message) {
        try { await navigator.clipboard.writeText(message.body || ""); }
        catch { this.state.error = feedbackError(this, _t("Couldn’t copy the message. Check clipboard permissions.")); }
    }
    react(message, reaction) {
        if (!message.actions.react.enabled || !message.actions.reactions.includes(reaction)) return;
        return this.run(async () => {
            await this.call("ab_crm_conversation", "action_reply", [[this.state.detail.id], "", [], message.id, reaction]);
            await this.refreshMessage(message.id);
            await this.refresh();
        });
    }
    reply(message) {
        if (!message.actions.reply.enabled) return;
        this.state.replyTo = {available: true, id: message.id, author: message.author,
            body: (message.body || message.media[0]?.name || _t("Attachment")).slice(0, 160),
            thumbnail: message.media.find(media => media.kind === "image" && media.state === "ready") || false};
        this.replyRef.el?.focus();
    }
    async openQuote(quote) {
        if (this.state.navigating || this.state.busy || !quote.available) return;
        const id = this.state.detail.id;
        const version = ++this.navigationVersion;
        await this.run(async () => {
            let result;
            try { result = await this.call("ab_crm_conversation", "workspace_reply", [[id], quote.id]); }
            catch { if (!this.destroyed && version === this.navigationVersion) quote.available = false; return; }
            if (this.destroyed || version !== this.navigationVersion || this.state.detail?.id !== id) return;
            if (!result.available) { quote.available = false; return; }
            this.pendingQuoteFocus = {id: quote.id, version};
            if (!this.state.detail.messages.some(message => message.id === quote.id)) {
                this.state.historyContext = true;
                this.state.detail.messages = result.messages;
                this.state.detail.has_older = result.has_older;
            }
            this.resetScroll = false;
        });
    }
    focusPendingQuote() {
        const focus = this.pendingQuoteFocus;
        if (!focus) return;
        if (this.destroyed || focus.version !== this.navigationVersion) { this.pendingQuoteFocus = null; return; }
        const target = this.messagesRef.el?.querySelector(`[data-message-id="${focus.id}"]`);
        if (!target) return;
        this.messagesRef.el.querySelectorAll(".ab_message_focus").forEach(element => element.classList.remove("ab_message_focus"));
        target.scrollIntoView({block: "center"});
        target.classList.add("ab_message_focus");
        target.focus({preventScroll: true});
        this.pendingQuoteFocus = null;
    }
    updateScroll() {
        const element = this.messagesRef.el;
        if (element) this.state.away = element.scrollHeight - element.scrollTop - element.clientHeight > 40;
    }
    async jumpLatest() {
        if (this.state.navigating || this.state.busy) return;
        const id = this.state.detail.id;
        const version = ++this.navigationVersion;
        await this.run(async () => {
            const detail = await this.call("ab_crm_conversation", "workspace_detail", [[id]]);
            if (this.destroyed || version !== this.navigationVersion || this.state.detail?.id !== id) return;
            this.resetScroll = true;
            this.state.historyContext = false;
            this.state.detail = detail;
            const latest = [...detail.messages].reverse().find(message => message.direction === "in" && !message.historical && message.item_type !== "information");
            if (latest && await this.acknowledgeRead(latest.id)) this.chatterSession.unreadChanged(true, [this.state.detail.id]);
        });
    }
    jumpUnread() { if (this.state.firstUnread) return this.openQuote({id: this.state.firstUnread, available: true}); }
    toggleSearch() {
        if (this.state.searchOpen) return this.closeSearch();
        this.state.searchOpen = true;
        this.focusSearch = true;
    }
    closeSearch(restoreFocus = true) {
        this.state.searchOpen = false;
        this.focusSearch = false;
        if (restoreFocus) this.searchToggleRef?.el?.focus({preventScroll: true});
    }
    async openSearchResult(result) {
        if (this.state.navigating || this.state.busy) return;
        const conversationId = this.state.detail.id;
        await this.openQuote({id: result.id, available: true});
        if (this.state.detail?.id === conversationId) this.closeSearch(false);
    }
    clearSearch() {
        this.preservedSearchScroll = this.messagesRef?.el?.scrollTop;
        this.searchVersion = (this.searchVersion || 0) + 1;
        Object.assign(this.state, {searchQuery: "", searchResults: [], searchOlder: false, searchBusy: false, searchSubmitted: false, searchError: ""});
    }
    searchInput(event) {
        this.clearSearch();
        this.state.searchQuery = event.target.value;
    }
    async searchMessages(older = false) {
        const query = this.state.searchQuery.trim();
        if (!query || this.state.searchBusy) return;
        const id = this.state.detail.id;
        const version = this.navigationVersion;
        const request = this.searchVersion = (this.searchVersion || 0) + 1;
        this.state.searchBusy = true;
        this.state.searchError = "";
        try {
            const detail = await this.call("ab_crm_conversation", "workspace_detail", [[id]], {query, before_id: older ? this.state.searchResults.at(-1)?.id : false});
            if (this.destroyed || version !== this.navigationVersion || request !== this.searchVersion || this.state.detail?.id !== id) return;
            const results = [...detail.messages].reverse();
            this.state.searchResults = older ? [...this.state.searchResults, ...results] : results;
            this.state.searchOlder = detail.has_older;
            this.state.searchSubmitted = true;
        } catch (error) {
            if (request === this.searchVersion && version === this.navigationVersion) this.state.searchError = feedbackError(this, error);
        } finally { if (request === this.searchVersion) this.state.searchBusy = false; }
    }
    async acknowledgeRead(messageId) {
        const id = this.state.detail?.id;
        const token = this.state.token;
        const key = `${token}:${this.draftKey(id)}`;
        if (!id || !messageId || messageId <= (this.acknowledged.get(key) || 0)) return false;
        if (!this.state.firstUnread && !this.state.detail?.unread_count) return false;
        if (this.state.firstUnread && messageId < this.state.firstUnread) {
            this.acknowledged.set(key, messageId);
            return false;
        }
        await this.call("ab_crm_conversation", "workspace_acknowledge", [[id], messageId]);
        this.acknowledged.set(key, messageId);
        if (`${this.state.token}:${this.draftKey(this.state.detail?.id)}` !== key) return false;
        this.readVersion = (this.readVersion || 0) + 1;
        this.applyReadPosition(messageId);
        return true;
    }
    applyReadPosition(messageId) {
        const detail = this.state.detail;
        if (!detail) return;
        const remaining = (detail.messages || []).filter(message => message.id > messageId && message.direction === "in" && !message.historical && message.item_type !== "information");
        this.state.firstUnread = remaining[0]?.id || false;
        detail.unread_count = remaining.length;
        const item = this.state.inbox?.find(row => this.selectedStream(row));
        const stream = item?.streams?.find(row => row.id === detail.id);
        if (stream) {
            stream.unread = remaining.length;
            item.unread = item.streams.reduce((total, row) => total + (row.unread || 0), 0);
        }
    }
    async acknowledgeVisible() {
        if (document.visibilityState !== "visible" || !document.hasFocus() || this.focusingAlert || this.destroyed || !this.state.loggedIn || this.state.searchOpen || this.state.busy || this.state.navigating || this.refreshing || this.reading || this.chatterSession.focusHandler !== this.focusHandler) return;
        const messageId = visibleMessageId(this.messagesRef.el);
        if (!messageId) return;
        this.reading = true;
        this.readPromise = this.acknowledgeRead(messageId);
        try {
            if (await this.readPromise) this.chatterSession.unreadChanged(true, [this.state.detail.id]);
        } catch (error) { this.feedback?.report(error); }
        finally { this.reading = false; this.readPromise = null; }
    }
    time(value) { return messageDate(value)?.toLocaleString({hour: "2-digit", minute: "2-digit"}) || ""; }
    fullTime(value) { return messageDate(value)?.toLocaleString({dateStyle: "full", timeStyle: "short"}) || ""; }
    day(value) { return messageDate(value)?.toLocaleString({dateStyle: "long"}) || ""; }
    newDay(index) { return !index || this.day(this.state.detail.messages[index - 1].timestamp) !== this.day(this.state.detail.messages[index].timestamp); }

}
registry.category("actions").add("ab_crm_sales_workspace.workspace", SalesWorkspace);

registry.category("actions").add("ab_crm_sales_workspace.orders", SalesWorkspace);
