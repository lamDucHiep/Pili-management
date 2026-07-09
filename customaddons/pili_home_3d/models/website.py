# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.fields import Domain


class Website(models.Model):
    _inherit = "website"

    @api.model
    def _pili_home_3d_setup_homepage(self):
        pili_view = self.env.ref("pili_home_3d.pili_homepage_document")
        WebsitePage = self.env["website.page"].sudo()
        IrModelData = self.env["ir.model.data"].sudo()

        def existing_xmlid_record(xmlid):
            record = self.env.ref(xmlid, raise_if_not_found=False)
            return record.exists() if record else record

        def sync_xmlid(module, name, page):
            xmlid = IrModelData.search(
                [
                    ("module", "=", module),
                    ("name", "=", name),
                    ("model", "=", "website.page"),
                ],
                limit=1,
            )
            if xmlid:
                xmlid.write({"res_id": page.id})
            else:
                IrModelData.create(
                    {
                        "module": module,
                        "name": name,
                        "model": "website.page",
                        "res_id": page.id,
                    }
                )

        websites = self.sudo().search([])
        if not websites:
            return

        for website in websites:
            page_domain = Domain("url", "=", "/") & website.website_domain()
            pages = WebsitePage.search(page_domain, order="website_id asc, id asc")
            default_page = existing_xmlid_record("website.homepage_page")
            module_page = existing_xmlid_record("pili_home_3d.pili_homepage_page")

            if default_page and (default_page in pages):
                page = default_page
            elif module_page and (module_page in pages):
                page = module_page
            else:
                page = pages[:1]

            page_values = {
                "name": "Trang chủ PILI",
                "url": "/",
                "view_id": pili_view.id,
                "is_published": True,
                "header_visible": False,
                "footer_visible": False,
            }

            if page:
                page.write(page_values)
            else:
                page_values["website_id"] = website.id
                page = WebsitePage.create(page_values)

            sync_xmlid("pili_home_3d", "pili_homepage_page", page)
            if not existing_xmlid_record("website.homepage_page"):
                sync_xmlid("website", "homepage_page", page)

            duplicates = pages - page
            for duplicate in duplicates:
                duplicate.write(
                    {
                        "url": f"/pili-home-3d-disabled-{duplicate.id}",
                        "is_published": False,
                    }
                )

            website.write({"homepage_url": False})

        self.env.registry.clear_cache("templates")
