from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tests.common import ChromeBrowser, new_test_user


@tagged("post_install", "-at_install")
class TestStorefrontBarcodeDashboardUI(HttpCase):
    browser_size = "1456x1000"

    def test_arabic_dashboard_checks_reviews_and_applies(self):
        self.env["ir.config_parameter"].sudo().set_param("ir_attachment.location", "db")
        manager = new_test_user(self.env, login="barcode_dashboard_ui", lang="ar_001",
            groups="base.group_user,stock.group_stock_manager,product.group_product_manager,ab_store.ab_login_from_anywhere")
        source = self.env["ab_product"].with_context(install_mode=True).create({
            "name": "Barcode Browser Product", "product_card_name": "Barcode Browser Product", "code": "BARCODE-UI", "default_price": 25,
        })
        source.barcode_ids = self.env["ab_product_barcode"].create({"name": "BARCODE-UI-APPROVED"})
        template = self.env["product.template"].create({
            "name": source.name, "ab_product_id": source.id, "list_price": 25,
            "barcode": "BARCODE-UI-OLD", "company_id": manager.company_id.id,
        })
        action = self.env.ref("ab_ecommerce_storefront.barcode_dashboard_action")

        def process_now(run):
            run._process_checkpoint()

        original_wait = ChromeBrowser._wait_code_ok

        def capture(browser, *args, **kwargs):
            original_wait(browser, *args, **kwargs)
            browser.take_screenshot(prefix="barcode_dashboard_").result(timeout=15)

        with patch.object(type(self.env["ab_storefront_barcode_run"]), "_enqueue", process_now), patch.object(ChromeBrowser, "_wait_code_ok", capture):
            self.browser_js(f"/odoo/action-{action.id}", """
                (async () => {
                    const wait = async (getter) => {
                        for (let attempt = 0; attempt < 200; attempt++) {
                            const value = getter();
                            if (value) return value;
                            if (document.querySelector('.o_error_dialog')) throw new Error('Barcode dashboard raised a client error');
                            await new Promise(resolve => setTimeout(resolve, 100));
                        }
                        throw new Error('Barcode dashboard did not reach its expected state');
                    };
                    const root = await wait(() => document.querySelector('.ab-storefront-barcode-dashboard'));
                    if (!root.querySelector('h1').textContent.includes('فحص باركود المنتجات')) throw new Error('Dashboard title was not translated');
                    if (root.querySelector('label[for="ab_barcode_source"]').textContent.trim() !== 'مصدر الباركود') throw new Error('Source label was not translated');
                    if (!root.querySelector('#ab_barcode_source option[value="replica"]').textContent.includes('منتجات عبدين')) throw new Error('Replication source was not translated');
                    const start = await wait(() => root.querySelector('.ab-barcode-start:not(:disabled)'));
                    start.click();
                    const apply = await wait(() => root.querySelector('.ab-barcode-apply:not(:disabled)'));
                    if (!root.textContent.includes('جاهز للمراجعة')) throw new Error('Expected review before application');
                    if (!root.querySelector('[role="progressbar"]')) throw new Error('Progress indicator missing');
                    if (root.scrollWidth > root.clientWidth + 2) throw new Error('Dashboard overflows horizontally');
                    apply.click();
                    await wait(() => [...root.querySelectorAll('.badge')].some(badge => badge.textContent.includes('مكتمل')));
                    if (![...root.querySelectorAll('button')].some(button => button.textContent.trim() === 'كل النتائج')) throw new Error('Results link was not translated');
                    console.log('test successful');
                })();
            """, login=manager.login, timeout=120, cookies={"frontend_lang": "ar_001"})
        self.assertEqual(template.barcode, "BARCODE-UI-APPROVED")
        run = self.env["ab_storefront_barcode_run"].search([("create_uid", "=", manager.id)])
        self.assertEqual(run.state, "done")
        self.assertEqual(run.item_ids.old_barcode, "BARCODE-UI-OLD")
        self.assertEqual(run.item_ids.new_barcode, "BARCODE-UI-APPROVED")
