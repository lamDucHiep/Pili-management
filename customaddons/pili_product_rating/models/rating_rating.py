from odoo import api, models


class RatingRating(models.Model):
    _inherit = 'rating.rating'

    _pili_product_unique = models.Constraint(
        """UNIQUE (res_model, res_id, partner_id, parent_res_model, parent_res_id)
           WHERE res_model = 'product.template'""",
        'Bạn đã đánh giá sản phẩm này trong đơn hàng này rồi.',
    )

    @api.model
    def get_product_rating_stats(self, template_ids):
        """Return {template_id: {'avg': float, 'count': int}} for given product templates."""
        if not template_ids:
            return {}
        groups = self.sudo().read_group(
            domain=[
                ('res_model', '=', 'product.template'),
                ('res_id', 'in', list(template_ids)),
                ('consumed', '=', True),
                ('rating', '>=', 1),
            ],
            fields=['rating:avg'],
            groupby=['res_id'],
        )
        return {
            g['res_id']: {
                'avg': round(g['rating'], 1),
                'count': g['res_id_count'],
            }
            for g in groups
        }
