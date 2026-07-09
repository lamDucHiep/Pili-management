from odoo import fields, models
from odoo.tools.sql import column_exists, create_column


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _auto_init(self):
        """Create mobile-map coordinate columns before module upgrade reads partners.

        On a rolling deploy, Odoo can load this new Python field definition
        while the production database still lacks the matching columns. Login
        and website requests read ``res.partner`` very early, so the database
        must be made compatible before normal ORM fetches happen.
        """
        if not column_exists(self.env.cr, "res_partner", "pili_latitude"):
            create_column(self.env.cr, "res_partner", "pili_latitude", "double precision")
        if not column_exists(self.env.cr, "res_partner", "pili_longitude"):
            create_column(self.env.cr, "res_partner", "pili_longitude", "double precision")
        return super()._auto_init()

    pili_latitude = fields.Float(
        string="Latitude",
        digits=(10, 6),
        help="Latitude of this address. Optional. The mobile map uses it as "
             "the destination marker for the order; mock shipments can plot "
             "a believable route from the warehouse to this point.",
    )
    pili_longitude = fields.Float(
        string="Longitude",
        digits=(10, 6),
    )
    district_id = fields.Many2one("res.district", string="District")
    ward_id = fields.Many2one("res.ward", string="Ward")

    def _get_frontend_writable_fields(self):
        frontend_writable_fields = super()._get_frontend_writable_fields()
        frontend_writable_fields.update({"district_id", "ward_id"})
        return frontend_writable_fields

    def _is_website_delivery_address_complete(self):
        """Whether this partner satisfies website delivery mandatory fields."""
        self.ensure_one()
        partner = self.sudo()
        required_fields = {'name', 'email', 'phone', 'street', 'city', 'country_id'}
        country = partner.country_id
        if country and country.state_required:
            required_fields.add('state_id')
        if country and country.code == 'VN':
            required_fields |= {'district_id', 'ward_id'}
        values = partner.read(list(required_fields))[0]
        return all(values.values())
