import { useLanguage, useUiText } from "../../context/LanguageContext";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { TonedIcon, V22Icon } from "../ui";
import { NotificationItem } from "./NotificationItem";
import type { WorkspaceNotification as Note } from "./NotificationItem";

import {
  apiRequest,
  getSessionVersion,
} from "../../services/api";

import {
  errorMessage,
} from "../../services/workspaceService";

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

export default function LiveNotificationBell({ platform = false }: { platform?: boolean }) {
  const uiText = useUiText();
  const { language } = useLanguage();
  const endpoint = platform ? "/platform/notifications" : "/notifications";
  const center = platform ? "/platform/audit" : CENTER;
  const formatCount = new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-US");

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

        const [list, unread] = platform
          ? [await apiRequest<NotificationList>(endpoint, options), null] as const
          : await Promise.all([
            apiRequest<NotificationList>(endpoint, { ...options, query: { page: 1, size: 10 } }),
            apiRequest<{ unread: number }>(endpoint + "/unread-count", options),
          ]);

        if (!current() || mutation.current) {
          return;
        }

        const fresh = list.items.find(
          note =>
            !note.read &&
            !platform && HIGH_PRIORITY.has(note.code ?? "") &&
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
        setCount(unread?.unread ?? list.unread);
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
  }, [endpoint, platform, refresh]);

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
          ? `${endpoint}/${encodeURIComponent(id)}/read`
          : endpoint + "/read-all",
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
            : `${uiText("Notifications")}, ${formatCount.format(count)} ${uiText("unread")}`
        }
        className="relative grid h-9 w-9 place-items-center rounded-xl border border-[var(--df-border)] bg-[var(--df-surface)] text-[var(--df-text-secondary)] transition-colors hover:bg-[var(--df-hover)] aria-expanded:bg-[var(--df-selected-bg)] aria-expanded:text-[var(--df-blue-text)]"
        onClick={show}
      >
        <V22Icon name="bell" size={18} />

        {count !== null && count > 0 && (
          <span
            id="notif-badge"
            className="absolute -top-1.5 -end-1.5 grid min-w-[19px] h-[19px] place-items-center rounded-full bg-blue-700 px-1 text-[10px] font-semibold text-white ring-2 ring-[var(--df-surface)]"
          >
            {count > 99 ? formatCount.format(99) + "+" : formatCount.format(count)}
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
            className="fixed inset-x-0 bottom-0 z-50 flex max-h-[90dvh] min-h-0 flex-col rounded-t-2xl border border-[var(--df-border)] bg-[var(--df-surface)] text-[var(--df-text)] shadow-2xl view-enter motion-reduce:animate-none sm:inset-x-auto sm:inset-s-auto sm:end-4 sm:top-4 sm:bottom-4 sm:max-h-none sm:w-[min(26rem,calc(100vw-2rem))] sm:rounded-2xl"
          >
            <header className="p-4 sm:p-5 border-b border-[var(--df-border)] flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2
                  id="live-notif-title"
                  className="text-base font-bold"
                >{uiText("Notifications")}</h2>

                {count !== null && <p className="text-xs text-[var(--df-muted)]">
                  {formatCount.format(count)} {uiText("unread")}
                </p>}
              </div>

              <button
                type="button"
                className="df-btn !min-h-8 !px-2.5 !text-xs"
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
                className="df-btn !min-h-8 !px-2"
                aria-label={uiText("Close panel")}
                onClick={() => setOpen(false)}
              ><V22Icon name="close" size={16} /></button>
            </header>

            <div
              id="notif-list"
              className="min-h-0 flex-1 space-y-2 overflow-y-auto overscroll-contain px-3 py-3 sm:px-4"
            >
              {error && (
                <div className="space-y-2 p-3 text-sm" role="alert">
                  <p>{error}</p>
                  <button className={textButton} type="button" onClick={() => setRefresh((value) => value + 1)}>{uiText("Try again")}</button>
                </div>
              )}

              {mutationError && (
                <p
                  className="p-6 text-center text-sm text-[var(--df-muted)]"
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
                  <div className="space-y-3 p-8 text-center text-sm text-[var(--df-muted)]">
                    <TonedIcon name="bell" tone="slate" className="mx-auto" />
                    <p>{uiText("No notifications.")}</p>
                  </div>
                )
              }

              {notes.map((note) => (
                <NotificationItem key={note.id} note={note} platform={platform} busy={busy}
                  to={note.document_id ? `/documents/${encodeURIComponent(note.document_id)}` : center}
                  onOpen={() => setOpen(false)} mark={() => void mark(note.id)} />
              ))}
            </div>

            <Link
              className="block border-t border-[var(--df-border)] p-4 text-sm font-semibold text-[var(--df-blue-text)]"
              to={center}
              onClick={() => setOpen(false)}
            >
              {uiText(platform ? "Open activity log" : "View all notifications")}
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
