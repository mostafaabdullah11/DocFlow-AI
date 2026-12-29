import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useUiText } from "../context/LanguageContext";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { useAuth } from "../context/AuthContext";
import { useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import {
  canManageEmail,
  EMAIL_PAGE_SIZE,
  emailService,
  groupEmailThreads,
} from "../services/emailService";
import { isApiClientError } from "../services/api";
import type {
  EmailAttachment,
  EmailConnection,
  EmailDocumentType,
  EmailMessage,
  EmailSyncResult,
} from "../types/email";
import EtaPanel from "./EtaPanel";
import {
  LifecycleBadge,
  TonedIcon,
  V22Accordion,
  V22Icon,
} from "../components/ui";

function errorText(error: unknown) {
  if (isApiClientError(error)) {
    if (error.status === 403)
      return "You do not have permission for this operation.";
    if (error.status === 503)
      return "Email provider or database unavailable. Authorization may still be pending.";
    if (error.status === 409)
      return "The operation conflicts with current data. Refresh before retrying.";
  }
  return "The operation could not be confirmed. Refresh before retrying.";
}

function ProviderGlyph({
  provider,
}: {
  provider: EmailConnection["provider"];
}) {
  if (provider === "GMAIL") {
    return (
      <span
        aria-hidden="true"
        className="w-9 h-9 rounded-xl bg-rose-50 border border-rose-200 text-rose-600 inline-flex items-center justify-center shrink-0"
      >
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <rect x="2" y="4" width="20" height="16" rx="3" />
          <path d="m22 7-10 7L2 7" />
        </svg>
      </span>
    );
  }

  if (provider === "MICROSOFT365") {
    return (
      <span
        aria-hidden="true"
        className="w-9 h-9 rounded-xl bg-sky-50 border border-sky-200 text-sky-600 inline-flex items-center justify-center shrink-0"
      >
        <svg width="16" height="16" viewBox="0 0 20 20" fill="currentColor">
          <rect x="1.5" y="1.5" width="7.5" height="7.5" rx="1.2" />
          <rect x="11" y="1.5" width="7.5" height="7.5" rx="1.2" opacity="0.8" />
          <rect x="1.5" y="11" width="7.5" height="7.5" rx="1.2" opacity="0.8" />
          <rect x="11" y="11" width="7.5" height="7.5" rx="1.2" opacity="0.6" />
        </svg>
      </span>
    );
  }

  return (
    <span
      aria-hidden="true"
      className="w-9 h-9 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-600 inline-flex items-center justify-center shrink-0"
    >
      <V22Icon name="shield" size={18} />
    </span>
  );
}

function readinessBadgeClasses(
  readiness: string,
  disconnected: boolean,
): string {
  if (disconnected) {
    return "bg-rose-50 text-rose-700 border-rose-200";
  }
  const upper = readiness.toUpperCase();
  if (upper.includes("READY") || upper.includes("VERIFIED") || upper.includes("ACTIVE")) {
    return "bg-emerald-50 text-emerald-700 border-emerald-200";
  }
  if (upper.includes("PENDING") || upper.includes("CONSENT")) {
    return "bg-amber-50 text-amber-700 border-amber-200";
  }
  return "bg-slate-100 text-slate-700 border-slate-200";
}

function senderInitials(sender: string | null | undefined): string {
  const cleaned = (sender || "").trim();
  if (!cleaned) return "EM";
  const local = cleaned.split("@")[0] || cleaned;
  const parts = local.split(/[._\-\s]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return local.slice(0, 2).toUpperCase();
}

function AttachmentReview({
  connection,
  message,
  attachment,
  refresh,
}: {
  connection: EmailConnection;
  message: EmailMessage;
  attachment: EmailAttachment;
  refresh: () => void;
}) {
  const uiText = useUiText();

  const [kind, setKind] = useState<EmailDocumentType | "">("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [result, setResult] = useState<EmailAttachment | null>(null);

  const current = result ?? attachment;
  const reviewable =
    current.processing_result === "PENDING_REVIEW" &&
    !connection.disconnected_at;

  async function importDocument() {
    if (!kind || busy || !reviewable) return;

    setBusy(true);
    setNotice("");

    try {
      const imported = await emailService.importAttachment(
        connection.id,
        message.id,
        attachment.id,
        kind,
      );

      setResult({
        ...attachment,
        ...imported,
      });

      setNotice(
        "Import response received. Open the linked document to follow processing.",
      );
    } catch (error) {
      setNotice(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="rounded-2xl border border-[#EAECF0] bg-[#FCFCFD] p-4 space-y-3.5 transition hover:border-[#D0D5DD]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <TonedIcon name="file" tone="blue" className="!w-10 !h-10 !rounded-xl" />
          <div className="min-w-0">
            <strong
              dir="auto"
              className="text-[13.5px] font-bold text-[#101828] block truncate"
            >
              {current.normalized_filename || "Unnamed attachment"}
            </strong>
            <p className="text-[12px] text-[#667085] mt-0.5">
              {current.mime_type || "Unknown type"}
              {" · "}
              {current.size_bytes}
              {uiText(" bytes")}
            </p>
          </div>
        </div>

        <LifecycleBadge status={current.processing_result} />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white border border-[#EAECF0] px-3 py-2 text-[12px]">
        <span className="text-[#475467]">
          {uiText("Import status:")}{" "}
          <strong className="font-semibold text-[#101828]">
            {current.processing_result}
          </strong>
        </span>
        <span className="text-[#667085] font-mono text-[11px] truncate max-w-full">
          {uiText("Source: ")}
          {connection.account_label} / {message.id} / {current.id}
        </span>
      </div>

      {current.document_id ? (
        <div className="pt-1">
          <Link
            to={`/documents/${encodeURIComponent(current.document_id)}`}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[12.5px] font-semibold text-[#1D63ED] hover:bg-blue-100/70 transition"
          >
            <V22Icon name="file" size={14} />
            <span>{uiText("Open linked document and preview")}</span>
            <V22Icon
              name="chevron-right"
              size={14}
              className="rtl:rotate-180"
            />
          </Link>
        </div>
      ) : (
        <p className="text-[12px] text-[#667085]">
          {uiText("Attachment content preview is unavailable before import.")}
        </p>
      )}

      {reviewable && (
        <form
          className="pt-3 border-t border-[#EAECF0] space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            void importDocument();
          }}
        >
          <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
            <label className="sm:col-span-6 block">
              <span className="block text-[12px] font-semibold text-[#344054] mb-1.5">
                {uiText("Review document type")}
              </span>
              <select
                value={kind}
                disabled={busy}
                onChange={(event) =>
                  setKind(event.target.value as EmailDocumentType | "")
                }
                className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828]"
              >
                <option value="">{uiText("Select type")}</option>
                <option value="INVOICE">{uiText("Invoice")}</option>
                <option value="PO">{uiText("Purchase order")}</option>
              </select>
            </label>

            <div className="sm:col-span-6">
              <button
                type="submit"
                className="df-btn df-btn--primary w-full !min-h-[40px]"
                disabled={!kind || busy}
              >
                <V22Icon name="upload" size={15} />
                <span>{busy ? "Importing…" : "Confirm type and import"}</span>
              </button>
            </div>
          </div>

          <small className="block text-[11.5px] text-[#667085]">
            {uiText(
              "Import queues extraction; it does not approve or post a financial transaction.",
            )}
          </small>
        </form>
      )}

      {busy && (
        <p role="status" className="text-[12.5px] font-medium text-[#1D63ED]">
          {uiText("Import request in progress…")}
        </p>
      )}

      {notice && (
        <p
          role="status"
          className="rounded-xl border border-blue-200 bg-[#EFF6FF] px-3.5 py-2.5 text-[12.5px] text-[#1E3A8A] flex flex-wrap items-center justify-between gap-2"
        >
          <span>{uiText(notice)}</span>
          <button
            type="button"
            className="font-semibold underline"
            onClick={() => {
              setResult(null);
              refresh();
            }}
          >
            {uiText("Refresh status")}
          </button>
        </p>
      )}
    </article>
  );
}

function MessageDetails({
  connection,
  message,
}: {
  connection: EmailConnection;
  message: EmailMessage;
}) {
  const uiText = useUiText();

  const load = useCallback(
    (signal: AbortSignal) =>
      emailService.attachments(connection.id, message.id, signal),
    [connection.id, message.id],
  );

  const resource = useWorkspaceResource(load);

  return (
    <section
      className="card-crisp p-5 sm:p-6 space-y-4"
      aria-label={uiText("Selected email")}
    >
      <div className="pb-4 border-b border-[#EAECF0] space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0">
            <span
              className="dfv-avatar !w-10 !h-10 shrink-0 mt-0.5"
              data-tone="blue"
              aria-hidden="true"
            >
              {senderInitials(message.sender_address)}
            </span>
            <div className="min-w-0">
              <h2
                dir="auto"
                className="text-[16px] font-bold text-[#101828] leading-snug"
              >
                {message.subject || "No subject"}
              </h2>
              <p dir="auto" className="text-[13px] text-[#344054] mt-0.5">
                {uiText("From: ")}
                <span className="font-medium">
                  {message.sender_address || "Unknown sender"}
                </span>
              </p>
              <p className="text-[12px] text-[#667085] mt-0.5">
                {uiText("Received: ")}
                {message.received_at || "Unknown"}
              </p>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 border border-blue-200 text-[11.5px] font-semibold text-[#1D63ED]">
            <V22Icon name="review" size={13} />
            <span>
              {uiText("Message classification:")}{" "}
              {message.classification || "Not available"}
            </span>
          </span>
        </div>

        <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] px-3.5 py-2.5 flex items-center gap-2 text-[12px] text-[#667085]">
          <V22Icon name="info" size={15} className="text-[#98A2B3] shrink-0" />
          <span>
            {uiText(
              "Email body preview and AI confidence are not provided by this API.",
            )}
          </span>
        </div>
      </div>

      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[14.5px] font-bold text-[#101828]">
          {uiText("Attachments")}
        </h3>
        {resource.data && (
          <span className="px-2 py-0.5 rounded-full bg-[#F2F4F7] text-[11.5px] font-semibold text-[#475467] tabular-nums">
            {resource.data.length}
          </span>
        )}
      </div>

      {resource.loading && (
        <p role="status" className="text-[13px] text-[#667085]">
          {uiText("Loading attachments…")}
        </p>
      )}

      {resource.error && (
        <p
          role="alert"
          className="local-message local-message--error flex items-center justify-between gap-2"
        >
          <span>{uiText("Unable to load attachments.")}</span>
          <button
            type="button"
            className="df-btn !min-h-[30px]"
            onClick={resource.refresh}
          >
            {uiText("Retry")}
          </button>
        </p>
      )}

      {!resource.loading && !resource.error && resource.data?.length === 0 && (
        <div className="rounded-xl border border-dashed border-[#D0D5DD] bg-[#F8FAFC] py-8 px-4 text-center text-[13px] text-[#667085]">
          {uiText("No attachments.")}
        </div>
      )}

      {!resource.loading && !resource.error && (resource.data?.length ?? 0) > 0 && (
        <div className="space-y-3">
          {resource.data?.map((attachment) => (
            <AttachmentReview
              key={attachment.id}
              connection={connection}
              message={message}
              attachment={attachment}
              refresh={resource.refresh}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function AccountInbox({ connection }: { connection: EmailConnection }) {
  const uiText = useUiText();

  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [summary, setSummary] = useState<EmailSyncResult | null>(null);

  const load = useCallback(
    (signal: AbortSignal) =>
      emailService.messages(connection.id, offset, signal),
    [connection.id, offset],
  );

  const resource = useWorkspaceResource(load);

  const messages =
    resource.loading || resource.error ? [] : (resource.data ?? []);
  const message = messages.find((item) => item.id === selected);
  const isDisconnected = Boolean(connection.disconnected_at);

  async function sync() {
    if (busy || isDisconnected) return;

    setBusy(true);
    setNotice("");
    setSummary(null);

    try {
      setSummary(await emailService.sync(connection.id));
    } catch (error) {
      setNotice(errorText(error));
    } finally {
      setBusy(false);
      setSelected(null);
      resource.refresh();
    }
  }

  return (
    <section className="space-y-4">
      <div className="card-crisp p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <ProviderGlyph provider={connection.provider} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <strong className="text-[14px] font-bold text-[#101828] truncate">
                {connection.account_label}
              </strong>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${readinessBadgeClasses(
                  connection.readiness,
                  isDisconnected,
                )}`}
              >
                <span className="w-1.5 h-1.5 rounded-full bg-current" />
                <span>
                  {isDisconnected ? uiText("Disconnected") : connection.readiness}
                </span>
              </span>
            </div>
            <p className="text-[12.5px] text-[#667085] mt-0.5">
              {uiText("Provider readiness:")}{" "}
              <strong className="font-semibold text-[#344054]">
                {connection.readiness}
              </strong>
              {isDisconnected && " · Disconnected"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="df-btn df-btn--primary !min-h-[38px]"
            disabled={busy || isDisconnected}
            onClick={() => void sync()}
          >
            <V22Icon
              name="refresh"
              size={14}
              className={busy ? "spinner" : ""}
            />
            <span>{busy ? "Synchronizing…" : "Sync email"}</span>
          </button>

          <button
            type="button"
            className="df-btn !min-h-[38px]"
            disabled={busy}
            onClick={() => {
              setSelected(null);
              resource.refresh();
            }}
          >
            <V22Icon name="refresh" size={14} />
            <span>{uiText("Refresh inbox")}</span>
          </button>
        </div>
      </div>

      {isDisconnected && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 flex items-start gap-2.5 text-[12.5px] text-amber-900">
          <V22Icon name="alert" size={16} className="text-amber-600 shrink-0 mt-0.5" />
          <span>
            {uiText(
              "This mailbox connection is disconnected. Synchronization and new attachment imports are disabled while previously imported documents remain preserved.",
            )}
          </span>
        </div>
      )}

      {notice && (
        <p role="alert" className="local-message local-message--error">
          {uiText(notice)}
        </p>
      )}

      {summary && (
        <p role="status" className="local-message local-message--success">
          {uiText("Messages: ")}
          {summary.messages}
          {" · Documents: "}
          {summary.documents}
          {" · Duplicates: "}
          {summary.duplicates}
          {" · Review: "}
          {summary.review}
          {" · Rejected: "}
          {summary.rejected}.{" "}
          {summary.has_more
            ? "More pages remain; sync again to continue."
            : "Sync batch finished."}
        </p>
      )}

      {resource.loading && (
        <div
          role="status"
          className="card-crisp py-8 px-4 flex items-center justify-center gap-2.5 text-[13px] text-[#667085]"
        >
          <span className="local-spinner" aria-hidden="true" />
          <span>{uiText("Loading inbox…")}</span>
        </div>
      )}

      {resource.error && (
        <p
          role="alert"
          className="local-message local-message--error flex items-center justify-between gap-2"
        >
          <span>{uiText("Unable to load inbox.")}</span>
          <button
            type="button"
            className="df-btn !min-h-[30px]"
            onClick={resource.refresh}
          >
            {uiText("Retry")}
          </button>
        </p>
      )}

      {!resource.loading && !resource.error && messages.length === 0 && (
        <div className="card-crisp py-10 px-6 text-center space-y-2">
          <TonedIcon name="email" tone="slate" className="mx-auto" />
          <p className="text-[13.5px] font-semibold text-[#101828]">
            {uiText("No messages on this page.")}
          </p>
          <p className="text-[12.5px] text-[#667085]">
            {uiText(
              "Run Sync email to check for new read-only messages from your authorized provider.",
            )}
          </p>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <section
          aria-label={uiText("Email threads")}
          className="lg:col-span-5 card-crisp p-5 space-y-3.5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-[15px] font-bold text-[#101828]">
              {uiText("Threads on this page")}
            </h2>
            <span className="px-2 py-0.5 rounded-full bg-[#F2F4F7] text-[11.5px] font-semibold text-[#475467] tabular-nums">
              {messages.length}
            </span>
          </div>

          <div className="space-y-2.5">
            {groupEmailThreads(messages).map((group, idx) => (
              <V22Accordion
                key={group[0].id}
                defaultOpen
                variant="subtle"
                titleDir="auto"
                buttonAriaLabel={`${uiText("Toggle thread")} ${idx + 1} (${group.length})`}
                title={group[0].subject || "No subject"}
                badge={
                  <span className="px-1.5 py-0.5 rounded-md bg-white border border-[#EAECF0] text-[11px] font-semibold text-[#667085] tabular-nums">
                    {group.length}
                  </span>
                }
              >
                <div className="space-y-1.5 pt-1">
                  {group.map((item) => {
                    const active = selected === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelected(item.id)}
                        className={`w-full text-start rounded-xl border p-3 flex items-start gap-2.5 transition-all ${
                          active
                            ? "border-[#1D63ED] bg-[#EFF6FF] ring-1 ring-[#1D63ED]"
                            : "border-[#EAECF0] bg-white hover:border-[#D0D5DD] hover:bg-[#F8FAFC]"
                        }`}
                      >
                        <span
                          className="dfv-avatar !w-8 !h-8 !text-[10.5px] shrink-0 mt-0.5"
                          data-tone={active ? "blue" : "slate"}
                          aria-hidden="true"
                        >
                          {senderInitials(item.sender_address)}
                        </span>
                        <span className="min-w-0 flex-1 block space-y-0.5">
                          <strong
                            dir="auto"
                            className="text-[13px] font-semibold text-[#101828] block truncate"
                          >
                            {item.subject || "No subject"}
                          </strong>
                          <span
                            dir="auto"
                            className="text-[12px] text-[#475467] block truncate"
                          >
                            {item.sender_address || "Unknown sender"}
                          </span>
                          <small className="text-[11px] text-[#667085] block">
                            {item.received_at || "Unknown date"}
                          </small>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </V22Accordion>
            ))}
          </div>

          <div className="local-pagination">
            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={offset === 0 || resource.loading}
              onClick={() => {
                setSelected(null);
                setOffset(Math.max(0, offset - EMAIL_PAGE_SIZE));
              }}
            >
              {uiText("Previous")}
            </button>

            <span className="tabular-nums">
              {uiText("Page ")}
              {offset / EMAIL_PAGE_SIZE + 1}
            </span>

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={messages.length < EMAIL_PAGE_SIZE || resource.loading}
              onClick={() => {
                setSelected(null);
                setOffset(offset + EMAIL_PAGE_SIZE);
              }}
            >
              {uiText("Next")}
            </button>
          </div>
        </section>

        <div className="lg:col-span-7">
          {message ? (
            <MessageDetails
              key={message.id}
              connection={connection}
              message={message}
            />
          ) : (
            <div className="card-crisp py-16 px-6 text-center space-y-2.5">
              <TonedIcon
                name="email"
                tone="blue"
                className="!w-12 !h-12 !rounded-2xl mx-auto"
              />
              <h3 className="text-[14.5px] font-bold text-[#101828]">
                {uiText("No email message selected")}
              </h3>
              <p className="text-[13px] text-[#667085] max-w-sm mx-auto">
                {uiText(
                  "Select a message to inspect its source and attachments.",
                )}
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

const PROVIDERS: readonly {
  id: EmailConnection["provider"];
  title: string;
  scope: string;
  desc: string;
}[] = [
  {
    id: "GMAIL",
    title: "Gmail",
    scope: "gmail.readonly",
    desc: "Google Workspace read-only OAuth consent",
  },
  {
    id: "MICROSOFT365",
    title: "Microsoft 365 / Outlook",
    scope: "Mail.Read",
    desc: "Microsoft Entra read-only mailbox scope",
  },
  {
    id: "IMAP",
    title: "Authorized business IMAP",
    scope: "Read-only IMAP",
    desc: "Provisioned read-only corporate mail session",
  },
];

function ConnectionSetup({
  connection,
  open,
  onToggle,
  refresh,
}: {
  connection?: EmailConnection;
  open: boolean;
  onToggle: (next: boolean) => void;
  refresh: () => void;
}) {
  const uiText = useUiText();

  const [provider, setProvider] =
    useState<EmailConnection["provider"]>("GMAIL");
  const [label, setLabel] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const error = params.get("error");

    if (!code && !error) return;

    const id = sessionStorage.getItem("docflow-email-oauth-connection");

    window.history.replaceState(
      window.history.state,
      "",
      window.location.pathname + window.location.hash,
    );

    if (error) {
      sessionStorage.removeItem("docflow-email-oauth-connection");
      setNotice("Google authorization was cancelled or rejected.");
      return;
    }

    if (!id || !state || !code) {
      setNotice("OAuth callback information is incomplete.");
      return;
    }

    sessionStorage.removeItem("docflow-email-oauth-connection");

    void emailService
      .oauthCallback(id, state, code)
      .then(() => {
        setNotice("Mailbox authorized successfully.");
        refresh();
      })
      .catch(() => {
        setNotice("OAuth callback failed. Check backend configuration.");
      });
  }, [refresh]);

  async function change(disconnect: boolean) {
    if (
      busy ||
      (!disconnect && (!label.trim() || !consent)) ||
      (disconnect && !connection)
    )
      return;

    setBusy(true);
    setNotice("");

    try {
      if (disconnect && connection) {
        await emailService.disconnect(connection.id);
        setNotice(
          "Connection disconnected. Previously imported records are retained according to company policy.",
        );
      } else {
        await emailService.connect(provider, label.trim());
        setNotice(
          "Consent record created. Provider authorization is still required; this is not a live connection.",
        );
        setLabel("");
        setConsent(false);
      }
      refresh();
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const isDisconnected = Boolean(connection?.disconnected_at);

  return (
    <V22Accordion
      variant="card"
      open={open}
      onToggle={onToggle}
      icon={<TonedIcon name="email" tone="blue" className="!w-10 !h-10 !rounded-xl" />}
      title={uiText("Manage email connection")}
      subtitle={uiText(
        "Configure read-only mailbox consent, OAuth authorization, or account disconnection.",
      )}
      badge={
        connection ? (
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${readinessBadgeClasses(
              connection.readiness,
              isDisconnected,
            )}`}
          >
            <span className="w-1.5 h-1.5 rounded-full bg-current" />
            <span>
              {isDisconnected
                ? uiText("Disconnected")
                : connection.account_label}
            </span>
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border bg-amber-50 text-amber-700 border-amber-200">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
            <span>{uiText("Setup required")}</span>
          </span>
        )
      }
    >
      <div className="pt-3 space-y-5">
        <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] px-4 py-3 flex items-start gap-2.5 text-[12.5px] text-[#475467]">
          <V22Icon name="shield" size={16} className="text-[#1D63ED] shrink-0 mt-0.5" />
          <span>
            {uiText(
              "Gmail uses read-only mail access, Microsoft 365 uses Mail.Read, and IMAP must use an authorized read-only session. No mailbox password is collected.",
            )}
          </span>
        </div>

        {/* VISUAL PROVIDER CARDS */}
        <div
          className="grid grid-cols-1 md:grid-cols-3 gap-3"
          role="group"
          aria-label={uiText("Select email provider")}
        >
          {PROVIDERS.map((item) => {
            const active = provider === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={active}
                disabled={busy}
                onClick={() => setProvider(item.id)}
                className="df-choice-card p-3.5 text-start flex items-start gap-3"
              >
                <ProviderGlyph provider={item.id} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-1.5">
                    <strong className="text-[13px] font-bold text-[#101828] break-words">
                      {uiText(item.title)}
                    </strong>
                  </div>
                  <span className="mt-1 inline-block px-1.5 py-0.5 rounded bg-white border border-[#EAECF0] font-mono text-[10.5px] font-semibold text-[#1D63ED]">
                    {uiText(item.scope)}
                  </span>
                  <p className="mt-1 text-[11.5px] text-[#667085] leading-snug">
                    {uiText(item.desc)}
                  </p>
                </div>
              </button>
            );
          })}
        </div>

        <form
          className="email-card !p-4 !bg-[var(--df-subtle)] space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            void change(false);
          }}
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label>
              {uiText("Provider")}
              <select
                value={provider}
                onChange={(e) =>
                  setProvider(e.target.value as EmailConnection["provider"])
                }
              >
                <option value="GMAIL">Gmail</option>
                <option value="MICROSOFT365">Microsoft 365 / Outlook</option>
                <option value="IMAP">
                  {uiText("Authorized business IMAP")}
                </option>
              </select>
            </label>

            <label>
              {uiText("Account label")}
              <input
                required
                maxLength={254}
                placeholder="invoices@company.com"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
              />
            </label>
          </div>

          <label className="rounded-xl border border-[#EAECF0] bg-white p-3.5 flex items-start gap-3 text-[12.5px] font-medium text-[#344054] cursor-pointer">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 rounded border-[#D0D5DD] text-[#1D63ED]"
            />
            <span>
              {uiText(
                "I authorize read-only access to this company mailbox and understand imported records may be retained.",
              )}
            </span>
          </label>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              className="df-btn df-btn--primary"
              disabled={busy || !consent || !label.trim()}
              type="submit"
            >
              <V22Icon name="check-circle" size={15} />
              <span>{uiText("Create consent record")}</span>
            </button>

            {connection &&
              (connection.provider === "GMAIL" ||
                connection.provider === "MICROSOFT365") && (
                <button
                  type="button"
                  className="df-btn"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setNotice("");
                    try {
                      const result = await emailService.oauthStart(
                        connection.id,
                      );
                      const target = new URL(result.authorization_url);
                      if (
                        target.protocol !== "https:" ||
                        ![
                          "accounts.google.com",
                          "login.microsoftonline.com",
                        ].includes(target.hostname)
                      ) {
                        throw new Error("Unexpected OAuth destination");
                      }
                      sessionStorage.setItem(
                        "docflow-email-oauth-connection",
                        connection.id,
                      );
                      window.location.assign(target.href);
                    } catch {
                      setNotice(
                        "Authorization could not start. Check provider configuration.",
                      );
                      setBusy(false);
                    }
                  }}
                >
                  <V22Icon name="shield" size={15} />
                  <span>
                    {connection.provider === "GMAIL"
                      ? "Authorize Gmail"
                      : "Authorize Microsoft 365"}
                  </span>
                </button>
              )}

            {connection && !connection.disconnected_at && (
              <button
                type="button"
                className="df-btn df-btn--danger"
                disabled={busy}
                onClick={() => {
                  if (
                    window.confirm(uiText("Disconnect the selected email account?"))
                  ) {
                    void change(true);
                  }
                }}
              >
                {uiText("Disconnect selected account")}
              </button>
            )}
          </div>
        </form>

        {notice && (
          <p role="status" className="local-notice">
            {uiText(notice)}
          </p>
        )}
      </div>
    </V22Accordion>
  );
}

function Inbox() {
  const uiText = useUiText();

  const load = useCallback(
    (signal: AbortSignal) => emailService.connections(signal),
    [],
  );

  const resource = useWorkspaceResource(load);
  const [selected, setSelected] = useState("");
  const [tab, setTab] = useState<"email" | "eta">("email");
  const [setupOpen, setSetupOpen] = useState(false);

  const connections = resource.data ?? [];
  const connection =
    connections.find((item) => item.id === selected) ?? connections[0];

  return (
    <AriesWorkspace
      active="email"
      title={uiText("Email Inbox")}
      description={uiText(
        "Review read-only email sources and import documents.",
      )}
    >
      <div className="email-inbox">
        {/* TOP INTEGRATION CHANNEL HEADER */}
        <div className="card-crisp p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-3">
          <nav
            className="operations-tabs !border-0 !shadow-none !p-1 !bg-[var(--df-raised)]"
            aria-label={uiText("Integration views")}
          >
            <button
              type="button"
              aria-pressed={tab === "email"}
              onClick={() => setTab("email")}
            >
              <V22Icon name="email" size={15} />
              <span>{uiText("Email Inbox")}</span>
            </button>

            <button
              type="button"
              aria-pressed={tab === "eta"}
              onClick={() => setTab("eta")}
            >
              <V22Icon name="building" size={15} />
              <span>{uiText("ETA eInvoicing")}</span>
            </button>
          </nav>

          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#F8FAFC] border border-[#EAECF0] text-[11.5px] font-semibold text-[#475467]">
            <V22Icon name="lock" size={13} className="text-[#1D63ED]" />
            <span>{uiText("Read-only ingestion · Human review required")}</span>
          </span>
        </div>

        {tab === "eta" ? (
          <EtaPanel />
        ) : (
          <>
            <ConnectionSetup
              connection={connection}
              open={setupOpen}
              onToggle={setSetupOpen}
              refresh={resource.refresh}
            />

            {resource.loading && (
              <div
                role="status"
                className="card-crisp py-8 px-4 flex items-center justify-center gap-2.5 text-[13px] text-[#667085]"
              >
                <span className="local-spinner" aria-hidden="true" />
                <span>{uiText("Loading email accounts…")}</span>
              </div>
            )}

            {resource.error && (
              <p
                role="alert"
                className="local-message local-message--error flex items-center justify-between gap-2"
              >
                <span>{uiText("Unable to load email accounts.")}</span>
                <button
                  type="button"
                  className="df-btn !min-h-[30px]"
                  onClick={resource.refresh}
                >
                  {uiText("Retry")}
                </button>
              </p>
            )}

            {!resource.loading && !resource.error && connections.length === 0 && (
              <section className="card-crisp p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-5">
                <div className="flex items-start gap-3.5">
                  <TonedIcon
                    name="email"
                    tone="blue"
                    className="!w-11 !h-11 !rounded-2xl shrink-0"
                  />
                  <div className="space-y-1">
                    <h2 className="text-[16px] font-bold text-[#101828]">
                      {uiText(
                        "No email accounts connected. Authorized connection setup is required.",
                      )}
                    </h2>
                    <p className="text-[13px] text-[#667085] max-w-xl leading-relaxed">
                      {uiText(
                        "Connect a company Gmail, Microsoft 365, or read-only IMAP mailbox to inspect incoming attachments and queue invoices or purchase orders for extraction.",
                      )}
                    </p>
                  </div>
                </div>

                {!setupOpen && (
                  <button
                    type="button"
                    onClick={() => setSetupOpen(true)}
                    className="df-btn df-btn--primary shrink-0 self-start sm:self-center"
                  >
                    <V22Icon name="plus" size={15} />
                    <span>{uiText("Configure connection")}</span>
                  </button>
                )}
              </section>
            )}

            {!resource.loading && !resource.error && connection && (
              <>
                <div className="email-card space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <label className="w-full sm:max-w-sm">
                      {uiText("Email account")}
                      <select
                        value={connection.id}
                        onChange={(event) => setSelected(event.target.value)}
                      >
                        {connections.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.account_label} ({item.provider})
                          </option>
                        ))}
                      </select>
                    </label>

                    {connections.length > 1 && (
                      <div className="flex flex-wrap gap-2">
                        {connections.map((item) => {
                          const active = item.id === connection.id;
                          return (
                            <button
                              key={item.id}
                              type="button"
                              aria-pressed={active}
                              onClick={() => setSelected(item.id)}
                              className="df-choice-card !rounded-xl px-3 py-1.5 text-[12px] font-semibold inline-flex items-center gap-2"
                            >
                              <span
                                className={`w-1.5 h-1.5 rounded-full ${
                                  item.disconnected_at
                                    ? "bg-rose-500"
                                    : "bg-emerald-500"
                                }`}
                              />
                              <span>{item.account_label}</span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>

                <AccountInbox key={connection.id} connection={connection} />
              </>
            )}
          </>
        )}
      </div>
    </AriesWorkspace>
  );
}

export default function EmailInboxPage() {
  const uiText = useUiText();
  const { user } = useAuth();

  useEffect(() => {
    document.title = "Email Inbox | DocFlow AI";
  }, []);

  if (!canManageEmail(user?.role)) {
    return (
      <p role="alert" className="local-message local-message--error m-6">
        {uiText(
          "Access denied. Email inbox requires company settings permission.",
        )}
      </p>
    );
  }

  return <Inbox key={user?.id} />;
}
