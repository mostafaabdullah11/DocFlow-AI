import { Link } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import {
  ConfidenceMiniRing,
  LifecycleBadge,
  OutcomeBadge,
  TonedIcon,
  V22Icon,
} from "../ui";
import {
  dateLabel,
  sizeLabel,
  isLiveWorkspace,
} from "../../services/workspaceService";
import type { LocalDocument } from "../../services/workspaceService";

export function documentInfo(doc: LocalDocument) {
  const extraction = doc.extraction;
  const invoice = extraction?.invoice;
  const po = extraction?.purchase_order;
  const values = invoice ?? po;

  const scores = (extraction?.confidences ?? [])
    .map((field) => field.score)
    .filter((score) => Number.isFinite(score) && score >= 0 && score <= 1);

  const confidence = scores.length
    ? Math.round((scores.reduce((a, b) => a + b, 0) / scores.length) * 100)
    : null;

  return {
    number: invoice?.invoice_number ?? po?.po_number ?? doc.file_name,
    supplier: values?.supplier_name ?? "—",
    date: invoice?.invoice_date ?? po?.order_date ?? null,
    amount: values?.total_amount ?? null,
    currency: values?.currency ?? "",
    outcome: extraction?.outcome ?? null,
    confidence,
  };
}

export function ConfidenceRing({ value }: { value: number | null }) {
  return <ConfidenceMiniRing value={value} />;
}

export function ExtractionBadge({ outcome }: { outcome: string | null }) {
  return <OutcomeBadge outcome={outcome} />;
}

export function EmptyDocuments({
  text = "No documents match your filters.",
}: {
  text?: string;
}) {
  const uiText = useUiText();

  return (
    <div className="py-12 px-6 flex flex-col items-center justify-center text-center">
      <span className="w-11 h-11 rounded-2xl bg-[#F2F4F7] border border-[#EAECF0] flex items-center justify-center text-[#667085] mb-3">
        <V22Icon name="library" size={21} />
      </span>
      <strong className="text-[14px] font-semibold text-[#101828]">
        {uiText("No documents")}
      </strong>
      <p className="mt-1 text-[13px] text-[#667085] max-w-sm">{uiText(text)}</p>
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
    <div className="overflow-x-auto">
      <table
        className={`df-doc-table ${compact ? "df-doc-table--compact" : ""} text-start`}
      >
        <thead className="bg-[#F8FAFC] border-y border-[#EAECF0] text-[#667085] uppercase">
          <tr>
            <th className="py-3 text-start">{uiText("Document")}</th>
            {!compact && (
              <>
                <th className="py-3 text-start">{uiText("Supplier & Date")}</th>
                <th className="py-3 text-end">{uiText("Amount")}</th>
              </>
            )}
            {compact && <th className="py-3 text-start">{uiText("Uploaded")}</th>}
            <th className="py-3 text-start">{uiText("Lifecycle Status")}</th>
            <th className="py-3 text-start">{uiText("Extraction Outcome")}</th>
            {!compact && <th className="py-3 text-start">{uiText("AI Conf.")}</th>}
            <th className="py-3 text-center">{uiText("Actions")}</th>
          </tr>
        </thead>

        <tbody className="divide-y divide-[#F2F4F7] text-[13px]">
          {documents.length === 0 && (
            <tr data-empty-row="true">
              <td colSpan={compact ? 5 : 7} className="p-0">
                <EmptyDocuments />
              </td>
            </tr>
          )}

          {documents.map((doc) => {
            const info = documentInfo(doc);
            const detailsPath = `/documents/${doc.document_id}`;
            const reviewPath = isLiveWorkspace
              ? `${detailsPath}/review`
              : detailsPath;
            const isPo = doc.document_type === "PO";
            const warningCount = doc.extraction?.warnings?.length ?? 0;

            return (
              <tr
                key={doc.document_id}
                className="hover:bg-[#F8FAFC] transition-colors"
              >
                <td className="py-3.5">
                  <div className="flex items-start gap-3">
                    <TonedIcon
                      name={isPo ? "approval-queue" : "file"}
                      tone={isPo ? "purple" : "blue"}
                      className="mt-0.5"
                    />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          dir="auto"
                          className="font-semibold text-[#101828] hover:text-[#1D63ED] truncate max-w-[240px]"
                          to={detailsPath}
                          title={info.number}
                        >
                          {info.number}
                        </Link>
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded-md text-[10.5px] font-semibold border ${
                            isPo
                              ? "bg-indigo-50 text-indigo-700 border-indigo-200"
                              : "bg-blue-50 text-[#1D63ED] border-blue-200"
                          }`}
                        >
                          {doc.document_type === "INVOICE"
                            ? uiText("Invoice")
                            : uiText("Purchase Order")}
                        </span>
                      </div>
                      <div
                        dir="auto"
                        title={doc.file_name}
                        className="text-[12px] text-[#667085] mt-0.5 truncate max-w-[280px]"
                      >
                        {doc.file_name} · {sizeLabel(doc.file_size)}
                        {doc.page_count != null && ` · ${doc.page_count}p`}
                      </div>
                    </div>
                  </div>
                </td>

                {!compact && (
                  <>
                    <td className="py-3.5 max-w-[220px]">
                      <div
                        dir="auto"
                        title={info.supplier !== "—" ? info.supplier : undefined}
                        className="font-semibold text-[#101828] truncate"
                      >
                        {info.supplier}
                      </div>
                      <div className="text-[12px] text-[#667085] mt-0.5 whitespace-nowrap">
                        {info.date
                          ? `Doc: ${info.date}`
                          : `Uploaded: ${dateLabel(doc.created_at)}`}
                      </div>
                    </td>

                    <td className="py-3.5 text-end font-bold text-[#101828] tabular-nums whitespace-nowrap">
                      {info.amount !== null ? (
                        <bdi dir="ltr">{info.currency ? `${info.amount} ${info.currency}` : info.amount}</bdi>
                      ) : (
                        "—"
                      )}
                    </td>
                  </>
                )}

                {compact && (
                  <td className="py-3.5 text-[#475467] whitespace-nowrap">
                    {dateLabel(doc.created_at)}
                  </td>
                )}

                <td className="py-3.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <LifecycleBadge status={doc.status} />
                    {warningCount > 0 && (
                      <span
                        title={`${warningCount} extraction warning${warningCount > 1 ? "s" : ""}`}
                        className="inline-flex items-center px-1.5 py-0.5 rounded-md bg-amber-50 text-amber-700 border border-amber-200 text-[10.5px] font-bold tabular-nums whitespace-nowrap"
                      >
                        {warningCount} {uiText("Warn")}
                      </span>
                    )}
                  </div>
                </td>

                <td className="py-3.5">
                  <OutcomeBadge outcome={info.outcome} />
                </td>

                {!compact && (
                  <td className="py-3.5">
                    <ConfidenceMiniRing value={info.confidence} />
                  </td>
                )}

                <td className="py-3.5 text-center">
                  <div className="df-row-actions">
                    <Link
                      to={reviewPath}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#EAECF0] bg-white hover:border-[#1D63ED] hover:bg-[#EFF6FF] hover:text-[#1D63ED] text-[#344054] text-[12px] font-semibold"
                    >
                      {uiText("Review")}
                    </Link>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
