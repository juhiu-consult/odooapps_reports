# Part of Odoo.
# See LICENSE file for full copyright & licensing details.

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    report_font_size = fields.Float(
        "Report Font Size (pt)", digits=(4, 1),
        help="Size of the text of the documents printed with the company header. Titles are twice as big. "
             "The sizes set in Report Styles for a report have priority.")

    @api.constrains('report_font_size')
    def _check_report_font_size(self):
        for company in self:
            if company.report_font_size and not 4 <= company.report_font_size <= 36:
                raise ValidationError(self.env._("The font size must be between 4 and 36 pt (empty keeps the default)."))
