/** @odoo-module **/

import { Component, onWillUpdateProps, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

class ReplicaPasswordField extends Component {
    static template = "ab_store.ReplicaPasswordField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ password: "", submitting: false });
        this.canMask = CSS.supports("-webkit-text-security", "disc");
        this.inputLabel = _t("New Branch password");
        onWillUpdateProps(({ record }) => {
            if (record !== this.props.record) {
                this.state.password = "";
            }
        });
    }

    get ciphertext() {
        return this.props.record.data[this.props.name];
    }

    get canSubmit() {
        const { resId, data } = this.props.record;
        return Boolean(resId && data.active && !data.replica_ids.count);
    }

    get placeholder() {
        return this.ciphertext ? _t("Leave blank to reuse the stored password") : this.inputLabel;
    }

    onInput(event) {
        this.state.password = event.target.value;
    }

    async submit() {
        if (this.state.submitting || !this.canSubmit) {
            return;
        }
        const record = this.props.record;
        const password = this.state.password;
        const resetPassword = Boolean(record.data.reset_password);
        this.state.submitting = true;
        try {
            if (!(await record.save()) || record !== this.props.record) {
                return;
            }
            await this.orm.call(record.resModel, "action_submit_inline", [
                [record.resId], password, resetPassword,
            ]);
            if (record === this.props.record) {
                this.state.password = "";
                await record.load();
            }
        } finally {
            this.state.submitting = false;
        }
    }
}

registry.category("fields").add("ab_store_inline_replica_password", {
    component: ReplicaPasswordField,
    supportedTypes: ["char"],
});
