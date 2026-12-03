from urllib.parse import unquote, urlsplit

from lxml import html

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestLegacyWebsiteUrls(HttpCase):
    def setUp(self):
        super().setUp()
        self.opener.cookies.set("frontend_lang", "ar_001")

    def test_permanent_redirects(self):
        redirects = {
            "/branches": "/store-locations",
            "/branches/": "/store-locations",
            "/store-locator": "/store-locations",
            "/home": "/",
            "/store": "/shop",
            "/ourservice": "/our-services",
            "/shop/category/promotions-1222": "/offers",
            "/terms": "/terms-conditions",
            "/terms-and-conditions": "/terms-conditions",
        }
        for source, destination in redirects.items():
            with self.subTest(source=source):
                response = self.url_open(source, allow_redirects=False)
                self.assertEqual(response.status_code, 301)
                self.assertEqual(urlsplit(response.headers["Location"]).path, destination)

    def test_redirect_keeps_query_and_ignores_external_destination(self):
        response = self.url_open(
            "/branches?utm_source=old&next=https%3A%2F%2Fexample.org&tag=one&tag=two",
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 301)
        destination = urlsplit(response.headers["Location"])
        self.assertEqual(destination.path, "/store-locations")
        self.assertIn("utm_source=old", destination.query)
        self.assertIn("tag=one&tag=two", destination.query)

    def test_legacy_pages_are_public_and_canonical(self):
        for path in ("/store-locations", "/terms-conditions", "/privacy-policy", "/our-services", "/careers"):
            with self.subTest(path=path):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)
                document = response.content.decode()
                canonical = html.fromstring(document).xpath("//link[@rel='canonical']/@href")
                self.assertEqual(len(canonical), 1)
                self.assertEqual(unquote(urlsplit(canonical[0]).path), path)

    def test_english_and_arabic_pages(self):
        for path, english, arabic in (
            ("/careers", "Careers", "الوظائف"),
            ("/privacy-policy", "Privacy Policy", "سياسة الخصوصية"),
            ("/our-services", "Abdin Pharmacies Services", "خدمات صيدليات عابدين"),
        ):
            with self.subTest(path=path):
                en = self.url_open("/en" + path)
                ar = self.url_open("/ar" + path)
                self.assertEqual(en.status_code, 200)
                self.assertEqual(ar.status_code, 200)
                en_title = html.fromstring(en.content).xpath("string(//div[@id='wrap']//h1)")
                ar_title = html.fromstring(ar.content).xpath("string(//div[@id='wrap']//h1)")
                self.assertEqual(en_title, english)
                self.assertEqual(ar_title, arabic)

    def test_sitemap_uses_legacy_canonical_paths(self):
        response = self.url_open("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        document = html.fromstring(response.content)
        paths = {urlsplit(node.text).path for node in document.iter() if node.tag.endswith("loc") and node.text}
        for path in ("/store-locations", "/terms-conditions", "/privacy-policy", "/our-services", "/careers"):
            self.assertIn(path, paths)
        self.assertNotIn("/branches", paths)
        self.assertNotIn("/terms", paths)
