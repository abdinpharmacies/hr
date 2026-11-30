/** @odoo-module **/

import { Component, onWillUnmount, useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

class ImageBatchProgress extends Component {
    static template = "ab_ecommerce_storefront.ImageBatchProgress";
    static props = { ...standardWidgetProps };

    setup() {
        this.loading = false;
        this.disposed = false;
        this.notification = useService("notification");
        useEffect(() => {
            if (!["scanning", "applying"].includes(this.props.record.data.phase)) {
                return;
            }
            const timer = setInterval(async () => {
                if (this.loading || this.disposed || this.props.record.dirty) {
                    return;
                }
                this.loading = true;
                try {
                    await this.props.record.load();
                } catch {
                    clearInterval(timer);
                    if (!this.disposed) {
                        this.notification.add(_t("Progress could not be refreshed. Reopen this batch to see its saved results."), {
                            type: "warning", sticky: true,
                        });
                    }
                } finally {
                    this.loading = false;
                }
            }, 5000);
            return () => clearInterval(timer);
        }, () => [this.props.record.data.phase]);
        onWillUnmount(() => { this.disposed = true; });
    }
}

registry.category("view_widgets").add("ab_image_batch_progress", { component: ImageBatchProgress });
