# Part of Odoo.
# See LICENSE file for full copyright & licensing details.

from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestReportStyle(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.ui.view'].create({
            'type': 'qweb', 'name': 'dv test', 'key': 'dv_report_style.test_doc',
            'arch': '''<t t-name="dv_report_style.test_doc"><t t-call="web.html_container">
                <t t-foreach="docs" t-as="o"><t t-call="web.external_layout">
                    <div class="page"><span t-out="o.name"/></div>
                </t></t></t></t>''',
        })
        cls.report, cls.other_report = cls.env['ir.actions.report'].create([{
            'name': name, 'model': 'res.partner', 'report_type': 'qweb-pdf',
            'report_name': 'dv_report_style.test_doc',
        } for name in ('Styled', 'Other')])
        cls.partner = cls.env['res.partner'].create({'name': 'Styled Partner'})
        cls.style = cls.env['dv.report.style'].create({
            'report_id': cls.report.id, 'font_family': 'Roboto', 'body_font_size': 9,
        })

    def _html(self, report):
        return self.env['ir.actions.report']._render_qweb_html(report, self.partner.ids)[0].decode()

    def test_only_selected_report_is_styled(self):
        self.assertIn("font-family: 'Roboto' !important", self._html(self.report))
        self.assertNotIn("font-family: 'Roboto' !important", self._html(self.other_report))

    def test_pdf_parts_and_space(self):
        self.style.write({'custom_space': True, 'header_offset': 5, 'header_space': 70, 'footer_space': 40})
        report = self.report._dv_with_report_style(self.report, self.partner.ids)
        bodies, _ids, header, footer, args = report._prepare_html(self._html(self.report), 'res.partner')
        for part in (bodies[0], header, footer):
            self.assertIn("font-family: 'Roboto' !important", str(part))
        command = report._build_wkhtmltopdf_args(
            self.report.get_paperformat() or self.env.ref('base.paperformat_euro'), False, args)
        self.assertEqual(command[command.index('--margin-top') + 1], '70.0')
        self.assertEqual(command[command.index('--header-spacing') + 1], '65.0')
        self.assertEqual(command[command.index('--margin-bottom') + 1], '40.0')

    def test_pdf_whatever_the_report_reference(self):
        self.style.write({'custom_space': True, 'header_space': 70, 'footer_space': 40})
        Report = self.env.registry['ir.actions.report']
        for ref in (self.report, self.report.id):
            with patch.object(Report, '_run_wkhtmltopdf', return_value=b'') as run, \
                 patch.object(Report, 'get_wkhtmltopdf_state', return_value='ok'):
                self.env['ir.actions.report']._render_qweb_pdf_prepare_streams(ref, {}, self.partner.ids)
            self.assertIn("font-family: 'Roboto' !important", str(run.call_args.args[0][0]))
            self.assertIn("font-family: 'Roboto' !important", str(run.call_args.kwargs['header']))
            self.assertEqual(run.call_args.kwargs['specific_paperformat_args']['data-report-margin-top'], 70)

    def test_live_preview(self):
        """ The preview uses the values of the form, not the saved ones. """
        Style = self.env['dv.report.style'].with_context(force_report_rendering=True)
        values = {
            'report_id': self.report.id, 'preview_res_id': self.partner.id, 'font_family': 'Oswald',
            'block_ids': [(0, 0, {'block': 'title', 'move_x': 10})],
        }
        Report = self.env.registry['ir.actions.report']
        with patch.object(Report, '_run_wkhtmltopdf', return_value=b'pdf') as run, \
             patch.object(Report, 'get_wkhtmltopdf_state', return_value='ok'):
            self.assertEqual(Style.get_preview_pdf(values), 'cGRm')
            body = str(run.call_args.args[0][0])
            for part in ('header', 'footer'):
                # This rule makes wkhtmltopdf drop the header.
                self.assertNotIn('html { overflow', str(run.call_args.kwargs[part]))
        self.assertIn('html { overflow', body)
        self.assertIn("font-family: 'Oswald' !important", body)
        self.assertNotIn("'Roboto' !important", body)
        self.assertIn('Styled Partner', body)
        self.assertEqual(self.env['dv.report.style'].search_count([('report_id', '=', self.report.id)]), 1)
        with self.assertRaises(ValidationError):
            Style.get_preview_pdf(dict(values, body_font_size=1))

    def test_default_hints(self):
        paperformat = self.env['report.paperformat'].create({'name': 'Test', 'dpi': 90})
        self.report.paperformat_id = paperformat
        style = self.env['dv.report.style'].new({'report_id': self.report.id})
        self.assertEqual(style.default_body_hint, 'Default (10 pt)')
        self.assertEqual(style.default_title_hint, 'Default (20 pt)')
        self.assertEqual(style.default_table_hint, 'Default (10 pt)')
        style.body_font_size = 12
        self.assertEqual(style.default_table_hint, 'Default (12 pt)')
        self.assertEqual(style.default_body_hint, 'Default (10 pt)')

    def test_company_font_size(self):
        self.env.company.report_font_size = 7
        # Report without style: the size of the company, for letterhead documents only
        html = self._html(self.other_report)
        self.assertIn('.article[class*="o_company_"] { font-size: 7.00pt', html)
        self.assertIn('.article[class*="o_company_"] h2, .header[class*="o_company_"] h2 { font-size: 14.00pt', html)
        # Report with a style: its own values first
        html = self._html(self.report)
        self.assertIn('.article { font-size: 9.00pt', html)
        self.assertIn('.footer[class*="o_company_"] { font-size: 7.00pt', html)
        self.assertEqual(self.style.default_footer_hint, 'Default (7 pt)')
        self.assertEqual(self.style.default_title_hint, 'Default (14 pt)')
        self.assertEqual(self.style.default_table_hint, 'Default (9 pt)')
        with self.assertRaises(ValidationError):
            self.env.company.report_font_size = 100

    def test_document_layout(self):
        with Form(self.env['base.document.layout']) as layout:
            layout.report_layout_id = self.env.ref('web.report_layout_standard')
            before = layout.preview
            layout.report_font_size = 8
            self.assertNotEqual(layout.preview, before)
            self.assertIn('.article[class*="o_company_"] { font-size: ', layout.preview)
        self.assertEqual(self.env.company.report_font_size, 8)

    def test_company_style_first(self):
        company_style = self.env['dv.report.style'].create({
            'report_id': self.report.id, 'company_id': self.env.company.id, 'font_family': 'Oswald'})
        Style = self.env['dv.report.style']
        self.assertEqual(Style._get_for_report(self.report), company_style)
        company_style.active = False
        self.assertEqual(Style._get_for_report(self.report), self.style)

    def test_unique_and_copy(self):
        with self.assertRaises(ValidationError):
            self.env['dv.report.style'].create({'report_id': self.report.id})
        self.assertFalse(self.style.copy().active)

    def test_selector_validation(self):
        for selector in (False, 'a { color: red }', '</style><script>', 'x;y'):
            with self.assertRaises(ValidationError):
                self.style.block_ids = [(0, 0, {'block': 'custom', 'selector': selector})]
        self.style.block_ids = [(0, 0, {'block': 'custom', 'selector': '[name="note"] > p', 'move_x': -5})]
        self.assertIn('[name="note"] > p { position: relative !important; left: -5.00mm', self._html(self.report))

    def test_standard_user_can_print(self):
        user = self.env['res.users'].create({
            'name': 'u', 'login': 'dv_style_user', 'group_ids': [(6, 0, self.env.ref('base.group_user').ids)]})
        html = self.env['ir.actions.report'].with_user(user)._render_qweb_html(self.report, user.partner_id.ids)[0]
        self.assertIn(b"font-family: 'Roboto' !important", html)
