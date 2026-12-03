import { expect, test } from "@odoo/hoot";
import { Dashboard, DashboardDetails, openConversation } from "@ab_crm_dashboard/dashboard";

function dashboard(call) {
    const component = Object.create(Dashboard.prototype);
    component.state = { filters: { range: "7" }, loading: false, error: false, data: null };
    component.generation = 0;
    component.orm = { call };
    return component;
}

test("dashboard discards stale responses and serializes refreshes", async () => {
    let resolve;
    let calls = 0;
    const component = dashboard(() => {
        calls++;
        if (calls === 1) return new Promise(done => { resolve = done; });
        return Promise.resolve({ filters: { start: "new", end: "new" }, metrics: { incoming: 2 } });
    });
    const first = component.refresh();
    component.generation++;
    component.state.filters.range = "30";
    await component.refresh();
    expect(calls).toBe(1);
    resolve({ filters: { start: "old", end: "old" }, metrics: { incoming: 1 } });
    await first;
    await Promise.resolve();
    expect(calls).toBe(2);
    expect(component.state.data.metrics.incoming).toBe(2);
    expect(component.state.loading).toBe(false);
});

test("dashboard retains stale data on failure and recovers", async () => {
    const previous = { updated_at: "2026-12-01", filters: {} };
    const component = dashboard(async () => { throw new Error("offline"); });
    component.state.data = previous;
    await component.refresh();
    expect(component.state.data).toBe(previous);
    expect(component.state.error).toBe(true);
    component.orm.call = async () => ({ filters: {}, updated_at: "2026-12-02" });
    await component.refresh();
    expect(component.state.error).toBe(false);
    expect(component.state.data.updated_at).toBe("2026-12-02");
});

test("dashboard ignores completion after unmount", async () => {
    let resolve;
    const component = dashboard(() => new Promise(done => { resolve = done; }));
    const request = component.refresh();
    component.destroyed = true;
    resolve({ filters: {} });
    await request;
    expect(component.state.data).toBe(null);
});

test("dashboard details paginate without duplicate rows", async () => {
    const component = Object.create(DashboardDetails.prototype);
    component.props = { metric: "incoming", filters: { range: "7" } };
    component.state = { rows: [], next: 0, loading: false, error: false };
    let calls = 0;
    component.orm = { call: async (model, method, args, options) => {
        calls++;
        expect(options.cursor).toBe(calls === 1 ? 0 : 25);
        return calls === 1 ? { rows: [{ key: "one" }], next_cursor: 25 }
            : { rows: [{ key: "one" }, { key: "two" }], next_cursor: false };
    } };
    await component.load();
    await component.load();
    await component.load();
    expect(component.state.rows.map(row => row.key)).toEqual(["one", "two"]);
    expect(calls).toBe(2);
});

test("dashboard navigation preserves the exact website target", async () => {
    const target = { kind: "order", uuid: "087268a5-f2d6-48d0-8586-c78b67446a82" };
    let received;
    await openConversation({ doAction: async (...args) => { received = args; } },
        { conversation_id: 42, website_target: target });
    expect(received).toEqual(["ab_crm_sales_workspace.action_workspace", {
        additionalContext: { chatter_conversation_id: 42, chatter_website_target: target },
    }]);
});
