{
    'name': 'Mahsulotlar Sinxronizatsiyasi',
    'version': '18.0.1.0.0',
    'category': 'Sales',
    'summary': 'Boshqa Odoo tizimidan mahsulotlarni sinxronlashtirish',
    'description': """
        Ushbu modul boshqa Odoo tizimidan mahsulotlarni sinxronlashtiradi.
        - Tashqi Odoo bilan XML-RPC orqali ulanish
        - Har 5 daqiqada mahsulotlarni sinxronlashtirish
        - Sinxronizatsiya holatini kuzatish
        - Mijozlar bilan bog'lash
    """,
    'author': 'Shohjahon Obruyev',
    'depends': ['base', 'product', 'sale_management', 'stock'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'views/product_sync_config_views.xml',
        'views/product_template_views.xml',
        'views/res_config_settings_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}