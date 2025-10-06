from odoo import models, api


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model
    def create(self, vals):
        """Sotuv yaratilganda mahsulotga mijozni bog'lash"""
        order = super(SaleOrder, self).create(vals)
        
        # Buyurtmadagi har bir mahsulot uchun mijozni bog'lash
        for line in order.order_line:
            if line.product_id and order.partner_id:
                product = line.product_id.product_tmpl_id
                if order.partner_id not in product.customer_ids:
                    product.customer_ids = [(4, order.partner_id.id)]
        
        return order
