import base64
import binascii
import hashlib
import re
import unicodedata
from collections import defaultdict

from odoo import Command, _, fields, models
from odoo.exceptions import AccessError, UserError

from .offer_workbook import _draft_date, _november_offers, _offer_text, draft_source_evidence, parse_offer_workbook


def _normalized(value):
    return re.sub(r"[^\w]+", "", (value or "").casefold())


_SELLING_UNIT_SUFFIX = re.compile(
    r"\s+1\s+(?:box|one unit|unit|bottle|tube|spray|packet)"
    r"(?:,\s*1\s+(?:one unit|unit|bottle))?\s*$", re.IGNORECASE,
)


def _product_name_matches(source, catalog_name):
    def tokens(name):
        return re.findall(r"\d+(?:[.,]\d+)?|[^\W\d_]+|[+/%×-]", unicodedata.normalize("NFKC", name).casefold())

    expected = tokens(source)
    actual = catalog_name or ""
    return expected == tokens(actual) or expected == tokens(_SELLING_UNIT_SUFFIX.sub("", actual))


class OfferSheet(models.TransientModel):
    _name = "ab_storefront_offer_sheet"
    _description = "Storefront Offer Sheet"

    website_id = fields.Many2one("website", required=True, default=lambda self: self.env["website"].search(
        [("company_id", "=", self.env.company.id)], limit=1))
    workbook = fields.Binary(string="Excel Workbook", attachment=False, required=True)
    filename = fields.Char(string="File Name")
    preview_digest = fields.Char(readonly=True)
    include_brands = fields.Boolean(string="Link verified brands from the entire sheet")
    brand_summary = fields.Text(string="Brand Links", readonly=True)
    brand_signature = fields.Char(readonly=True)
    line_ids = fields.One2many("ab_storefront_offer_sheet_line", "wizard_id", string="Offers")

    def _check_scope(self):
        self.ensure_one()
        self.check_access("write")
        if not self.env.user.has_group("sales_team.group_sale_manager") or self.website_id.company_id != self.env.company:
            raise AccessError(_("Choose a website in your current company."))
        self.website_id.check_access("read")

    def _uploaded_file(self):
        encoded = self.with_context(bin_size=False).workbook
        if not encoded or (self.filename and not self.filename.lower().endswith(".xlsx")):
            raise UserError(_("Choose a readable Excel workbook (.xlsx)."))
        if len(encoded) > 16 * 1024 * 1024:
            raise UserError(_("The workbook is too large."))
        try:
            return base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise UserError(_("Choose a readable Excel workbook (.xlsx).")) from exc

    def _source_issue_labels(self):
        return {
            "dates": _("Missing or invalid dates"), "allocation": _("Branch allocation required"),
            "gift": _("Specific gift product required"), "identity": _("Conflicting product identity"),
            "terms": _("Offer and description disagree"), "scope": _("Eligible items need clarification"),
            "group_policy": _("Group offers require buying two items and apply the benefit to the cheapest item."),
            "codes": _("No confirmed product codes"),
        }

    def _snapshot(self, payload):
        sheet = parse_offer_workbook(payload, _november_offers())
        products = self.env["product.product"].with_context(lang="en_US")
        codes = list(sheet["products"])
        scope = fields.Domain([
            ("company_id", "in", [False, self.env.company.id]),
            ("website_id", "in", [False, self.website_id.id]), ("sale_ok", "=", True),
        ])
        variants = products.search_fetch(scope & (fields.Domain("default_code", "in", codes)
            | fields.Domain("ab_product_id.code", "in", codes)), ["default_code", "ab_product_id", "product_tmpl_id"])
        by_code = defaultdict(list)
        conflicting_codes = set()
        for product in variants:
            identifiers = {product.default_code, product.ab_product_id.code} - {False}
            if len(identifiers) > 1:
                conflicting_codes.update(identifiers)
            for code in identifiers:
                by_code[code].append(product)
        brands = defaultdict(list)
        for brand in self.env["ab_product_company"].with_context(active_test=False).search_fetch([], ["name", "active"]):
            brands[_normalized(brand.name)].append(brand)
        installed = self.env["loyalty.program"].with_context(active_test=False).search([
            ("website_id", "=", self.website_id.id), ("company_id", "=", self.env.company.id),
            ("ab_sheet_key", "!=", False), ("ab_storefront_offer_deleted", "=", False)])
        existing = {program.ab_sheet_key: program for program in installed}
        today = fields.Date.context_today(self)
        keys = {row["key"] for row in sheet["offers"]}
        current = installed.filtered(lambda p: p.active and (not p.date_to or p.date_to >= today)
                                      and p.ab_sheet_key in keys)
        eligible_by_key = {
            p.ab_sheet_key: p.rule_ids.filtered("active").product_ids & p.reward_ids.filtered("active").discount_product_ids
            for p in current.sudo()
        }
        existing_products = products.browse({pid for members in eligible_by_key.values() for pid in members.ids})
        scoped_products = products.search(scope & fields.Domain("id", "in", existing_products.ids))
        quantities = self.website_id._ab_offer_available_quantities(variants | scoped_products)
        issues = self._source_issue_labels()
        template_brands = defaultdict(set)
        for code, (_source_name, name) in sheet["products"].items():
            if name and len(by_code[code]) == 1:
                template_brands[by_code[code][0].product_tmpl_id.id].add(_normalized(name))
        matches = {}
        product_problems = {}
        brand_products = defaultdict(set)
        brand_summary = defaultdict(list)
        for code, (name, brand_name) in sheet["products"].items():
            candidates = by_code[code]
            heading = f"{code}  {name}"
            if code in conflicting_codes:
                product_problems[code] = {"identifiers": [[p.name, p.default_code, p.ab_product_id.code]
                                          for p in candidates if p.default_code and p.ab_product_id.code
                                          and p.default_code != p.ab_product_id.code]}
                matches[code] = (False, False, f"{heading} — {issues['identity']}", True)
                continue
            if len(candidates) != 1:
                product_problems[code] = {"candidates": [p.display_name for p in candidates]}
                reason = _("Code missing from store") if not candidates else _("Code matches multiple products")
                matches[code] = (False, False, f"{heading} — {reason}", True)
                continue
            product = candidates[0]
            current = product.ab_storefront_brand_id
            choices = brands[_normalized(brand_name)]
            blocked_brand = len(choices) > 1 or (choices and not choices[0].active)
            note = []
            problem = {}
            if not any(_product_name_matches(name, candidate) for candidate in (product.name, product.ab_product_id.name)):
                problem["store_name"] = product.name
                note.append(_("Store name: %s", product.name))
            if len(template_brands[product.product_tmpl_id.id]) > 1:
                problem["variant_brands"] = sorted(template_brands[product.product_tmpl_id.id])
                note.append(_("The variants have different sheet brands"))
                brand_name = False
            if blocked_brand or (current and _normalized(current.name) != _normalized(brand_name)):
                problem["brand"] = [sheet["products"][code][1], current.name or "", len(choices), bool(choices and not choices[0].active)]
                note.append(_("Existing brand needs review: %s", current.name or brand_name))
                brand_name = False
            if brand_name:
                heading += f" — {brand_name}"
            if brand_name and not note and not current:
                brand_products[brand_name].add(product.id)
                brand_summary[brand_name].append(code)
            if problem:
                product_problems[code] = problem
            matches[code] = (product, brand_name, " | ".join([heading, *note]), bool(note))

        entries = {}
        for row in sheet["offers"]:
            picked = {}
            details = []
            review = row.get("review", False)
            for code in row["codes"]:
                product, brand_name, detail, flag = matches[code]
                if "terms" in row["issues"]:
                    rates = [_offer_text(value) for value in sheet["code_offers"][code]]
                    detail = f"{detail} | {', '.join(rates)}"
                details.append(detail)
                review |= flag
                if product:
                    picked[product.id] = brand_name
            reasons = [issues[issue] for issue in row["issues"]]
            if not picked and not reasons:
                reasons.append(_("No matching store products"))
            key = row["key"]
            program = existing.get(key)
            pending = set(picked)
            already_imported = False
            if program:
                imported_ids = set(program.ab_sheet_imported_product_ids.ids)
                pending.difference_update(imported_ids)
                if imported_ids.difference(picked):
                    reasons.append(_("The existing program needs manual review"))
                elif not pending:
                    already_imported = True
                    reasons.append(_("Already imported"))
                elif not program.active or len(program.rule_ids) != 1 or len(program.reward_ids) != 1:
                    reasons.append(_("The existing program needs manual review"))
            eligible = scoped_products & eligible_by_key.get(key, products.browse())
            existing_issue = ""
            if key in eligible_by_key:
                if set(eligible.ids) != set(eligible_by_key[key].ids):
                    existing_issue = _("The existing program needs manual review")
                else:
                    existing_issue = self.website_id._ab_offer_stock_issue(eligible, quantities, program.ab_sheet_group_qty)
            proposed = (eligible | products.browse(pending)) if program else products.browse(picked)
            stock_issue = existing_issue
            if not stock_issue and proposed:
                stock_issue = self.website_id._ab_offer_stock_issue(proposed, quantities, program.ab_sheet_group_qty if program else row["bundle"])
            if stock_issue:
                details.append(stock_issue)
                reasons.append(stock_issue)
            evidence = draft_source_evidence(row, sheet, product_problems) if reasons or review else {}
            if stock_issue:
                evidence["stock_issue"] = stock_issue
            if program and not already_imported and reasons:
                evidence["existing_program"] = program.name
            state = (self.website_id.id, picked, details, reasons, review, sorted(pending), sorted(eligible.ids),
                     (program.ab_sheet_priority, program.ab_sheet_group_qty) if program else False)
            fingerprint = hashlib.sha256(repr(state).encode()).hexdigest()
            entries[key] = dict(row=row, evidence=evidence, products=picked, details="\n".join(details), review=review,
                                reason=" / ".join(reasons), signature=fingerprint, existing=program, pending=pending, already_imported=already_imported,
                                eligible=eligible, existing_stock_issue=existing_issue)
        brand_text = "\n".join(f"{name} ({len(items)}) — {', '.join(sorted(items))}"
                               for name, items in sorted(brand_summary.items()))
        brand_signature = hashlib.sha256(repr(sorted(
            (name, sorted(ids)) for name, ids in brand_products.items()
        )).encode()).hexdigest()
        other_programs = installed.filtered(lambda program: program.active and program.ab_sheet_key not in entries)
        return entries, brands, brand_products, brand_text, brand_signature, other_programs

    def action_preview(self):
        self._check_scope()
        payload = self._uploaded_file()
        entries, _brands, _products, summary, signature, other_programs = self._snapshot(payload)
        self.write({"brand_summary": summary, "brand_signature": signature, "preview_digest": hashlib.sha256(payload).hexdigest()})
        saved = self.env["ab_storefront_offer_draft"].search([
            ("website_id", "=", self.website_id.id), ("sheet_key", "in", list(entries)),
        ])
        saved_by_key = {draft.sheet_key: draft for draft in saved}
        state_labels = dict(saved._fields["state"]._description_selection(self.env))
        commands = [Command.clear()]
        for key, entry in entries.items():
            row = entry["row"]
            start, end = row["start"], row["end"]
            overlaps = []
            for other in entries.values():
                if other is entry or entry["reason"]:
                    continue
                program = other["existing"]
                if program:
                    if not program.active:
                        continue
                    from_date = fields.Date.to_string(program.date_from) or ""
                    to_date = fields.Date.to_string(program.date_to) or "9999-12-31"
                    product_ids = program.rule_ids.product_ids.ids
                elif not other["reason"]:
                    from_date, to_date = other["row"]["start"], other["row"]["end"]
                    product_ids = other["products"]
                else:
                    continue
                if start <= to_date and end >= from_date and not entry["products"].keys().isdisjoint(product_ids):
                    overlaps.append(other["row"]["source"])
            if not entry["reason"]:
                for program in other_programs:
                    if (not program.date_from or fields.Date.to_string(program.date_from) <= end) and (
                        not program.date_to or fields.Date.to_string(program.date_to) >= start
                    ) and not entry["products"].keys().isdisjoint(program.rule_ids.product_ids.ids):
                        overlaps.append(program.name)
            status = entry["reason"]
            if entry["existing_stock_issue"]:
                status = _("Pause existing offer for review")
            elif key in saved_by_key:
                status = state_labels[saved_by_key[key].state]
            if entry["existing"] and not status and not entry["review"]:
                status = _("Additional matched products")
            if not status:
                status = _("Review matches") if entry["review"] else _("Ready")
            commands.append(Command.create({
                "sheet_key": key, "name": row["name"], "offer": self._offer_label(row), "source": row["source"],
                "description": row["description"], "period": f"{start} — {end}", "result": status,
                "details": entry["details"], "overlap": "\n".join(overlaps), "signature": entry["signature"],
                "available": not (key in saved_by_key or entry["reason"] or entry["review"]), "matched": len(entry["products"]),
                "priority": entry["existing"].ab_sheet_priority if entry["existing"] else 0,
            }))
        self.line_ids = commands
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
                "name": _("Add Offers from a Spreadsheet"), "view_mode": "form", "target": "new"}

    @staticmethod
    def _offer_label(row):
        if re.fullmatch(r"0\.\d+|1", row["offer"]):
            return f"{row['rate']:g}%"
        return row["offer"]

    def action_apply(self):
        self._check_scope()
        payload = self._uploaded_file()
        if not self.preview_digest or hashlib.sha256(payload).hexdigest() != self.preview_digest:
            raise UserError(_("The selection needs a new preview."))
        self.website_id.lock_for_update(allow_referencing=True)
        entries, brands, brand_products, _text, signature, _other_programs = self._snapshot(payload)
        draft_model = self.env["ab_storefront_offer_draft"]
        drafts = draft_model.search([("website_id", "=", self.website_id.id), ("sheet_key", "in", list(entries))])
        known = set(drafts.mapped("sheet_key"))
        stock_drafts = draft_model.search([
            ("website_id", "=", self.website_id.id), ("stock_review", "=", True),
            ("program_id", "in", [entry["existing"].id for entry in entries.values() if entry["existing"]]),
        ])
        stock_drafts_by_program = {draft.program_id.id: draft for draft in stock_drafts}
        drafts |= stock_drafts
        if self.include_brands and self.brand_signature != signature and brand_products:
            raise UserError(_("The selection needs a new preview."))
        lines = {line.sheet_key: line for line in self.line_ids}
        if lines.keys() != entries.keys() or len(lines) != len(self.line_ids):
            raise UserError(_("The selection needs a new preview."))
        programs = self.env["loyalty.program"]
        publication_ids = set()
        assignments = defaultdict(set)
        draft_values = []
        for key, entry in entries.items():
            line = lines[key]
            existing = entry["existing"]
            if existing and not existing.active and existing.id in stock_drafts_by_program:
                continue
            if entry["existing_stock_issue"]:
                if line.signature != entry["signature"]:
                    raise UserError(_("The selection needs a new preview."))
                values = {
                    "state": "draft", "reason": entry["existing_stock_issue"],
                    "details": entry["details"], "review_evidence": entry["evidence"],
                    "name": existing.name, "group_qty": existing.ab_sheet_group_qty,
                    "discount_qty": existing.ab_sheet_discount_qty, "fixed_price": existing.ab_sheet_fixed_price,
                    "rate": existing.reward_ids.filtered("active")[:1].discount,
                    "priority": existing.ab_sheet_priority, "date_from": existing.date_from,
                    "date_to": existing.date_to, "product_ids": [Command.set(entry["eligible"].ids)],
                }
                self._set_stock_review_program_active(existing, False)
                stock_draft = stock_drafts_by_program.get(existing.id)
                if stock_draft:
                    stock_draft._reopen_stock_review(values)
                else:
                    draft_values.append(dict(values, website_id=self.website_id.id, program_id=existing.id,
                                             sheet_key=f"stock-review:{key}", stock_review=True,
                                             source=f"{self.filename or ''} · {entry['row']['source']}"))
                continue
            if entry["already_imported"]:
                publication_ids.update(entry["eligible"].ids)
                if not existing.ab_storefront_offer_id:
                    self._adopt_program(existing)
                programs |= existing
            if key in known or entry["already_imported"]:
                continue
            if line.signature != entry["signature"] or line.priority < 0:
                raise UserError(_("The selection needs a new preview."))
            row = entry["row"]
            if entry["reason"] or entry["review"]:
                start, end = _draft_date(row["start"]), _draft_date(row["end"])
                confirmed_ids = [] if {"identity", "codes", "scope"}.intersection(row["issues"]) else sorted(entry["products"])
                draft_values.append({
                    "website_id": self.website_id.id, "sheet_key": key, "name": row["name"] or row["source"],
                    "source": f"{self.filename or ''} · {row['source']}",
                    "review_evidence": entry["evidence"],
                    "original_terms": "\n".join(filter(None, [self._offer_label(row), row["description"], f"{row['start']} — {row['end']}"])),
                    "reason": entry["reason"] or _("Review matches"), "details": entry["details"],
                    "program_id": existing.id if existing else False,
                    "manual_only": bool(existing or {"gift", "allocation"}.intersection(row["issues"])),
                    "date_from": start, "date_to": end if not (start and end and end < start) else False,
                    "group_qty": row["bundle"], "discount_qty": row["units"],
                    "rate": 0 if "terms" in row["issues"] else row["rate"],
                    "fixed_price": 0 if "terms" in row["issues"] else row["fixed"], "priority": line.priority,
                    "product_ids": [Command.set(confirmed_ids)],
                })
                continue
            ids = sorted(entry["pending"])
            if existing:
                owner = existing.ab_storefront_offer_id or self._adopt_program(existing)
                owner.write({"second_product_ids": [Command.link(i) for i in ids if i != owner.product_id.id],
                             "sheet_priority": line.priority})
                programs |= existing
            else:
                programs |= self._create_program(row, ids, line.priority)
            if _draft_date(row["end"]) >= fields.Date.context_today(self):
                publication_ids.update(ids)
                publication_ids.update(entry["eligible"].ids)
            for product_id, brand_name in entry["products"].items():
                if self.include_brands and product_id in entry["pending"] and brand_name:
                    assignments[brand_name].add(product_id)
        self.website_id._ab_publish_offer_products(self.env["product.product"].browse(sorted(publication_ids)))
        if draft_values:
            drafts |= draft_model._from_sheet(draft_values)
        if self.include_brands:
            for name, ids in brand_products.items():
                assignments[name].update(ids)
        for name, ids in assignments.items():
            templates = self.env["product.product"].browse(ids).product_tmpl_id.filtered(lambda p: not p.ab_storefront_brand_id)
            if not templates:
                continue
            templates.check_access("read")
            templates.lock_for_update(allow_referencing=True)
            choices = brands[_normalized(name)]
            brand = choices[0] if choices else self.env["ab_product_company"].with_context({}).sudo().create({
                "name": name, "ab_sheet_brand_key": _normalized(name)})
            templates.with_context({}).sudo().write({"ab_sheet_brand_id": brand.id})
        pending_drafts = drafts.filtered(lambda draft: draft.state == "draft")
        if pending_drafts:
            return {"type": "ir.actions.act_window", "res_model": draft_model._name, "view_mode": "list,form",
                    "name": _("Applied: %(applied)s · Awaiting review: %(pending)s",
                              applied=len(programs), pending=len(pending_drafts)),
                    "domain": [("id", "in", pending_drafts.ids)]}
        if not programs:
            return {"type": "ir.actions.act_window_close"}
        return {"type": "ir.actions.act_window", "res_model": "ab_storefront_offer", "view_mode": "list,form",
                "name": _("Imported Offers"), "domain": [("id", "in", programs.ab_storefront_offer_id.ids)]}

    def _set_stock_review_program_active(self, program, active):
        program.ensure_one()
        if (not self.env.user.has_group("sales_team.group_sale_manager") or program.company_id != self.env.company
                or program.website_id != self.website_id or not program.ab_sheet_key):
            raise AccessError(_("Choose a website in your current company."))
        program.check_access("write")
        program.lock_for_update(allow_referencing=True)
        program = program.with_context({}, active_test=False, allowed_company_ids=self.env.company.ids)
        reward = program.with_context(lang="en_US").reward_ids
        service = reward.discount_line_product_id
        if (len(reward) != 1 or len(program.rule_ids) != 1 or program.communication_plan_ids or len(service) != 1
                or service.type != "service" or service.sale_ok or service.purchase_ok or service.lst_price
                or service.is_published or service.ab_product_id
                or service.name != reward.description or service.create_date != reward.create_date
                or service.create_uid != reward.create_uid
                or reward.sudo().search_count([("discount_line_product_id", "=", service.id)], limit=2) != 1
                or (service.company_id and service.company_id != program.company_id)
                or (service.website_id and service.website_id != program.website_id)):
            raise UserError(_("The existing program needs manual review"))
        if program.ab_storefront_offer_id:
            program.ab_storefront_offer_id.write({"active": active})
        else:
            program.sudo().write({"active": active})

    def _create_program(self, row, product_ids, priority):
        self._check_scope()
        name = f"{row['name']} · {self._offer_label(row)}"
        offer = self.env["ab_storefront_offer"].with_context({}).create({
            "name": name, "website_id": self.website_id.id, "offer_type": "sheet",
            "product_id": product_ids[0], "second_product_ids": [Command.set(product_ids[1:])],
            "sheet_key": row["key"], "sheet_group_qty": row["bundle"], "sheet_discount_qty": row["units"],
            "sheet_rate": row["rate"], "sheet_fixed_price": row["fixed"], "sheet_priority": priority,
            "date_from": row["start"], "date_to": row["end"],
        })
        return offer.generated_program_ids

    def _adopt_program(self, program):
        self._check_scope()
        if (program.website_id != self.website_id or program.company_id != self.env.company
                or not program.ab_sheet_key or len(program.rule_ids) != 1 or len(program.reward_ids) != 1):
            raise UserError(_("The existing program needs manual review"))
        products = program.rule_ids.product_ids & program.reward_ids.discount_product_ids
        if not products:
            raise UserError(_("The existing program needs manual review"))
        return self.env["ab_storefront_offer"].with_context({}).create({
            "name": program.name, "active": program.active, "offer_type": "sheet",
            "website_id": self.website_id.id, "product_id": products[0].id,
            "second_product_ids": [Command.set(products[1:].ids)], "sheet_key": program.ab_sheet_key,
            "sheet_group_qty": program.ab_sheet_group_qty, "sheet_discount_qty": program.ab_sheet_discount_qty,
            "sheet_rate": program.reward_ids.discount, "sheet_fixed_price": program.ab_sheet_fixed_price,
            "sheet_priority": program.ab_sheet_priority, "date_from": program.date_from, "date_to": program.date_to,
            "carousel_slide_id": program.ab_program_slide_id.id,
        })


class OfferSheetLine(models.TransientModel):
    _name = "ab_storefront_offer_sheet_line"
    _description = "Offer Sheet Preview Line"

    wizard_id = fields.Many2one("ab_storefront_offer_sheet", required=True, ondelete="cascade")
    sheet_key = fields.Char(readonly=True)
    name = fields.Char(readonly=True)
    offer = fields.Char(readonly=True)
    source = fields.Char(readonly=True)
    period = fields.Char(readonly=True)
    description = fields.Text(readonly=True)
    details = fields.Text(string="Product Codes and Brands", readonly=True)
    result = fields.Char(readonly=True)
    matched = fields.Integer(readonly=True)
    overlap = fields.Text(string="Overlapping Sheet Rows", readonly=True)
    signature = fields.Char(readonly=True)
    available = fields.Boolean(readonly=True)
    priority = fields.Integer(help="Zero chooses the best saving. A higher priority takes precedence for overlapping items.")
