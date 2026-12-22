import { useUiText } from "../context/LanguageContext";
import {
  useState,
} from "react";

import type {
  FormEvent,
} from "react";

import {
  Link,
} from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import {
  WorkspaceNotice,
} from "../components/workspace/WorkspaceUI";

import {
  downloadBlob,
  errorMessage,
  isLiveWorkspace,
  workspaceApi,
} from "../services/workspaceService";

import type {
  DocumentType,
} from "../types/documents";


export default function LocalExportPage() {
  const uiText = useUiText();


  const [format, setFormat] =
    useState<"csv" | "xlsx">("xlsx");

  const [type, setType] =
    useState<DocumentType | "">("");

  const [supplier, setSupplier] =
    useState("");

  const [from, setFrom] =
    useState("");

  const [to, setTo] =
    useState("");

  const [busy, setBusy] =
    useState(false);

  const [message, setMessage] =
    useState("");

  const [error, setError] =
    useState("");


  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {

    event.preventDefault();

    if (busy) return;

    setError("");
    setMessage("");

    if (
      from
      && to
      && from > to
    ) {

      setError(
        "Start date must not follow end date.",
      );

      return;

    }

    setBusy(true);

    try {

      const blob =
        await workspaceApi.export({

          format,

          document_type:
            type || undefined,

          supplier:
            supplier.trim(),

          date_from:
            from || undefined,

          date_to:
            to || undefined,

        });

      const today =
        new Date()
          .toISOString()
          .slice(0, 10);

      downloadBlob(
        blob,
        `docflow-approved-${today}.${format}`,
      );

      setMessage(
        "Export generated successfully.",
      );

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy(false);

    }
  }


  return (
    <AriesWorkspace
      active="dashboard"
      title={uiText("Export Documents")}
      description={uiText("Download approved business documents in CSV or Excel format.")}
      action={
        <Link
          to="/dashboard"
          className="aries-btn aries-btn--outline"
        >
          Back to dashboard
        </Link>
      }
    >

      <WorkspaceNotice />

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">{uiText("DATA EXPORT")}</span>

            <h3>{uiText("Export configuration")}</h3>

            <p>{uiText("Only approved documents belonging to your company are eligible.")}</p>

          </div>

        </div>

        <form
          className="local-form"
          onSubmit={submit}
        >

          <div className="local-format-grid">

            <button
              type="button"
              className={
                `local-format-card ${
                  format === "xlsx"
                    ? "local-format-card--active"
                    : ""
                }`
              }
              aria-pressed={format === "xlsx"}
              disabled={busy}
              onClick={() =>
                setFormat("xlsx")
              }
            >

              <strong>Excel</strong>

              <span>.xlsx</span>

              <small>{uiText("Documents and Line Items sheets.")}</small>

            </button>

            <button
              type="button"
              className={
                `local-format-card ${
                  format === "csv"
                    ? "local-format-card--active"
                    : ""
                }`
              }
              aria-pressed={format === "csv"}
              disabled={busy}
              onClick={() =>
                setFormat("csv")
              }
            >

              <strong>CSV</strong>

              <span>.csv</span>

              <small>{uiText("One row for each line item.")}</small>

            </button>

          </div>

          <div className="local-filters">

            <label className="local-field">

              <span>{uiText("Document type")}</span>

              <select
                value={type}
                disabled={busy}
                onChange={event =>
                  setType(
                    event.target.value as
                      DocumentType | "",
                  )
                }
              >

                <option value="">{uiText("All types")}</option>

                <option value="INVOICE">{uiText("Invoices")}</option>

                <option value="PO">{uiText("Purchase Orders")}</option>

              </select>

            </label>

            <label className="local-field">

              <span>{uiText("Supplier")}</span>

              <input
                value={supplier}
                maxLength={255}
                disabled={busy}
                placeholder={uiText("All suppliers")}
                onChange={event =>
                  setSupplier(
                    event.target.value,
                  )
                }
              />

            </label>

            <label className="local-field">

              <span>{uiText("Document date from")}</span>

              <input
                type="date"
                value={from}
                max={to || undefined}
                disabled={busy}
                onChange={event =>
                  setFrom(
                    event.target.value,
                  )
                }
              />

            </label>

            <label className="local-field">

              <span>{uiText("Document date to")}</span>

              <input
                type="date"
                value={to}
                min={from || undefined}
                disabled={busy}
                onChange={event =>
                  setTo(
                    event.target.value,
                  )
                }
              />

            </label>

          </div>

          <div className="local-notice">

            <strong>{uiText("Approved documents only")}</strong>

            <span>

              {isLiveWorkspace
                ? "The export reads approved records from PostgreSQL. If no records match, the file contains headers only."
                : "Development fixtures may be included and identified in the Fixture column."}

            </span>

          </div>

          <button
            type="submit"
            className="aries-btn aries-btn--primary aries-btn--full"
            disabled={busy}
          >

            {busy
              ? "Generating export..."
              : `Download ${format.toUpperCase()}`}

          </button>

          {error && (

            <div
              className="local-message local-message--error"
              role="alert"
            >
              {error}
            </div>

          )}

          {message && (

            <div
              className="local-message local-message--success"
              role="status"
            >
              {message}
            </div>

          )}

        </form>

      </section>

    </AriesWorkspace>
  );
}