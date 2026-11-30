/** @odoo-module **/
import {readControl, safePath} from "@ab_navigation_performance/js/core";
import {rpc} from "@web/core/network/rpc";

function sample() {
    const launcher = document.getElementById("ab-speed-launcher");
    if (!launcher || document.hidden) return;
    try {
        const control = readControl(launcher.dataset.scope);
        const nav = performance.getEntriesByType("navigation")[0];
        if (!control || control.startedAt > performance.timeOrigin || !nav?.loadEventEnd) return;
        rpc("/ab/monitoring/browser", {
            route: safePath(location.pathname, new URLSearchParams(location.search)),
            phase: control.phase, seconds: nav.loadEventEnd / 1000,
        }).catch(() => {});
    } catch {}
}
if (document.readyState === "complete") setTimeout(sample, 0);
else window.addEventListener("load", () => setTimeout(sample, 0), {once: true});
