/** @odoo-module **/

import {Component, onMounted, onWillStart, onWillUnmount, useExternalListener, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {registry} from "@web/core/registry";
import {patch} from "@web/core/utils/patch";
import {session} from "@web/session";

const PosAction = registry.category("actions").get("ab_sales.pos");

const POS_HR_SESSION_KEY = `ab_employee_access_sales_pos_session_${session.user_id || 0}`;
const POS_HR_DEVICE_KEY = `ab_employee_access_sales_pos_device_${session.user_id || 0}`;

function makeDeviceUid() {
    try {
        const raw = localStorage.getItem(POS_HR_DEVICE_KEY);
        if (raw) {
            return raw;
        }
        const generated = `pos_device_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
        localStorage.setItem(POS_HR_DEVICE_KEY, generated);
        return generated;
    } catch {
        return `pos_device_${session.user_id || 0}`;
    }
}

function makeDeviceName() {
    const nav = globalThis.navigator || {};
    const platform = nav.userAgentData?.platform || nav.platform || "";
    const agent = nav.userAgent || "";
    const value = [platform, agent].filter(Boolean).join(" / ").trim();
    return value || "POS Terminal";
}

function parseNumber(value, fallback = 0) {
    const parsed = parseFloat(value ?? fallback);
    return Number.isFinite(parsed) ? parsed : fallback;
}

class AbSalesHrManagerApprovalDialog extends Component {
    static template = "ab_employee_access_sales.ManagerApprovalDialog";
    static components = {Dialog};
    static props = {
        title: {type: String, optional: true},
        message: {type: String, optional: true},
        requestApproval: Function,
        close: Function,
    };

    setup() {
        this.state = useState({
            managerCode: "",
            managerPin: "",
            error: "",
            submitting: false,
        });
        this.onManagerCodeInput = this.onManagerCodeInput.bind(this);
        this.onManagerPinInput = this.onManagerPinInput.bind(this);
        this.approve = this.approve.bind(this);
        this.cancel = this.cancel.bind(this);
    }

    onManagerCodeInput(ev) {
        this.state.managerCode = ev.target.value || "";
        this.state.error = "";
    }

    onManagerPinInput(ev) {
        this.state.managerPin = ev.target.value || "";
        this.state.error = "";
    }

    async approve() {
        if (this.state.submitting) {
            return;
        }
        this.state.submitting = true;
        this.state.error = "";
        try {
            await this.props.requestApproval({
                managerCode: this.state.managerCode,
                managerPin: this.state.managerPin,
            });
            this.props.close();
        } catch (err) {
            const data = err?.data || err?.response?.data || {};
            const rpcArgs = data?.["arguments"];
            this.state.error = (Array.isArray(rpcArgs) && rpcArgs[0]) || data?.message || err?.message || "Approval failed.";
        } finally {
            this.state.submitting = false;
        }
    }

    cancel() {
        this.props.close();
    }
}

if (PosAction) {
    patch(PosAction.prototype, {
        setup() {
            super.setup(...arguments);

            this._abSalesHrDeviceUid = makeDeviceUid();
            this._abSalesHrHeartbeatTimer = null;
            this._abSalesHrIdleTimer = null;
            this._abSalesHrLastActivityAt = Date.now();
            this._abSalesHrDeviceName = makeDeviceName();

            this.state.abSalesHr = {
                loading: true,
                session: false,
                requireLogin: true,
                selectedStoreId: 0,
                allowedStoreIds: [],
                employeeId: 0,
                employee: false,
                pin: "",
                unlockPin: "",
                error: "",
            };

            this._abSalesHrLoadCachedSession = this._abSalesHrLoadCachedSession.bind(this);
            this._abSalesHrSaveCachedSession = this._abSalesHrSaveCachedSession.bind(this);
            this._abSalesHrClearCachedSession = this._abSalesHrClearCachedSession.bind(this);
            this._abSalesHrBootstrap = this._abSalesHrBootstrap.bind(this);
            this._abSalesHrApplySession = this._abSalesHrApplySession.bind(this);
            this._abSalesHrSessionToken = this._abSalesHrSessionToken.bind(this);
            this._abSalesHrPermissions = this._abSalesHrPermissions.bind(this);
            this._abSalesHrIdleSeconds = this._abSalesHrIdleSeconds.bind(this);
            this._abSalesHrEnsureActiveSession = this._abSalesHrEnsureActiveSession.bind(this);
            this._abSalesHrStoreOptions = this._abSalesHrStoreOptions.bind(this);
            this.abSalesHrStoreValue = this.abSalesHrStoreValue.bind(this);
            this.abSalesHrStoreDomain = this.abSalesHrStoreDomain.bind(this);
            this.abSalesHrEmployeeValue = this.abSalesHrEmployeeValue.bind(this);
            this.abSalesHrEmployeeDomain = this.abSalesHrEmployeeDomain.bind(this);
            this._abSalesHrScheduleTimers = this._abSalesHrScheduleTimers.bind(this);
            this._abSalesHrClearTimers = this._abSalesHrClearTimers.bind(this);
            this._abSalesHrTouchActivity = this._abSalesHrTouchActivity.bind(this);
            this._abSalesHrChangeStore = this._abSalesHrChangeStore.bind(this);
            this._abSalesHrRequestApproval = this._abSalesHrRequestApproval.bind(this);
            this._abSalesHrRegisterApprovalToken = this._abSalesHrRegisterApprovalToken.bind(this);
            this._abSalesHrApprovalTokens = this._abSalesHrApprovalTokens.bind(this);
            this._abSalesHrDefaultLinePrice = this._abSalesHrDefaultLinePrice.bind(this);
            this._abSalesHrAnalyzePriceChange = this._abSalesHrAnalyzePriceChange.bind(this);
            this._abSalesHrPendingApprovalForBill = this._abSalesHrPendingApprovalForBill.bind(this);
            this._abSalesHrLogOperation = this._abSalesHrLogOperation.bind(this);
            this.canOpenReturnScreen = this.canOpenReturnScreen.bind(this);
            this.openReturnWindow = this.openReturnWindow.bind(this);
            this.onAbSalesHrStoreChange = this.onAbSalesHrStoreChange.bind(this);
            this.onAbSalesHrStoreUpdate = this.onAbSalesHrStoreUpdate.bind(this);
            this.onAbSalesHrEmployeeUpdate = this.onAbSalesHrEmployeeUpdate.bind(this);
            this.onAbSalesHrPinInput = this.onAbSalesHrPinInput.bind(this);
            this.onAbSalesHrPinKeydown = this.onAbSalesHrPinKeydown.bind(this);
            this.onAbSalesHrUnlockPinInput = this.onAbSalesHrUnlockPinInput.bind(this);
            this.abSalesHrLogin = this.abSalesHrLogin.bind(this);
            this.abSalesHrUnlock = this.abSalesHrUnlock.bind(this);
            this.abSalesHrLock = this.abSalesHrLock.bind(this);
            this.abSalesHrLogout = this.abSalesHrLogout.bind(this);
            this.abSalesHrClosePopup = this.abSalesHrClosePopup.bind(this);

            useExternalListener(window, "keydown", this._abSalesHrTouchActivity, {capture: true});
            useExternalListener(window, "pointerdown", this._abSalesHrTouchActivity, {capture: true});
            useExternalListener(window, "touchstart", this._abSalesHrTouchActivity, {capture: true});

            if (!this._abSalesHrOrmWrapped) {
                const rawCall = this.orm.call.bind(this.orm);
                this.orm.call = async (model, method, args = [], kwargs = {}) => {
                    if (model === "ab_sales_pos_api" && method === "pos_submit" && kwargs && typeof kwargs === "object") {
                        kwargs = {
                            ...kwargs,
                            pos_hr_session_token: this._abSalesHrSessionToken(),
                            pos_hr_approval_tokens: this._abSalesHrApprovalTokens(this.currentBill),
                        };
                    }
                    return rawCall(model, method, args, kwargs);
                };
                this._abSalesHrOrmWrapped = true;
            }

            onWillStart(async () => {
                await this._abSalesHrBootstrap();
            });

            onMounted(() => {
                this._abSalesHrScheduleTimers();
            });

            onWillUnmount(() => {
                this._abSalesHrClearTimers();
            });
        },

        _normalizeBill(bill) {
            const normalized = super._normalizeBill(...arguments);
            normalized.header.pos_hr_approval_tokens = Array.isArray(normalized?.header?.pos_hr_approval_tokens)
                ? normalized.header.pos_hr_approval_tokens
                : [];
            return normalized;
        },

        _abSalesHrLoadCachedSession() {
            try {
                const raw = localStorage.getItem(POS_HR_SESSION_KEY);
                return raw ? JSON.parse(raw) : {};
            } catch {
                return {};
            }
        },

        _abSalesHrSaveCachedSession(payload) {
            try {
                localStorage.setItem(POS_HR_SESSION_KEY, JSON.stringify(payload || {}));
            } catch {
                // Ignore local storage failures.
            }
        },

        _abSalesHrClearCachedSession() {
            try {
                localStorage.removeItem(POS_HR_SESSION_KEY);
            } catch {
                // Ignore local storage failures.
            }
        },

        _abSalesHrSessionToken() {
            return this.state.abSalesHr?.session?.token || "";
        },

        _abSalesHrPermissions() {
            return this.state.abSalesHr?.session?.permissions || {};
        },

        canOpenReturnScreen() {
            const permissions = this._abSalesHrPermissions();
            return !!(permissions.allow_return_screen || permissions.allow_return);
        },

        _abSalesHrIdleSeconds() {
            return parseInt(this.state.abSalesHr?.session?.idle_lock_seconds || 600, 10) || 600;
        },

        _abSalesHrStoreOptions() {
            const allowedIds = this.state.abSalesHr?.allowedStoreIds || [];
            if (!allowedIds.length) {
                return this.state.stores || [];
            }
            return (this.state.stores || []).filter((store) => allowedIds.includes(store.id));
        },

        abSalesHrStoreValue() {
            const storeId = parseInt(this.state.abSalesHr?.selectedStoreId || 0, 10) || 0;
            if (!storeId) {
                return false;
            }
            const store = (this.state.stores || []).find((row) => row.id === storeId);
            if (!store) {
                return false;
            }
            return {
                id: store.id,
                display_name: store.name || store.code || "",
            };
        },

        abSalesHrStoreDomain() {
            const allowedIds = this.state.abSalesHr?.allowedStoreIds || [];
            const domain = [["allow_sale", "=", true]];
            if (allowedIds.length) {
                domain.push(["id", "in", allowedIds]);
            }
            return domain;
        },

        abSalesHrEmployeeValue() {
            const employeeId = parseInt(this.state.abSalesHr?.employee?.id || this.state.abSalesHr?.employeeId || 0, 10) || 0;
            if (!employeeId) {
                return false;
            }
            return {
                id: employeeId,
                display_name: this.state.abSalesHr?.employee?.display_name
                    || this.state.abSalesHr?.session?.employee?.name
                    || "",
            };
        },

        abSalesHrEmployeeDomain() {
            return [];
        },

        async _abSalesHrBootstrap() {
            this.state.abSalesHr.loading = true;
            this.state.abSalesHr.error = "";
            const cached = this._abSalesHrLoadCachedSession();
            try {
                const result = await this.orm.call("ab_employee_access_sales_pos_api", "pos_bootstrap", [], {
                    session_token: cached?.token || "",
                    store_id: this.currentBill?.header?.store_id || cached?.store_id || false,
                    device_uid: this._abSalesHrDeviceUid,
                    device_name: this._abSalesHrDeviceName,
                });
                this.state.abSalesHr.allowedStoreIds = Array.isArray(result?.allowed_store_ids) ? result.allowed_store_ids : [];
                this.state.abSalesHr.selectedStoreId = parseInt(
                    this.currentBill?.header?.store_id || result?.default_store_id || 0,
                    10
                ) || 0;
                if (result?.session?.token) {
                    this._abSalesHrApplySession(result.session);
                } else {
                    this.state.abSalesHr.session = false;
                    this.state.abSalesHr.requireLogin = true;
                    this._abSalesHrClearCachedSession();
                }
            } catch (err) {
                this.state.abSalesHr.session = false;
                this.state.abSalesHr.requireLogin = true;
                this.state.abSalesHr.error = err?.message || "Failed to initialize POS HR.";
            } finally {
                this.state.abSalesHr.loading = false;
                this._abSalesHrScheduleTimers();
            }
        },

        _abSalesHrApplySession(sessionPayload) {
            const payload = sessionPayload || false;
            this.state.abSalesHr.session = payload;
            this.state.abSalesHr.requireLogin = !payload || payload.state !== "active";
            this.state.abSalesHr.selectedStoreId = parseInt(payload?.store?.id || this.state.abSalesHr.selectedStoreId || 0, 10) || 0;
            this.state.abSalesHr.employeeId = parseInt(payload?.employee?.id || this.state.abSalesHr.employeeId || 0, 10) || 0;
            this.state.abSalesHr.employee = this.state.abSalesHr.employeeId
                ? {
                    id: this.state.abSalesHr.employeeId,
                    display_name: payload?.employee?.name || this.state.abSalesHr.employee?.display_name || "",
                }
                : false;
            if (payload?.token) {
                this._abSalesHrSaveCachedSession({
                    token: payload.token,
                    store_id: payload.store?.id || false,
                });
            } else {
                this._abSalesHrClearCachedSession();
            }
            this._abSalesHrLastActivityAt = Date.now();
            this._abSalesHrScheduleTimers();
            const sessionStoreId = parseInt(payload?.store?.id || 0, 10) || 0;
            if (sessionStoreId && !this.currentBill) {
                super.createNewBill(sessionStoreId);
            }
        },

        async _abSalesHrChangeStore(storeId, {silent = false} = {}) {
            const currentSession = this._abSalesHrEnsureActiveSession(!silent);
            if (!currentSession) {
                return false;
            }
            const targetStoreId = parseInt(storeId || 0, 10) || 0;
            if (!targetStoreId) {
                return currentSession;
            }
            if (targetStoreId === parseInt(currentSession.store?.id || 0, 10)) {
                return currentSession;
            }
            const payload = await this.orm.call("ab_employee_access_sales_pos_api", "change_store", [], {
                session_token: currentSession.token,
                store_id: targetStoreId,
            });
            this._abSalesHrApplySession(payload);
            return payload;
        },

        _abSalesHrClearTimers() {
            if (this._abSalesHrHeartbeatTimer) {
                clearInterval(this._abSalesHrHeartbeatTimer);
                this._abSalesHrHeartbeatTimer = null;
            }
            if (this._abSalesHrIdleTimer) {
                clearTimeout(this._abSalesHrIdleTimer);
                this._abSalesHrIdleTimer = null;
            }
        },

        _abSalesHrScheduleTimers() {
            this._abSalesHrClearTimers();
            if (!this.state.abSalesHr?.session || this.state.abSalesHr.session.state !== "active") {
                return;
            }
            this._abSalesHrHeartbeatTimer = setInterval(() => {
                const token = this._abSalesHrSessionToken();
                if (!token || this.state.abSalesHr.session.state !== "active") {
                    return;
                }
                this.orm.call("ab_employee_access_sales_pos_api", "heartbeat", [], {session_token: token}).catch(() => {
                });
            }, 60000);
            const idleMs = Math.max(this._abSalesHrIdleSeconds(), 15) * 1000;
            this._abSalesHrIdleTimer = setTimeout(() => {
                this.abSalesHrLock("idle");
            }, idleMs);
        },

        _abSalesHrTouchActivity() {
            if (!this.state.abSalesHr?.session || this.state.abSalesHr.session.state !== "active") {
                return;
            }
            this._abSalesHrLastActivityAt = Date.now();
            this._abSalesHrScheduleTimers();
        },

        _abSalesHrEnsureActiveSession(notify = true) {
            const currentSession = this.state.abSalesHr?.session;
            if (currentSession?.state === "active") {
                this._abSalesHrTouchActivity();
                return currentSession;
            }
            if (notify) {
                this.notification.add("Employee login is required.", {type: "warning"});
            }
            return false;
        },

        onAbSalesHrStoreChange(ev) {
            this.state.abSalesHr.selectedStoreId = parseInt(ev.target.value || 0, 10) || 0;
            this.state.abSalesHr.error = "";
        },

        onAbSalesHrStoreUpdate(value) {
            this.state.abSalesHr.selectedStoreId = parseInt(value?.id || 0, 10) || 0;
            this.state.abSalesHr.error = "";
        },

        onAbSalesHrEmployeeUpdate(value) {
            const employeeId = parseInt(value?.id || 0, 10) || 0;
            this.state.abSalesHr.employeeId = employeeId;
            this.state.abSalesHr.employee = employeeId
                ? {id: employeeId, display_name: value?.display_name || ""}
                : false;
            this.state.abSalesHr.error = "";
        },

        onAbSalesHrPinInput(ev) {
            this.state.abSalesHr.pin = ev.target.value || "";
            this.state.abSalesHr.error = "";
        },

        onAbSalesHrPinKeydown(ev) {
            if (ev.key !== "Enter") {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();
            this.abSalesHrLogin();
        },

        onAbSalesHrUnlockPinInput(ev) {
            this.state.abSalesHr.unlockPin = ev.target.value || "";
            this.state.abSalesHr.error = "";
        },

        onAbSalesHrUnlockPinKeydown(ev) {
            if (ev.key !== "Enter") {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();
            this.abSalesHrUnlock();
        },

        async abSalesHrLogin() {
            try {
                const employeeId = parseInt(this.state.abSalesHr.employee?.id || this.state.abSalesHr.employeeId || 0, 10) || 0;
                if (!employeeId || !String(this.state.abSalesHr.pin || "").trim()) {
                    this.state.abSalesHr.error = "Employee and PIN are required.";
                    return;
                }
                const payload = await this.orm.call("ab_employee_access_sales_pos_api", "employee_login", [], {
                    employee_id: employeeId || false,
                    pin: this.state.abSalesHr.pin,
                    store_id: false,
                    device_uid: this._abSalesHrDeviceUid,
                    device_name: this._abSalesHrDeviceName,
                });
                this.state.abSalesHr.pin = "";
                this.state.abSalesHr.unlockPin = "";
                this.state.abSalesHr.error = "";
                this._abSalesHrApplySession(payload);
                this.notification.add(`Logged in as ${payload?.employee?.name || "employee"}.`, {type: "success"});
            } catch (err) {
                const data = err?.data || err?.response?.data || {};
                const rpcArgs = data?.["arguments"];
                this.state.abSalesHr.error = (Array.isArray(rpcArgs) && rpcArgs[0]) || data?.message || err?.message || "Login failed.";
            }
        },

        async abSalesHrUnlock() {
            try {
                const payload = await this.orm.call("ab_employee_access_sales_pos_api", "unlock_session", [], {
                    session_token: this._abSalesHrSessionToken(),
                    pin: this.state.abSalesHr.unlockPin,
                });
                this.state.abSalesHr.unlockPin = "";
                this.state.abSalesHr.error = "";
                this._abSalesHrApplySession(payload);
            } catch (err) {
                const data = err?.data || err?.response?.data || {};
                const rpcArgs = data?.["arguments"];
                this.state.abSalesHr.error = (Array.isArray(rpcArgs) && rpcArgs[0]) || data?.message || err?.message || "Unlock failed.";
            }
        },

        async abSalesHrLock(reason = "manual") {
            const currentSession = this.state.abSalesHr?.session;
            if (!currentSession || currentSession.state !== "active") {
                return;
            }
            try {
                const payload = await this.orm.call("ab_employee_access_sales_pos_api", "lock_session", [], {
                    session_token: currentSession.token,
                    reason,
                });
                this._abSalesHrApplySession(payload);
            } catch {
                // Ignore lock failures and keep UI usable.
            }
        },

        async abSalesHrLogout() {
            const currentSession = this.state.abSalesHr?.session;
            if (currentSession?.token) {
                try {
                    await this.orm.call("ab_employee_access_sales_pos_api", "logout_session", [], {
                        session_token: currentSession.token,
                        close_shift: true,
                    });
                } catch {
                    // Ignore logout transport failures.
                }
            }
            this._abSalesHrClearCachedSession();
            this.state.abSalesHr.session = false;
            this.state.abSalesHr.requireLogin = true;
            this.state.abSalesHr.unlockPin = "";
            this.state.bills = [];
            this.state.selectedId = null;
            this.persistCache();
            this._abSalesHrClearTimers();
        },

        abSalesHrClosePopup() {
            this.closeWindow();
        },

        _abSalesHrLogOperation(operationType, details = {}, status = "success") {
            const token = this._abSalesHrSessionToken();
            if (!token) {
                return;
            }
            this.orm.call("ab_employee_access_sales_pos_api", "log_operation", [], {
                session_token: token,
                operation_type: operationType,
                status,
                details,
            }).catch(() => {
            });
        },

        openReturnWindow() {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession) {
                return;
            }
            if (!this.canOpenReturnScreen()) {
                this.notification.add("This employee cannot access return screen.", {type: "warning"});
                return;
            }
            const storeId = parseInt(
                this.currentBill?.header?.store_id || currentSession.store?.id || 0,
                10
            ) || false;
            this._abSalesHrLogOperation("return_open", {
                action: "open_return_screen",
                store_id: storeId || false,
            });
            this.action.doAction({
                type: "ir.actions.act_window",
                name: "Sales Return",
                res_model: "ab_sales_return_header",
                view_mode: "form",
                views: [[false, "form"]],
                target: "current",
                context: {
                    default_store_id: storeId,
                },
            });
        },

        _abSalesHrRegisterApprovalToken(bill, approvalToken) {
            if (!bill?.header || !approvalToken) {
                return;
            }
            const existing = Array.isArray(bill.header.pos_hr_approval_tokens) ? bill.header.pos_hr_approval_tokens : [];
            if (!existing.includes(approvalToken)) {
                bill.header.pos_hr_approval_tokens = [...existing, approvalToken];
                this.persistCache();
            }
        },

        _abSalesHrApprovalTokens(bill) {
            return Array.isArray(bill?.header?.pos_hr_approval_tokens) ? bill.header.pos_hr_approval_tokens : [];
        },

        _abSalesHrDefaultLinePrice(line) {
            return parseNumber(line?.default_sell_price || line?.base_sell_price || line?.sell_price || 0, 0);
        },

        _abSalesHrAnalyzePriceChange(line, rawValue) {
            const permissions = this._abSalesHrPermissions();
            const nextPrice = parseNumber(rawValue, 0);
            const defaultPrice = this._abSalesHrDefaultLinePrice(line);
            const changed = Math.abs(nextPrice - defaultPrice) > 0.0001;
            if (!changed) {
                return {allowed: true, changed: false, operationType: "price_change", percent: 0};
            }
            if (nextPrice > defaultPrice) {
                if (permissions.allow_change_price) {
                    return {allowed: true, changed: true, operationType: "price_change", percent: 0};
                }
                if (permissions.require_manager_for_price_change) {
                    return {
                        allowed: false,
                        requiresManager: true,
                        changed: true,
                        operationType: "price_change",
                        percent: 0
                    };
                }
                return {allowed: false, denied: true, changed: true, operationType: "price_change", percent: 0};
            }

            const percent = defaultPrice > 0 ? ((defaultPrice - nextPrice) / defaultPrice) * 100 : 0;
            const directLimit = parseNumber(permissions.discount_percent_limit, 0);
            const managerLimit = parseNumber(permissions.discount_percent_with_manager_limit, 0);
            if (percent <= directLimit && (permissions.allow_discount || permissions.allow_change_price)) {
                return {allowed: true, changed: true, operationType: "discount", percent};
            }
            if (percent <= managerLimit) {
                return {allowed: false, requiresManager: true, changed: true, operationType: "discount", percent};
            }
            return {allowed: false, denied: true, changed: true, operationType: "discount", percent};
        },

        _abSalesHrPendingApprovalForBill(bill) {
            const tokenCount = this._abSalesHrApprovalTokens(bill).length;
            if (tokenCount) {
                return false;
            }
            for (const line of bill?.lines || []) {
                const info = this._abSalesHrAnalyzePriceChange(line, line.sell_price);
                if (info.requiresManager) {
                    return {
                        operationType: info.operationType,
                        details: {
                            product_id: line.product_id,
                            product_name: line.product_name,
                            next_price: parseNumber(line.sell_price, 0),
                            default_price: this._abSalesHrDefaultLinePrice(line),
                            discount_percent: parseNumber(info.percent, 0),
                        },
                    };
                }
            }
            return false;
        },

        _abSalesHrRequestApproval(operationType, details = {}) {
            return this.orm.call("ab_employee_access_sales_pos_api", "request_manager_approval", [], {
                session_token: this._abSalesHrSessionToken(),
                manager_code: details.managerCode,
                manager_pin: details.managerPin,
                operation_type: operationType,
                details: details.payload || {},
            });
        },

        onKeydown(ev) {
            if (this.state.abSalesHr?.loading || !this.state.abSalesHr?.session || this.state.abSalesHr.session.state === "locked") {
                return;
            }
            return super.onKeydown(...arguments);
        },

        openNewBillDialog() {
            if (!this._abSalesHrEnsureActiveSession()) {
                return;
            }
            return super.openNewBillDialog(...arguments);
        },

        async createNewBill(storeId) {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession) {
                return;
            }
            const targetStoreId = parseInt(storeId || currentSession.store.id || 0, 10) || parseInt(currentSession.store.id || 0, 10) || 0;
            if (targetStoreId && targetStoreId !== parseInt(currentSession.store.id, 10)) {
                try {
                    await this._abSalesHrChangeStore(targetStoreId, {silent: true});
                } catch (err) {
                    const data = err?.data || err?.response?.data || {};
                    const rpcArgs = data?.["arguments"];
                    this.notification.add((Array.isArray(rpcArgs) && rpcArgs[0]) || data?.message || err?.message || "Store change failed.", {type: "warning"});
                    return;
                }
            }
            return super.createNewBill(targetStoreId);
        },

        async onStoreM2OUpdate(value) {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession) {
                return;
            }
            const targetStoreId = parseInt(value?.id || 0, 10) || 0;
            if (targetStoreId && targetStoreId !== parseInt(currentSession.store.id, 10)) {
                try {
                    await this._abSalesHrChangeStore(targetStoreId, {silent: true});
                } catch (err) {
                    const data = err?.data || err?.response?.data || {};
                    const rpcArgs = data?.["arguments"];
                    this.notification.add((Array.isArray(rpcArgs) && rpcArgs[0]) || data?.message || err?.message || "Store change failed.", {type: "warning"});
                    return;
                }
            }
            return super.onStoreM2OUpdate(...arguments);
        },

        updateLineSellPrice(line, value) {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession || !line) {
                return;
            }
            const info = this._abSalesHrAnalyzePriceChange(line, value);
            if (info.denied) {
                this.notification.add("This employee cannot change product price or apply this discount.", {type: "danger"});
                return;
            }
            if (info.requiresManager) {
                this.dialog.add(AbSalesHrManagerApprovalDialog, {
                    title: "Manager PIN Required",
                    message: "Manager approval is required for this price change.",
                    requestApproval: async ({managerCode, managerPin}) => {
                        const result = await this._abSalesHrRequestApproval(info.operationType, {
                            managerCode,
                            managerPin,
                            payload: {
                                product_id: line.product_id,
                                product_name: line.product_name,
                                default_price: this._abSalesHrDefaultLinePrice(line),
                                next_price: parseNumber(value, 0),
                                discount_percent: parseNumber(info.percent, 0),
                            },
                        });
                        this._abSalesHrRegisterApprovalToken(this.currentBill, result?.approval_token);
                        super.updateLineSellPrice(line, value);
                        this._abSalesHrLogOperation(info.operationType, {
                            product_id: line.product_id,
                            next_price: parseNumber(value, 0),
                            approved: true,
                        });
                        return result;
                    },
                });
                return;
            }
            super.updateLineSellPrice(line, value);
            if (info.changed) {
                this._abSalesHrLogOperation(info.operationType, {
                    product_id: line.product_id,
                    next_price: parseNumber(value, 0),
                    discount_percent: parseNumber(info.percent, 0),
                });
            }
        },

        onAvailablePriceSelect(line, priceValue) {
            return this.updateLineSellPrice(line, String(priceValue));
        },

        removeLine(line) {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession || !line) {
                return;
            }
            const permissions = this._abSalesHrPermissions();
            if (permissions.allow_cancel) {
                this._abSalesHrLogOperation("cancel", {product_id: line.product_id, product_name: line.product_name});
                return super.removeLine(...arguments);
            }
            if (permissions.require_manager_for_cancel) {
                this.dialog.add(AbSalesHrManagerApprovalDialog, {
                    title: "Manager PIN Required",
                    message: "Removing a line requires manager approval.",
                    requestApproval: async ({managerCode, managerPin}) => {
                        const result = await this._abSalesHrRequestApproval("cancel", {
                            managerCode,
                            managerPin,
                            payload: {
                                product_id: line.product_id,
                                product_name: line.product_name,
                            },
                        });
                        this._abSalesHrLogOperation("cancel", {
                            product_id: line.product_id,
                            product_name: line.product_name,
                            approved: true,
                        });
                        super.removeLine(line);
                        return result;
                    },
                });
                return;
            }
            this.notification.add("This employee cannot cancel or remove line items.", {type: "danger"});
        },

        async submitCurrentBill() {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession) {
                return;
            }
            return super.submitCurrentBill(...arguments);
        },

        async _submitBillInternal(bill) {
            const currentSession = this._abSalesHrEnsureActiveSession();
            if (!currentSession || !bill) {
                return;
            }
            const pendingApproval = this._abSalesHrPendingApprovalForBill(bill);
            if (pendingApproval) {
                this.dialog.add(AbSalesHrManagerApprovalDialog, {
                    title: "Manager PIN Required",
                    message: "This bill contains operations that require manager approval.",
                    requestApproval: async ({managerCode, managerPin}) => {
                        const result = await this._abSalesHrRequestApproval(pendingApproval.operationType, {
                            managerCode,
                            managerPin,
                            payload: pendingApproval.details,
                        });
                        this._abSalesHrRegisterApprovalToken(bill, result?.approval_token);
                        await super._submitBillInternal(bill);
                        return result;
                    },
                });
                return;
            }
            return super._submitBillInternal(...arguments);
        },
    });
}
