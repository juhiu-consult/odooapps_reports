# Part of Odoo.
# See LICENSE file for full copyright & licensing details.

import base64
import json
import re
from urllib.parse import urlencode

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval

# CSS selectors of the blocks shared by the standard Odoo layouts and reports.
BLOCK_SELECTORS = {
    'logo': ['.header img'],
    'tagline': ['.header .o_company_tagline'],
    'company_address': ['.header [name="company_address"]'],
    'address': ['.article .address [name="address"]'],
    'information_block': ['.article .address [name="information_block"]'],
    'title': ['.article h2', '.header h2'],
    'informations': ['.article #informations'],
    'table': ['.article table.o_main_table', '.article .page > table'],
    'total': ['.article #total'],
    'signature': ['.article [name="signature"]'],
    'page': ['.article .page'],
    'footer': ['.footer .o_footer_content'],
}

# The selector ends up in a <style> tag: only allow what a selector needs.
SELECTOR_RE = re.compile(r'^[\w\s.#\-\[\]="\':(),>+~*]+$')


# Text size of the Odoo report stylesheet (1rem), in CSS points. The titles are twice as big.
DEFAULT_TEXT_SIZE = 12
TITLE_RATIO = 2


class DvReportStyle(models.Model):
    _name = 'dv.report.style'
    _description = "Report Font & Layout"
    _order = 'report_id, company_id, id'
    _rec_name = 'report_id'

    active = fields.Boolean(default=True)
    report_id = fields.Many2one(
        'ir.actions.report', string="Report", required=True, index=True, ondelete='cascade',
        domain=[('report_type', 'in', ('qweb-pdf', 'qweb-html'))])
    report_model = fields.Char(related='report_id.model', string="Report Model")
    company_id = fields.Many2one(
        'res.company', string="Company",
        help="Leave empty to use this style for every company that has no style of its own.")

    font_family = fields.Selection(
        selection='_selection_font_family', string="Font",
        help="Leave empty to keep the font of the company document layout.")
    body_font_size = fields.Float("Body Size (pt)", digits=(4, 1))
    title_font_size = fields.Float("Title Size (pt)", digits=(4, 1))
    table_font_size = fields.Float("Table Size (pt)", digits=(4, 1))
    header_font_size = fields.Float("Header Size (pt)", digits=(4, 1))
    footer_font_size = fields.Float("Footer Size (pt)", digits=(4, 1))

    default_body_hint = fields.Char(compute='_compute_default_hints')
    default_title_hint = fields.Char(compute='_compute_default_hints')
    default_table_hint = fields.Char(compute='_compute_default_hints')
    default_header_hint = fields.Char(compute='_compute_default_hints')
    default_footer_hint = fields.Char(compute='_compute_default_hints')

    custom_space = fields.Boolean(
        "Adjust Header & Footer Space",
        help="Use this when the header or footer overlaps the content of the document.")
    header_offset = fields.Float(
        "Header Starts At (mm)", digits=(5, 1), help="Distance between the top of the paper and the header.")
    header_space = fields.Float(
        "Content Starts At (mm)", digits=(5, 1),
        help="Distance between the top of the paper and the content. "
             "Increase it when the header overlaps the content.")
    footer_space = fields.Float(
        "Space for Footer (mm)", digits=(5, 1),
        help="Height kept free at the bottom of each page. "
             "Increase it when the footer overlaps the content.")

    block_ids = fields.One2many('dv.report.style.block', 'style_id', string="Blocks", copy=True)
    preview_res_id = fields.Many2oneReference(
        "Preview Document", model_field='report_model', copy=False,
        help="Document used by the preview. The most recent one is used when empty.")

    @api.model
    def _selection_font_family(self):
        return self.env['res.company']._fields['font']._description_selection(self.env)

    @api.depends('report_id', 'company_id', 'body_font_size')
    def _compute_default_hints(self):
        """ Sizes printed when the style does not set any, shown in place of 0. """
        for style in self:
            company = (style.company_id or self.env.company).sudo()
            text = title = False
            if style.report_id:
                paperformat = style.report_id.sudo().with_company(company).get_paperformat()
                text, title = self._get_default_sizes(paperformat, company.report_font_size)
            style.default_body_hint = style.default_header_hint = style.default_footer_hint = \
                self._format_size_hint(text)
            style.default_title_hint = self._format_size_hint(title)
            # The table follows the size of the body.
            style.default_table_hint = self._format_size_hint(style.body_font_size or text)

    @api.model
    def _get_default_sizes(self, paperformat, company_size=0):
        """ Return the printed sizes of the text and of the title, without report style. """
        if company_size:
            return company_size, company_size * TITLE_RATIO
        size = DEFAULT_TEXT_SIZE / self._get_pdf_scale(paperformat)
        return round(size), round(size * TITLE_RATIO)

    @api.model
    def _format_size_hint(self, size):
        if not size:
            return self.env._("Default")
        return self.env._("Default (%(size)s pt)", size=f'{round(size, 1):g}')

    # ------------------------------------------------------------
    # Constraints / onchange / CRUD
    # ------------------------------------------------------------

    @api.constrains('report_id', 'company_id', 'active')
    def _check_unique_report(self):
        for style in self.filtered('active'):
            if self.search_count([
                ('id', '!=', style.id),
                ('report_id', '=', style.report_id.id),
                ('company_id', '=', style.company_id.id),
            ], limit=1):
                raise ValidationError(self.env._(
                    "There is already a style for “%(report)s” and this company.",
                    report=style.report_id.name))

    @api.constrains('body_font_size', 'title_font_size', 'table_font_size', 'header_font_size', 'footer_font_size')
    def _check_font_sizes(self):
        for style in self:
            for fname in ('body_font_size', 'title_font_size', 'table_font_size',
                          'header_font_size', 'footer_font_size'):
                if style[fname] and not 4 <= style[fname] <= 72:
                    raise ValidationError(self.env._("Font sizes must be between 4 and 72 pt (empty keeps the default)."))

    @api.constrains('custom_space', 'header_offset', 'header_space', 'footer_space')
    def _check_space(self):
        for style in self.filtered('custom_space'):
            if not 0 <= style.header_offset <= style.header_space <= 200 or not 0 <= style.footer_space <= 100:
                raise ValidationError(self.env._(
                    "The content must start below the header, at most 200 mm from the top, "
                    "and the footer can use at most 100 mm."))

    @api.onchange('custom_space', 'report_id')
    def _onchange_custom_space(self):
        """ Start from the values the report uses today. """
        if self.custom_space and self.report_id and not self.header_space:
            paperformat = self.report_id.sudo().get_paperformat()
            self.header_space = paperformat.margin_top
            self.header_offset = max(paperformat.margin_top - paperformat.header_spacing, 0)
            self.footer_space = paperformat.margin_bottom

    @api.onchange('report_id')
    def _onchange_report_id(self):
        self.preview_res_id = False

    def copy_data(self, default=None):
        # Only one active style per report and company: the copy starts archived.
        return [dict(vals, active=(default or {}).get('active', False)) for vals in super().copy_data(default)]

    # ------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------

    @api.model
    def _get_document_company(self, report, res_ids=None):
        """ Company of the printed documents, or the current one when they have several. """
        if res_ids and report.model in self.env and 'company_id' in self.env[report.model]._fields:
            companies = self.env[report.model].sudo().browse(res_ids).exists().company_id
            if len(companies) == 1 and companies._name == 'res.company':
                return companies
        return self.env.company

    @api.model
    def _get_for_report(self, report, res_ids=None):
        """ Return the style (sudo) of the report, the one of the company first. """
        company = self._get_document_company(report, res_ids)
        styles = self.sudo().search([
            ('report_id', '=', report.id),
            ('company_id', 'in', (company.id, False)),
        ])
        return styles.filtered('company_id')[:1] or styles[:1]

    @api.model
    def _get_pdf_scale(self, paperformat):
        """ wkhtmltopdf does not print CSS units at their real size: the result depends on
        the DPI, and smart shrinking reduces it by 20%. Return the factor to apply to the
        CSS sizes so that the values of the style are the ones measured on paper.
        """
        printed_ratio = 95.25 / (paperformat.dpi or 96)
        if not paperformat.disable_shrinking:
            printed_ratio *= 0.8
        return 1 / printed_ratio

    def _get_css(self, scale=1.0, company_size=0):
        """ Return the CSS of the style of a report, which can be empty.

        :param scale: factor to apply to the sizes, see `_get_pdf_scale`
        :param company_size: font size of the company, used when the style does not set one
        """
        rules = []
        if self.font_family:
            rules.append(f".header, .article, .footer {{ font-family: '{self.font_family}' !important; }}")
        for size, default, selectors in (
            (self.header_font_size, company_size, ['.header']),
            (self.body_font_size, company_size, ['.article']),
            (self.footer_font_size, company_size, ['.footer']),
            (self.title_font_size, company_size * TITLE_RATIO, BLOCK_SELECTORS['title']),
            # Without its own size, the table follows the body.
            (self.table_font_size, 0, [
                f'{selector}{cell}' for selector in BLOCK_SELECTORS['table'] for cell in ('', ' th', ' td')]),
        ):
            if not size and default:
                # Only the documents with the company header: not the labels, badges...
                selectors = [re.sub(r'^\.(header|article|footer)', r'\g<0>[class*="o_company_"]', selector)
                             for selector in selectors]
            if size or default:
                rules.append(f"{', '.join(selectors)} {{ font-size: {(size or default) * scale:.2f}pt !important; }}")
        rules.extend(filter(None, (block._get_css(scale) for block in self.block_ids)))
        return '\n'.join(rules)

    def _get_body_css(self):
        """ CSS for the content of the PDF only: it would hide the header and the footer. """
        self.ensure_one()
        if any(block.move_x > 0 for block in self.block_ids):
            # A block going over the right side would make wkhtmltopdf shrink the whole page.
            return 'html { overflow: hidden !important; } body { height: auto !important; }'
        return ''

    def _get_paperformat_args(self):
        self.ensure_one()
        if not self.custom_space:
            return {}
        return {
            'data-report-margin-top': self.header_space,
            'data-report-header-spacing': self.header_space - self.header_offset,
            'data-report-margin-bottom': self.footer_space,
        }

    @api.model
    def _get_guides_css(self):
        """ Outline every known block with its name, to help choosing the one to move. """
        rules = []
        for key, label in self.env['dv.report.style.block']._fields['block']._description_selection(self.env):
            selectors = BLOCK_SELECTORS.get(key)
            if not selectors:
                continue
            label = re.sub(r'["\\<>\n]', '', label)
            before = ', '.join(f'{selector}:before' for selector in selectors)
            rules.append(f"{', '.join(selectors)} {{ outline: 1px dashed #d6336c; position: relative; }}")
            rules.append(
                f'{before} {{ content: "{label}"; position: absolute; top: -9px; right: 0; z-index: 99; '
                'padding: 0 3px; font-size: 9px; line-height: 11px; font-weight: normal; '
                'color: #fff; background: #d6336c; }')
        return '\n'.join(rules)

    # ------------------------------------------------------------
    # Preview
    # ------------------------------------------------------------

    @api.model
    def get_preview_pdf(self, values, show_guides=False):
        """ Return the PDF (base64) of the values of the form, which may not be saved yet. """
        self.browse().check_access('write')
        style = self.new(values)
        style._check_font_sizes()
        style._check_space()
        style.block_ids._check_selector()
        style.block_ids._check_values()
        record = style._get_preview_record()
        content, _type = self.env['ir.actions.report'].with_context(
            report_pdf_no_attachment=True,
            dv_report_style_preview=style,
            dv_report_style_guides=show_guides,
        )._render_qweb_pdf(style.report_id.id, record.ids)
        return base64.b64encode(content).decode()

    def _get_preview_record(self):
        self.ensure_one()
        report = self.report_id
        if not report:
            raise UserError(self.env._("Choose a report to preview."))
        if report.model not in self.env:
            raise UserError(self.env._("This report cannot be previewed here. Print it from its own menu."))
        Model = self.env[report.model]
        record = Model.browse(self.preview_res_id or []).exists()
        if not record:
            domain = safe_eval(report.domain, {'uid': self.env.uid}) if report.domain else []
            if self.company_id and 'company_id' in Model._fields:
                domain = list(domain) + [('company_id', '=', self.company_id.id)]
            if 'move_type' in Model._fields:
                # Journal entries cannot be printed as invoices.
                domain = list(domain) + [('move_type', '!=', 'entry')]
            record = Model.search(domain, order='id desc', limit=1)
        if not record:
            raise UserError(self.env._("There is no document to preview. Create one first."))
        return record

    def action_preview(self):
        self.ensure_one()
        report = self.report_id
        record = self._get_preview_record()
        context = {
            'report_pdf_no_attachment': True,
            'dv_report_style_id': self.id,
            'dv_report_style_guides': bool(self.env.context.get('show_guides')),
        }
        return {
            'type': 'ir.actions.act_url',
            'url': f"/report/pdf/{report.report_name}/{record.id}?{urlencode({'context': json.dumps(context)})}",
            'target': 'new',
        }


class DvReportStyleBlock(models.Model):
    _name = 'dv.report.style.block'
    _description = "Report Block Position"
    _order = 'sequence, id'

    style_id = fields.Many2one('dv.report.style', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    block = fields.Selection([
        ('logo', "Company Logo"),
        ('tagline', "Company Tagline"),
        ('company_address', "Company Address"),
        ('address', "Customer Address"),
        ('information_block', "Second Address"),
        ('title', "Document Title"),
        ('informations', "Dates & References"),
        ('table', "Lines Table"),
        ('total', "Totals"),
        ('signature', "Signature"),
        ('page', "Whole Content"),
        ('footer', "Footer"),
        ('custom', "Other (CSS Selector)"),
    ], required=True)
    selector = fields.Char(
        "CSS Selector", help='Only for "Other". Example: [name="payment_term"] or .my_class')
    move_x = fields.Float(
        "Move Right (mm)", digits=(5, 1), help="Negative values move the block to the left. Other blocks stay in place.")
    move_y = fields.Float(
        "Move Down (mm)", digits=(5, 1), help="Negative values move the block up. Other blocks stay in place.")
    space_above = fields.Float(
        "Space Above (mm)", digits=(5, 1), help="Pushes this block and everything after it down. 0 keeps the default.")
    space_below = fields.Float(
        "Space Below (mm)", digits=(5, 1), help="Pushes everything after this block down. 0 keeps the default.")
    width = fields.Float("Width (%)", digits=(4, 1), help="0 keeps the default.")
    align = fields.Selection([('left', "Left"), ('center', "Center"), ('right', "Right")], string="Text Align")
    font_size = fields.Float("Size (pt)", digits=(4, 1), help="0 keeps the default.")
    hidden = fields.Boolean("Hide")

    @api.constrains('block', 'selector')
    def _check_selector(self):
        for line in self.filtered(lambda b: b.block == 'custom'):
            if not line.selector or not SELECTOR_RE.match(line.selector):
                raise ValidationError(self.env._(
                    "Enter a valid CSS selector for the “Other” block, for example [name=\"payment_term\"]."))

    @api.constrains('width', 'font_size', 'move_x', 'move_y', 'space_above', 'space_below')
    def _check_values(self):
        for line in self:
            if not 0 <= line.width <= 100:
                raise ValidationError(self.env._("The width must be between 0 and 100 %."))
            if line.font_size and not 4 <= line.font_size <= 72:
                raise ValidationError(self.env._("Font sizes must be between 4 and 72 pt (empty keeps the default)."))
            if any(abs(line[fname]) > 300 for fname in ('move_x', 'move_y', 'space_above', 'space_below')):
                raise ValidationError(self.env._("Positions must be between -300 and 300 mm."))

    def _get_css(self, scale=1.0):
        self.ensure_one()
        selectors = [self.selector] if self.block == 'custom' else BLOCK_SELECTORS[self.block]
        rules = []
        if self.hidden:
            rules.append('display: none')
        if self.move_x or self.move_y:
            rules += ['position: relative', f'left: {self.move_x * scale:.2f}mm', f'top: {self.move_y * scale:.2f}mm']
        if self.space_above:
            rules.append(f'margin-top: {self.space_above * scale:.2f}mm')
        if self.space_below:
            rules.append(f'margin-bottom: {self.space_below * scale:.2f}mm')
        if self.width:
            # Bootstrap columns also set max-width and flex-basis.
            rules += [f'{prop}: {self.width:.2f}%' for prop in ('width', 'max-width')] + ['-webkit-box-flex: 0', 'flex: none']
        if self.align:
            rules.append(f'text-align: {self.align}')
        if self.font_size:
            rules.append(f'font-size: {self.font_size * scale:.2f}pt')
        if not rules:
            return ''
        return '%s { %s }' % (', '.join(selectors), ' '.join(f'{rule} !important;' for rule in rules))
