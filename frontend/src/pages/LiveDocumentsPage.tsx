import { useUiText } from "../context/LanguageContext";
import {
  useEffect,
  useState,
} from "react";

import { Link } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import {
  fetchStoredDocuments,
} from "../services/liveDocumentService";

import type {
  DocumentListResponse,
  DocumentStatus,
  DocumentType,
} from "../types/documents";


const STATES: DocumentStatus[] = [
  "UPLOADED",
  "PROCESSING",
  "PENDING_REVIEW",
  "REVIEWED",
  "APPROVED",
  "DUPLICATE",
];

const PAGE_SIZE = 5;


function dateLabel(value: string) {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "Unknown"
    : date.toLocaleDateString("en-US");
}


function sizeLabel(n: number) {

  return n < 1048576
    ? `${(n / 1024).toFixed(1)} KB`
    : `${(n / 1048576).toFixed(2)} MB`;
}


function statusLabel(value: string) {

  return value
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(
      /^./,
      a => a.toUpperCase()
    );
}


export default function LiveDocumentsPage() {
  const uiText = useUiText();


  const [search, setSearch] = useState("");

  const [type, setType] =
    useState<DocumentType | "ALL">("ALL");

  const [status, setStatus] =
    useState<DocumentStatus | "ALL">("ALL");

  const [page, setPage] = useState(1);

  const [result, setResult] =
    useState<DocumentListResponse | null>(null);

  const [busy, setBusy] = useState(true);

  const [error, setError] = useState("");


  // ======================================
  // LOAD DOCUMENTS
  // ======================================

  useEffect(() => {

    let active = true;

    setBusy(true);
    setError("");

    fetchStoredDocuments({
      search,
      documentType: type,
      status,
      page,
      pageSize: PAGE_SIZE,
    })
      .then(data => {

        if (active) {
          setResult(data);
        }

      })
      .catch(reason => {

        if (active) {

          setError(
            reason instanceof Error
              ? reason.message
              : "Loading failed."
          );
        }

      })
      .finally(() => {

        if (active) {
          setBusy(false);
        }

      });

    return () => {
      active = false;
    };

  }, [
    search,
    type,
    status,
    page,
  ]);


  // ======================================
  // PAGINATION
  // ======================================

  const total = result?.total ?? 0;

  const pages = Math.max(
    1,
    Math.ceil(total / PAGE_SIZE)
  );

  const first = (
    total === 0
      ? 0
      : (page - 1) * PAGE_SIZE + 1
  );

  const last = Math.min(
    page * PAGE_SIZE,
    total
  );


  function reset() {

    setSearch("");
    setType("ALL");
    setStatus("ALL");
    setPage(1);
  }


  // ======================================
  // COMPONENT
  // ======================================

  return (
    <AriesWorkspace
      active="documents"
      title={uiText("Documents")}
      description={uiText("Browse stored invoices and purchase orders.")}
      action={
        <Link
          to="/upload"
          className="aries-btn aries-btn--primary"
        >
          Upload Document
        </Link>
      }
    >

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">{uiText("DOCUMENT LIBRARY")}</span>

            <h3>{uiText("All Documents")}</h3>

            <p>{uiText("Files saved in your company workspace.")}</p>

          </div>

          <span className="aries-tag">{uiText("Database")}</span>

        </div>


        {/* SEARCH AND FILTERS */}

        <div
          style={{
            display: "flex",
            gap: 12,
            flexWrap: "wrap",
            marginBottom: 24,
          }}
        >

          <input
            aria-label={uiText("Search documents")}
            placeholder={uiText("Search by filename...")}
            value={search}
            onChange={event => {
              setSearch(event.target.value);
              setPage(1);
            }}
            style={{
              flex: "2 1 220px",
              padding: 12,
              border: "1px solid #d9dce5",
              borderRadius: 10,
            }}
          />

          <select
            aria-label={uiText("Filter by document type")}
            value={type}
            onChange={event => {
              setType(
                event.target.value as DocumentType | "ALL"
              );
              setPage(1);
            }}
            style={{
              flex: "1 1 160px",
              padding: 12,
              border: "1px solid #d9dce5",
              borderRadius: 10,
            }}
          >

            <option value="ALL">{uiText("All types")}</option>

            <option value="INVOICE">{uiText("Invoices")}</option>

            <option value="PO">{uiText("Purchase Orders")}</option>

          </select>

          <select
            aria-label={uiText("Filter by document status")}
            value={status}
            onChange={event => {
              setStatus(
                event.target.value as DocumentStatus | "ALL"
              );
              setPage(1);
            }}
            style={{
              flex: "1 1 160px",
              padding: 12,
              border: "1px solid #d9dce5",
              borderRadius: 10,
            }}
          >

            <option value="ALL">{uiText("All statuses")}</option>

            {STATES.map(item => (

              <option
                key={item}
                value={item}
              >
                {uiText(statusLabel(item))}
              </option>

            ))}

          </select>

          <button
            type="button"
            className="aries-btn"
            onClick={reset}
          >{uiText("Reset")}</button>

        </div>


        {/* LOADING AND ERROR STATES */}

        {busy && (

          <p role="status">{uiText("Loading documents...")}</p>

        )}

        {error && (

          <p
            role="alert"
            style={{
              color: "#b42318",
            }}
          >
            {error}
          </p>

        )}


        {/* DOCUMENTS TABLE */}

        {!busy && !error && (

          <>

            <div
              style={{
                overflowX: "auto",
              }}
            >

              <table
                aria-label={uiText("Documents table")}
                style={{
                  width: "100%",
                  borderCollapse: "collapse",
                  textAlign: "left",
                }}
              >

                <thead>
                  <tr>

                    {[
                      "File Name",
                      "Type",
                      "Status",
                      "Size",
                      "Uploaded",
                    ].map(label => (

                      <th
                        key={uiText(label)}
                        style={{
                          padding: "14px 12px",
                          borderBottom: "1px solid #e6e8ef",
                        }}
                      >
                        {uiText(label)}
                      </th>

                    ))}

                  </tr>
                </thead>

                <tbody>

                  {result?.items.map(doc => (

                    <tr key={doc.document_id}>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid #eef0f5",
                        }}
                      >
                        <strong>
                          {doc.file_name}
                        </strong>
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid #eef0f5",
                        }}
                      >
                        {doc.document_type === "INVOICE"
                          ? uiText("Invoice")
                          : uiText("Purchase Order")}
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid #eef0f5",
                        }}
                      >
                        <span className="aries-tag">
                          {uiText(statusLabel(doc.status))}
                        </span>
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid #eef0f5",
                        }}
                      >
                        {sizeLabel(doc.file_size)}
                      </td>

                      <td
                        style={{
                          padding: 12,
                          borderBottom: "1px solid #eef0f5",
                        }}
                      >
                        {dateLabel(doc.created_at)}
                      </td>

                    </tr>

                  ))}

                </tbody>

              </table>

              {result?.items.length === 0 && (

                <p
                  role="status"
                  style={{
                    textAlign: "center",
                    padding: 32,
                  }}
                >{uiText("No documents match your filters.")}</p>

              )}

            </div>


            {/* PAGINATION */}

            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginTop: 24,
                flexWrap: "wrap",
                gap: 12,
              }}
            >

              <p>{uiText("Showing ")}{first}–{last}{uiText(" of ")}{total}{uiText(" documents")}</p>

              <nav
                aria-label={uiText("Document pagination")}
                style={{
                  display: "flex",
                  gap: 10,
                  alignItems: "center",
                }}
              >

                <button
                  className="aries-btn"
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage(
                    current => current - 1
                  )}
                >{uiText("Previous")}</button>

                <span>{uiText("Page ")}{page}{uiText(" of ")}{pages}
                </span>

                <button
                  className="aries-btn"
                  type="button"
                  disabled={page >= pages}
                  onClick={() => setPage(
                    current => current + 1
                  )}
                >{uiText("Next")}</button>

              </nav>

            </div>

          </>

        )}

      </section>

    </AriesWorkspace>
  );
}