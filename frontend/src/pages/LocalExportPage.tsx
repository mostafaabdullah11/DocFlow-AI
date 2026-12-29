import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { TonedIcon, V22Icon } from "../components/ui";
import { useUiText } from "../context/LanguageContext";
import {
  downloadBlob,
  errorMessage,
  workspaceApi,
} from "../services/workspaceService";
import type { DocumentType } from "../types/documents";

function isoDateOffset(daysOffset: number): string {
  const d = new Date();
  d.setDate(d.getDate() + daysOffset);
  return new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()))
    .toISOString()
    .slice(0, 10);
}

function monthStartIso(): string {
  const d = new Date();
  return new Date(Date.UTC(d.getFullYear(), d.getMonth(), 1))
    .toISOString()
    .slice(0, 10);
}

function yearStartIso(): string {
  const d = new Date();
  return new Date(Date.UTC(d.getFullYear(), 0, 1))
    .toISOString()
    .slice(0, 10);
}

export default function LocalExportPage() {
  const uiText = useUiText();

  const [format, setFormat] = useState<"csv" | "xlsx">("xlsx");
  const [type, setType] = useState<DocumentType | "">("");
  const [supplier, setSupplier] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const hasFilters = Boolean(type || supplier.trim() || from || to);

  function resetFilters() {
    if (busy) return;
    setType("");
    setSupplier("");
    setFrom("");
    setTo("");
    setError("");
    setMessage("");
  }

  function applyDatePreset(preset: "30d" | "month" | "year" | "all") {
    if (busy) return;
    setError("");
    if (preset === "all") {
      setFrom("");
      setTo("");
      return;
    }
    const today = isoDateOffset(0);
    setTo(today);
    if (preset === "30d") setFrom(isoDateOffset(-29));
    else if (preset === "month") setFrom(monthStartIso());
    else setFrom(yearStartIso());
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;

    setError("");
    setMessage("");

    if (from && to && from > to) {
      setError("Start date must not follow end date.");
      return;
    }

    setBusy(true);
    try {
      const blob = await workspaceApi.export({
        format,
        document_type: type || undefined,
        supplier: supplier.trim(),
        date_from: from || undefined,
        date_to: to || undefined,
      });

      const today = isoDateOffset(0);
      downloadBlob(blob, `docflow-approved-${today}.${format}`);
      setMessage("Export generated successfully.");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const scopeLabel =
    type === "INVOICE"
      ? uiText("Invoices")
      : type === "PO"
        ? uiText("Purchase Orders")
        : uiText("All types");

  return (
    <AriesWorkspace
      active="export"
      title={uiText("Export Center")}
      description={uiText(
        "Download approved business documents in CSV or Excel format.",
      )}
      action={
        <Link
          to="/dashboard"
          aria-label={uiText("Back to dashboard")}
          title={uiText("Back to dashboard")}
          className="df-btn !min-h-[36px] !px-2.5 sm:!px-3.5"
        >
          <V22Icon name="chevron-left" size={15} className="rtl:rotate-180" />
          <span className="hidden sm:inline">
            {uiText("Back to dashboard")}
          </span>
        </Link>
      }
    >
      <div className="max-w-4xl mx-auto space-y-5">
        <section className="card-crisp p-6 sm:p-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-5 border-b border-[#EAECF0]">
            <div className="flex items-start gap-3.5">
              <TonedIcon
                name="export"
                tone="blue"
                className="!w-10 !h-10 !rounded-xl shrink-0 mt-0.5"
              />
              <div>
                <h2 className="text-[18px] font-bold text-[#101828]">
                  {uiText("Export approved documents")}
                </h2>
                <p className="text-[13px] text-[#667085] mt-0.5">
                  {uiText(
                    "Only approved documents belonging to your company are eligible.",
                  )}
                </p>
              </div>
            </div>

            {hasFilters && (
              <button
                type="button"
                disabled={busy}
                onClick={resetFilters}
                className="df-btn !min-h-[34px] !px-3 !text-[12px] self-start sm:self-center"
              >
                {uiText("Reset filters")}
              </button>
            )}
          </div>

          <form onSubmit={submit} noValidate className="mt-6 space-y-6">
            {/* FORMAT CARDS */}
            <div className="space-y-2.5">
              <div className="text-[12.5px] font-semibold text-[#344054]">
                {uiText("Select export file format")}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <button
                  type="button"
                  aria-pressed={format === "xlsx"}
                  disabled={busy}
                  onClick={() => setFormat("xlsx")}
                  className="df-choice-card p-3.5 sm:p-5 text-start relative"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <TonedIcon
                        name="layers"
                        tone={format === "xlsx" ? "blue" : "green"}
                        className="!w-10 !h-10 !rounded-xl"
                      />
                      <div>
                        <div className="flex items-center gap-2">
                          <strong className="text-[15px] font-bold text-[#101828]">
                            Excel
                          </strong>
                          <span dir="ltr" className="px-2 py-0.5 rounded-md text-[11px] font-mono font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            .xlsx
                          </span>
                        </div>
                        <span className="text-[12px] font-medium text-[#667085]">
                          {uiText("Structured multi-sheet workbook")}
                        </span>
                      </div>
                    </div>

                    <span
                      aria-hidden="true"
                      className={`w-5 h-5 rounded-full border flex items-center justify-center shrink-0 mt-0.5 ${
                        format === "xlsx"
                          ? "bg-[#1D63ED] border-[#1D63ED] text-white"
                          : "border-[#D0D5DD]"
                      }`}
                    >
                      {format === "xlsx" && <V22Icon name="check" size={12} />}
                    </span>
                  </div>

                  <p className="mt-3 text-[12.5px] text-[#475467] leading-relaxed">
                    {uiText(
                      "Separate Documents and Line Items worksheets formatted for finance review and archiving.",
                    )}
                  </p>
                </button>

                <button
                  type="button"
                  aria-pressed={format === "csv"}
                  disabled={busy}
                  onClick={() => setFormat("csv")}
                  className="df-choice-card p-3.5 sm:p-5 text-start relative"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <TonedIcon
                        name="file"
                        tone="blue"
                        className="!w-10 !h-10 !rounded-xl"
                      />
                      <div>
                        <div className="flex items-center gap-2">
                          <strong className="text-[15px] font-bold text-[#101828]">
                            CSV
                          </strong>
                          <span dir="ltr" className="px-2 py-0.5 rounded-md text-[11px] font-mono font-bold bg-blue-50 text-[#1D63ED] border border-blue-200">
                            .csv
                          </span>
                        </div>
                        <span className="text-[12px] font-medium text-[#667085]">
                          {uiText("Universal tabular feed")}
                        </span>
                      </div>
                    </div>

                    <span
                      aria-hidden="true"
                      className={`w-5 h-5 rounded-full border flex items-center justify-center shrink-0 mt-0.5 ${
                        format === "csv"
                          ? "bg-[#1D63ED] border-[#1D63ED] text-white"
                          : "border-[#D0D5DD]"
                      }`}
                    >
                      {format === "csv" && <V22Icon name="check" size={12} />}
                    </span>
                  </div>

                  <p className="mt-3 text-[12.5px] text-[#475467] leading-relaxed">
                    {uiText(
                      "Flat comma-separated rows with one row per line item, ready for ERP or accounting import.",
                    )}
                  </p>
                </button>
              </div>
            </div>

            {/* STEP 2: FILTER FIELDS */}
            <div className="pt-5 border-t border-[#EAECF0] space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[12.5px] font-semibold text-[#344054]">
                  {uiText("Optional filters & date range")}
                </span>

                <div className="flex flex-wrap items-center gap-1.5">
                  {(
                    [
                      ["30d", "Last 30 days"],
                      ["month", "This month"],
                      ["year", "This year"],
                      ["all", "All dates"],
                    ] as const
                  ).map(([id, presetLabel]) => (
                    <button
                      key={id}
                      type="button"
                      disabled={busy}
                      onClick={() => applyDatePreset(id)}
                      className="px-2.5 py-1 rounded-lg border border-[#EAECF0] bg-[#F8FAFC] hover:bg-[#EFF6FF] hover:border-[#BFDBFE] hover:text-[#1D63ED] text-[11.5px] font-semibold text-[#475467] transition"
                    >
                      {uiText(presetLabel)}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <label className="block">
                  <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                    {uiText("Document type")}
                  </span>
                  <select
                    value={type}
                    disabled={busy}
                    onChange={(event) =>
                      setType(event.target.value as DocumentType | "")
                    }
                    className="w-full h-11 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED] focus:ring-2 focus:ring-[#1D63ED]/15"
                  >
                    <option value="">{uiText("All types")}</option>
                    <option value="INVOICE">{uiText("Invoices")}</option>
                    <option value="PO">{uiText("Purchase Orders")}</option>
                  </select>
                </label>

                <label className="block">
                  <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                    {uiText("Supplier")}
                  </span>
                  <div className="relative">
                    <V22Icon
                      name="building"
                      size={16}
                      className="text-[#98A2B3] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                    />
                    <input
                      value={supplier}
                      maxLength={255}
                      disabled={busy}
                      placeholder={uiText("All suppliers")}
                      onChange={(event) => setSupplier(event.target.value)}
                      className="w-full h-11 rounded-xl border border-[#D0D5DD] bg-white ps-10 pe-3.5 text-[13.5px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED] focus:ring-2 focus:ring-[#1D63ED]/15"
                    />
                  </div>
                </label>

                <label className="block">
                  <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                    {uiText("Document date from")}
                  </span>
                  <input
                    type="date"
                    value={from}
                    max={to || undefined}
                    disabled={busy}
                    onChange={(event) => setFrom(event.target.value)}
                    className="w-full h-11 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] text-[#101828] focus:outline-none focus:border-[#1D63ED] focus:ring-2 focus:ring-[#1D63ED]/15"
                  />
                </label>

                <label className="block">
                  <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                    {uiText("Document date to")}
                  </span>
                  <input
                    type="date"
                    value={to}
                    min={from || undefined}
                    disabled={busy}
                    onChange={(event) => setTo(event.target.value)}
                    className="w-full h-11 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] text-[#101828] focus:outline-none focus:border-[#1D63ED] focus:ring-2 focus:ring-[#1D63ED]/15"
                  />
                </label>
              </div>
            </div>

            {/* STEP 3: SUMMARY & DOWNLOAD ACTION BAR */}
            <div className="rounded-2xl border border-[#EAECF0] bg-[#F8FAFC] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="text-[12px] font-semibold text-[#667085]">
                  {uiText("Ready to download")}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[13px] font-semibold text-[#101828]">
                  <span dir="ltr" className="px-2 py-0.5 rounded-md bg-white border border-[#EAECF0] font-mono text-[11.5px] text-[#1D63ED]">
                    .{format.toUpperCase()}
                  </span>
                  <span>{scopeLabel}</span>
                  {supplier.trim() && (
                    <span className="text-[#475467] truncate max-w-[200px]">
                      · {supplier.trim()}
                    </span>
                  )}
                  {(from || to) && (
                    <span className="text-[#667085] text-[12px] tabular-nums">
                      · <bdi dir="ltr">{from || "…"} → {to || "…"}</bdi>
                    </span>
                  )}
                </div>
              </div>

              <button
                type="submit"
                className="df-btn df-btn--primary !min-h-[44px] !px-6 sm:w-auto w-full shrink-0"
                disabled={busy}
              >
                <V22Icon name="download" size={16} />
                <span>
                  {busy
                    ? uiText("Generating export...")
                    : `${uiText("Download")} ${format.toUpperCase()}`}
                </span>
              </button>
            </div>

            {error && (
              <div
                className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 flex items-center gap-2.5 text-[13px] font-medium text-rose-800"
                role="alert"
              >
                <V22Icon name="alert" size={17} className="text-rose-600 shrink-0" />
                <span>{uiText(error)}</span>
              </div>
            )}

            {message && (
              <div
                className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 flex items-center gap-2.5 text-[13px] font-semibold text-emerald-800"
                role="status"
              >
                <V22Icon
                  name="check-circle"
                  size={17}
                  className="text-emerald-600 shrink-0"
                />
                <span>{uiText(message)}</span>
              </div>
            )}
          </form>
        </section>
      </div>
    </AriesWorkspace>
  );
}
