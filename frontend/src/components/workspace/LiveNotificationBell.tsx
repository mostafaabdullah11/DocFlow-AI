import { useLanguage, useUiText } from "../../context/LanguageContext";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";

import {
  apiRequest,
  getSessionVersion,
} from "../../services/api";

import {
  errorMessage,
} from "../../services/workspaceService";

interface Note {
  id: string;
  code: string;
  title: string;
  body: string | null;
  document_id: string | null;
  read: boolean;
  at: string;
}

interface NotificationList {
  items: Note[];
  unread: number;
}

const CENTER =
  "/operations/business?tab=notifications";

const HIGH_PRIORITY = new Set([
  "N4",
  "N8",
  "N9",
  "ORDER_EXCEPTION",
]);

const textButton =
  "text-xs font-semibold text-[var(--df-blue-text)] hover:underline disabled:text-[var(--df-muted)] disabled:no-underline disabled:cursor-default";

function noteTime(value: string, language: "en" | "ar") {
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString(language === "ar" ? "ar-EG" : "en-US");
}

export default function LiveNotificationBell() {
  const uiText = useUiText();
  const { language } = useLanguage();

  const [notes, setNotes] = useState<Note[]>([]);
  const [count, setCount] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [mutationError, setMutationError] = useState("");
  const [notice, setNotice] = useState("");
  const [refresh, setRefresh] = useState(0);

  const pollRequest = useRef<AbortController | null>(null);
  const mutation = useRef<AbortController | null>(null);

  const seen = useRef(new Set<string>());
  const initialized = useRef(false);

  const trigger = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const drawer = useRef<HTMLElement>(null);

  useEffect(() => () => {
    mutation.current?.abort();
    mutation.current = null;
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    pollRequest.current = controller;

    const version = getSessionVersion();

    let running = false;

    const current = () =>
      !controller.signal.aborted &&
      version === getSessionVersion();

    async function poll() {
      if (
        document.hidden ||
        running ||
        !current() ||
        mutation.current
      ) {
        return;
      }

      running = true;

      try {
        const options = {
          requiresAuth: true,
          signal: controller.signal,
          cache: "no-store" as const,
        };

        const [list, unread] = await Promise.all([
          apiRequest<NotificationList>(
            "/notifications",
            {
              ...options,
              query: {
                page: 1,
                size: 10,
              },
            },
          ),

          apiRequest<{ unread: number }>(
            "/notifications/unread-count",
            options,
          ),
        ]);

        if (!current() || mutation.current) {
          return;
        }

        const fresh = list.items.find(
          note =>
            !note.read &&
            HIGH_PRIORITY.has(note.code) &&
            !seen.current.has(note.id),
        );

        if (initialized.current && fresh) {
          setNotice(fresh.title);
        }

        for (const note of list.items) {
          seen.current.add(note.id);
        }

        while (seen.current.size > 500) {
          const oldest =
            seen.current.values().next();

          if (oldest.done) {
            break;
          }

          seen.current.delete(oldest.value);
        }

        initialized.current = true;

        setNotes(list.items);
        setCount(unread.unread);
        setError("");

      } catch (reason) {
        if (current()) {
          setCount(null);
          setError(errorMessage(reason));
        }

      } finally {
        running = false;
      }
    }

    void poll();

    const timer = window.setInterval(
      poll,
      30000,
    );

    document.addEventListener(
      "visibilitychange",
      poll,
    );

    return () => {
      controller.abort();

      window.clearInterval(timer);

      document.removeEventListener(
        "visibilitychange",
        poll,
      );
    };
  }, [refresh]);

  useEffect(() => {
    if (!notice) {
      return;
    }

    const timer = window.setTimeout(
      () => setNotice(""),
      8000,
    );

    return () => window.clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    if (!open) {
      return;
    }

    const previous = trigger.current;

    closeButton.current?.focus();

    function keyboard(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();

        setOpen(false);

        return;
      }

      if (event.key !== "Tab") {
        return;
      }

      const items = Array.from(
        drawer.current?.querySelectorAll<HTMLElement>(
          "button:not(:disabled), a[href]",
        ) ?? [],
      );

      const first = items[0];
      const last = items.at(-1);

      if (!first || !last) {
        return;
      }

      const outside =
        !drawer.current?.contains(
          document.activeElement,
        );

      if (
        outside ||
        (
          event.shiftKey &&
          document.activeElement === first
        ) ||
        (
          !event.shiftKey &&
          document.activeElement === last
        )
      ) {
        event.preventDefault();

        (event.shiftKey ? last : first).focus();
      }
    }

    document.addEventListener(
      "keydown",
      keyboard,
    );

    return () => {
      document.removeEventListener(
        "keydown",
        keyboard,
      );

      previous?.focus();
    };
  }, [open]);

  async function mark(id?: string) {
    if (mutation.current) {
      return;
    }

    const controller = new AbortController();

    mutation.current = controller;

    pollRequest.current?.abort();

    const version = getSessionVersion();

    const current = () =>
      !controller.signal.aborted &&
      version === getSessionVersion();

    setBusy(true);
    setMutationError("");

    try {
      await apiRequest(
        id
          ? `/notifications/${encodeURIComponent(id)}/read`
          : "/notifications/read-all",
        {
          method: "POST",
          requiresAuth: true,
          body: {},
          signal: controller.signal,
        },
      );

    } catch (reason) {
      if (current()) {
        setMutationError(errorMessage(reason));
      }

    } finally {
      if (mutation.current === controller) {
        mutation.current = null;
      }

      if (current()) {
        setBusy(false);

        setRefresh(value => value + 1);
      }
    }
  }

  function show() {
    setOpen(true);
    setNotice("");
    setRefresh(value => value + 1);
  }

  return (
    <>
      <button
        ref={trigger}
        type="button"
        title={uiText("Notifications")}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={
          open ? "notif-drawer" : undefined
        }
        aria-label={
          count === null
            ? uiText("Notifications, count unavailable")
            : `${uiText("Notifications")}, ${count} ${uiText("unread")}`
        }
        className="relative w-9 h-9 rounded-xl border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] flex items-center justify-center text-[#475467] transition"
        onClick={show}
      >
        <svg
          className="w-[18px] h-[18px]"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          viewBox="0 0 24 24"
          aria-hidden="true"
        >
          <path
            d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>

        {count !== null && count > 0 && (
          <span
            id="notif-badge"
            className="absolute -top-1 -end-1 min-w-[18px] h-[18px] px-1 rounded-full bg-red-700 text-white text-[10px] font-bold flex items-center justify-center"
          >
            {count > 99 ? "99+" : count}
          </span>
        )}
      </button>

      {open && createPortal(
        <>
          <div
            id="notif-backdrop"
            className="fixed inset-0 bg-slate-900/25 backdrop-blur-[1px] z-50"
            onClick={() => setOpen(false)}
            aria-hidden="true"
          />

          <aside
            ref={drawer}
            id="notif-drawer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="live-notif-title"
            className="fixed inset-y-0 end-0 w-full max-w-[400px] bg-[var(--df-surface)] text-[var(--df-text)] border-s border-[var(--df-border)] shadow-2xl z-50 flex flex-col"
          >
            <header className="p-4 sm:p-5 border-b border-[var(--df-border)] flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2
                  id="live-notif-title"
                  className="text-base font-bold"
                >{uiText("Notifications")}</h2>

                {count !== null && <p className="text-xs text-[var(--df-muted)]">
                  {new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-US").format(count)} {uiText("unread")}
                </p>}
              </div>

              <button
                type="button"
                className={textButton}
                disabled={
                  busy ||
                  count === null ||
                  count === 0
                }
                onClick={() => void mark()}
              >{uiText("Mark all read")}</button>

              <button
                ref={closeButton}
                type="button"
                className={textButton}
                aria-label={uiText("Close panel")}
                onClick={() => setOpen(false)}
              >{uiText("Close")}</button>
            </header>

            <div
              id="notif-list"
              className="flex-1 overflow-y-auto divide-y divide-[var(--df-border)]"
            >
              {error && (
                <p
                  className="p-4"
                  role="alert"
                >
                  {error}
                </p>
              )}

              {mutationError && (
                <p
                  className="p-4"
                  role="alert"
                >
                  {mutationError}
                </p>
              )}

              {count === null && !error && (
                <p
                  className="p-4"
                  role="status"
                >
                  {uiText("Loading notifications...")}
                </p>
              )}

              {count !== null &&
                !notes.length &&
                !error && (
                  <p className="p-4">{uiText("No notifications.")}</p>
                )
              }

              {notes.map(note => (
                <article
                  key={note.id}
                  className={
                    note.read
                      ? "p-4 border-s-4 border-transparent"
                      : "p-4 border-s-4 border-[#1D63ED] bg-[var(--df-selected-bg)]"
                  }
                >
                  <p
                    className="font-semibold text-sm"
                    dir="auto"
                  >
                    {uiText(note.title)}
                  </p>

                  {note.body && (
                    <p
                      className="text-sm mt-1"
                      dir="auto"
                    >
                      {uiText(note.body)}
                    </p>
                  )}

                  <p className="text-xs text-[var(--df-muted)] mt-1">
                    {noteTime(note.at, language)}
                    {" · "}
                    {uiText(note.read ? "Read" : "Unread")}
                  </p>

                  <div className="flex flex-wrap gap-3 mt-2">
                    <Link
                      className={textButton}
                      to={
                        note.document_id
                          ? `/documents/${encodeURIComponent(
                              note.document_id,
                            )}`
                          : CENTER
                      }
                      onClick={() => setOpen(false)}
                    >
                      {uiText("Open")}
                    </Link>

                    <button
                      type="button"
                      className={textButton}
                      disabled={busy || note.read}
                      onClick={() => void mark(note.id)}
                    >{uiText("Mark read")}</button>
                  </div>
                </article>
              ))}
            </div>

            <Link
              className="block border-t border-[var(--df-border)] p-4 text-sm font-semibold text-[var(--df-blue-text)]"
              to={CENTER}
              onClick={() => setOpen(false)}
            >
              {uiText("View all notifications")}
            </Link>
          </aside>
        </>,
        document.body,
      )}

      {notice && (
        <div
          className="fixed bottom-5 end-5 z-[80] max-w-sm w-[calc(100%-2.5rem)] card-crisp p-4 shadow-lg"
          role="alert"
        >
          <p className="font-semibold">
            {uiText("New notification")}
          </p>

          <p dir="auto">
            {uiText(notice)}
          </p>

          <button
            type="button"
            className={textButton}
            onClick={show}
          >
            {uiText("View notifications")}
          </button>

          <button
            type="button"
            className={textButton}
            onClick={() => setNotice("")}
          >{uiText("Dismiss")}</button>
        </div>
      )}
    </>
  );
}
