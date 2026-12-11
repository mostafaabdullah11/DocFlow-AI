import { apiRequest } from "./api";

import type {
  LocalDocument,
} from "./workspaceService";

import type {
  DocumentStatus,
  ExtractionOutcome,
} from "../types/documents";


export interface EditableItem {
  description: string | null;
  quantity: string | null;
  unit_price: string | null;
  line_total: string | null;
}


export interface EditableData {
  number: string | null;
  po_reference?: string | null;
  supplier_name: string | null;
  business_date: string | null;
  currency: string | null;
  subtotal: string | null;
  tax_amount: string | null;
  discount_amount: string | null;
  total_amount: string | null;
  items: EditableItem[];
}


export interface WorkflowStatus {
  document_id: string;
  status: DocumentStatus;
  outcome: ExtractionOutcome | null;
  updated_at: string;
  message: string | null;

  reviewed_by: string | null;
  reviewed_at: string | null;

  approved_by: string | null;
  approved_at: string | null;

  is_mock: boolean;

  manual_edit: {
    user_id: string;
    note: string;
  } | null;
}


export interface POCandidate {
  document_id: string;
  po_number: string | null;
  supplier_name: string | null;
  order_date: string | null;
  currency: string | null;
  total_amount: string | null;
  status: DocumentStatus;
}


export interface Comparison {
  field: string;
  invoice: string | null;
  purchase_order: string | null;
  difference: string | null;
  matched: boolean;
}


export interface ComparisonResult {
  result: "MATCHED" | "HAS_DIFFERENCES";
  comparisons: Comparison[];
  differences: Comparison[];
  invoice_fingerprint: string;
  po_fingerprint: string;
}


export interface SavedMatch {
  id: string;
  po_document_id: string;
  po_number: string | null;
  result: "MATCHED" | "HAS_DIFFERENCES";

  differences: ComparisonResult | unknown;

  created_at: string;
  created_by: string | null;
  stale: boolean;
}


function path(id: string): string {

  return `/documents/${encodeURIComponent(id)}`;

}


function post<T>(
  url: string,
  body?: unknown,
): Promise<T> {

  return apiRequest<T>(
    url,
    {
      method: "POST",
      body,
      requiresAuth: true,
      timeoutMs: 60000,
    },
  );

}


export const workflowApi = {

  status(
    id: string,
    signal?: AbortSignal,
  ): Promise<WorkflowStatus> {

    return apiRequest<WorkflowStatus>(
      `${path(id)}/status`,
      {
        requiresAuth: true,
        signal,
      },
    );

  },


  process(
    id: string,
  ) {

    return post(
      `${path(id)}/process`,
    );

  },


  reprocess(
    id: string,
  ) {

    return post(
      `${path(id)}/reprocess`,
    );

  },


  save(
    id: string,
    revision: string,
    data: EditableData,
    note: string,
  ): Promise<LocalDocument> {

    return apiRequest<LocalDocument>(
      `${path(id)}/data`,
      {
        method: "PUT",
        requiresAuth: true,
        timeoutMs: 60000,

        body: {
          revision,
          data,
          note,
        },
      },
    );

  },


  review(
    id: string,
    revision: string,
  ): Promise<LocalDocument> {

    return post<LocalDocument>(
      `${path(id)}/review`,
      {
        revision,
      },
    );

  },


  approve(
    id: string,
    revision: string,
  ): Promise<LocalDocument> {

    return post<LocalDocument>(
      `${path(id)}/approve`,
      {
        revision,
      },
    );

  },


  candidates(
    id: string,
    signal?: AbortSignal,
  ): Promise<POCandidate[]> {

    return apiRequest<POCandidate[]>(
      `${path(id)}/po-candidates`,
      {
        requiresAuth: true,
        signal,
      },
    );

  },


  match(
    invoiceId: string,
    poId: string,
    revision: string,
  ): Promise<
    ComparisonResult & {
      id: string;
      po_document_id: string;
    }
  > {

    return post(
      "/matches",
      {
        invoice_document_id: invoiceId,
        po_document_id: poId,
        revision,
      },
    );

  },


  matches(
    id: string,
    signal?: AbortSignal,
  ): Promise<SavedMatch[]> {

    return apiRequest<SavedMatch[]>(
      `${path(id)}/matches`,
      {
        requiresAuth: true,
        signal,
      },
    );

  },


  removeMatch(
    id: string,
    matchId: string,
    revision: string,
  ): Promise<{ removed: boolean }> {

    return apiRequest(
      `${path(id)}/matches/${encodeURIComponent(matchId)}`,
      {
        method: "DELETE",
        requiresAuth: true,
        body: {
          revision,
        },
      },
    );

  },

};