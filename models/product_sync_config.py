import xmlrpc.client
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ProductSyncConfig(models.Model):
    _name = 'product.sync.config'
    _description = 'Mahsulot Sinxronizatsiya Sozlamalari'

    name = fields.Char(string='Konfiguratsiya nomi', required=True)
    source_url = fields.Char(string='Manba Odoo URL', required=True, 
                             help='Misol: https://source.odoo.com')
    source_db = fields.Char(string='Manba Ma\'lumotlar bazasi', required=True)
    source_username = fields.Char(string='Manba Foydalanuvchi', required=True)
    source_password = fields.Char(string='Manba Parol', required=True)
    active = fields.Boolean(string='Faol', default=True)
    last_sync_date = fields.Datetime(string='Oxirgi sinxronizatsiya sanasi', readonly=True)
    sync_status = fields.Text(string='Oxirgi sinxronizatsiya holati', readonly=True)
    sync_sales = fields.Boolean(string='Sotuvlarni sinxronlashtirish', default=True,
                                help='Mahsulotlar bilan birga sotuvlarni ham sinxronlashtirish')

    def test_connection(self):
        """Manba Odoo tizimiga ulanishni tekshirish"""
        self.ensure_one()
        try:
            common = xmlrpc.client.ServerProxy(f'{self.source_url}/xmlrpc/2/common')
            uid = common.authenticate(self.source_db, self.source_username, 
                                     self.source_password, {})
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

    def sync_products(self):
        """Manba Odoo tizimidan mahsulotlarni sinxronlashtirish"""
        self.ensure_one()
        
        if not self.active:
            _logger.info('Sinxronizatsiya konfiguratsiyasi %s faol emas', self.name)
            return
        
        try:
            # Manba Odoo ga ulanish
            common = xmlrpc.client.ServerProxy(f'{self.source_url}/xmlrpc/2/common')
            uid = common.authenticate(self.source_db, self.source_username, 
                                     self.source_password, {})
            
            if not uid:
                raise UserError('Autentifikatsiya muvaffaqiyatsiz')
            
            models_proxy = xmlrpc.client.ServerProxy(f'{self.source_url}/xmlrpc/2/object')
            
            # Sinxronlashtirish uchun maydonlar
            fields_to_read = [
                'name', 'default_code', 'type', 'categ_id', 'list_price',
                'standard_price', 'uom_id', 'uom_po_id', 'description',
                'description_sale', 'description_purchase', 'weight',
                'volume', 'sale_ok', 'purchase_ok', 'active', 'barcode',
                'image_1920'  # Mahsulot rasmini qo'shdik
            ]
            
            # Manbadan mahsulotlarni qidirish
            product_ids = models_proxy.execute_kw(
                self.source_db, uid, self.source_password,
                'product.template', 'search', [[]]
            )
            
            if not product_ids:
                status_msg = f'Sinxronizatsiya tugallandi: {fields.Datetime.now()}\nSinxronlashtirish uchun mahsulotlar topilmadi.'
                self.write({
                    'last_sync_date': fields.Datetime.now(),
                    'sync_status': status_msg
                })
                _logger.info('Sinxronlashtirish uchun mahsulotlar topilmadi')
                return
            
            # Mahsulot ma'lumotlarini o'qish
            products = models_proxy.execute_kw(
                self.source_db, uid, self.source_password,
                'product.template', 'read', [product_ids], {'fields': fields_to_read}
            )
            
            synced_count = 0
            updated_count = 0
            error_count = 0
            
            for product_data in products:
                try:
                    # Mahsulot qiymatlarini tayyorlash
                    vals = self._prepare_product_values(product_data)
                    
                    # Mahsulot mavjudligini tekshirish (sync_ref bo'yicha)
                    existing_product = self.env['product.template'].search([
                        ('sync_ref', '=', str(product_data['id']))
                    ], limit=1)
                    
                    if existing_product:
                        # Mavjud mahsulotni yangilash
                        existing_product.write(vals)
                        updated_count += 1
                        
                        # Rasmlarni yangilash
                        self._sync_product_images(models_proxy, uid, product_data['id'], existing_product)
                        
                    else:
                        # Barcode bo'yicha dublikatni tekshirish
                        if product_data.get('barcode'):
                            duplicate = self.env['product.template'].search([
                                ('barcode', '=', product_data['barcode'])
                            ], limit=1)
                            if duplicate:
                                duplicate.write({
                                    'sync_ref': str(product_data['id']),
                                    **vals
                                })
                                updated_count += 1
                                
                                # Rasmlarni yangilash
                                self._sync_product_images(models_proxy, uid, product_data['id'], duplicate)
                                continue
                        
                        # Yangi mahsulot yaratish
                        vals['sync_ref'] = str(product_data['id'])
                        new_product = self.env['product.template'].create(vals)
                        synced_count += 1
                        
                        # Qo'shimcha rasmlarni sinxronlashtirish
                        self._sync_product_images(models_proxy, uid, product_data['id'], new_product)
                        
                        # Agar sotuvlarni sinxronlashtirish kerak bo'lsa
                        if self.sync_sales:
                            self._sync_product_sales(models_proxy, uid, product_data['id'], new_product)
                        
                except Exception as e:
                    _logger.error('Mahsulotni sinxronlashtirish xatosi %s: %s', 
                                product_data.get('name', 'Noma\'lum'), str(e))
                    error_count += 1
            
            # Sinxronizatsiya holatini yangilash
            status_msg = f"""Sinxronizatsiya tugallandi: {fields.Datetime.now()}
- Yangi mahsulotlar: {synced_count}
- Yangilangan mahsulotlar: {updated_count}
- Xatolar: {error_count}
- Jami qayta ishlangan: {len(products)}"""
            
            self.write({
                'last_sync_date': fields.Datetime.now(),
                'sync_status': status_msg
            })
            
            _logger.info('Mahsulot sinxronizatsiyasi tugallandi: %s yangi, %s yangilangan, %s xato',
                        synced_count, updated_count, error_count)
            
        except Exception as e:
            error_msg = f'Sinxronizatsiya xatosi: {fields.Datetime.now()}: {str(e)}'
            self.write({'sync_status': error_msg})
            _logger.error('Mahsulot sinxronizatsiyasi xatosi: %s', str(e))
            raise

    def _prepare_product_values(self, product_data):
        """Mahsulot yaratish/yangilash uchun qiymatlarni tayyorlash"""
        vals = {
            'name': product_data.get('name', ''),
            'default_code': product_data.get('default_code', False),
            'type': product_data.get('type', 'consu'),
            'list_price': product_data.get('list_price', 0.0),
            'standard_price': product_data.get('standard_price', 0.0),
            'description': product_data.get('description', False),
            'description_sale': product_data.get('description_sale', False),
            'description_purchase': product_data.get('description_purchase', False),
            'weight': product_data.get('weight', 0.0),
            'volume': product_data.get('volume', 0.0),
            'sale_ok': product_data.get('sale_ok', True),
            'purchase_ok': product_data.get('purchase_ok', True),
            'active': product_data.get('active', True),
            'barcode': product_data.get('barcode', False),
        }
        
        # Rasmni yuklash
        if product_data.get('image_1920'):
            vals['image_1920'] = product_data['image_1920']
        
        # Kategoriyani qayta ishlash
        if product_data.get('categ_id'):
            categ_name = product_data['categ_id'][1] if isinstance(product_data['categ_id'], (list, tuple)) else product_data['categ_id']
            category = self.env['product.category'].search([
                ('name', '=', categ_name)
            ], limit=1)
            
            if not category:
                category = self.env['product.category'].create({'name': categ_name})
            
            vals['categ_id'] = category.id
        
        # O'lchov birligini qayta ishlash
        if product_data.get('uom_id'):
            uom_name = product_data['uom_id'][1] if isinstance(product_data['uom_id'], (list, tuple)) else product_data['uom_id']
            uom = self.env['uom.uom'].search([
                ('name', '=', uom_name)
            ], limit=1)
            if uom:
                vals['uom_id'] = uom.id
                vals['uom_po_id'] = uom.id
        
        return vals

    def _sync_product_sales(self, models_proxy, uid, source_product_id, local_product):
        """Mahsulot uchun sotuvlarni sinxronlashtirish va mijozlar bilan bog'lash"""
        try:
            # Manbadan sotuvlarni qidirish
            sale_line_ids = models_proxy.execute_kw(
                self.source_db, uid, self.source_password,
                'sale.order.line', 'search', [[('product_id', '=', source_product_id)]]
            )
            
            if not sale_line_ids:
                return
            
            # Sotuv qatori ma'lumotlarini o'qish
            sale_lines = models_proxy.execute_kw(
                self.source_db, uid, self.source_password,
                'sale.order.line', 'read', [sale_line_ids], 
                {'fields': ['order_id', 'product_uom_qty', 'price_unit']}
            )
            
            for line in sale_lines:
                if not line.get('order_id'):
                    continue
                
                # Sotuv buyurtmasini olish
                order_data = models_proxy.execute_kw(
                    self.source_db, uid, self.source_password,
                    'sale.order', 'read', [[line['order_id'][0]]],
                    {'fields': ['partner_id', 'name', 'date_order', 'state']}
                )
                
                if not order_data or not order_data[0].get('partner_id'):
                    continue
                
                order_info = order_data[0]
                partner_id = order_info['partner_id'][0]
                
                # Mijozni topish (sync_ref bo'yicha)
                partner = self.env['res.partner'].search([
                    ('sync_ref', '=', str(partner_id))
                ], limit=1)
                
                if partner:
                    # Mahsulotga mijozni bog'lash (through m2m field)
                    if hasattr(local_product, 'customer_ids'):
                        if partner not in local_product.customer_ids:
                            local_product.customer_ids = [(4, partner.id)]
                    
                    _logger.info('Mahsulot %s mijozga bog\'landi: %s', 
                               local_product.name, partner.name)
                
        except Exception as e:
            _logger.error('Sotuvlarni sinxronlashtirish xatosi: %s', str(e))

    @api.model
    def cron_sync_products(self):
        """Barcha faol konfiguratsiyalardan mahsulotlarni sinxronlashtirish uchun cron"""
        # Sozlamalarda sinxronizatsiya yoqilganligini tekshirish
        ICP = self.env['ir.config_parameter'].sudo()
        sync_enabled = ICP.get_param('product_sync.enabled', 'False') == 'True'
        
        if not sync_enabled:
            _logger.info('Mahsulot sinxronizatsiyasi sozlamalarda o\'chirilgan')
            return
        
        # Sozlamalarga asoslangan konfiguratsiya
        config = self.search([('name', '=', 'Sozlamalar Sinxronizatsiya Konfiguratsiyasi')], limit=1)
        if config and config.active:
            try:
                config.sync_products()
            except Exception as e:
                _logger.error('Sozlamalar sinxronizatsiyasi xatosi: %s', str(e))
        
        # Boshqa faol konfiguratsiyalarni sinxronlashtirish
        configs = self.search([('active', '=', True), ('name', '!=', 'Sozlamalar Sinxronizatsiya Konfiguratsiyasi')])
        for config in configs:
            try:
                config.sync_products()
            except Exception as e:
                _logger.error('Konfiguratsiya %s uchun sinxronizatsiya xatosi: %s', 
                            config.name, str(e))
