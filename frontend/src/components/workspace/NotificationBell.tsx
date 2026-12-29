import { useUiText } from "../../context/LanguageContext";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { V22Accordion } from "../ui";
import { apiRequest, getSessionVersion } from "../../services/api";
import { errorMessage, isLiveWorkspace } from "../../services/workspaceService";

type Note = {
  id: string;
  code: string;
  title: string;
  read: boolean;
  document_id: string | null;
  at: string;
};

type Result = {
  unread: number;
  items: Note[];
};

type Answer = {
  language: string;
  answer_text: string;
  intent: string;
  source: string;
  explanation: string;
  data: Record<string, unknown>[];
  citations: string[];
  suggestions: string[];
  slots: Record<string, unknown>;
  chart_spec: {
    currency: string;
    x: string[];
    y: string[];
  }[] | null;
};

type Turn = {
  question: string;
  answer: Answer;
};

type Suggestion = {
  intent: string;
  en: string;
  ar: string;
};

let historySession = -1;
let sessionHistory: Turn[] = [];

const closePath = "m6 6 12 12M18 6 6 18";

const button =
  "text-[12px] font-semibold text-[#1D63ED] hover:underline";

function Close({
  onClick,
}: {
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label="Close panel"
      className="p-1.5 rounded-lg text-[#667085] hover:bg-[#F8FAFC]"
      onClick={onClick}
    >
      <svg
        className="w-5 h-5"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        <path d={closePath} />
      </svg>
    </button>
  );
}

function Copilot() {
  const version = getSessionVersion();

  const [history, setHistory] = useState<Turn[]>(
    () => historySession === version ? sessionHistory : [],
  );

  const [question, setQuestion] = useState("");
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const lock = useRef(false);
  const pending = useRef<AbortController | null>(null);

  useEffect(() => {
    const c = new AbortController();

    apiRequest<Suggestion[]>(
      "/operations/copilot/suggestions",
      {
        requiresAuth: true,
        signal: c.signal,
      },
    )
      .then(setSuggestions)
      .catch(e => {
        if (!c.signal.aborted) {
          setError(errorMessage(e));
        }
      });

    return () => {
      c.abort();
      pending.current?.abort();
    };
  }, []);

  async function ask() {
    const input = question.trim();

    if (!input || lock.current) return;

    lock.current = true;
    setBusy(true);
    setError("");

    const c = new AbortController();

    pending.current = c;

    try {
      const answer = await apiRequest<Answer>(
        "/operations/extended/copilot",
        {
          requiresAuth: true,
          method: "POST",
          body: {
            question: input,
            fixture: true,
          },
          signal: c.signal,
        },
      );

      if (
        c.signal.aborted ||
        version !== getSessionVersion()
      ) return;

      const next = [{ question: input, answer }]
        .concat(history)
        .slice(0, 20);

      historySession = version;
      sessionHistory = next;

      setHistory(next);
      setQuestion("");

    } catch (e) {

      if (!c.signal.aborted) {
        setError(errorMessage(e));
      }

    } finally {

      if (!c.signal.aborted) {
        setBusy(false);
      }

      lock.current = false;
    }
  }

  return (
    <div className="p-4 financial-operations">

      <p className="text-[12px] text-[#667085]">
        Read-only · synthetic ledger and test document records
      </p>

      {error && (
        <p role="alert">{error}</p>
      )}

      <form onSubmit={e => {
        e.preventDefault();
        void ask();
      }}>

        <label>
          Question

          <textarea
            dir="auto"
            maxLength={500}
            value={question}
            onChange={e => setQuestion(e.target.value)}
            required
          />
        </label>

        <button
          className="df-button df-button-primary"
          disabled={busy || !question.trim()}
        >
          Ask
        </button>
      </form>

      <V22Accordion title="Suggested questions">
        <div className="space-y-2">
          {suggestions.map(s => (
            <div
              key={s.intent}
              className="space-y-1"
            >
              <button
                type="button"
                className={button}
                disabled={busy}
                onClick={() => setQuestion(s.en)}
              >
                {s.en}
              </button>

              <button
                type="button"
                className={button}
                dir="rtl"
                disabled={busy}
                onClick={() => setQuestion(s.ar)}
              >
                {s.ar}
              </button>
            </div>
          ))}
        </div>
      </V22Accordion>

      <button
        disabled={busy}
        onClick={() => {
          historySession = version;
          sessionHistory = [];
          setHistory([]);
        }}
      >
        Clear session history
      </button>

      {history.map((turn, i) => (
        <article
          key={i}
          className="card-crisp p-4 space-y-2"
        >

          <p className="font-semibold" dir="auto">
            {turn.question}
          </p>

          <p dir="auto">
            {turn.answer.answer_text}
          </p>

          <p className="text-xs">
            {turn.answer.source}
          </p>

          {turn.answer.chart_spec?.map(chart => (
            <div key={chart.currency}>
              {chart.x.map((x, j) => (
                <label key={`${x}:${j}`}>
                  {x} · {chart.y[j]} {chart.currency}

                  <progress
                    max={Math.max(
                      1,
                      chart.y.reduce(
                        (max, v) => Math.max(max, Math.abs(Number(v))),
                        0,
                      ),
                    )}
                    value={Math.abs(Number(chart.y[j]))}
                  />
                </label>
              ))}
            </div>
          ))}

          {turn.answer.data.map((row, j) => (
            <dl key={j} className="text-xs">
              {Object.entries(row).map(([key, value]) => (
                <div key={key}>
                  <dt className="font-semibold">{key}</dt>

                  <dd style={{ overflowWrap: "anywhere" }}>
                    {typeof value === "object"
                      ? JSON.stringify(value)
                      : String(value ?? "—")}
                  </dd>
                </div>
              ))}
            </dl>
          ))}

          <V22Accordion title="How this was calculated">
            <p className="text-xs text-[#475467]">
              {turn.answer.intent}
              {" · "}
              {turn.answer.explanation}
            </p>

            <p className="text-xs font-mono text-[#667085] mt-1">
              {JSON.stringify(turn.answer.slots)}
            </p>
          </V22Accordion>

          <div className="space-y-1">
            {turn.answer.citations.map((id, j) => (
              <div key={`${id}:${j}`}>
                <Link
                  className={button}
                  to={
                    turn.answer.source !== "SYNTHETIC_LEDGER" &&
                    /^[0-9a-f-]{36}$/i.test(id)
                      ? `/documents/${encodeURIComponent(id)}`
                      : "/operations/business/extended?view=orders"
                  }
                >
                  {id}
                </Link>
              </div>
            ))}
          </div>

          {turn.answer.suggestions.map(q => (
            <button
              key={q}
              className={button}
              onClick={() => setQuestion(q)}
            >
              {q}
            </button>
          ))}

        </article>
      ))}

    </div>
  );
}

export default function NotificationBell() {
  const uiText = useUiText();


  const [count, setCount] = useState<number | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);

  const [panel, setPanel] = useState<
    "notifications" | "copilot" | null
  >(null);

  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);

  const seen = useRef(new Set<string>());
  const initial = useRef(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLElement>(null);
  const mutation = useRef(false);

  useEffect(() => {
    const c = new AbortController();

    let running = false;

    async function poll() {
      if (
        document.hidden ||
        running ||
        c.signal.aborted ||
        mutation.current
      ) return;

      running = true;

      try {

        const result = await apiRequest<Result>(
          "/operations/notifications",
          {
            requiresAuth: true,
            signal: c.signal,
            query: {
              size: 10,
            },
          },
        );

        if (c.signal.aborted) return;

        const unread = await apiRequest<{ unread: number }>(
          "/operations/notifications/unread-count",
          {
            requiresAuth: true,
            signal: c.signal,
          },
        );

        if (
          c.signal.aborted ||
          mutation.current
        ) return;

        setNotes(result.items);
        setCount(unread.unread);
        setError("");

        const fresh = result.items.find(
          n =>
            !n.read &&
            !seen.current.has(n.id) &&
            [
              "N4",
              "N8",
              "N9",
              "ORDER_EXCEPTION",
            ].includes(n.code),
        );

        if (initial.current && fresh) {
          setNotice(fresh.title);
        }

        result.items.forEach(
          n => seen.current.add(n.id),
        );

        initial.current = true;

      } catch (e) {

        if (!c.signal.aborted) {
          setCount(null);
          setError(errorMessage(e));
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
      c.abort();
      window.clearInterval(timer);

      document.removeEventListener(
        "visibilitychange",
        poll,
      );
    };
  }, [refresh]);

  useEffect(() => {
    if (!notice) return;

    const timer = window.setTimeout(
      () => setNotice(""),
      8000,
    );

    return () => window.clearTimeout(timer);

  }, [notice]);

  const open = panel !== null;

  useEffect(() => {
    if (!open) return;

    const previous = trigger.current;

    dialog.current
      ?.querySelector<HTMLElement>("button")
      ?.focus();

    function keyboard(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setPanel(null);
        return;
      }

      if (e.key !== "Tab") return;

      const items = Array.from(
        dialog.current?.querySelectorAll<HTMLElement>(
          "button:not(:disabled),a[href],textarea:not(:disabled),input:not(:disabled),summary",
        ) || [],
      );

      const first = items[0];
      const last = items.at(-1);

      if (
        e.shiftKey &&
        document.activeElement === first
      ) {
        e.preventDefault();
        last?.focus();

      } else if (
        !e.shiftKey &&
        document.activeElement === last
      ) {
        e.preventDefault();
        first?.focus();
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
    if (mutation.current) return;

    mutation.current = true;

    setBusy(true);
    setError("");

    try {

      await apiRequest(
        id
          ? `/operations/notifications/${id}/read`
          : "/operations/notifications/read-all",
        {
          requiresAuth: true,
          method: "POST",
          body: {},
        },
      );

      setRefresh(x => x + 1);

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      mutation.current = false;
      setBusy(false);
    }
  }

  return (
    <>

      <button
        ref={trigger}
        type="button"
        className="relative w-9 h-9 rounded-xl border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] flex items-center justify-center text-[#475467] transition"
        title={uiText("Notifications")}
        aria-expanded={open}
        aria-label={
          count === null
            ? "Notifications, count unavailable"
            : `Notifications, ${count} unread`
        }
        onClick={() => {
          setPanel("notifications");
          setRefresh(x => x + 1);
        }}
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
            className="absolute -top-1 -end-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#F04438] text-white text-[10px] font-bold flex items-center justify-center"
          >
            {count > 99 ? "99+" : count}
          </span>
        )}
      </button>

      {open && (
        <>

          <div
            id="notif-backdrop"
            className="fixed inset-0 bg-slate-900/25 backdrop-blur-[1px] z-50"
            onClick={() => setPanel(null)}
            aria-hidden="true"
          />

          <aside
            ref={dialog}
            id="notif-drawer"
            role="dialog"
            aria-modal="true"
            aria-label={
              panel === "copilot"
                ? uiText("Financial Copilot")
                : uiText("Notifications")
            }
            className="fixed top-0 end-0 h-screen w-full max-w-[400px] bg-white border-s border-[#EAECF0] shadow-2xl z-50 transition-transform duration-200 flex flex-col"
          >

            <div className="p-5 border-b border-[#EAECF0] flex items-center justify-between">

              <div>
                <h2 className="text-[16px] font-bold text-[#101828]">
                  {panel === "copilot"
                    ? uiText("Financial Copilot")
                    : uiText("Notifications")}
                </h2>

                <p className="text-[12px] text-[#667085]">
                  {panel === "copilot"
                    ? uiText("Read-only queries")
                    : uiText("AI & financial alerts")}
                </p>
              </div>

              <div className="flex items-center gap-2">

                {panel === "notifications" && (
                  <button
                    className={button}
                    disabled={busy || count === 0}
                    onClick={() => void mark()}
                  >{uiText("Mark all read")}</button>
                )}

                <Close onClick={() => setPanel(null)} />

              </div>
            </div>

            <div className="p-3 border-b border-[#EAECF0] flex items-center gap-3">

              <button
                className={button}
                onClick={() => setPanel("notifications")}
              >{uiText("Notifications")}</button>

              {!isLiveWorkspace && (

                <button
                  className={button}
                  onClick={() => setPanel("copilot")}
                >

                  {uiText("Copilot")}

                </button>

              )}

              <Link
                className={button}
                to={isLiveWorkspace ? "/operations/business?tab=notifications" : "/operations/business/extended"}
                onClick={() => setPanel(null)}
              >
                {uiText("Business tools")}
              </Link>
            </div>

            <div
              id="notif-list"
              className="flex-1 overflow-y-auto divide-y divide-[#EAECF0]"
            >

              {panel === "copilot" ? (
                <Copilot />
              ) : (
                <>

                  {error && (
                    <p role="alert" className="p-4">
                      {error}
                    </p>
                  )}

                  {notes.map(n => (
                    <article key={n.id} className="p-4">

                      <p className="font-semibold text-sm">
                        {n.title}
                      </p>

                      <p className="text-xs text-[#667085] mt-1">
                        {n.code}
                        {" · "}
                        {n.at}
                        {" · "}
                        {n.read ? uiText("Read") : uiText("Unread")}
                      </p>

                      <div className="flex gap-2 mt-2">

                        <Link
                          className={button}
                          to={
                            n.document_id
                              ? `/documents/${n.document_id}`
                              : n.code.startsWith("PO_") ||
                                n.code === "ORDER_EXCEPTION"
                                ? "/operations/business/extended?view=insights"
                                : "/operations/business?tab=notifications"
                          }
                          onClick={() => setPanel(null)}
                        >
                          {uiText("Open")}
                        </Link>

                        <button
                          className={button}
                          disabled={busy || n.read}
                          onClick={() => void mark(n.id)}
                        >{uiText("Mark read")}</button>
                      </div>

                    </article>
                  ))}

                  {!notes.length && !error && (
                    <p className="p-4">{uiText("No notifications.")}</p>
                  )}

                  <Link
                    className="block p-4 text-sm font-semibold text-[#1D63ED]"
                    to="/operations/business?tab=notifications"
                    onClick={() => setPanel(null)}
                  >
                    {uiText("View all notifications")}
                  </Link>

                </>
              )}

            </div>
          </aside>

        </>
      )}

      {notice && (
        <div
          className="fixed bottom-5 end-5 z-[80] max-w-sm w-full pointer-events-none"
          role="alert"
        >

          <div className="card-crisp p-4 flex items-start gap-3 shadow-lg toast-enter pointer-events-auto">

            <div className="flex-1 min-w-0">

              <p className="text-[13px] font-semibold text-[#101828]">
                {uiText("New notification")}
              </p>

              <p
                className="mt-1 text-[12px] text-[#667085] leading-relaxed"
                dir="auto"
              >
                {notice}
              </p>

              <button
                className={button}
                onClick={() => {
                  setPanel("notifications");
                  setNotice("");
                }}
              >
                {uiText("View notifications")}
              </button>

            </div>

            <Close onClick={() => setNotice("")} />

          </div>
        </div>
      )}

    </>
  );
}