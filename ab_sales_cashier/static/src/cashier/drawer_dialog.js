/** @odoo-module **/
import { Component, onMounted, useRef, useState } from '@odoo/owl';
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
    static props = { prepared: Object, confirm: Function, close: Function, previous: Function };
    setup() {
        const p = this.props.prepared;
        this.nextId = 1;
        this.state = useState({rows: p.lines.map(w => ({...w, amount:w.amount == null ? '' : w.amount.toFixed(2),
            transfers:(w.transfers || []).map(t => ({...t,id:this.nextId++}))})), notes:p.notes || '',
            result: p.state === 'closed' ? p.lines : null, busy:false, error:'' });
    }
    add(row) { row.transfers.push({ id:this.nextId++, wallet:'', amount:'', purpose:'' }); }
    async previous() {
        this.state.busy = true;
        try { this.state.result = (await this.props.previous()).lines; }
        catch (err) { this.state.error = err?.data?.message || _t('Failed to open handover.'); }
        finally { this.state.busy = false; }
    }
    remove(row, t) { row.transfers.splice(row.transfers.indexOf(t), 1); }
    async submit(draft = false) {
        if (this.state.busy) return;
        const data = {};
        for (const r of this.state.rows) {
            if ((!draft && r.amount === '') || !Number.isFinite(Number(r.amount)) || (r.cash && Number(r.amount)<0)) {
                this.state.error = _t('Enter a counted amount for each wallet.'); return;
            }
            const transfers = r.transfers.map(t => ({wallet:t.wallet, amount:String(t.amount), purpose:t.purpose.trim()}));
            const remainder = Number(r.amount) - transfers.reduce((v,t) => v + Number(t.amount),0);
            if (transfers.some(t => !t.wallet || !(Number(t.amount)>0)) || (!draft && transfers.length && remainder < -0.000001)) {
                this.state.error = _t('Invalid wallet allocation.'); return;
            }
            data[r.wallet] = {amount:String(r.amount), transfers};
        }
        this.state.busy = true; this.state.error = '';
        try {
            const result = await this.props.confirm(data, this.state.notes, draft);
            if (draft) this.props.close();
            else this.state.result = result.lines;
        }
        catch (err) { this.state.error = err?.data?.message || _t('Reopen handover to refresh or recover the confirmation.'); }
        finally { this.state.busy = false; }
    }
}
