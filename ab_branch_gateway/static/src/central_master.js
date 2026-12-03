import { uuid } from '@web/core/utils/strings';
import { registry } from '@web/core/registry';
import { formView } from '@web/views/form/form_view';
import { useService } from '@web/core/utils/hooks';
import { FormController } from '@web/views/form/form_controller';
import { Component, useState } from '@odoo/owl';
import { Dialog } from '@web/core/dialog/dialog';
import { _t } from '@web/core/l10n/translation';
import { xml } from '@odoo/owl';

const newRequestId = () => {
    const chars = (uuid() + uuid()).split('');
    chars[12] = '4';
    chars[16] = ((parseInt(chars[16], 16) & 3) | 8).toString(16);
    const value = chars.join('');
    return `${value.slice(0, 8)}-${value.slice(8, 12)}-${value.slice(12, 16)}-${value.slice(16, 20)}-${value.slice(20)}`;
};

const queueMessage = (result) => {
    if (result.error_code === 'authorization_or_validation_failed') return _t('Request needs review. Check Central status before resubmitting.');
    if (result.state === 'completed') return result.replicated
        ? _t('Saved on Central and replicated to Branch.')
        : _t('Saved on Central; no Branch copy was created or updated.');
    if (result.state === 'pending_replication') return _t('Saved on Central. Branch replication is pending.');
    if (result.state === 'rejected') return _t('Central rejected this request. Review Branch Model Requests.');
    return _t('Request saved locally. Central confirmation is pending.');
};

class CentralMasterForm extends FormController {
    setup() { super.setup(); this.notification = useService('notification'); }
    async save(params = {}) {
        const record = this.model.root;
        if (!(await record.checkValidity({ displayNotification: true }))) return false;
        const options = await this.orm.call('ab_branch_gateway_request', 'master_options', [this.props.resModel]);
        if (!options.enabled) return super.save(params);
        const changed = await record.getChanges();
        const values = Object.fromEntries(Object.entries(changed).filter(([key]) => options.writable_fields.includes(key)));
        if (!Object.keys(values).length) {
            if (await record.isDirty()) {
                this.notification.add(_t('No permitted fields to submit.'), {type:'warning'});
                return false;
            }
            return true;
        }
        const fingerprint = JSON.stringify(values);
        if (this.centralPayload !== fingerprint) {
            this.centralPayload = fingerprint;
            this.centralRequestId = newRequestId();
        }
        const queued = await this.orm.call('ab_branch_gateway_request', 'submit_master', [], {
            model: this.props.resModel, values, local_id: record.resId || 0, request_id: this.centralRequestId,
        });
        const status = await this.orm.call('ab_branch_gateway_request', 'master_status', [queued.request_id]);
        this.notification.add(queueMessage(status), { type: status.state === 'rejected' ? 'danger' : 'info' });
        if (status.state === 'rejected') return false;
        await record.discard();
        if (status.replicated && status.local_id) {
            await this.model.load({ resId: status.local_id });
        } else {
            await this.actionService.doAction({type: 'ir.actions.act_window', res_model: this.props.resModel, views: [[false, 'list'], [false, 'form']]});
        }
        return true;
    }
}
registry.category('views').add('ab_central_master_form', { ...formView, Controller: CentralMasterForm });

class CentralDoctorDialog extends Component {
    static components = { Dialog };
    static props = { orm: Object, notify: Function, onSelect: Function, close: Function };
    static template = xml`<Dialog title="labels.title">
        <div class="mb-2"><label t-esc="labels.name"/><input class="form-control" t-model="state.name"/></div>
        <div class="mb-2"><label t-esc="labels.code"/><input class="form-control" t-model="state.code"/></div>
        <div class="mb-2"><label t-esc="labels.phone"/><input class="form-control" t-model="state.phone"/></div>
        <div class="mb-2"><label t-esc="labels.specialty"/><input class="form-control" t-model="state.specialty"/></div>
        <p t-if="state.error" class="text-danger" t-esc="state.error"/>
        <t t-set-slot="footer"><button class="btn btn-primary" t-on-click="submit" t-att-disabled="state.busy"><t t-esc="labels.submit"/></button></t>
    </Dialog>`;
    setup() { this.labels={name:_t('Name'),code:_t('Code'),phone:_t('Phone'),specialty:_t('Specialty'),submit:_t('Submit to Central'),title:_t('Create Doctor on Central')}; this.state = useState({name:'',code:'',phone:'',specialty:'',busy:false,error:''}); }
    async submit() {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            const fingerprint = JSON.stringify([this.state.name,this.state.code,this.state.phone,this.state.specialty]);
            if (fingerprint !== this.fingerprint) { this.fingerprint=fingerprint; this.requestId=newRequestId(); }
            const queued = await this.props.orm.call('ab_sales_pos_api', 'pos_create_main_doctor', [], {values: {
                name:this.state.name,code:this.state.code,phone:this.state.phone,specialty:this.state.specialty,
            }, request_id:this.requestId});
            const status = await this.props.orm.call('ab_branch_gateway_request', 'master_status', [queued.request_id]);
            if (status.replicated && status.local_id) {
                this.props.onSelect({id:status.local_id, display_name:this.state.name});
            }
            this.props.notify(queueMessage(status));
            this.props.close();
        } catch (error) { this.state.error = error.data?.message || error.message; }
        finally { this.state.busy = false; }
    }
}
const OriginalPOS = registry.category('actions').get('ab_sales.pos');
const OriginalCustomerDialog = OriginalPOS.components.AbSalesPosCustomerLookupDialog;
class CentralCustomerDialog extends OriginalCustomerDialog {
    async create() {
        const options = await this.orm.call('ab_branch_gateway_request', 'master_options', ['ab_customer']);
        if (!options.enabled) return super.create();
        if (this.state.loading) return;
        this.state.loading = true;
        try {
            const store = this._branchId();
            const fingerprint=JSON.stringify([this.state.phone,this.state.name,this.state.address,store]);
            if (fingerprint !== this.fingerprint) { this.fingerprint=fingerprint; this.requestId=newRequestId(); }
            const queued = await this.orm.call('ab_sales_pos_api', 'pos_customer_create', [], {
                phone:this.state.phone, name:this.state.name, address:this.state.address, store_id:store, request_id:this.requestId,
            });
            if (queued.customer) { this.state.customer=queued.customer; this.state.mode='found'; return; }
            const status = await this.orm.call('ab_branch_gateway_request','master_status',[queued.request_id]);
            this.state.message=queueMessage(status);
            if (status.replicated && status.local_id) {
                const [customer] = await this.orm.read('ab_customer',[status.local_id],['name','code','mobile_phone','work_phone','address']);
                this.state.customer=customer; this.state.mode='found';
            }
        } catch (error) { this.state.message=error.data?.message || error.message; }
        finally { this.state.loading=false; }
    }
}
const OriginalSubmitDialog = OriginalPOS.components.AbSalesPosSubmitDialog;
class CentralSubmitDialog extends OriginalSubmitDialog {
    setup() {
        super.setup();
        const dialog = this.dialog;
        this.dialog = { ...dialog, add: (component, props, ...args) => dialog.add(
            component === OriginalCustomerDialog ? CentralCustomerDialog : component, props, ...args) };
    }
}
class CentralPOS extends OriginalPOS {
    setup() {
        super.setup();
        const dialog = this.dialog;
        this.dialog = { ...dialog, add: (component, props, ...args) => dialog.add(
            component === OriginalCustomerDialog ? CentralCustomerDialog :
                component === OriginalSubmitDialog ? CentralSubmitDialog : component, props, ...args) };
    }
    static components = {...OriginalPOS.components, AbSalesPosCustomerLookupDialog:CentralCustomerDialog};
    async openDoctorCreateDialog() {
        const options = await this.orm.call('ab_branch_gateway_request','master_options',['ab_doctor']);
        if (!options.enabled) return super.openDoctorCreateDialog();
        if (!this.currentBill?.header?.is_doctor_prescription) return;
        this.dialog.add(CentralDoctorDialog, {orm:this.orm, notify:(message)=>this.notification.add(message,{type:'info'}),
            onSelect:(doctor)=>this.onDoctorM2OUpdate(doctor)});
    }
}
registry.category('actions').add('ab_sales.pos',CentralPOS,{force:true});
