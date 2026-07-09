
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResWard(models.Model):
    _name = "res.ward"
    _description = "Vietnamese Ward (Phuong/Xa)"
    _order = "name"
    _rec_name = "name"

    name = fields.Char(string="Ward Name", required=True, translate=True)
    code = fields.Char(string="Ward Code", required=True, index=True)
    district_id = fields.Many2one(
        "res.district",
        string="District",
        required=True,
        ondelete="cascade",
        index=True,
    )
    province_id = fields.Many2one(
        related="district_id.province_id",
        store=True,
        string="Province",
        index=True,
    )

    @api.constrains("code")
    def _check_code_unique(self):
        for rec in self:
            if self.search_count([("id", "!=", rec.id), ("code", "=", rec.code)]):
                raise ValidationError(_("Ward code must be unique."))
