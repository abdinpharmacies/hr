import base64
from io import BytesIO

from lxml import etree
from PIL import Image

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestAbProductImage(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param("ir_attachment.location", "db")
        cls.env["ab_product_classification_taxonomy"].action_prepare()
        cls.editor = new_test_user(
            cls.env, login="ab_image_editor", groups="base.group_user,product.group_product_manager",
        )
        cls.reader = new_test_user(cls.env, login="ab_image_reader", groups="base.group_user")
        cls.images = []
        for color in ("red", "blue"):
            image = BytesIO()
            Image.new("RGB", (8, 8), color).save(image, format="PNG")
            cls.images.append(base64.b64encode(image.getvalue()))

    def _product(self, **values):
        return self.env["ab_product"].create({
            "name": "Abdin image test",
            "product_card_name": "Abdin image test",
            "code": "AB-IMAGE-TEST",
            **values,
        })

    def _template(self, source, **values):
        return self.env["product.template"].create({
            "name": source.name,
            "ab_product_id": source.id,
            "list_price": source.default_price,
            **values,
        })

    def test_upload_before_sync_does_not_create_or_publish_product(self):
        source = self._product(ab_pending_image_1920=self.images[0])
        self.assertEqual(source.ab_pending_image_1920, self.images[0])
        self.assertFalse(source.website_sync_template_ids)
        source.ab_pending_image_1920 = False
        self.assertFalse(source.ab_pending_image_1920)

    def test_pending_upload_requires_native_product_write_access(self):
        source = self._product()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_user(self.reader).write({"ab_pending_image_1920": self.images[0]})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.env["ab_product"].with_user(self.reader).create({
                "name": "Denied pending image", "ab_pending_image_1920": self.images[0],
            })
        source.with_user(self.editor).ab_pending_image_1920 = self.images[0]
        self.assertEqual(source.ab_pending_image_1920, self.images[0])

    def test_pending_image_transfers_once_and_preserves_later_native_edit(self):
        source = self._product(ab_pending_image_1920=self.images[0])
        template = source._sync_website_products(create_missing=True)
        self.assertEqual(template.image_1920, self.images[0])
        self.assertFalse(template.is_published)
        self.assertFalse(source.ab_pending_image_1920)
        self.assertEqual(source.ab_image_1920, template.image_1920)
        template.image_1920 = self.images[1]
        self.assertEqual(source.ab_image_1920, self.images[1])
        source._sync_website_products()
        self.assertEqual(template.image_1920, self.images[1])

    def test_linked_image_can_be_replaced_and_removed(self):
        source = self._product()
        template = self._template(source, image_1920=self.images[0])
        self.assertEqual(source.ab_image_1920, self.images[0])
        source.with_user(self.editor).ab_image_1920 = self.images[1]
        self.assertEqual(template.image_1920, self.images[1])
        source.with_user(self.editor).ab_image_1920 = False
        self.assertFalse(template.image_1920)
        self.assertFalse(source.ab_pending_image_1920)

    def test_archived_linked_image_is_updated_without_duplicate(self):
        source = self._product()
        template = self._template(source, active=False, image_1920=self.images[0])
        self.assertEqual(source.ab_image_1920, self.images[0])
        source.with_user(self.editor).ab_image_1920 = self.images[1]
        self.assertEqual(template.image_1920, self.images[1])
        self.assertFalse(template.active)
        self.assertFalse(source.ab_pending_image_1920)

    def test_linked_upload_with_web_client_binary_size_context(self):
        source = self._product()
        template = self._template(source, image_1920=self.images[0])
        source.with_user(self.editor).with_context(bin_size=True).write({"ab_image_1920": self.images[1]})
        self.assertEqual(template.image_1920, self.images[1])

    def test_skipped_sync_keeps_pending_upload(self):
        source = self._product(ab_pending_image_1920=self.images[0])
        self.assertFalse(source._sync_website_products())
        self.assertEqual(source.ab_pending_image_1920, self.images[0])

    def test_source_write_rule_is_enforced(self):
        source = self._product()
        self.env["ir.rule"].create({
            "name": "Deny image test source writes",
            "model_id": self.env["ir.model"]._get_id("ab_product"),
            "domain_force": repr([("id", "!=", source.id)]),
            "perm_read": False,
            "perm_write": True,
            "perm_create": False,
            "perm_unlink": False,
        })
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_user(self.reader).write({"ab_pending_image_1920": self.images[0]})
        self.assertFalse(source.ab_pending_image_1920)

    def test_linked_template_write_acl_is_enforced(self):
        source = self._product()
        template = self._template(source, image_1920=self.images[0])
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_user(self.reader).write({"ab_image_1920": self.images[1]})
        self.assertEqual(template.image_1920, self.images[0])

    def test_linked_template_write_rule_is_enforced(self):
        source = self._product()
        template = self._template(source, image_1920=self.images[0])
        self.env["ir.rule"].create({
            "name": "Deny image test template writes",
            "model_id": self.env["ir.model"]._get_id("product.template"),
            "domain_force": repr([("id", "!=", template.id)]),
            "perm_read": False,
            "perm_write": True,
            "perm_create": False,
            "perm_unlink": False,
        })
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_user(self.editor).write({"ab_image_1920": self.images[1]})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_user(self.editor).write({"ab_pending_image_1920": self.images[1]})
        self.assertEqual(template.image_1920, self.images[0])

    def test_other_company_image_is_not_exposed(self):
        source = self._product()
        company = self.env["res.company"].create({"name": "Image test other company"})
        self._template(source, company_id=company.id, image_1920=self.images[0])
        source_as_editor = source.with_user(self.editor).with_context(allowed_company_ids=self.editor.company_ids.ids)
        with self.assertRaises(AccessError):
            source_as_editor.read(["ab_image_1920"])
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source_as_editor.write({"ab_image_1920": self.images[1]})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source_as_editor.write({"ab_pending_image_1920": self.images[1]})

    def test_form_has_editable_image_before_title_in_both_languages(self):
        labels = {}
        for lang in ("en_US", "ar_001"):
            model = self.env["ab_product"].with_context(lang=lang)
            view = model.get_view(view_type="form")
            root = etree.fromstring(view["arch"].encode())
            image = root.xpath("//sheet/field[@name='ab_image_1920']")
            self.assertEqual(len(image), 1)
            self.assertEqual(image[0].get("widget"), "image")
            self.assertEqual(image[0].getnext().get("class"), "oe_title")
            self.assertTrue(model._fields["ab_image_1920"].inverse)
            labels[lang] = model.fields_get(["ab_image_1920"])["ab_image_1920"]["string"]
        self.assertEqual(labels["en_US"], "Product Image")
        self.assertEqual(labels["ar_001"], "صورة المنتج")
