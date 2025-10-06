from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Mahsulot sinxronizatsiya sozlamalari
    product_sync_enabled = fields.Boolean(
        string='Mahsulot sinxronizatsiyasini yoqish',
        config_parameter='product_sync.enabled',
        default=False
    )
    product_sync_interval = fields.Integer(
        string='Sinxronizatsiya intervali (daqiqa)',
        config_parameter='product_sync.interval',
        default=5,
        help='Qancha vaqt oralig\'ida sinxronlashtirish (daqiqada)'
    )
    product_sync_url = fields.Char(
        string='Manba Odoo URL',
        config_parameter='product_sync.source_url',
        help='Misol: https://source.odoo.com'
    )
    product_sync_db = fields.Char(
        string='Manba Ma\'lumotlar bazasi',
        config_parameter='product_sync.source_db'
    )
    product_sync_username = fields.Char(
        string='Manba Foydalanuvchi',
        config_parameter='product_sync.source_username'
    )
    product_sync_password = fields.Char(
        string='Manba Parol',
        config_parameter='product_sync.source_password'
    )
    product_sync_sales = fields.Boolean(
        string='Sotuvlarni sinxronlashtirish',
        config_parameter='product_sync.sync_sales',
        default=True,
        help='Mahsulotlar bilan birga sotuvlarni ham sinxronlashtirish'
    )
    product_sync_images = fields.Boolean(
        string='Rasmlarni sinxronlashtirish',
        config_parameter='product_sync.sync_images',
        default=True,
        help='Mahsulot rasmlarini sinxronlashtirish (asosiy va qo\'shimcha rasmlar)'
    )

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        self._update_product_cron_interval()

    def _update_product_cron_interval(self):
        """Cron ish intervalini sozlamalarga asosan yangilash"""
        cron = self.env.ref('product_sync.ir_cron_sync_products', raise_if_not_found=False)
        if cron:
            interval = self.product_sync_interval or 5
            cron.write({
                'interval_number': interval,
                'active': self.product_sync_enabled
            })

    def action_test_product_connection(self):
        """Manba Odoo tizimiga ulanishni tekshirish"""
        import xmlrpc.client
        from odoo.exceptions import UserError
        
        try:
            if not all([self.product_sync_url, self.product_sync_db, 
                       self.product_sync_username, self.product_sync_password]):
                raise UserError('Iltimos, barcha ulanish maydonlarini to\'ldiring')
            
            common = xmlrpc.client.ServerProxy(f'{self.product_sync_url}/xmlrpc/2/common')
            uid = common.authenticate(
                self.product_sync_db, 
                self.product_sync_username,
                self.product_sync_password, 
                {}
            )
            
            if uid:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Ulanish muvaffaqiyatli',
                        'message': 'Manba Odoo tizimiga muvaffaqiyatli ulandi',
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise UserError('Autentifikatsiya muvaffaqiyatsiz. Iltimos, ma\'lumotlarni tekshiring.')
        except Exception as e:
            raise UserError(f'Ulanish xatosi: {str(e)}')

    def action_sync_products_now(self):
        """Darhol sinxronizatsiyani ishga tushirish"""
        from odoo.exceptions import UserError
        
        if not self.product_sync_enabled:
            raise UserError('Iltimos, avval Mahsulot sinxronizatsiyasini yoqing')
        
        # Sozlamalardan sinxronizatsiya konfiguratsiyasini olish yoki yaratish
        SyncConfig = self.env['product.sync.config']
        config = SyncConfig.search([('name', '=', 'Sozlamalar Sinxronizatsiya Konfiguratsiyasi')], limit=1)
        
        if not config:
            config = SyncConfig.create({
                'name': 'Sozlamalar Sinxronizatsiya Konfiguratsiyasi',
                'source_url': self.product_sync_url,
                'source_db': self.product_sync_db,
                'source_username': self.product_sync_username,
                'source_password': self.product_sync_password,
                'active': True,
                'sync_sales': self.product_sync_sales,
            })
        else:
            config.write({
                'source_url': self.product_sync_url,
                'source_db': self.product_sync_db,
                'source_username': self.product_sync_username,
                'source_password': self.product_sync_password,
                'sync_sales': self.product_sync_sales,
            })
        
        # Sinxronizatsiyani ishga tushirish
        config.sync_products()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Sinxronizatsiya tugallandi',
                'message': 'Mahsulot sinxronizatsiyasi tugallandi',
                'type': 'success',
                'sticky': False,
            }
        }