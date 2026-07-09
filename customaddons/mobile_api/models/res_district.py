
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResDistrict(models.Model):
    _name = "res.district"
    _description = "Vietnamese District (Quan/Huyen)"
    _order = "name"
    _rec_name = "name"

    name = fields.Char(string="District Name", required=True, translate=True)
    code = fields.Char(string="District Code", required=True, index=True)
    province_id = fields.Many2one(
        "res.country.state",
        string="Province",
        required=True,
        ondelete="cascade",
        index=True,
    )
    ward_ids = fields.One2many("res.ward", "district_id", string="Wards")

    @api.constrains("code")
    def _check_code_unique(self):
        for rec in self:
            if self.search_count([("id", "!=", rec.id), ("code", "=", rec.code)]):
                raise ValidationError(_("District code must be unique."))
