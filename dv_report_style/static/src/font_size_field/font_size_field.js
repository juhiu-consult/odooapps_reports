import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { FloatField, floatField } from "@web/views/fields/float/float_field";

/** Float field showing the default size as a hint, instead of 0.0, when no size is set. */
export class FontSizeField extends FloatField {
    static template = "dv_report_style.FontSizeField";
    static props = { ...FloatField.props, placeholder: { type: String, optional: true } };

    get formattedValue() {
        return this.value ? super.formattedValue : "";
    }

    get hint() {
        return this.props.placeholder || _t("Default");
    }
}

registry.category("fields").add("dv_font_size", {
    ...floatField,
    component: FontSizeField,
    extractProps: (fieldInfo, dynamicInfo) => ({
        ...floatField.extractProps(fieldInfo, dynamicInfo),
        placeholder: fieldInfo.placeholder,
    }),
});
