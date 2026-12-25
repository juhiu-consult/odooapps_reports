import { Component, onWillUnmount, status, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { loadPDFJSAssets } from "@web/core/utils/pdfjs";
import { useService } from "@web/core/utils/hooks";
import { useRecordObserver } from "@web/model/relational_model/utils";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const STYLE_FIELDS = [
    "font_family",
    "body_font_size",
    "title_font_size",
    "table_font_size",
    "header_font_size",
    "footer_font_size",
    "custom_space",
    "header_offset",
    "header_space",
    "footer_space",
];
const BLOCK_FIELDS = [
    "block",
    "selector",
    "move_x",
    "move_y",
    "space_above",
    "space_below",
    "width",
    "align",
    "font_size",
    "hidden",
];
const DELAY = 600;
const MAX_PAGES = 5;

/** Shows the real PDF of the report next to the form, including unsaved changes. */
export class ReportStylePreview extends Component {
    static template = "dv_report_style.ReportStylePreview";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.pagesRef = useRef("pages");
        this.state = useState({ loading: false, error: "", guides: false, empty: true, more: 0 });
        this.lastKey = null;
        this.requestId = 0;
        useRecordObserver((record) => {
            // Read the values here, so that the observer is called when they change.
            this.values = this.getValues(record);
            this.schedule();
        });
        onWillUnmount(() => {
            browser.clearTimeout(this.timer);
            this.requestId++;
        });
    }

    getValues(record) {
        const pick = (data, names) => Object.fromEntries(names.map((name) => [name, data[name]]));
        const { report_id, company_id, preview_res_id, block_ids } = record.data;
        return {
            ...pick(record.data, STYLE_FIELDS),
            report_id: report_id ? report_id.id : false,
            company_id: company_id ? company_id.id : false,
            preview_res_id: preview_res_id ? preview_res_id.resId : false,
            block_ids: block_ids.records
                .map((block) => pick(block.data, BLOCK_FIELDS))
                .filter((block) => block.block && (block.block !== "custom" || block.selector))
                .map((block) => [0, 0, block]),
        };
    }

    schedule() {
        browser.clearTimeout(this.timer);
        this.timer = browser.setTimeout(() => this.refresh(), DELAY);
    }

    onToggleGuides(ev) {
        this.state.guides = ev.target.checked;
        this.refresh();
    }

    /**
     * Only one preview is generated at a time: wkhtmltopdf calls the server back to load
     * its assets, so parallel previews could occupy all the workers and block each other.
     */
    async refresh() {
        if (this.running) {
            this.pending = true;
            return;
        }
        this.running = true;
        try {
            do {
                this.pending = false;
                await this.updatePreview();
            } while (this.pending && status(this) !== "destroyed");
        } finally {
            this.running = false;
        }
    }

    async updatePreview() {
        const values = this.values;
        const key = JSON.stringify([values, this.state.guides]);
        if (key === this.lastKey) {
            return;
        }
        this.lastKey = key;
        const requestId = ++this.requestId;
        this.state.error = "";
        if (!values.report_id) {
            this.pagesRef.el?.replaceChildren();
            Object.assign(this.state, { loading: false, empty: true, more: 0 });
            return;
        }
        this.state.loading = true;
        try {
            const [content] = await Promise.all([
                this.orm.silent.call("dv.report.style", "get_preview_pdf", [
                    values,
                    this.state.guides,
                ]),
                loadPDFJSAssets(),
            ]);
            if (requestId === this.requestId) {
                await this.showPdf(content, requestId);
            }
        } catch (error) {
            if (requestId === this.requestId) {
                this.lastKey = null;
                this.state.error = error.data?.message || _t("The preview could not be generated.");
            }
        } finally {
            if (requestId === this.requestId) {
                this.state.loading = false;
            }
        }
    }

    async showPdf(content, requestId) {
        const pdf = await globalThis.pdfjsLib.getDocument({ data: atob(content) }).promise;
        try {
            const canvases = [];
            const width = (this.pagesRef.el?.clientWidth || 600) * (browser.devicePixelRatio || 1);
            for (let number = 1; number <= Math.min(pdf.numPages, MAX_PAGES); number++) {
                const page = await pdf.getPage(number);
                const scale = width / page.getViewport({ scale: 1 }).width;
                const viewport = page.getViewport({ scale });
                const canvas = document.createElement("canvas");
                canvas.className = "d-block w-100 mb-3 border bg-white shadow-sm";
                canvas.width = viewport.width;
                canvas.height = viewport.height;
                await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
                canvases.push(canvas);
            }
            if (requestId === this.requestId && this.pagesRef.el) {
                this.pagesRef.el.replaceChildren(...canvases);
                this.state.empty = false;
                this.state.more = Math.max(pdf.numPages - MAX_PAGES, 0);
            }
        } finally {
            pdf.destroy();
        }
    }
}

registry.category("view_widgets").add("dv_report_style_preview", {
    component: ReportStylePreview,
});
