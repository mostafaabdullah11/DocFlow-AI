// Contract v2 extraction reason codes (closed list) and their user-facing text.
//
// Source of truth: REASON_CODES in ai/schemas.py, documented in
// docs/ai/reason-codes.md. Codes are stable identifiers: the UI translates
// them and never parses them. src/utils/reasonCodes.test.ts fails when the
// closed list in ai/schemas.py gains a code that has no text here.

export type ReasonTone = "info" | "warning";

export interface ReasonText {
    label: string;
    tone: ReasonTone;
}

const info = (label: string): ReasonText => ({ label, tone: "info" });
const warning = (label: string): ReasonText => ({ label, tone: "warning" });

export const REASON_TEXT: Readonly<Record<string, ReasonText>> = {
    // How the value was selected
    RULE_SELECTED: info("Chosen by the extraction rules."),
    RANKER_SELECTED: info("Found by the layout model where the rules found nothing."),
    RULE_RANKER_AGREE: info("The rules and the layout model chose the same value."),
    RANKER_DISAGREES: warning("The layout model preferred another value. Review it."),
    RANKER_OVERRIDE: warning("The layout model replaced an unverified rule value."),
    LLM_SUGGESTED: info("Suggested by the optional Gemini service."),
    SOURCES_AGREE: info("The rules and Gemini agreed."),
    FIELD_CONFLICT: warning("Extraction methods disagree. Choose the correct value."),
    CONFLICT_RESOLVED: info("A disagreement was resolved by arithmetic or evidence."),
    CALIBRATED: info("Confidence is calibrated against measured accuracy."),

    // Label evidence
    LABEL_MATCH_NUMBER: info("Next to an invoice-number label."),
    LABEL_MATCH_DATE: info("Next to a date label."),
    LABEL_MATCH_SUPPLIER: info("Next to a supplier label."),
    LABEL_MATCH_CURRENCY: info("Next to a currency label."),
    LABEL_MATCH_SUBTOTAL: info("Next to a subtotal label."),
    LABEL_MATCH_TAX: info("Next to a tax label."),
    LABEL_MATCH_DISCOUNT: info("Next to a discount label."),
    LABEL_MATCH_TOTAL: info("Next to a total label."),
    LABEL_MATCH_PO_REFERENCE: info("Next to a purchase-order label."),
    LABEL_MATCH_AR: info("The matching label is Arabic."),
    LABEL_ABOVE: info("The label is directly above the value."),
    COMPETING_LABEL: warning("The nearest label belongs to another field."),
    NO_LABEL: warning("No label near the value; chosen by position and pattern."),

    // Layout and value pattern
    POSITION_PRIOR: info("In the usual position for this field."),
    FONT_SIZE: info("Printed larger than the surrounding text."),
    RTL_LAYOUT: info("Read from a right-to-left (Arabic) line."),
    PATTERN_MATCH: info("Has the expected format for this field."),
    LEGAL_SUFFIX: info("Ends with a company legal form (e.g. LLC, ش.م.م)."),
    AMOUNT_RANK: info("Its size among the page's amounts fits this field."),
    TAX_RATE_MATCH: info("Equals a standard tax rate of the subtotal."),
    DATE_ORDER: info("Its order among the page's dates fits this field."),
    CURRENCY_NEAR_AMOUNT: info("A currency marker is next to the amount."),
    MULTIPLE_CANDIDATES: warning("Several printed values competed closely."),
    VALUE_NORMALIZED_DIGITS: info("Arabic-Indic digits were converted."),

    // Arithmetic
    ARITHMETIC_CONSISTENT: info("The amounts add up."),
    ARITHMETIC_MISMATCH: warning("The amounts do not add up. Review all amounts."),
    ROW_ARITHMETIC_OK: info("Quantity × unit price equals the line total."),
    ROW_ARITHMETIC_MISMATCH: warning("Quantity × unit price does not equal the line total."),
    TABLE_COLUMNS: info("Read from the table's columns."),

    // Reading source
    TEXT_LAYER: info("Read from the PDF text (no OCR)."),
    OCR_WORD_CONF_HIGH: info("OCR read this value with high confidence."),
    OCR_WORD_CONF_LOW: warning("OCR was unsure about this value. Check it."),

    // Absence
    NO_EVIDENCE: warning("No source location found. Verify the value manually."),
    MISSING: warning("No value was found."),
};

// Codes may carry a qualifier, e.g. the warning "RANKER_OVERRIDE:total_amount".
export function baseCode(code: string): string {
    const separator = code.indexOf(":");
    return separator === -1 ? code : code.slice(0, separator);
}

export function reasonText(code: string): ReasonText | undefined {
    return REASON_TEXT[baseCode(code)];
}

export function describeReason(code: string, fallback?: Record<string, string>): string {
    return reasonText(code)?.label
        ?? fallback?.[code]
        ?? code.replaceAll("_", " ").toLowerCase();
}
