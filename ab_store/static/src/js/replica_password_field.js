/** @odoo-module **/

import { Component, onWillUpdateProps, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useInputField } from "@web/views/fields/input_field_hook";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

class ReplicaPasswordField extends Component {
    static template = "ab_store.ReplicaPasswordField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ editing: false, submitting: false });
        this.canMask = CSS.supports("-webkit-text-security", "disc");
        this.inputLabel = _t("New Branch password");
        useInputField({ getValue: () => this.value });
        onWillUpdateProps(({ record }) => {
            if (record !== this.props.record) {
                this.state.editing = false;
            }
        });
    }

    get ciphertext() {
        return this.props.record.data.password_ciphertext || "";
    }

    get value() {
        return this.props.record.data[this.props.name] || this.ciphertext;
    }

    get masked() {
        return this.state.editing || this.value !== this.ciphertext;
    }

    get canSubmit() {
        const { data } = this.props.record;
        return data.active && !data.replica_ids.count && !this.props.readonly;
    }

    onFocus() {
        this.state.editing = true;
    }

    async submit() {
        if (this.state.submitting || !this.canSubmit) {
            return;
        }
        const record = this.props.record;
        this.state.submitting = true;
        try {
            if (!(await record.save()) || record !== this.props.record) {
                return;
            }
            await this.orm.call(record.resModel, "action_submit_inline", [[record.resId]]);
            if (record === this.props.record) {
                await record.load();
                this.state.editing = false;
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
