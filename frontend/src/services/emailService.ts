import { api } from "./api";

import type {
    EmailConnection,
    EmailMessage,
    EmailAttachment,
    EmailSyncResult,
    EmailDocumentType,
    EmailImportResult,
} from "../types/email";


export const EMAIL_PAGE_SIZE = 20;


export function canManageEmail(
    role: unknown,
): boolean {

    return role === "ADMIN"
        || role === "OWNER";
}


const connectionPath = (id: string) =>
    `/email/connections/${encodeURIComponent(id)}`;


const messagePath = (
    connection: string,
    message: string,
) =>
    `${connectionPath(connection)}/messages/${encodeURIComponent(message)}`;


export const emailService = {

    oauthStart: (id: string, reconnect = false) =>
        api.post<{ authorization_url: string; expires_in: number }>(
            `${connectionPath(id)}/oauth/start`,
            {},
            { requiresAuth: true, query: reconnect ? { reconnect: true } : undefined },
        ),

    oauthCallback: (id: string, state: string, code: string) =>
        api.post<{
            connection_id: string;
            authorized: boolean;
            mailbox_identity_verified: boolean;
            readiness: string;
        }>(
            `${connectionPath(id)}/oauth/callback`,
            { state, code },
            { requiresAuth: true },
        ),


    connect: (
        provider: EmailConnection["provider"],
        account_label: string,
    ) => api.post<EmailConnection>(
        "/email/connections",
        {
            provider,
            account_label,
            consent: true,
        },
        {
            requiresAuth: true,
        },
    ),

    disconnect: (
        id: string,
    ) => api.post<void>(
        `${connectionPath(id)}/disconnect`,
        undefined,
        {
            requiresAuth: true,
        },
    ),

    deleteConnection: (id: string) =>
        api.delete<void>(connectionPath(id), { requiresAuth: true }),

    connections: (
        signal?: AbortSignal,
    ) => api.get<EmailConnection[]>(
        "/email/connections",
        {
            signal,
            requiresAuth: true,
        },
    ),

    messages: (
        connection: string,
        offset: number,
        signal?: AbortSignal,
    ) => api.get<EmailMessage[]>(
        `${connectionPath(connection)}/messages?limit=${EMAIL_PAGE_SIZE}&offset=${offset}`,
        {
            signal,
            requiresAuth: true,
        },
    ),

    attachments: (
        connection: string,
        message: string,
        signal?: AbortSignal,
    ) => api.get<EmailAttachment[]>(
        `${messagePath(connection, message)}/attachments`,
        {
            signal,
            requiresAuth: true,
        },
    ),

    sync: (
        connection: string,
        signal?: AbortSignal,
    ) => api.post<EmailSyncResult>(
        `${connectionPath(connection)}/sync`,
        {
            days: 30,
            page_size: 20,
            max_pages: 5,
        },
        {
            signal,
            requiresAuth: true,
            timeoutMs: 120000,
        },
    ),

    importAttachment: (
        connection: string,
        message: string,
        attachment: string,
        documentType: EmailDocumentType,
        signal?: AbortSignal,
    ) => api.post<EmailImportResult>(
        `${messagePath(connection, message)}/attachments/${encodeURIComponent(attachment)}/import`,
        {
            document_type: documentType,
        },
        {
            signal,
            requiresAuth: true,
            timeoutMs: 120000,
        },
    ),

};


export function groupEmailThreads(
    messages: EmailMessage[],
): EmailMessage[][] {

    const groups = new Map<
        string,
        EmailMessage[]
    >();

    for (const message of messages) {

        const key = message.thread_id
            ? `thread:${message.thread_id}`
            : `message:${message.id}`;

        const group = groups.get(key) ?? [];

        group.push(message);

        groups.set(key, group);

    }

    return Array.from(
        groups.values(),
    );

}
