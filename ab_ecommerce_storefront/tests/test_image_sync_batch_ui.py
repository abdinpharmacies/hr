import base64
import hashlib
import io

from PIL import Image

from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user
from odoo.addons.integration_queue_job.job import Job

from ..models.image_sync_batch import _internal


@tagged("post_install", "-at_install")
class TestStorefrontImageBatchUI(HttpCase):
    def _dialog_navigation(self, language):
        user, batch, line = self._fixture(language)
        action = self.env.ref("ab_ecommerce_storefront.image_upload_action")
        self.browser_js(f"/odoo/action-{action.id}", """
            (async () => {
                const wait = async (getter) => {
                    for (let i = 0; i < 150; i++) {
                        const result = getter();
                        if (result) return result;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Image dialog did not reach the expected state: ' + document.querySelector('.o_dialog .modal')?.textContent);
                };
                const initialUrl = location.href;
                const dialog = () => document.querySelector('.o_dialog:not(.o_inactive_modal) .modal');
                const assertDialog = () => {
                    if (location.href !== initialUrl) throw new Error('Image workflow navigated away from the dialog');
                    if (document.querySelectorAll('.o_dialog .modal').length !== 1) throw new Error('Image workflow stacked dialogs');
                    if (document.querySelector('.o_error_dialog')) throw new Error('Image dialog failed');
                };
                await wait(() => dialog()?.querySelector('.ab-storefront-image-upload'));
                (await wait(() => dialog()?.querySelector('button[name="action_open_image_batches"]'))).click();
                const row = await wait(() => [...(dialog()?.querySelectorAll('.o_list_view.o_view_controller tr.o_data_row') || [])].find(row => row.textContent.includes('Image review browser test')));
                assertDialog();
                row.querySelector('td.o_data_cell').click();
                await wait(() => dialog()?.querySelector('.ab-image-batch-progress'));
                assertDialog();
                const file = await wait(() => [...dialog().querySelectorAll('[name="line_ids"] tr.o_data_row')].find(row => row.textContent.includes('113175 - Copy.jpg')));
                file.querySelector('button[name="action_open"]').click();
                await wait(() => dialog()?.querySelector('[name="match_code"]'));
                assertDialog();
                if (!dialog().textContent.includes('__BACK_LABEL__')) throw new Error('Return action translation missing');
                dialog().querySelector('button[name="action_open_batch"]').click();
                await wait(() => dialog()?.querySelector('.ab-image-batch-progress'));
                assertDialog();
                dialog().querySelector('button[name="action_review_files"]').click();
                const reviewRow = await wait(() => [...(dialog()?.querySelectorAll('.o_list_view.o_view_controller tr.o_data_row') || [])].find(row => row.textContent.includes('113175 - Copy.jpg')));
                assertDialog();
                reviewRow.querySelector('td.o_data_cell').click();
                await wait(() => dialog()?.querySelector('[name="match_code"]'));
                assertDialog();
                dialog().querySelector('button[name="action_open_batch"]').click();
                await wait(() => dialog()?.querySelector('.ab-image-batch-progress'));
                dialog().querySelector('button[name="action_open_image_batches"]').click();
                await wait(() => dialog()?.querySelector('.o_list_view.o_view_controller tr.o_data_row'));
                assertDialog();
                const upload = dialog().querySelector('button[name="__UPLOAD_ACTION__"]');
                if (!upload) throw new Error('Upload button missing from dialog history');
                upload.click();
                await wait(() => dialog()?.querySelector('.ab-storefront-image-upload'));
                assertDialog();
                console.log('test successful');
            })();
        """.replace("__UPLOAD_ACTION__", str(action.id)).replace(
            "__BACK_LABEL__", "الرجوع إلى دفعة الصور" if language == "ar_001" else "Back to Image Batch"
        ), login=user.login, timeout=120, cookies={"frontend_lang": language})

    def test_image_dialog_navigation_english(self):
        self._dialog_navigation("en_US")

    def test_image_dialog_navigation_arabic(self):
        self._dialog_navigation("ar_001")

    def test_upload_scan_pause_and_resume_stay_in_dialog(self):
        user, batch, line = self._fixture("en_US")
        action = self.env.ref("ab_ecommerce_storefront.image_upload_action")
        self.browser_js(f"/odoo/action-{action.id}", """
            (async () => {
                const wait = async (getter) => {
                    for (let i = 0; i < 150; i++) {
                        const result = getter();
                        if (result) return result;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Image upload dialog did not reach the expected state');
                };
                await wait(() => document.querySelector('.o_dialog:not(.o_inactive_modal) .modal .ab-storefront-image-upload'));
                const initialUrl = location.href;
                const originalClick = HTMLInputElement.prototype.click;
                HTMLInputElement.prototype.click = function () {
                    if (this.type !== 'file') return originalClick.call(this);
                    HTMLInputElement.prototype.click = originalClick;
                    const raw = Uint8Array.from(atob('__IMAGE__'), value => value.charCodeAt(0));
                    const file = new File([raw], '123.png', { type: 'image/png' });
                    Object.defineProperty(file, 'webkitRelativePath', { value: 'Dialog upload/123.png' });
                    Object.defineProperty(this, 'files', { value: [file] });
                    this.dispatchEvent(new Event('change'));
                };
                document.querySelector('.ab-storefront-image-upload button').click();
                await wait(() => document.querySelector('.o_dialog:not(.o_inactive_modal) .modal .ab-image-batch-progress'));
                if (!document.querySelector('.o_dialog:not(.o_inactive_modal) .modal').textContent.includes('123.png')) throw new Error('Uploaded file missing');
                document.querySelector('.o_dialog:not(.o_inactive_modal) .modal button[name="action_scan"]').click();
                const pause = await wait(() => {
                    const button = document.querySelector('.o_dialog:not(.o_inactive_modal) .modal button[name="action_pause"]');
                    return button?.getClientRects().length ? button : null;
                });
                pause.click();
                const pauseOutcome = await wait(() => {
                    const button = document.querySelector('.o_dialog:not(.o_inactive_modal) .modal button[name="action_resume"]');
                    const requested = [...document.querySelectorAll('.o_dialog:not(.o_inactive_modal) .modal .alert-info')]
                        .some(alert => alert.getClientRects().length && alert.textContent.includes('Pause requested'));
                    return button?.getClientRects().length ? button : requested;
                });
                if (pauseOutcome instanceof HTMLElement) {
                    pauseOutcome.click();
                    await wait(() => document.querySelector('.o_dialog:not(.o_inactive_modal) .modal button[name="action_pause"]')?.getClientRects().length);
                }
                if (location.href !== initialUrl) throw new Error('Upload processing navigated away');
                if (document.querySelectorAll('.o_dialog .modal').length !== 1) throw new Error('Upload processing stacked dialogs');
                if (document.querySelector('.o_error_dialog')) throw new Error('Upload processing failed');
                console.log('test successful');
            })();
        """.replace("__IMAGE__", line.image.decode()), login=user.login, timeout=120,
                        cookies={"frontend_lang": "en_US"})

    def _fixture(self, language):
        self.env["res.lang"]._activate_lang(language)
        user = new_test_user(self.env, login="image_batch_ui_" + language,
                             groups="base.group_system,ab_store.ab_login_from_anywhere", lang=language)
        self.assertEqual(user.lang, language)
        website = self.env["website"].search([("company_id", "=", user.company_id.id)], limit=1)
        batch = _internal(self.env["ab_storefront_image_batch"].with_user(user)).create({
            "name": "Image review browser test", "company_id": user.company_id.id,
            "website_id": website.id, "phase": "review"})
        stream = io.BytesIO()
        Image.new("RGB", (30, 30), "red").save(stream, format="PNG")
        raw = stream.getvalue()
        line = _internal(self.env["ab_storefront_image_file"].with_user(user)).create({
            "batch_id": batch.id, "name": "READY.png", "image": base64.b64encode(raw),
            "before_image": base64.b64encode(raw),
            "source_checksum": hashlib.sha256(raw).hexdigest(), "state": "ready", "issue": "ready", "selected": True,
        })
        _internal(self.env["ab_storefront_image_file"].with_user(user)).create({
            "batch_id": batch.id, "name": "113175 - Copy.jpg", "image": base64.b64encode(raw),
            "source_checksum": hashlib.sha256(raw).hexdigest(), "state": "needs_match", "issue": "copy_name", "match_code": "113175",
        })
        batch._log_event("scan_completed")
        return user, batch, line

    def test_batch_form_log_and_selection_save(self):
        user, batch, line = self._fixture("en_US")
        action = self.env.ref("ab_ecommerce_storefront.image_batch_action")
        self.browser_js(f"/odoo/action-{action.id}/{batch.id}", """
            (async () => {
                const wait = async (getter) => {
                    for (let i = 0; i < 150; i++) {
                        const result = getter();
                        if (result) return result;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Image batch UI did not reach the expected state');
                };
                await wait(() => document.querySelector('.ab-image-batch-progress'));
                if (!document.body.textContent.includes('Activity Log')) throw new Error('Activity log is missing');
                if (!document.body.textContent.includes('Scan completed')) throw new Error('Stored activity is missing');
                if (!document.body.textContent.includes('Before Image') || !document.body.textContent.includes('After / Proposed Image')) throw new Error('Image comparison columns are missing');
                const row = await wait(() => [...document.querySelectorAll('[name="line_ids"] tr.o_data_row')].find(row => row.textContent.includes('READY.png')));
                await wait(() => row.querySelector('td[name="before_image"] img') && row.querySelector('td[name="image"] img'));
                row.querySelector('td[name="selected"]').click();
                const checkbox = await wait(() => {
                    const input = row.querySelector('td[name="selected"] input[type="checkbox"]');
                    return input && !input.disabled ? input : null;
                });
                if (checkbox.checked) checkbox.click();
                const save = await wait(() => document.querySelector('.o_form_status_indicator_buttons:not(.invisible) .o_form_button_save'));
                save.click();
                await wait(() => document.querySelector('.o_form_status_indicator_buttons.invisible'));
                if (document.querySelector('.o_error_dialog')) throw new Error('Saving review choices failed');
                console.log('test successful');
            })();
        """, login=user.login, timeout=90, cookies={"frontend_lang": "en_US"})
        line.invalidate_recordset()
        self.assertFalse(line.selected)

    def test_arabic_batch_history_and_review_form(self):
        user, batch, line = self._fixture("ar_001")
        action = self.env.ref("ab_ecommerce_storefront.image_batch_action")
        self.browser_js(f"/odoo/action-{action.id}", """
            (async () => {
                const wait = async (getter) => {
                    for (let i = 0; i < 150; i++) {
                        const result = getter();
                        if (result) return result;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Arabic image history did not reach the expected state');
                };
                const row = await wait(() => [...document.querySelectorAll('tr.o_data_row')].find(row => row.textContent.includes('Image review browser test')));
                row.querySelector('td.o_data_cell').click();
                await wait(() => document.querySelector('.ab-image-batch-progress'));
                if (!document.body.textContent.includes('سجل النشاط')) throw new Error('Activity log is not translated');
                if (!document.body.textContent.includes('بدأ') && !document.body.textContent.includes('اكتمل الفحص')) throw new Error('Activity is not translated');
                if (!document.body.textContent.includes('الملفات المستلمة')) throw new Error('Counts are not translated');
                if (!document.body.textContent.includes('الصورة قبل') || !document.body.textContent.includes('الصورة بعد / المقترحة')) throw new Error('Image comparison columns are not translated');
                if (getComputedStyle(document.querySelector('.o_web_client')).direction !== 'rtl') throw new Error('Arabic layout is not RTL');
                const translations = await (await fetch('/web/webclient/translations?mods=ab_ecommerce_storefront&lang=ar_001')).json();
                const messages = translations.modules.ab_ecommerce_storefront.messages;
                const progressWarning = messages.find(message => message.id === 'Progress connection was lost. Retrying automatically. Reopen this batch if the warning remains; saved results are kept.');
                if (!progressWarning || !progressWarning.string.includes('انقطع الاتصال')) throw new Error('Progress warning translation is missing from the browser payload');
                if (document.querySelector('.o_error_dialog')) throw new Error('Arabic image history failed');
                console.log('test successful');
            })();
        """, login=user.login, timeout=90, cookies={"frontend_lang": "ar_001"})

    def test_interrupted_application_is_visible_in_arabic(self):
        user, batch, line = self._fixture("ar_001")
        batch.action_apply_selected()
        job = Job.load(batch.env, batch.job_uuid)
        job.set_started()
        job.worker_pid = 999999999
        job.store()
        action = self.env.ref("ab_ecommerce_storefront.image_batch_action")
        self.browser_js(f"/odoo/action-{action.id}/{batch.id}", """
            (async () => {
                const wait = async (getter) => {
                    for (let i = 0; i < 150; i++) {
                        const result = getter();
                        if (result) return result;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Interrupted image batch did not render');
                };
                const alert = await wait(() => [...document.querySelectorAll('.alert-warning')].find(node => node.getClientRects().length && node.textContent.includes('توقف تطبيق الصور')));
                if (!alert.textContent.includes('1')) throw new Error('Saved file counts are missing');
                if (document.querySelector('.ab-image-batch-progress [role="progressbar"]')) throw new Error('Interrupted batch still looks active');
                const resume = document.querySelector('button[name="action_resume"]');
                if (!resume?.getClientRects().length) throw new Error('Resume button is hidden');
                console.log('test successful');
            })();
        """, login=user.login, timeout=90, cookies={"frontend_lang": "ar_001"})

    def _cancel_stopped_task_dialog(self, language):
        user, batch, line = self._fixture(language)
        batch.action_apply_selected()
        job = Job.load(batch.env, batch.job_uuid)
        job.set_failed(exc_message="Worker stopped")
        job.store()
        upload = self.env.ref("ab_ecommerce_storefront.image_upload_action")
        label = "إلغاء المهمة المتوقفة" if language == "ar_001" else "Cancel Stopped Task"
        self.browser_js(f"/odoo/action-{upload.id}", """
            (async () => {
                const wait = async (getter) => {
                    for (let i = 0; i < 150; i++) {
                        const result = getter();
                        if (result) return result;
                        await new Promise(resolve => setTimeout(resolve, 100));
                    }
                    throw new Error('Stopped task dialog did not reach the expected state');
                };
                const initialUrl = location.href;
                const dialog = () => document.querySelector('.o_dialog:not(.o_inactive_modal) .modal');
                await wait(() => dialog()?.querySelector('.ab-storefront-image-upload'));
                dialog().querySelector('button[name="action_open_image_batches"]').click();
                const row = await wait(() => [...(dialog()?.querySelectorAll('tr.o_data_row') || [])].find(node => node.textContent.includes('Image review browser test')));
                row.querySelector('td.o_data_cell').click();
                const cancel = await wait(() => {
                    const button = dialog()?.querySelector('button[name="action_cancel_stopped_task"]');
                    return button?.getClientRects().length ? button : null;
                });
                if (!cancel.textContent.includes('__LABEL__')) throw new Error('Cancellation label is not translated');
                cancel.click();
                const confirm = await wait(() => dialog()?.querySelector('.modal-footer .btn-primary'));
                confirm.click();
                await wait(() => [...(dialog()?.querySelectorAll('.alert-info') || [])].some(node => node.getClientRects().length && node.textContent.includes('__SUCCESS__')));
                await wait(() => document.querySelectorAll('.o_dialog .modal').length === 1);
                if (location.href !== initialUrl) throw new Error('Cancellation navigated away from the dialog');
                if (document.querySelectorAll('.o_dialog .modal').length !== 1) throw new Error('Cancellation stacked dialogs');
                const resume = dialog().querySelector('button[name="action_resume"]');
                if (!resume?.getClientRects().length) throw new Error('Remaining work cannot be resumed');
                if (dialog().querySelector('button[name="action_cancel_stopped_task"]')?.getClientRects().length) throw new Error('Cancelled task can be cancelled again');
                if (document.querySelector('.o_error_dialog')) throw new Error('Task cancellation failed');
                console.log('test successful');
            })();
        """.replace("__LABEL__", label).replace(
            "__SUCCESS__", "تم إلغاء المهمة المتوقفة" if language == "ar_001" else "The stopped task was cancelled."
        ), login=user.login, timeout=120, cookies={"frontend_lang": language})
        batch.invalidate_recordset()
        line.invalidate_recordset()
        self.assertEqual(batch.phase, "paused")
        self.assertEqual(line.state, "queued")
        self.assertEqual(job.db_record().state, "cancelled")

    def test_cancel_stopped_task_stays_in_dialog_english(self):
        self._cancel_stopped_task_dialog("en_US")

    def test_cancel_stopped_task_stays_in_dialog_arabic(self):
        self._cancel_stopped_task_dialog("ar_001")
