import { useState, useCallback } from "react";
import type { FormEvent } from "react";
import { useUiText } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";
import { errorMessage, workspaceApi } from "../services/workspaceService";
import { useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import { TonedIcon } from "../components/ui";

type Row = Record<string, string | number | boolean | null>;

type Props = {
  orderId: string;
  invoices: Row[];
  refresh: () => void;
  mode: "date" | "link";
};

export default function LifecycleEvidencePanel(props: Props) {
  const { user } = useAuth();
  const permitted =
    hasPermission(user, "analytics:view") &&
    hasPermission(user, "documents:approve");

  if (!permitted) return null;

  return <EvidenceForm {...props} />;
}

function EvidenceForm({ orderId, invoices, refresh, mode }: Props) {
  const uiText = useUiText();

  const [invoice, setInvoice] = useState("");
  const [due, setDue] = useState("");
  const [documentId, setDocumentId] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.list(
        {
          status: "APPROVED",
          page,
          page_size: 10,
          search,
        },
        signal,
      ),
    [search, page],
  );

  const docs = useWorkspaceResource(load);

  async function save(event: FormEvent) {
    event.preventDefault();

    if (busy || !documentId || (mode === "date" && (!invoice || !due))) {
      return;
    }

    if (
      !window.confirm(
        mode === "date"
          ? "Verify this invoice due date using the selected source?"
          : "Link the selected document to this purchase order?",
      )
    ) {
      return;
    }

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      const path =
        mode === "date"
          ? `/invoices/${encodeURIComponent(invoice)}/due-date`
          : `/purchase-orders/${encodeURIComponent(orderId)}/required-document-links/${encodeURIComponent(documentId)}`;

      await apiRequest(path, {
        method: "PUT",
        requiresAuth: true,
        ...(mode === "date"
          ? {
              body: {
                due_date: due,
                evidence_document_id: documentId,
              },
            }
          : {}),
      });

      setSuccess(
        "Verified evidence saved. Refresh the order to see updated server values.",
      );
      setDocumentId("");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-crisp p-6 space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-[15.5px] font-bold text-[#101828]">
            {mode === "date"
              ? "Verify invoice due date"
              : "Link required document"}
          </h2>
          <p className="text-[12.5px] text-[#667085] mt-0.5">
            Use an approved source document. No date or financial status is
            inferred by the UI.
          </p>
        </div>
        <TonedIcon name="shield" tone="blue" />
      </div>

      {error && (
        <p role="alert" className="local-message local-message--error">
          {error}
        </p>
      )}

      {success && (
        <div
          role="status"
          className="local-message local-message--success flex flex-wrap items-center justify-between gap-2"
        >
          <span>{success}</span>
          <button type="button" className="df-btn !min-h-[32px]" onClick={refresh}>
            Refresh order
          </button>
        </div>
      )}

      <form className="local-form space-y-4" onSubmit={save}>
        {mode === "date" && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label className="local-field">
              <span>Linked invoice</span>
              <select
                required
                value={invoice}
                onChange={(event) => setInvoice(event.target.value)}
              >
                <option value="">Select invoice</option>
                {invoices
                  .filter(
                    (row) =>
                      typeof row.invoice_id === "string" &&
                      row.approval_status === "APPROVED",
                  )
                  .map((row) => (
                    <option
                      key={String(row.invoice_id)}
                      value={String(row.invoice_id)}
                    >
                      {row.invoice_number || row.invoice_id}
                    </option>
                  ))}
              </select>
            </label>

            <label className="local-field">
              <span>Verified due date</span>
              <input
                type="date"
                value={due}
                required
                onChange={(event) => setDue(event.target.value)}
              />
            </label>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <label className="local-field">
            <span>Search approved documents</span>
            <input
              dir="auto"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
                setDocumentId("");
              }}
            />
          </label>

          <label className="local-field">
            <span>Evidence document</span>
            <select
              required
              value={documentId}
              onChange={(event) => setDocumentId(event.target.value)}
              disabled={docs.loading || !!docs.error}
            >
              <option value="">Select evidence</option>
              {docs.data?.items.map((doc) => (
                <option key={doc.document_id} value={doc.document_id}>
                  {doc.file_name} · {doc.document_type}
                </option>
              ))}
            </select>
          </label>
        </div>

        {docs.loading && (
          <p role="status" className="text-[12.5px] text-[#667085]">
            Loading approved sources…
          </p>
        )}

        {docs.error && (
          <p role="alert" className="local-message local-message--error">
            {docs.error}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex items-center gap-2 text-[12.5px] text-[#667085]">
            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={page === 1 || docs.loading}
              onClick={() => {
                setPage((value) => value - 1);
                setDocumentId("");
              }}
            >
              {uiText("Previous")}
            </button>

            <span className="tabular-nums">
              {uiText("Page ")}
              {page}
            </span>

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={
                !docs.data || page * 10 >= docs.data.total || docs.loading
              }
              onClick={() => {
                setPage((value) => value + 1);
                setDocumentId("");
              }}
            >
              {uiText("Next")}
            </button>
          </div>

          <button
            type="submit"
            className="df-btn df-btn--primary"
            disabled={
              busy || !documentId || (mode === "date" && (!invoice || !due))
            }
          >
            {busy ? "Saving…" : "Confirm verified evidence"}
          </button>
        </div>
      </form>
    </section>
  );
}
