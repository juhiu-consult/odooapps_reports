# Part of Odoo.
# See LICENSE file for full copyright & licensing details.

from markupsafe import Markup

from odoo import api, fields, models


class BaseDocumentLayout(models.TransientModel):
    _inherit = 'base.document.layout'

    report_font_size = fields.Float(related='company_id.report_font_size', readonly=False)
    default_font_size_hint = fields.Char(compute='_compute_default_font_size_hint')

    @api.depends('paperformat_id')
    def _compute_default_font_size_hint(self):
        Style = self.env['dv.report.style']
        for wizard in self:
            wizard.default_font_size_hint = Style._format_size_hint(
                Style._get_default_sizes(wizard.paperformat_id)[0])

    @api.depends('report_font_size', 'paperformat_id')
    def _compute_preview(self):
        super()._compute_preview()

    def _get_render_information(self, styles):
        values = super()._get_render_information(styles)
        if self.report_font_size:
            Style = self.env['dv.report.style']
            css = Style._get_css(Style._get_pdf_scale(self.paperformat_id), self.report_font_size)
            values['preview_css'] = Markup('%s\n%s') % (Markup(values['preview_css']), Markup(css))
        return values

    @api.onchange('company_id')
    def _onchange_company_id(self):
        super()._onchange_company_id()
        for wizard in self:
            wizard.report_font_size = wizard.company_id.report_font_size
