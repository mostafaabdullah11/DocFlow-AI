import { useUiText } from "../context/LanguageContext";
import {
    useCallback,
    useEffect,
    useState,
} from "react";

import { Link } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import { useAuth } from "../context/AuthContext";

import {
    useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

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

import "../styles/emailInbox.css";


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


    const [kind, setKind] =
        useState<EmailDocumentType | "">("");

    const [busy, setBusy] = useState(false);

    const [notice, setNotice] = useState("");

    const [result, setResult] =
        useState<EmailAttachment | null>(null);

    const current = result ?? attachment;

    const reviewable =
        current.processing_result === "PENDING_REVIEW"
        && !connection.disconnected_at;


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
                "Import response received. Open the linked document to follow processing."
            );

        } catch (error) {

            setNotice(errorText(error));

        } finally {

            setBusy(false);

        }

    }


    return (
        <article className="email-card">

            <strong dir="auto">
                {current.normalized_filename || "Unnamed attachment"}
            </strong>

            <p>
                {current.mime_type || "Unknown type"}
                {" Â· "}
                {current.size_bytes}{uiText(" bytes")}</p>

            <p>{uiText("Import status:")}{" "}
                <strong>{current.processing_result}</strong>
            </p>

            <small>{uiText("Source: ")}{connection.account_label}
                {" / Message "}{message.id}
                {" / Attachment "}{current.id}
            </small>

            {current.document_id ? (

                <p>
                    <Link
                        to={`/documents/${encodeURIComponent(current.document_id)}`}
                    >{uiText("Open linked document and preview")}</Link>
                </p>

            ) : (

                <p>{uiText("Attachment content preview is unavailable before import.")}</p>

            )}

            {reviewable && (
                <form
                    onSubmit={event => {
                        event.preventDefault();
                        void importDocument();
                    }}
                >

                    <label>{uiText("Review document type")}<select
                            value={kind}
                            disabled={busy}
                            onChange={event =>
                                setKind(event.target.value as EmailDocumentType | "")
                            }
                        >
                            <option value="">{uiText("Select type")}</option>
                            <option value="INVOICE">{uiText("Invoice")}</option>
                            <option value="PO">{uiText("Purchase order")}</option>
                        </select>
                    </label>

                    <button type="submit" disabled={!kind || busy}>
                        {busy ? "Importingâ€¦" : "Confirm type and import"}
                    </button>

                    <small>{uiText("Import queues extraction; it does not approve or post a financial transaction.")}</small>

                </form>
            )}

            {busy && (
                <p role="status">{uiText("Import request in progressâ€¦")}</p>
            )}

            {notice && (
                <p role="status">
                    {notice}
                    <button
                        type="button"
                        onClick={() => {
                            setResult(null);
                            refresh();
                        }}
                    >{uiText("Refresh status")}</button>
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
            emailService.attachments(
                connection.id,
                message.id,
                signal,
            ),
        [connection.id, message.id],
    );

    const resource = useWorkspaceResource(load);

    return (
        <section
            className="email-card"
            aria-label={uiText("Selected email")}
        >

            <h2 dir="auto">
                {message.subject || "No subject"}
            </h2>

            <p dir="auto">{uiText("From: ")}{message.sender_address || "Unknown sender"}
            </p>

            <p>{uiText("Received: ")}{message.received_at || "Unknown"}
            </p>

            <p>{uiText("Message classification:")}{" "}
                {message.classification || "Not available"}
            </p>

            <p>{uiText("Email body preview and AI confidence are not provided by this API.")}</p>

            <h3>{uiText("Attachments")}</h3>

            {resource.loading && (
                <p role="status">{uiText("Loading attachmentsâ€¦")}</p>
            )}

            {resource.error && (
                <p role="alert">{uiText("Unable to load attachments.")}<button onClick={resource.refresh}>{uiText("Retry")}</button>
                </p>
            )}

            {!resource.loading
                && !resource.error
                && resource.data?.length === 0
                && <p>{uiText("No attachments.")}</p>}

            {!resource.loading
                && !resource.error
                && resource.data?.map(attachment => (
                    <AttachmentReview
                        key={attachment.id}
                        connection={connection}
                        message={message}
                        attachment={attachment}
                        refresh={resource.refresh}
                    />
                ))}

        </section>
    );

}


function AccountInbox({
    connection,
}: {
    connection: EmailConnection;
}) {
  const uiText = useUiText();


    const [offset, setOffset] = useState(0);

    const [selected, setSelected] =
        useState<string | null>(null);

    const [busy, setBusy] = useState(false);

    const [notice, setNotice] = useState("");

    const [summary, setSummary] =
        useState<EmailSyncResult | null>(null);

    const load = useCallback(
        (signal: AbortSignal) =>
            emailService.messages(
                connection.id,
                offset,
                signal,
            ),
        [connection.id, offset],
    );

    const resource = useWorkspaceResource(load);

    const messages =
        resource.loading || resource.error
            ? []
            : resource.data ?? [];

    const message = messages.find(
        item => item.id === selected
    );


    async function sync() {

        if (busy || connection.disconnected_at) return;

        setBusy(true);
        setNotice("");
        setSummary(null);

        try {

            setSummary(
                await emailService.sync(connection.id)
            );

        } catch (error) {

            setNotice(errorText(error));

        } finally {

            setBusy(false);
            setSelected(null);
            resource.refresh();

        }

    }


    return (
        <section>

            <div className="email-toolbar">

                <p>{uiText("Provider readiness:")}{" "}
                    <strong>{connection.readiness}</strong>
                    {connection.disconnected_at && " Â· Disconnected"}
                </p>

                <button
                    disabled={busy || !!connection.disconnected_at}
                    onClick={() => void sync()}
                >
                    {busy ? "Synchronizingâ€¦" : "Sync email"}
                </button>

                <button
                    disabled={busy}
                    onClick={() => {
                        setSelected(null);
                        resource.refresh();
                    }}
                >{uiText("Refresh inbox")}</button>

            </div>

            {notice && <p role="alert">{notice}</p>}

            {summary && (
                <p role="status">{uiText("Messages: ")}{summary.messages}
                    {" Â· Documents: "}{summary.documents}
                    {" Â· Duplicates: "}{summary.duplicates}
                    {" Â· Review: "}{summary.review}
                    {" Â· Rejected: "}{summary.rejected}.
                    {" "}
                    {summary.has_more
                        ? "More pages remain; sync again to continue."
                        : "Sync batch finished."}
                </p>
            )}

            {resource.loading && (
                <p role="status">{uiText("Loading inboxâ€¦")}</p>
            )}

            {resource.error && (
                <p role="alert">{uiText("Unable to load inbox.")}<button onClick={resource.refresh}>{uiText("Retry")}</button>
                </p>
            )}

            {!resource.loading
                && !resource.error
                && messages.length === 0
                && <p>{uiText("No messages on this page.")}</p>}

            <div className="email-grid">

                <section
                    aria-label={uiText("Email threads")}
                    className="email-card"
                >

                    <h2>{uiText("Threads on this page")}</h2>

                    {groupEmailThreads(messages).map(group => (
                        <details key={group[0].id} open>

                            <summary dir="auto">
                                {group[0].subject || "No subject"}
                                {" ("}{group.length}{")"}
                            </summary>

                            {group.map(item => (
                                <button
                                    key={item.id}
                                    type="button"
                                    className="email-message"
                                    aria-pressed={selected === item.id}
                                    onClick={() => setSelected(item.id)}
                                >

                                    <strong dir="auto">
                                        {item.subject || "No subject"}
                                    </strong>

                                    <span dir="auto">
                                        {item.sender_address || "Unknown sender"}
                                    </span>

                                    <small>
                                        {item.received_at || "Unknown date"}
                                    </small>

                                </button>
                            ))}

                        </details>
                    ))}

                    <div className="email-toolbar">

                        <button
                            disabled={offset === 0 || resource.loading}
                            onClick={() => {
                                setSelected(null);
                                setOffset(
                                    Math.max(0, offset - EMAIL_PAGE_SIZE)
                                );
                            }}
                        >{uiText("Previous")}</button>

                        <span>{uiText("Page ")}{offset / EMAIL_PAGE_SIZE + 1}
                        </span>

                        <button
                            disabled={
                                messages.length < EMAIL_PAGE_SIZE
                                || resource.loading
                            }
                            onClick={() => {
                                setSelected(null);
                                setOffset(offset + EMAIL_PAGE_SIZE);
                            }}
                        >{uiText("Next")}</button>

                    </div>

                </section>

                {message ? (

                    <MessageDetails
                        key={message.id}
                        connection={connection}
                        message={message}
                    />

                ) : (

                    <p className="email-card">{uiText("Select a message to inspect its source and attachments.")}</p>

                )}

            </div>

        </section>
    );

}


function ConnectionSetup({
    connection,
    refresh,
}: {
    connection?: EmailConnection;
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

        const id = sessionStorage.getItem(
            "docflow-email-oauth-connection"
        );

        // Clear one-time credentials from browser history.
        window.history.replaceState(
            window.history.state, "",
            window.location.pathname + window.location.hash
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

        void emailService.oauthCallback(id, state, code)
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
            busy
            || (!disconnect && (!label.trim() || !consent))
            || (disconnect && !connection)
        ) return;

        setBusy(true);
        setNotice("");

        try {

            if (disconnect && connection) {

                await emailService.disconnect(connection.id);

                setNotice(
                    "Connection disconnected. Previously imported records are retained according to company policy."
                );

            } else {

                await emailService.connect(
                    provider,
                    label.trim(),
                );

                setNotice(
                    "Consent record created. Provider authorization is still required; this is not a live connection."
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


    return (
        <details className="email-card">

            <summary>{uiText("Manage email connection")}</summary>

            <p>{uiText("Gmail uses read-only mail access, Microsoft 365 uses Mail.Read, and IMAP must use an authorized read-only session. No mailbox password is collected.")}</p>

            <form
                onSubmit={e => {
                    e.preventDefault();
                    void change(false);
                }}
            >

                <label>{uiText("Provider")}<select
                        value={provider}
                        onChange={e =>
                            setProvider(
                                e.target.value as EmailConnection["provider"]
                            )
                        }
                    >
                        <option value="GMAIL">Gmail</option>
                        <option value="MICROSOFT365">
                            Microsoft 365 / Outlook
                        </option>
                        <option value="IMAP">{uiText("Authorized business IMAP")}</option>
                    </select>
                </label>

                <label>{uiText("Account label")}<input
                        required
                        maxLength={254}
                        value={label}
                        onChange={e => setLabel(e.target.value)}
                    />
                </label>

                <label>
                    <input
                        type="checkbox"
                        checked={consent}
                        onChange={e => setConsent(e.target.checked)}
                    />{uiText("I authorize read-only access to this company mailbox and understand imported records may be retained.")}</label>

                <button
                    disabled={busy || !consent || !label.trim()}
                    type="submit"
                >{uiText("Create consent record")}</button>

            </form>

            {connection &&
                (connection.provider === "GMAIL" ||
                 connection.provider === "MICROSOFT365") && (
                <button
                    type="button"
                    disabled={busy}
                    onClick={async () => {
                        setBusy(true);
                        setNotice("");
                        try {
                            const result = await emailService.oauthStart(connection.id);
                            const target = new URL(result.authorization_url);
                            if (target.protocol !== "https:" ||
                                !["accounts.google.com", "login.microsoftonline.com"]
                                    .includes(target.hostname)) {
                                throw new Error("Unexpected OAuth destination");
                            }
                            sessionStorage.setItem(
                                "docflow-email-oauth-connection",
                                connection.id,
                            );
                            window.location.assign(target.href);
                        } catch {
                            setNotice("Authorization could not start. Check provider configuration.");
                            setBusy(false);
                        }
                    }}
                >
                    {connection.provider === "GMAIL"
                        ? "Authorize Gmail"
                        : "Authorize Microsoft 365"}
                </button>
            )}

            {connection && !connection.disconnected_at && (

                <button
                    type="button"
                    disabled={busy}
                    onClick={() => {
                        if (
                            window.confirm(
                                "Disconnect the selected email account?"
                            )
                        ) void change(true);
                    }}
                >{uiText("Disconnect selected account")}</button>

            )}

            {notice && <p role="status">{notice}</p>}

        </details>
    );

}


function Inbox() {
  const uiText = useUiText();


    const load = useCallback(
        (signal: AbortSignal) =>
            emailService.connections(signal),
        [],
    );

    const resource = useWorkspaceResource(load);

    const [selected, setSelected] = useState("");

    const [tab, setTab] =
        useState<"email" | "eta">("email");

    const connections = resource.data ?? [];

    const connection =
        connections.find(item => item.id === selected)
        ?? connections[0];

    return (
        <AriesWorkspace
            active="email"
            title={uiText("Email Inbox")}
            description={uiText("Review read-only email sources and import documents.")}
        >

            <div className="email-inbox">

                <nav
                    className="email-toolbar"
                    aria-label={uiText("Integration views")}
                >

                    <button
                        type="button"
                        aria-pressed={tab === "email"}
                        onClick={() => setTab("email")}
                    >{uiText("Email Inbox")}</button>

                    <button
                        type="button"
                        aria-pressed={tab === "eta"}
                        onClick={() => setTab("eta")}
                    >{uiText("ETA eInvoicing")}</button>

                </nav>

                {tab === "eta" ? (

                    <EtaPanel />

                ) : (

                    <>

                        <ConnectionSetup
                            connection={connection}
                            refresh={resource.refresh}
                        />

                        {resource.loading && (
                            <p role="status">{uiText("Loading email accountsâ€¦")}</p>
                        )}

                        {resource.error && (
                            <p role="alert">{uiText("Unable to load email accounts.")}<button onClick={resource.refresh}>{uiText("Retry")}</button>
                            </p>
                        )}

                        {!resource.loading
                            && !resource.error
                            && connections.length === 0
                            && <p>{uiText("No email accounts connected. Authorized connection setup is required.")}</p>}

                        {!resource.loading
                            && !resource.error
                            && connection
                            && (
                                <>

                                    <label>{uiText("Email account")}<select
                                            value={connection.id}
                                            onChange={event =>
                                                setSelected(event.target.value)
                                            }
                                        >
                                            {connections.map(item => (
                                                <option
                                                    key={item.id}
                                                    value={item.id}
                                                >
                                                    {item.account_label}
                                                    {" ("}{item.provider}{")"}
                                                </option>
                                            ))}
                                        </select>
                                    </label>

                                    <AccountInbox
                                        key={connection.id}
                                        connection={connection}
                                    />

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
            <p role="alert">{uiText("Access denied. Email inbox requires company settings permission.")}</p>
        );

    }

    return <Inbox key={user?.id} />;

}
