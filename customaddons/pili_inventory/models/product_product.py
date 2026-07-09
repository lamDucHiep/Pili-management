from odoo import fields,api,models

class ProductProduct(models.Model):
    _inherit = "product.product"

    size_sequence = fields.Integer(
        compute = "_compute_sort_sequence",
        store = True
    )

    display_info_widget = fields.Html(
        string="Product & Variants",
        compute="_compute_display_info_widget"
    )

    @api.depends('product_template_attribute_value_ids')
    def _compute_sort_sequence(self):
        for record in self:
            size_values = record.product_template_attribute_value_ids.filtered(
                lambda x: x.attribute_id.name == 'Size'
            ).mapped('product_attribute_value_id')
            record.size_sequence = size_values.sorted('sequence')[0].sequence if size_values else 0

    @api.depends('name', 'product_template_variant_value_ids')
    def _compute_display_info_widget(self):
        for record in self:
            # Create the variant string
            variants = record.product_template_variant_value_ids.mapped('name')
            variant_html = ""
            if variants:
                # Joining variants into a small grey text line
                variant_html = f'<div class="text-muted small">({", ".join(variants)})</div>'

            # Combine everything into one HTML block
            record.display_info_widget = f"""
                    <div class="d-flex flex-column">
                        <span class="fw-bold">{record.display_name}</span>
                        {variant_html}
                    </div>
                """
