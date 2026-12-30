export interface EmailConnection {
    id: string;
    provider: "GMAIL" | "MICROSOFT365" | "IMAP";
    account_label: string;
    readiness: string;
    connection_status?: "CONNECTED" | "DISCONNECTED" | "AWAITING_AUTHORIZATION" | "RECONNECT_REQUIRED";
    scopes: string[];
    connected_at: string | null;
    disconnected_at: string | null;
    last_error_category: string | null;
}

export interface EmailMessage {
    id: string;
    thread_id: string | null;
    subject: string | null;
    sender_address: string | null;
    received_at: string | null;
    classification: string | null;
}

export interface EmailAttachment {
    id: string;
    normalized_filename: string | null;
    mime_type: string | null;
    size_bytes: number;
    processing_result: string;
    document_id: string | null;
}

export interface EmailSyncResult {
    messages: number;
    documents: number;
    duplicates: number;
    review: number;
    rejected: number;
    has_more: boolean;
}

export type EmailDocumentType = "INVOICE" | "PO";
export type EmailImportResult = Pick<EmailAttachment, "processing_result" | "document_id">;
