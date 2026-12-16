import { useService } from "@web/core/utils/hooks";

export function useEditorNotification() {
    const notification = useService("notification");
    return {
        add(message, options = {}) {
            return notification.add(message, {
                ...options,
                className: ["ab_editor__notification", options.className].filter(Boolean).join(" "),
            });
        },
    };
}
