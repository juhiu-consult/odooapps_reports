# Part of Odoo.
# See LICENSE file for full copyright & licensing details.

from markupsafe import Markup

from odoo import api, models


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _dv_with_report_style(self, report_ref, res_ids, pdf=False):
        """ Put the style of the report in the context, where the layouts read it. """
        Style = self.env['dv.report.style']
        report = self._get_report(report_ref)
        style = Style
        # Live preview: unsaved style given by `get_preview_pdf`.
        preview = self.env.context.get('dv_report_style_preview')
        if isinstance(preview, models.BaseModel) and preview._name == Style._name:
            style = preview
        # Previewing a given style (possibly archived): administrators only.
        preview_id = self.env.context.get('dv_report_style_id')
        if not style and preview_id and self.env.user.has_group('base.group_system'):
            style = Style.sudo().browse(preview_id).exists().filtered(lambda s: s.report_id == report)
        style = style or Style._get_for_report(report, res_ids)
        company = style.company_id or Style._get_document_company(report, res_ids)
        scale = Style._get_pdf_scale(report.get_paperformat()) if pdf else 1.0
        css = style._get_css(scale, company.sudo().report_font_size)
        if self.env.context.get('dv_report_style_guides'):
            css = f'{Style._get_guides_css()}\n{css}'
        return self.with_context(
            # No "<" can come from the style fields: this cannot close the <style> tag.
            dv_report_css=Markup(css.replace('<', '')),
            dv_report_body_css=Markup(style._get_body_css()) if style else '',
            dv_report_paperformat_args=style._get_paperformat_args() if style else {},
        )

    @api.model
    def _render_qweb_html(self, report_ref, docids, data=None):
        self = self._dv_with_report_style(report_ref, docids)
        return super()._render_qweb_html(report_ref, docids, data=data)

    def _render_qweb_pdf_prepare_streams(self, report_ref, data, res_ids=None):
        self = self._dv_with_report_style(report_ref, res_ids, pdf=True)
        if isinstance(report_ref, models.BaseModel):
            # `_get_report` keeps the context of a record given as reference, and
            # `_prepare_html` is called on it.
            report_ref = report_ref.with_context(
                dv_report_css=self.env.context['dv_report_css'],
                dv_report_body_css=self.env.context['dv_report_body_css'],
                dv_report_paperformat_args=self.env.context['dv_report_paperformat_args'],
            )
        return super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)

    @api.model
    def _build_wkhtmltopdf_args(self, *args, **kwargs):
        command_args = super()._build_wkhtmltopdf_args(*args, **kwargs)
        if self.env.context.get('dv_report_style_preview') and '--javascript-delay' in command_args:
            # The live preview must be quick.
            command_args[command_args.index('--javascript-delay') + 1] = '200'
        return command_args

    def _prepare_html(self, html, report_model=False):
        result = super()._prepare_html(html, report_model=report_model)
        args = self.env.context.get('dv_report_paperformat_args')
        if result and args:
            result[4].update(args)
        return result
