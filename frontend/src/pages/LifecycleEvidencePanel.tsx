import { useUiText } from "../context/LanguageContext";
import {
  useState,
  useCallback,
} from "react";

import type {
  FormEvent,
} from "react";

import {
  apiRequest,
} from "../services/api";

import {
  useAuth,
} from "../context/AuthContext";

import {
  hasPermission,
} from "../types/auth";

import {
  errorMessage,
  workspaceApi,
} from "../services/workspaceService";

import {
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";


type Row = Record<
  string,
  string | number | boolean | null
>;


type Props = {

  orderId: string;

  invoices: Row[];

  refresh: () => void;

  mode: "date" | "link";

};


export default function LifecycleEvidencePanel(
  props: Props,
) {

  const { user } = useAuth();

  const permitted =

    hasPermission(user, "analytics:view")

    && hasPermission(user, "documents:approve");

  if (!permitted) return null;

  return <EvidenceForm {...props} />;

}


function EvidenceForm({
  orderId,
  invoices,
  refresh,
  mode,
}: Props) {
  const uiText = useUiText();


  const [invoice, setInvoice] =
    useState("");

  const [due, setDue] =
    useState("");

  const [documentId, setDocumentId] =
    useState("");

  const [search, setSearch] =
    useState("");

  const [page, setPage] =
    useState(1);

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [success, setSuccess] =
    useState("");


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


  async function save(
    event: FormEvent,
  ) {

    event.preventDefault();

    if (

      busy

      || !documentId

      || (
        mode === "date"
        && (!invoice || !due)
      )

    ) {

      return;

    }


    if (!window.confirm(

      mode === "date"

        ? "Verify this invoice due date using the selected source?"

        : "Link the selected document to this purchase order?",

    )) {

      return;

    }


    setBusy(true);
    setError("");
    setSuccess("");


    try {

      const path = mode === "date"

        ? `/invoices/${encodeURIComponent(invoice)}/due-date`

        : `/purchase-orders/${encodeURIComponent(orderId)}/required-document-links/${encodeURIComponent(documentId)}`;


      await apiRequest(

        path,

        {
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

        },

      );


      setSuccess(

        "Verified evidence saved. "
        + "Refresh the order to see updated server values.",

      );

      setDocumentId("");

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy(false);

    }

  }


  return (

    <section className="df-card df-sec-section">

      <h2>

        {mode === "date"

          ? "Verify invoice due date"

          : "Link required document"}

      </h2>

      <p>

        Use an approved source document.
        No date or financial status is inferred
        by the UI.

      </p>


      {error && (

        <p
          role="alert"
          className="local-message local-message--error"
        >

          {error}

        </p>

      )}


      {success && (

        <p
          role="status"
          className="local-message local-message--success"
        >

          {success}

          {" "}

          <button
            type="button"
            className="df-btn df-btn--secondary"
            onClick={refresh}
          >

            Refresh order

          </button>

        </p>

      )}


      <form
        className="local-form"
        onSubmit={save}
      >

        {mode === "date" && (

          <>

            <label className="local-field">

              <span>

                Linked invoice

              </span>

              <select
                required
                value={invoice}
                onChange={event =>
                  setInvoice(event.target.value)
                }
              >

                <option value="">

                  Select invoice

                </option>

                {invoices.filter(row =>

                  typeof row.invoice_id === "string"

                  && row.approval_status === "APPROVED"

                ).map(row => (

                  <option
                    key={String(row.invoice_id)}
                    value={String(row.invoice_id)}
                  >

                    {row.invoice_number
                      || row.invoice_id}

                  </option>

                ))}

              </select>

            </label>


            <label className="local-field">

              <span>

                Verified due date

              </span>

              <input
                type="date"
                value={due}
                required
                onChange={event =>
                  setDue(event.target.value)
                }
              />

            </label>

          </>

        )}


        <label className="local-field">

          <span>

            Search approved documents

          </span>

          <input
            dir="auto"
            value={search}
            onChange={event => {

              setSearch(event.target.value);

              setPage(1);

              setDocumentId("");

            }}
          />

        </label>


        {docs.loading && (

          <p role="status">

            Loading approved sources…

          </p>

        )}


        {docs.error && (

          <p role="alert">

            {docs.error}

          </p>

        )}


        <label className="local-field">

          <span>

            Evidence document

          </span>

          <select
            required
            value={documentId}
            onChange={event =>
              setDocumentId(event.target.value)
            }
            disabled={
              docs.loading
              || !!docs.error
            }
          >

            <option value="">

              Select evidence

            </option>

            {docs.data?.items.map(doc => (

              <option
                key={doc.document_id}
                value={doc.document_id}
              >

                {doc.file_name}

                {" · "}

                {doc.document_type}

              </option>

            ))}

          </select>

        </label>


        <div className="local-actions">

          <button
            type="button"
            className="df-btn df-btn--secondary"
            disabled={
              page === 1
              || docs.loading
            }
            onClick={() => {

              setPage(value => value - 1);

              setDocumentId("");

            }}
          >{uiText("Previous")}</button>


          <span>{uiText("Page ")}{page}

          </span>


          <button
            type="button"
            className="df-btn df-btn--secondary"
            disabled={

              !docs.data

              || page * 10 >= docs.data.total

              || docs.loading

            }
            onClick={() => {

              setPage(value => value + 1);

              setDocumentId("");

            }}
          >{uiText("Next")}</button>

        </div>


        <button
          className="df-btn df-btn--primary"
          disabled={

            busy

            || !documentId

            || (
              mode === "date"
              && (!invoice || !due)
            )

          }
        >

          {busy

            ? "Saving…"

            : "Confirm verified evidence"}

        </button>

      </form>

    </section>

  );

}
