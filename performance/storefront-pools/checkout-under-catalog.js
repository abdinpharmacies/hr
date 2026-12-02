import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution';
import { Trend } from 'k6/metrics';

const base = 'http://127.0.0.1:19621';
const fixtures = JSON.parse(open(__ENV.FIXTURE));
const profiles = ['smoke', 'load'];
const smoke = __ENV.PROFILE === 'smoke';
const split = __ENV.MODE === 'split';
const workload = __ENV.WORKLOAD || 'browse';
const navigation = __ENV.NAVIGATION || 'entry';
const finalLinks = navigation === 'links';
const users = Number(__ENV.USERS || 50);
const purchaseUsers = users / 10;
const catalogUsers = users - purchaseUsers;
const purchaseJourney = new Trend('purchase_journey_ms', true);
const categoryNavigation = new Trend('category_navigation_ms', true);

if (!profiles.includes(__ENV.PROFILE) || !['shared', 'split'].includes(__ENV.MODE) ||
    !['browse', 'priority'].includes(workload) || ![50, 100].includes(users) ||
    !['entry', 'links'].includes(navigation) || (finalLinks && workload !== 'priority') ||
    !__ENV.REPORT || fixtures.length < purchaseUsers) {
    throw new Error('Set PROFILE, MODE, REPORT, and an isolated FIXTURE file. USERS can be 50 or 100. NAVIGATION=links requires WORKLOAD=priority.');
}

export const options = {
    maxRedirects: 0,
    noCookiesReset: true,
    summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
    scenarios: {
        catalog: smoke
            ? { executor: 'per-vu-iterations', vus: 2, iterations: 1, exec: 'catalog', maxDuration: '60s' }
            : {
                executor: 'ramping-vus', startVUs: 1, exec: 'catalog',
                stages: [{ duration: '35s', target: catalogUsers }, { duration: '90s', target: catalogUsers }, { duration: '10s', target: 0 }],
                gracefulRampDown: '15s', gracefulStop: '15s',
            },
        purchase: smoke
            ? { executor: 'per-vu-iterations', vus: 1, iterations: 1, exec: 'purchase', maxDuration: '60s' }
            : { executor: 'constant-vus', vus: purchaseUsers, duration: '125s', gracefulStop: '15s', exec: 'purchase' },
    },
    thresholds: {
        checks: [{ threshold: 'rate>0.99', abortOnFail: true, delayAbortEval: '30s' }],
        http_req_failed: [{ threshold: 'rate<0.01', abortOnFail: true, delayAbortEval: '30s' }],
        ...(!smoke ? {
            'http_req_duration{flow:catalog}': [
                'p(95)<5000',
                { threshold: 'p(95)<12000', abortOnFail: true, delayAbortEval: '45s' },
            ],
            'http_req_duration{flow:purchase}': ['p(95)<5000'],
        } : {}),
        ...(!smoke && workload === 'priority' ? {
            'category_navigation_ms{page:category}': ['p(95)<5000'],
            'category_navigation_ms{page:discounts}': ['p(95)<5000'],
        } : {}),
    },
};

export function setup() {
    const response = http.get(base + '/.well-known/ab-worker-pool-lab', { timeout: '3s' });
    if (response.status !== 200 || response.body.trim() !== 'storefront-pools-20261201') {
        exec.test.abort('Wrong isolated target.');
    }
}

function expect(response, name, passed) {
    const valid = check(response, { [name]: () => passed });
    if (smoke && !valid) {
        exec.test.abort('Smoke check failed: ' + name + ' (HTTP ' + response.status + ').');
    }
}

function parameters(flow, name) {
    return {
        timeout: '15s', tags: { flow, name },
        headers: { 'User-Agent': 'Abdin-Isolated-Pool-Test' },
    };
}

function get(path, flow, name, catalogRoute = false) {
    let url = base + path;
    const pool = split && catalogRoute ? 'storefront_catalog' : 'storefront_purchase';
    const port = split && catalogRoute ? '19630' : '19632';
    for (let attempt = 0; attempt < 4; attempt++) {
        const response = http.get(url, parameters(flow, name));
        expect(response, name + ' handled by expected worker pool',
            response.headers['X-Ab-Lab-Pool'] === pool &&
            response.headers['X-Ab-Lab-Backend'] === '127.0.0.1:' + port);
        if (![301, 302, 303, 307, 308].includes(response.status)) {
            return response;
        }
        const location = response.headers.Location;
        if (location?.startsWith('/') && !location.startsWith('//')) {
            url = base + location;
        } else if (location?.startsWith(base + '/')) {
            url = location;
        } else {
            exec.test.abort('Redirect left the isolated origin.');
        }
    }
    exec.test.abort('Too many redirects.');
}

function catalogPage(path, name, language) {
    const response = get(path, 'catalog', name, true);
    expect(response, name + ' renders expected language and product grid',
        response.status === 200 && response.body.includes('products_grid') &&
        new RegExp('<html\\b[^>]*lang="' + language).test(response.body));
    return response;
}

function categoryPage(prefix, language, discounted) {
    const path = prefix + '/shop/category' + (discounted ? '?deal=discount' : '');
    const page = discounted ? 'discounts' : 'category';
    const start = Date.now();
    const response = catalogPage(path, page, language);
    if (finalLinks) {
        expect(response, page + ' renders from the final link', response.url === base + path);
    }
    const selection = new RegExp('<a\\b[^>]*data-ab-deal="discount"[^>]*aria-checked="' + discounted + '"');
    expect(response, page + ' renders the expected discount filter', selection.test(response.body));
    categoryNavigation.add(Date.now() - start, { page, language });
}

export function catalog() {
    const language = exec.vu.idInTest % 2 === 0 ? 'en' : 'ar';
    const prefix = '/' + language;
    const entryPrefix = language === 'en' ? '' : prefix;
    const categoryPrefix = finalLinks ? (language === 'ar' ? '' : prefix) : entryPrefix;
    if (finalLinks && exec.vu.iterationInScenario === 0) {
        http.cookieJar().set(base, 'frontend_lang', language === 'en' ? 'en_US' : 'ar_001', { path: '/' });
    }
    if (workload === 'priority') {
        categoryPage(categoryPrefix, language, false);
    } else {
        catalogPage(prefix + '/shop', 'catalog', language);
    }
    sleep(2 + Math.random() * 2);
    if (workload === 'priority') {
        categoryPage(categoryPrefix, language, true);
    } else {
        catalogPage(prefix + '/shop?search=abimol', 'search', language);
    }
    sleep(2 + Math.random() * 2);
    const response = get(prefix + '/shop/21728-abimol-500-mg-tab-2-strip-20-tab-3',
        'catalog', 'product', true);
    expect(response, 'product detail renders', response.status === 200 && response.body.includes('product_detail'));
    sleep(3 + Math.random() * 2);
}

let product;
let expiresAt;

export function purchase() {
    const start = Date.now();
    if (!product) {
        product = fixtures[(exec.vu.idInTest - 1) % fixtures.length];
        const listing = workload === 'priority' ? '/en/shop/category' : '/en/shop';
        catalogPage(listing, 'buyer_catalog', 'en');
        const empty = get('/shop/ab/cart-hold', 'purchase', 'empty_hold');
        expect(empty, 'new buyer owns no existing hold', empty.status === 200 && empty.json('expires_at') === null);
        const options = parameters('purchase', 'cart_add');
        options.headers['Content-Type'] = 'application/json';
        const result = http.post(base + '/shop/cart/add', JSON.stringify({
            jsonrpc: '2.0', method: 'call',
            params: { product_template_id: product.template, product_id: product.variant, quantity: 1 },
        }), options);
        expect(result, 'purchase worker adds the product',
            result.status === 200 && result.headers['X-Ab-Lab-Pool'] === 'storefront_purchase' &&
            result.headers['X-Ab-Lab-Backend'] === '127.0.0.1:19632' &&
            result.json('result.quantity') === 1 && !result.json('result.notification_info.warning'));
        catalogPage(listing, 'buyer_returns_to_catalog', 'en');
    }
    const hold = get('/shop/ab/cart-hold', 'purchase', 'cart_hold');
    const expiry = hold.status === 200 ? hold.json('expires_at') : null;
    expect(hold, 'buyer retains the same active hold',
        Boolean(expiry && Date.parse(expiry) > Date.now() && (!expiresAt || expiry === expiresAt)));
    expiresAt = expiry;
    const cart = get('/en/shop/cart', 'purchase', 'cart');
    expect(cart, 'buyer retains their own cart across pools',
        cart.status === 200 && cart.body.includes(product.name));
    const checkout = get('/en/shop/checkout', 'purchase', 'checkout');
    expect(checkout, 'active cart reaches the checkout address form',
        checkout.status === 200 && checkout.body.includes('o_customer_address_fill'));
    purchaseJourney.add(Date.now() - start, { phase: exec.vu.iterationInScenario === 0 ? 'first' : 'repeat' });
    sleep(3 + Math.random() * 2);
}

export function handleSummary(data) {
    return {
        [__ENV.REPORT]: JSON.stringify({
            utc_end: new Date().toISOString(), mode: __ENV.MODE, profile: __ENV.PROFILE, workload, navigation, users, ...data,
        }, null, 2),
    };
}
