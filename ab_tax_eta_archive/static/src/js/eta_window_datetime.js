/** @odoo-module **/
import { Component } from "@odoo/owl";
import { formatDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

function formatWindowDateTime(value) {
    return formatDateTime(value, { tz: "Africa/Cairo", format: "yyyy-MM-dd HH:mm:ss ZZ" });
}

class EtaWindowDateTime extends Component {
    static template = "ab_tax_eta_archive.WindowDateTime";
    static props = { ...standardFieldProps };

    get formattedValue() {
        return formatWindowDateTime(this.props.record.data[this.props.name]);
    }
}

registry.category("fields").add("ab_eta_window_datetime", {
    component: EtaWindowDateTime,
    supportedTypes: ["datetime"],
});
registry.category("formatters").add("ab_eta_window_datetime", formatWindowDateTime);

class EtaHourlySubmissions extends Component {
    static template = "ab_tax_eta_archive.HourlySubmissions";
    static props = { ...standardFieldProps };
}

registry.category("fields").add("ab_eta_hourly_submissions", {
    component: EtaHourlySubmissions,
    supportedTypes: ["json"],
});
