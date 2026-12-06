const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
let Dashboard;
const source = fs.readFileSync('ab_crm_dashboard/static/src/dashboard.js', 'utf8')
    .replace(/^import .*;\n/gm, '').replace(/export /g, '');
vm.runInNewContext(source, {
    Component: class {}, Dialog: class {},
    registry: {category: () => ({add: (key, value) => { Dashboard = value; }})},
    _t: text => text, document: {hidden: false},
});
const component = () => {
    const result = Object.create(Dashboard.prototype);
    result.state = {filters: {range: '7'}, data: {channel_health: {accounts: ['old']}}, loading: false, healthTesting: false};
    result.generation = 0;
    return result;
};
(async () => {
    let resolve;
    const c = component();
    let calls = 0;
    c.orm = {call: (model, method) => {
        assert.equal(method, 'test_channel_connections'); calls++;
        return new Promise(done => { resolve = done; });
    }};
    const request = c.testConnections();
    await c.testConnections();
    assert.equal(calls, 1);
    assert.equal(c.state.healthTesting, true);
    resolve({accounts: ['new']}); await request;
    assert.equal(c.state.healthTesting, false);
    assert.equal(c.state.data.channel_health.accounts[0], 'new');
    c.orm.call = async () => { throw Error('offline'); };
    await c.testConnections();
    assert.equal(c.state.healthError, true);
    assert.equal(c.state.data.channel_health.accounts[0], 'new');
    c.orm.call = () => new Promise(done => { resolve = done; });
    const stale = c.testConnections(); c.generation++;
    resolve({accounts: ['wrong branch']}); await stale;
    assert.equal(c.state.data.channel_health.accounts[0], 'new');
    const removed = c.testConnections(); c.destroyed = true;
    resolve({accounts: ['unmounted']}); await removed;
    assert.equal(c.state.data.channel_health.accounts[0], 'new');
    const queued = component(); queued.state.healthTesting = true;
    queued.orm = {call: () => { throw Error('must not refresh during test'); }};
    await queued.refresh();
    assert.equal(queued.pending, true);
    console.log('PASS: manual check, duplicate-click guard, error retention, changed filters, unmount and refresh serialization.');
})().catch(error => { console.error(error); process.exitCode = 1; });
