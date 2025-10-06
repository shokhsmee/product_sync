from odoo import models, fields


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    sync_ref = fields.Char(string='Sinxronizatsiya havolasi', 
                           help='Manba tizimdan havola ID',
                           index=True, copy=False)
    customer_ids = fields.Many2many('res.partner', 'product_customer_rel', 
                                    'product_id', 'partner_id',
                                    string='Sotib olgan mijozlar',
                                    help='Ushbu mahsulotni sotib olgan mijozlar')