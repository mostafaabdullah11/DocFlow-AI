import { useUiText } from "../../context/LanguageContext";

import { Link } from "react-router-dom";

import Icon from "../common/Icon";
import { StatusPill } from "./WorkspaceUI";

import {
  dateLabel,
  sizeLabel,
  isLiveWorkspace,
} from "../../services/workspaceService";

import type {
  LocalDocument,
} from "../../services/workspaceService";

export function documentInfo(doc: LocalDocument) {
  const extraction = doc.extraction;

  const invoice = extraction?.invoice;
  const po = extraction?.purchase_order;

  const values = invoice ?? po;

  const scores = (extraction?.confidences ?? [])
    .map(field => field.score)
    .filter(score =>
      Number.isFinite(score) &&
      score >= 0 &&
      score <= 1
    );

  const confidence = scores.length
    ? Math.round(
        scores.reduce((a, b) => a + b, 0) /
        scores.length * 100
      )
    : null;

  return {
    number:
      invoice?.invoice_number ??
      po?.po_number ??
      doc.file_name,

    supplier: values?.supplier_name ?? "—",

    date:
      invoice?.invoice_date ??
      po?.order_date ??
      null,

    amount: values?.total_amount ?? null,
    currency: values?.currency ?? "",
    outcome: extraction?.outcome ?? null,
    confidence,
  };
}

export function ConfidenceRing({
  value,
}: {
  value: number | null;
}) {
  if (value === null) {
    return <span className="df-muted">—</span>;
  }

  const circumference = 2 * Math.PI * 8;

  const color = value >= 80
    ? "#10B981"
    : value >= 50
      ? "#F59E0B"
      : "#EF4444";

  return (
    <span className="df-confidence">
      <svg
        width="23"
        height="23"
        viewBox="0 0 22 22"
        aria-hidden="true"
      >
        <circle
          cx="11"
          cy="11"
          r="8"
          fill="none"
          stroke="#EAECF0"
          strokeWidth="3"
        />

        <circle
          cx="11"
          cy="11"
          r="8"
          fill="none"
          stroke={color}
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray={
            `${circumference * value / 100} ${circumference}`
          }
          transform="rotate(-90 11 11)"
        />
      </svg>

      <strong>{value}%</strong>
    </span>
  );
}

export function ExtractionBadge({
  outcome,
}: {
  outcome: string | null;
}) {
  return (
    <span
      className={`df-outcome df-outcome-${
        outcome?.toLowerCase() || "waiting"
      }`}
    >
      <i />

      {outcome === "SUCCESS"
        ? "Success"
        : outcome === "PARTIAL"
          ? "Partial"
          : outcome === "FAILED"
            ? "Failed"
            : "Not extracted"}
    </span>
  );
}

export function EmptyDocuments({
  text = "No documents match your filters.",
}: {
  text?: string;
}) {
  const uiText = useUiText();

  return (
    <div className="df-empty-state">
      <div className="df-empty-icon">
        <Icon name="files" size={25} />
      </div>

      <strong>{uiText("No documents")}</strong>
      <p>{text}</p>
    </div>
  );
}

export default function DocumentTable({
  documents,
  compact = false,
}: {
  documents: LocalDocument[];
  compact?: boolean;
}) {
  const uiText = useUiText();

  return (
    <div className="df-table-scroll">
      <table className="df-document-table">

        <thead>
          <tr>
            <th>{uiText("Document")}</th>

            {!compact && (
              <>
                <th>{uiText("Supplier & Date")}</th>
                <th className="df-align-right">{uiText("Amount")}</th>
              </>
            )}

            {compact && <th>{uiText("Uploaded")}</th>}

            <th>{uiText("Lifecycle Status")}</th>
            <th>{uiText("Extraction Outcome")}</th>

            {!compact && <th>{uiText("AI Conf.")}</th>}

            <th>{uiText("Actions")}</th>
          </tr>
        </thead>

        <tbody>
          {documents.length === 0 && (
            <tr>
              <td colSpan={compact ? 5 : 7}>
                <EmptyDocuments />
              </td>
            </tr>
          )}

          {documents.map(doc => {
            const info = documentInfo(doc);

            const detailsPath =
              `/documents/${doc.document_id}`;

            const reviewPath = isLiveWorkspace
              ? `${detailsPath}/review`
              : detailsPath;

            return (
              <tr key={doc.document_id}>

                <td>
                  <div className="df-document-cell">

                    <div
                      className={`df-file-icon ${
                        doc.document_type === "PO"
                          ? "df-po-icon"
                          : ""
                      }`}
                    >
                      <Icon
                        name={
                          doc.document_type === "PO"
                            ? "check-square"
                            : "file"
                        }
                        size={19}
                      />
                    </div>

                    <div className="df-document-copy">
                      <Link
                        className="df-document-title"
                        to={detailsPath}
                        title={info.number}
                      >
                        {info.number}
                      </Link>

                      <div className="df-document-meta">
                        {doc.file_name} · {sizeLabel(doc.file_size)}

                        {doc.page_count != null &&
                          ` · ${doc.page_count}p`}
                      </div>

                      <span
                        className={`df-type-badge ${
                          doc.document_type === "PO"
                            ? "df-type-po"
                            : ""
                        }`}
                      >
                        {doc.document_type === "INVOICE"
                          ? uiText("Invoice")
                          : uiText("Purchase Order")}
                      </span>

                      {doc.is_fixture && (
                        <small className="df-muted">
                          {" "}{uiText("Sample document")}</small>
                      )}
                    </div>
                  </div>
                </td>

                {!compact && (
                  <>
                    <td>
                      <strong>{info.supplier}</strong>

                      <small className="df-block-muted">
                        {info.date
                          ? `Doc: ${info.date}`
                          : `Uploaded: ${dateLabel(doc.created_at)}`}
                      </small>
                    </td>

                    <td className="df-align-right df-money">
                      {info.amount !== null
                        ? `${info.amount} ${info.currency}`
                        : "—"}
                    </td>
                  </>
                )}

                {compact && (
                  <td>{dateLabel(doc.created_at)}</td>
                )}

                <td>
                  <StatusPill status={doc.status} />
                </td>

                <td>
                  <ExtractionBadge outcome={info.outcome} />
                </td>

                {!compact && (
                  <td>
                    <ConfidenceRing value={info.confidence} />
                  </td>
                )}

                <td>
                  <Link
                    to={reviewPath}
                    className="df-review-button"
                  >{uiText("Review")}</Link>
                </td>

              </tr>
            );
          })}
        </tbody>

      </table>
    </div>
  );
}
