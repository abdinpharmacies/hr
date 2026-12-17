/** @odoo-module **/
import { Component, onMounted, useEffect, useRef, useState } from '@odoo/owl';
import { Dialog } from '@web/core/dialog/dialog';
import { _t } from '@web/core/l10n/translation';

function cents(value) {
    const text = value.trim().replace(/[٠-٩]/g, ch => String(ch.charCodeAt(0) - 0x660)).replace('٫', '.');
    if (!text) return 0;
    if (!/^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(text)) return NaN;
    const [whole, fraction = ''] = text.split('.');
    const result = Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
    return Number.isSafeInteger(result) ? result : NaN;
}

// Tender is what the customer hands over; only the net allocation is posted.
export function settleTender(rows, due, refund) {
    const amounts = rows.map(row => cents(row.amount));
    const total = amounts.reduce((sum, n) => sum + n, 0);
    const difference = total - cents(due.toFixed(2));
    if (!Number.isSafeInteger(total) || !Number.isSafeInteger(difference)) return {status:'invalid'};
    const base = {total, difference};
    if (difference < 0) return {...base, status:'short'};
    if (difference > 0 && refund) return {...base, status:'overRefund'};
    let change = difference;
    for (let i = rows.length - 1; i >= 0 && change; i--) {
        if (!rows[i].cash) continue;
        const returned = Math.min(change, amounts[i]);
        amounts[i] -= returned;
        change -= returned;
    }
    if (change) return {...base, status:'overWallet'};
    return {...base, status:difference ? 'change' : 'exact',
        allocations:rows.flatMap((row, i) => amounts[i] ? [{wallet_id:row.id, amount:(amounts[i]/100).toFixed(2)}] : [])};
}

export class AllocationDialog extends Component {
    static template = 'ab_sales_cashier.AllocationDialog';
    static components = { Dialog };
    static props = { wallets: Array, due: Number, refund: Boolean, number: String, finish: Function, close: Function };
    setup() {
        const cash = this.props.wallets.find(w => w.cash);
        const wallets = cash ? [cash, ...this.props.wallets.filter(w => w !== cash)] : this.props.wallets;
        this.state = useState({rows: wallets.map(w => ({...w, amount:w === cash ? this.props.due.toFixed(2) : ''}))});
        this.accounts = useRef('accounts');
        onMounted(() => this.accounts.el.querySelector('input')?.focus());
    }
    get title() { return this.props.refund ? _t('Issue Refund') : _t('Collect Payment'); }
    get tender() { return settleTender(this.state.rows, this.props.due, this.props.refund); }
    get statusLabel() {
        switch (this.tender.status) {
            case 'invalid': return _t('Enter a valid amount with at most two decimal places.');
            case 'short': return this.props.refund ? _t('Still to refund') : _t('Still to collect');
            case 'overRefund': return _t('Over refund');
            case 'overWallet': return _t('Electronic overpayment');
            case 'change': return _t('Change to give');
            default: return this.props.refund ? _t('Refund fully allocated') : _t('Paid in full');
        }
    }
    onAmountKeyDown(ev) {
        if (ev.isComposing || ev.ctrlKey || ev.metaKey || ev.altKey || ev.shiftKey) return;
        if (ev.key === 'Enter') {
            ev.preventDefault();
            ev.stopPropagation();
            if (!ev.repeat) this.save();
            return;
        }
        if (!['ArrowDown','ArrowUp'].includes(ev.key)) return;
        ev.preventDefault();
        const inputs = [...this.accounts.el.querySelectorAll('input')];
        const next = inputs.indexOf(ev.target) + (ev.key === 'ArrowDown' ? 1 : -1);
        inputs[next]?.focus();
    }
    save() {
        const {allocations} = this.tender;
        if (this.submitted || !allocations) return;
        this.submitted = true;
        this.props.finish(allocations);
        this.props.close();
    }
}

export class HandoverDialog extends Component {
    static template = 'ab_sales_cashier.HandoverDialog';
    static components = { Dialog };
    static props = {
        prepared: Object, confirm: Function, close: Function, previous: Function,
        deliver: Function, printReceipt: Function,
    };
    setup() {
        const p = this.props.prepared;
        this.nextId = 1;
        this.state = useState({rows: p.lines.map(w => ({...w, amount:String(w.amount ?? ''),
            transfers:(w.transfers || []).map(t => ({...t,id:this.nextId++}))})), notes:p.notes || '',
            result: p.state === 'closed' ? p : null, previousResult:false, busy:false, error:'',
            pending:p.pending_delivery || p.delivery === 'pending', delivering:false, deliveryError:'', printing:false });
        this.form = useRef('handoverForm');
        useEffect(id => {
            if (id) this.form.el?.querySelector(`[data-transfer="${id}"]`)?.focus();
        }, () => [this.state.focusTransfer]);
        useEffect(previous => {
            if (!previous) this.focusCount();
        }, () => [this.state.previousResult]);
    }
    focusCount() {
        const inputs = [...(this.form.el?.querySelectorAll('.ab_count_input') || [])];
        (inputs.find(input => !input.value) || inputs[0])?.focus();
    }
    countKey(ev) {
        if (ev.isComposing || !['ArrowUp','ArrowDown','Enter'].includes(ev.key)) return;
        ev.preventDefault();
        const inputs = [...this.form.el.querySelectorAll('.ab_count_input')];
        inputs[inputs.indexOf(ev.target) + (ev.key === 'ArrowUp' ? -1 : 1)]?.focus();
    }
    rowInfo(row) {
        const text = String(row.amount).trim();
        const negative = text.startsWith('-') && !row.cash;
        const counted = (negative ? -1 : 1) * cents(negative ? text.slice(1) || '?' : text);
        const amounts = row.transfers.map(t => cents(String(t.amount)));
        const transferred = amounts.reduce((a,b) => a+b, 0);
        const entered = text !== '' && Number.isSafeInteger(counted);
        let error = '';
        if (text && !entered) error = _t('Enter a valid amount with at most two decimal places.');
        else if (row.transfers.some((t,i) => !t.wallet || !(amounts[i] > 0)) || !Number.isSafeInteger(transferred))
            error = _t('Choose a treasury account and enter a positive transfer amount.');
        const excess = entered && row.transfers.length > 0 && transferred > counted;
        return {entered, counted, transferred, amounts, error, excess};
    }
    get countedRows() { return this.state.rows.filter(r => this.rowInfo(r).entered).length; }
    add(row) {
        const id = this.nextId++;
        row.transfers.push({ id, wallet:'', amount:'', purpose:'' });
        this.state.focusTransfer = id;
    }
    async previous() {
        this.state.busy = true;
        try { this.state.error = ''; this.state.result = await this.props.previous(); this.state.previousResult = true; }
        catch (err) { this.state.error = err?.data?.message || _t('Failed to open handover.'); }
        finally { this.state.busy = false; }
    }
    remove(row, t) { row.transfers.splice(row.transfers.indexOf(t), 1); }
    resume() {
        this.state.result = null;
        this.state.previousResult = false;
        this.state.error = '';
    }
    money(value) {
        return value == null ? '—' : value.toFixed(2);
    }
    async printReceipt() {
        if (this.state.printing) return;
        this.state.printing = true;
        this.state.error = '';
        try {
            await this.props.printReceipt(this.state.result.reference);
        } catch {
            this.state.error = _t('Could not download the handover PDF.');
        } finally {
            this.state.printing = false;
        }
    }
    async retry() {
        if (this.state.delivering) return;
        this.state.delivering = true;
        this.state.deliveryError = '';
        try {
            const {delivered, pending, error} = await this.props.deliver();
            this.state.pending = pending;
            this.state.deliveryError = error || '';
            const receipt = this.state.result;
            if (receipt && delivered[receipt.reference]) receipt.delivery = delivered[receipt.reference];
        } catch {
            this.state.pending = true;
        } finally {
            this.state.delivering = false;
        }
    }
    async submit(draft = false) {
        if (this.state.busy) return;
        const data = {};
        for (const r of this.state.rows) {
            const i = this.rowInfo(r);
            data[r.wallet] = {amount:i.entered ? (i.counted/100).toFixed(2) : r.amount,
                transfers:r.transfers.map((t,n) => ({wallet:t.wallet,
                    amount:Number.isSafeInteger(i.amounts[n]) && String(t.amount).trim()
                        ? (i.amounts[n]/100).toFixed(2) : t.amount, purpose:t.purpose.trim()}))};
        }
        this.state.busy = true; this.state.error = '';
        try {
            const result = await this.props.confirm(data, this.state.notes, draft);
            if (draft) this.props.close();
            else {
                this.state.result = result;
                this.state.pending = true;
                this.retry();
            }
        }
        catch (err) { this.state.error = err?.data?.message || _t('Reopen handover to refresh or recover the confirmation.'); }
        finally { this.state.busy = false; }
    }
}
