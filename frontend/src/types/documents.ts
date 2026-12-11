/**
 * DocFlow AI document types.
 *
 * Includes the PostgreSQL document lifecycle
 * and legacy statuses for Sprint 1 mock data.
 */

export type DocumentType =
  | "INVOICE"
  | "PO";


export type DocumentStatus =
  | "UPLOADED"
  | "PROCESSING"
  | "PENDING_REVIEW"
  | "REVIEWED"
  | "APPROVED"
  | "DUPLICATE"

  // Legacy demo-only statuses
  | "PROCESSED"
  | "REVIEW_REQUIRED"
  | "FAILED";


export type ExtractionOutcome =
  | "SUCCESS"
  | "PARTIAL"
  | "FAILED";


export type ExtractionMethod =
  | "PDF_TEXT"
  | "OCR"
  | "HYBRID"
  | "MOCK";


export type WarningCode =
  | "MISSING_FIELD"
  | "LOW_CONFIDENCE"
  | "OCR_QUALITY"
  | "UNREADABLE_DOCUMENT"
  | "VALIDATION_WARNING";


export type DecimalString = string;

export type ISODate = string;

export type ISODateTime = string;


export interface ExtractionWarning {
  code: WarningCode;
  message: string;
  field: string | null;
}


export interface FieldConfidence {
  field: string;
  score: number;
}


export interface LineItem {
  description: string;
  quantity: DecimalString | null;
  unit_price: DecimalString | null;
  line_total: DecimalString | null;
}


export interface InvoiceData {
  invoice_number: string | null;
  po_reference?: string | null;
  supplier_name: string | null;
  invoice_date: ISODate | null;
  currency: string | null;
  line_items: LineItem[];
  subtotal: DecimalString | null;
  tax_amount: DecimalString | null;
  discount_amount: DecimalString | null;
  total_amount: DecimalString | null;
}


export interface PurchaseOrderData {
  po_number: string | null;
  supplier_name: string | null;
  order_date: ISODate | null;
  currency: string | null;
  line_items: LineItem[];
  total_amount: DecimalString | null;
}


export interface ExtractionResult {
  document_type: DocumentType;
  outcome: ExtractionOutcome;
  method: ExtractionMethod;
  invoice: InvoiceData | null;
  purchase_order: PurchaseOrderData | null;
  confidences: FieldConfidence[];
  warnings: ExtractionWarning[];
}


export interface DocumentRecord {
  document_id: string;
  company_id: string;
  uploaded_by: string;
  document_type: DocumentType;
  status: DocumentStatus;
  file_name: string;
  content_type: string;
  file_size: number;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  extraction: ExtractionResult | null;
}


export interface DocumentListResponse {
  items: DocumentRecord[];
  total: number;
  page: number;
  page_size: number;
}


export interface DocumentStatusResponse {
  document_id: string;
  status: DocumentStatus;
  updated_at: ISODateTime;
  message: string | null;
}