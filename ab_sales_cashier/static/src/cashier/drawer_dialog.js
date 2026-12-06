/** @odoo-module **/
import { Component, useState } from '@odoo/owl';
import { Dialog } from '@web/core/dialog/dialog';
import { _t } from '@web/core/l10n/translation';

export class AllocationDialog extends Component {
    static template = 'ab_sales_cashier.AllocationDialog';
    static components = { Dialog };
    static props = { wallets: Array, due: Number, finish: Function, close: Function };
    setup() {
        const cash = this.props.wallets.find(w => w.cash);
        this.state = useState({ rows: this.props.wallets.map(w => ({...w, amount: w === cash ? String(this.props.due) : ''})), error: '' });
    }
    save() {
        const rows = this.state.rows.filter(w => w.amount !== '' && Number(w.amount) !== 0);
        if (rows.some(w => !Number.isFinite(Number(w.amount)) || Number(w.amount) < 0) ||
            Math.abs(rows.reduce((v,w) => v + Number(w.amount), 0) - this.props.due) > 0.000001) {
            this.state.error = _t('Wallet amounts must equal the bill total.');
            return;
        }
        this.props.finish(rows.map(w => ({wallet_id:w.id, amount:String(w.amount)})));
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
