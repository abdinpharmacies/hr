import runpy
from pathlib import Path

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged


class MonitoringEventAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin_a = cls.env.ref('ab_monitor_ui_qa.admin_a')
        cls.admin_b = cls.env.ref('ab_monitor_ui_qa.admin_b')
        cls.company_a = cls.env.ref('ab_monitor_ui_qa.company_a')
        cls.company_b = cls.env.ref('ab_monitor_ui_qa.company_b')
        cls.events_a = cls.env['ab_ecommerce_monitoring_event'].with_user(cls.admin_a)

    def test_admin_can_append_but_not_edit_or_delete(self):
        event = self.events_a.create({'title':'Change recorded','summary':'Evidence retained.'})
        self.assertEqual(event.company_id, self.company_a)
        self.assertEqual(event.read(['title'])[0]['title'], 'Change recorded')
        with self.assertRaises(AccessError):
            event.write({'title':'Rewrite history'})
        with self.assertRaises(AccessError):
            event.unlink()

    def test_ordinary_and_portal_direct_orm_denied(self):
        event = self.events_a.create({'title':'Private operation','summary':'Administrator evidence.'})
        for actor in ('ab_monitor_ui_qa.user_a','ab_monitor_ui_qa.portal_a'):
            model = self.env['ab_ecommerce_monitoring_event'].with_user(self.env.ref(actor))
            with self.assertRaises(AccessError):
                model.search([])
            with self.assertRaises(AccessError):
                model.create({'title':'Forbidden','summary':'Forbidden'})
            with self.assertRaises(AccessError):
                model.browse(event.id).read(['title'])

    def test_company_isolation(self):
        event_b = self.env['ab_ecommerce_monitoring_event'].with_user(self.admin_b).create({'title':'Company B operation','summary':'Private to B.'})
        self.assertFalse(self.events_a.search([('id','=',event_b.id)]))
        with self.assertRaises(AccessError):
            self.events_a.browse(event_b.id).read(['summary'])
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.events_a.create({'title':'Cross company','summary':'Forbidden.','company_id':self.company_b.id})

    def test_malformed_measurements_do_not_render_as_valid_evidence(self):
        event = self.events_a.create({'title':'Measurement','summary':'Untrusted numeric data.','evidence':{'pages':[{'name':'english_shop','before':True,'after':'0.5'},{'name':'product','before':2.0,'after':.5}],'traffic':{'blocked':'323','window_seconds':120}}})
        summary = event._measurement_summary()
        self.assertEqual(len(summary['pages']),1)
        self.assertEqual(summary['pages'][0]['after_width'],25)
        self.assertIsNone(summary['traffic']['blocked'])
        self.assertEqual(summary['traffic']['window_seconds'],120)

    def test_historical_import_is_idempotent_and_bilingual(self):
        root = Path('/opt/odoo19/custom-addons-ecommerce/performance/crawler-guard/20261208')
        importer = runpy.run_path(str(root / 'import_monitoring_log.py'))['import_events']
        first = importer(self.env, self.company_a, root / 'monitoring-events.json')
        second = importer(self.env, self.company_a, root / 'monitoring-events.json')
        self.assertEqual(first['created'],8)
        self.assertEqual(second['created'],0)
        record = self.events_a.search([('reference','=','crawler-20261208-verification')])
        self.assertEqual(record.with_context(lang='en_US').title,'Protection, recovery and storefront checks passed')
        self.assertNotEqual(record.with_context(lang='ar_001').title,record.with_context(lang='en_US').title)
        self.assertEqual(record._measurement_summary()['traffic']['blocked'],323)


@tagged('post_install','-at_install')
class MonitoringPage(HttpCase):
    def test_http_empty_page_and_anonymous_redirect(self):
        response = self.url_open('/ab/monitoring/overview?section=activity')
        self.assertIn('/web/login',response.url)
        self.authenticate('monitor_qa_admin_a','monitor_qa_test_only')
        response = self.url_open('/ab/monitoring/overview?section=overview')
        self.assertEqual(response.status_code,200)
        self.assertIn('No events to show',response.text)

    def test_http_admin_page_and_escaped_log(self):
        admin = self.env.ref('ab_monitor_ui_qa.admin_a')
        self.env['ab_ecommerce_monitoring_event'].with_user(admin).create({'title':'<script>alert("event")</script>','summary':'Recorded protection change.','details':'Evidence stays escaped.','kind':'verification','evidence':{'pages':[{'name':'english_shop','before':6.407,'after':.625}],'traffic':{'window_seconds':120,'blocked':323,'rate_limited':44,'errors_after':0}}})
        self.authenticate('monitor_qa_admin_a','monitor_qa_test_only')
        response = self.url_open('/ab/monitoring/overview?section=overview')
        self.assertEqual(response.status_code,200)
        self.assertIn('ab-monitor-timeline',response.text)
        self.assertIn('English shop',response.text)
        self.assertIn('&lt;script&gt;',response.text)
        self.assertNotIn('<script>alert("event")</script>',response.text)
        self.assertEqual(response.headers.get('Cache-Control'),'no-store')
        response = self.url_open('/ab/monitoring/overview?section=activity&kind=verification&query=Recorded&page=invalid')
        self.assertEqual(response.status_code,200)
        self.assertIn('Recorded protection change.',response.text)

    def test_http_non_admin_roles_denied(self):
        for login in ('monitor_qa_user','monitor_qa_portal'):
            self.authenticate(login,'monitor_qa_test_only')
            response = self.url_open('/ab/monitoring/overview?section=activity')
            self.assertEqual(response.status_code,403)

    def test_http_arabic_content_and_log(self):
        admin = self.env.ref('ab_monitor_ui_qa.admin_a')
        admin.write({'lang':'ar_001'})
        root = Path('/opt/odoo19/custom-addons-ecommerce/performance/crawler-guard/20261208')
        importer = runpy.run_path(str(root / 'import_monitoring_log.py'))['import_events']
        importer(self.env, admin.company_id, root / 'monitoring-events.json')
        self.authenticate('monitor_qa_admin_a','monitor_qa_test_only')
        response = self.url_open('/ab/monitoring/overview?section=overview')
        self.assertEqual(response.status_code,200)
        self.assertIn('dir="rtl"',response.text)
        self.assertIn('تشغيل المتجر',response.text)
        self.assertIn('المتجر بالإنجليزية',response.text)
        self.assertIn('نجاح فحوص الحماية والتعافي والمتجر',response.text)
        Path('/tmp/ab_monitoring_ui_ar.html').write_text(response.text)
