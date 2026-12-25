# Part of Odoo.
# See LICENSE file for full copyright & licensing details.

{
    "name": "Report Font & Layout Settings",
    "version": "19.0.1.6.0",
    "category": "Technical",
    "summary": "Set the font, font sizes, header space and block positions of each PDF report without code",
    "author": "ERP Solution Architecture",
    "support": "upadhyayjuhi93@gmail.com",
    "license": "OPL-1",
    "depends": ["base_setup"],
    "data": [
        "security/ir.model.access.csv",
        "views/report_style_views.xml",
        "views/base_document_layout_views.xml",
        "views/res_config_settings_views.xml",
        "views/report_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "dv_report_style/static/src/font_size_field/*",
            "dv_report_style/static/src/report_preview/*",
        ],
    },
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
