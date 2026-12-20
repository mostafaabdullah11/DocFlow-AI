import { useUiText } from "../../context/LanguageContext";
import {
    useEffect,
    useRef,
    useState,
} from "react";

import type {
    FormEvent,
} from "react";

import { Link } from "react-router-dom";

import {
    apiRequest,
    isApiClientError,
} from "../../services/api";

import "../../styles/copilot.css";


type Suggestion = {

    intent: string;

    en: string;

    ar: string;

};


type Citation = {

    document_id: string;

    label: string;

};


type ChartSpec = {

    type: "line" | "bar";

    currency: string;

    x: string[];

    y: (number | string)[];

};


type DataRow = Record<string, unknown>;


type CopilotResponse = {

    language: "en" | "ar";

    intent: string;

    intent_confidence: number;

    answer_text: string;

    explanation: string;

    source: string;

    slots: Record<string, unknown>;

    data: DataRow[];

    citations: Citation[];

    suggestions: Suggestion[];

    chart_spec: ChartSpec | null;

    total: number;

};


type Message = {

    id: string;

    role: "user" | "assistant";

    text: string;

    response?: CopilotResponse;

};


function messageId() {

    return crypto.randomUUID();

}


function displayValue(
    value: unknown,
): string {

    if (
        value === null
        || value === undefined
    ) {
        return "—";
    }

    if (typeof value === "object") {

        return JSON.stringify(value);

    }

    return String(value);

}


function prettyName(
    name: string,
) {

    return name
        .replaceAll("_", " ")
        .replace(
            /^\w/,
            letter => letter.toUpperCase(),
        );

}


function Sparkles() {

    return (

        <svg

            width="20"

            height="20"

            viewBox="0 0 24 24"

            fill="none"

            stroke="currentColor"

            strokeWidth="1.8"

            strokeLinecap="round"

            strokeLinejoin="round"

            aria-hidden="true"

        >

            <path
                d="M12 3l2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4L12 3z"
            />

            <path d="M19 2v4M17 4h4"/>

        </svg>

    );

}


function SendIcon() {

    return (

        <svg

            width="18"

            height="18"

            viewBox="0 0 24 24"

            fill="none"

            stroke="currentColor"

            strokeWidth="2"

            strokeLinecap="round"

            strokeLinejoin="round"

            aria-hidden="true"

        >

            <path d="M22 2L7 17"/>

            <path d="M22 2l-7 20-4-9-9-4z"/>

        </svg>

    );

}


function ResultTable({
    rows,
    total,
}: {

    rows: DataRow[];

    total: number;

}) {
  const uiText = useUiText();


    if (!rows.length) {

        return null;

    }

    const columns = Array.from(

        new Set(

            rows.flatMap(

                row => Object.keys(row),

            ),

        ),

    ).filter(

        column => (

            column !== "document_id"

            && !column.endsWith("_id")

        ),

    );

    if (!columns.length) {

        return null;

    }

    return (

        <details className="df-copilot-details">

            <summary>

                View result data ({rows.length})

            </summary>

            <p className="df-copilot-muted">{uiText("Showing ")}{rows.length}{uiText(" of ")}{total} matching records.

            </p>

            <div className="df-copilot-table-scroll">

                <table className="df-copilot-table">

                    <thead>

                        <tr>

                            {columns.map(column => (

                                <th
                                    key={column}
                                    scope="col"
                                >

                                    {prettyName(column)}

                                </th>

                            ))}

                        </tr>

                    </thead>

                    <tbody>

                        {rows.map((row, index) => (

                            <tr key={index}>

                                {columns.map(column => (

                                    <td
                                        key={column}
                                        dir="auto"
                                    >

                                        {displayValue(
                                            row[column],
                                        )}

                                    </td>

                                ))}

                            </tr>

                        ))}

                    </tbody>

                </table>

            </div>

        </details>

    );

}


function ResultChart({
    spec,
}: {

    spec: ChartSpec;

}) {

    if (

        !spec.x.length

        || spec.x.length !== spec.y.length

    ) {

        return null;

    }

    const values = spec.y.map(Number);

    if (

        values.some(

            value => !Number.isFinite(value),

        )

    ) {

        return null;

    }

    const width = 320;
    const height = 180;

    const margin = 16;

    const plotWidth = width - margin * 2;

    const plotHeight = height - margin * 2;

    const low = Math.min(0, ...values);

    const high = Math.max(0, ...values);

    const range = high - low || 1;

    const y = (value: number) => (

        margin

        + (high - value) / range

        * plotHeight

    );

    const zero = y(0);

    const step = plotWidth / values.length;

    const x = (index: number) => (

        margin + step * (index + 0.5)

    );

    const points = values.map(

        (value, index) => (

            `${x(index)},${y(value)}`

        ),

    ).join(" ");

    return (

        <div className="df-copilot-chart">

            <p className="df-copilot-chart-title">

                Financial trend · {spec.currency}

            </p>

            <svg

                viewBox={`0 0 ${width} ${height}`}

                role="img"

                aria-label={`Financial ${spec.type} chart in ${spec.currency}. Exact values are available in the table below.`}

            >

                <line

                    x1={margin}

                    y1={zero}

                    x2={width - margin}

                    y2={zero}

                    stroke="currentColor"

                    opacity=".25"

                />

                {spec.type === "line" ? (

                    <>

                        <polyline

                            points={points}

                            fill="none"

                            stroke="#2563EB"

                            strokeWidth="2.5"

                            strokeLinejoin="round"

                        />

                        {values.map((value, index) => (

                            <circle

                                key={index}

                                cx={x(index)}

                                cy={y(value)}

                                r="3"

                                fill="#2563EB"

                            >

                                <title>

                                    {spec.x[index]}:{" "}

                                    {spec.y[index]}{" "}

                                    {spec.currency}

                                </title>

                            </circle>

                        ))}

                    </>

                ) : (

                    values.map((value, index) => (

                        <rect

                            key={index}

                            x={x(index) - step * 0.32}

                            y={Math.min(y(value), zero)}

                            width={step * 0.64}

                            height={Math.abs(y(value) - zero)}

                            fill={

                                value < 0

                                    ? "#F59E0B"

                                    : "#2563EB"

                            }

                            rx="2"

                        >

                            <title>

                                {spec.x[index]}:{" "}

                                {spec.y[index]}{" "}

                                {spec.currency}

                            </title>

                        </rect>

                    ))

                )}

            </svg>

            <details>

                <summary>Chart values</summary>

                <div className="df-copilot-table-scroll">

                    <table className="df-copilot-table">

                        <thead>

                            <tr>

                                <th scope="col">Category</th>

                                <th scope="col">

                                    {spec.currency}

                                </th>

                            </tr>

                        </thead>

                        <tbody>

                            {spec.x.map((label, index) => (

                                <tr key={index}>

                                    <td dir="auto">

                                        {label}

                                    </td>

                                    <td>

                                        {spec.y[index]}

                                    </td>

                                </tr>

                            ))}

                        </tbody>

                    </table>

                </div>

            </details>

        </div>

    );

}


function Answer({
    result,
}: {

    result: CopilotResponse;

}) {

    return (

        <div className="df-copilot-answer">

            <p

                dir="auto"

                className="df-copilot-answer-text"

            >

                {result.answer_text}

            </p>

            {result.chart_spec && (

                <ResultChart

                    spec={result.chart_spec}

                />

            )}

            <ResultTable

                rows={result.data}

                total={result.total}

            />

            {result.citations.length > 0 && (

                <details className="df-copilot-details">

                    <summary>

                        Source documents ({result.citations.length})

                    </summary>

                    <div className="df-copilot-citations">

                        {result.citations.map(citation => (

                            <Link

                                key={citation.document_id}

                                to={`/documents/${encodeURIComponent(
                                    citation.document_id,
                                )}`}

                                dir="auto"

                            >

                                {citation.label}

                            </Link>

                        ))}

                    </div>

                </details>

            )}

            <details className="df-copilot-details">

                <summary>

                    How this was calculated

                </summary>

                <dl className="df-copilot-method">

                    <dt>Intent</dt>

                    <dd>

                        {prettyName(result.intent)}

                    </dd>

                    <dt>Intent confidence</dt>

                    <dd>

                        {

                            (
                                result.intent_confidence * 100

                            ).toFixed(1)

                        }%

                    </dd>

                    <dt>Data source</dt>

                    <dd>

                        {prettyName(result.source)}

                    </dd>

                    <dt>Filters</dt>

                    <dd>

                        <pre>

                            {JSON.stringify(
                                result.slots,
                                null,
                                2,
                            )}

                        </pre>

                    </dd>

                </dl>

                <p className="df-copilot-muted">

                    {result.explanation}

                </p>

            </details>

        </div>

    );

}


export default function FinancialCopilot() {
  const uiText = useUiText();


    const [open, setOpen] = useState(false);

    const [question, setQuestion] = useState("");

    const [language, setLanguage] =

        useState<"en" | "ar">("en");

    const [messages, setMessages] =

        useState<Message[]>([]);

    const [suggestions, setSuggestions] =

        useState<Suggestion[]>([]);

    const [suggestionsLoading, setSuggestionsLoading] =

        useState(false);

    const [suggestionsError, setSuggestionsError] =

        useState("");

    const [suggestionRetry, setSuggestionRetry] =

        useState(0);

    const [busy, setBusy] = useState(false);

    const [error, setError] = useState("");

    const requestRef =

        useRef<AbortController | null>(null);

    const launcherRef =

        useRef<HTMLButtonElement>(null);

    const inputRef =

        useRef<HTMLTextAreaElement>(null);

    const bottomRef =

        useRef<HTMLDivElement>(null);


    useEffect(() => {

        if (!open) {

            return;

        }

        inputRef.current?.focus();

        function escape(event: KeyboardEvent) {

            if (event.key === "Escape") {

                setOpen(false);

                launcherRef.current?.focus();

            }

        }

        document.addEventListener(

            "keydown",

            escape,

        );

        return () => {

            document.removeEventListener(

                "keydown",

                escape,

            );

        };

    }, [open]);


    useEffect(() => {

        if (!open) {

            return;

        }

        const controller = new AbortController();

        setSuggestionsLoading(true);

        setSuggestionsError("");

        apiRequest<Suggestion[]>(

            "/copilot/suggestions",

            {

                requiresAuth: true,

                signal: controller.signal,

            },

        ).then(result => {

            if (!controller.signal.aborted) {

                setSuggestions(result);

            }

        }).catch(() => {

            if (!controller.signal.aborted) {

                setSuggestionsError(

                    "Suggested questions could not be loaded.",

                );

            }

        }).finally(() => {

            if (!controller.signal.aborted) {

                setSuggestionsLoading(false);

            }

        });

        return () => controller.abort();

    }, [open, suggestionRetry]);


    useEffect(() => {

        if (open) {

            bottomRef.current?.scrollIntoView({

                block: "end",

                behavior: "auto",

            });

        }

    }, [messages, busy, open]);


    useEffect(() => {

        return () => {

            requestRef.current?.abort();

        };

    }, []);


    function close() {

        setOpen(false);

        launcherRef.current?.focus();

    }


    async function send(
        value: string,
    ) {

        const clean = value.trim();

        if (

            !clean

            || clean.length > 500

            || requestRef.current

        ) {

            return;

        }

        const controller = new AbortController();

        requestRef.current = controller;

        setError("");

        setBusy(true);

        setQuestion("");

        setMessages(previous => [

            ...previous,

            {

                id: messageId(),

                role: "user",

                text: clean,

            },

        ]);

        try {

            const result =

                await apiRequest<CopilotResponse>(

                    "/copilot/query",

                    {

                        method: "POST",

                        requiresAuth: true,

                        signal: controller.signal,

                        timeoutMs: 30000,

                        body: {

                            question: clean,

                        },

                    },

                );

            if (controller.signal.aborted) {

                return;

            }

            setMessages(previous => [

                ...previous,

                {

                    id: messageId(),

                    role: "assistant",

                    text: result.answer_text,

                    response: result,

                },

            ]);

            if (result.suggestions?.length) {

                setSuggestions(

                    result.suggestions,

                );

            }

        } catch (e) {

            if (controller.signal.aborted) {

                return;

            }

            if (

                isApiClientError(e)

                && e.status === 429

            ) {

                setError(

                    "Rate limit reached. Please wait one minute before trying again.",

                );

            } else if (

                isApiClientError(e)

                && e.status === 403

            ) {

                setError(

                    "Your role does not have permission to access this information.",

                );

            } else {

                setError(

                    "Copilot could not answer this question. Please try again.",

                );

            }

            setQuestion(clean);

        } finally {

            if (requestRef.current === controller) {

                requestRef.current = null;

                if (!controller.signal.aborted) {

                    setBusy(false);

                }

            }

        }

    }


    function clearConversation() {

        requestRef.current?.abort();

        requestRef.current = null;

        setMessages([]);

        setQuestion("");

        setError("");

        setBusy(false);

        inputRef.current?.focus();

    }


    function submit(event: FormEvent) {

        event.preventDefault();

        void send(question);

    }


    return (

        <>

            <button

                ref={launcherRef}

                type="button"

                className="df-copilot-launcher"

                aria-label={uiText("Open Financial Copilot")}

                aria-expanded={open}

                aria-controls="df-financial-copilot"

                onClick={() => {

                    if (open) {

                        close();

                    } else {

                        setOpen(true);

                    }

                }}

            >

                <Sparkles />

                <span>{uiText("AI Copilot")}</span>

            </button>

            {open && (

                <aside

                    id="df-financial-copilot"

                    className="df-copilot-panel"

                    aria-labelledby="df-copilot-title"

                >

                    <header className="df-copilot-header">

                        <div className="df-copilot-brand-icon">

                            <Sparkles />

                        </div>

                        <div className="df-copilot-heading">

                            <h2 id="df-copilot-title">

                                Financial Copilot

                            </h2>

                            <p>

                                DocFlow Intelligence

                            </p>

                        </div>

                        <button

                            type="button"

                            className="df-copilot-icon-button"

                            aria-label="Close Financial Copilot"

                            onClick={close}

                        >

                            ×

                        </button>

                    </header>

                    <div className="df-copilot-toolbar">

                        <span className="df-copilot-readonly">

                            <span aria-hidden="true" />

                            Read-only assistant

                        </span>

                        <button

                            type="button"

                            className="df-copilot-text-button"

                            onClick={clearConversation}

                        >

                            New conversation

                        </button>

                    </div>

                    <div

                        className="df-copilot-messages"

                        aria-label="Copilot conversation"

                    >

                        {messages.length === 0 && (

                            <div className="df-copilot-welcome">

                                <div className="df-copilot-welcome-icon">

                                    <Sparkles />

                                </div>

                                <h3>

                                    What would you like to know?

                                </h3>

                                <p>

                                    Explore your documents, financial records,

                                    purchase orders and supplier insights.

                                </p>

                                <p className="df-copilot-muted">

                                    English and Arabic questions are supported.

                                </p>

                            </div>

                        )}

                        {messages.map(message => (

                            <article

                                key={message.id}

                                className={`df-copilot-message df-copilot-message--${message.role}`}

                            >

                                <span className="df-copilot-message-label">

                                    {message.role === "user"

                                        ? "You"

                                        : "DocFlow AI"}

                                </span>

                                {message.response ? (

                                    <Answer

                                        result={message.response}

                                    />

                                ) : (

                                    <p dir="auto">

                                        {message.text}

                                    </p>

                                )}

                            </article>

                        ))}

                        {busy && (

                            <div

                                className="df-copilot-thinking"

                                role="status"

                            >

                                <span className="df-copilot-spinner" />

                                Analyzing authorized records...

                            </div>

                        )}

                        {error && (

                            <p

                                className="df-copilot-error"

                                role="alert"

                            >

                                {error}

                            </p>

                        )}

                        <div ref={bottomRef} />

                    </div>

                    <div className="df-copilot-suggestions">

                        <div className="df-copilot-suggestions-header">

                            <span>

                                Suggested questions

                            </span>

                            <div

                                className="df-copilot-language"

                                aria-label="Suggested question language"

                            >

                                <button

                                    type="button"

                                    aria-pressed={language === "en"}

                                    onClick={() => setLanguage("en")}

                                >

                                    EN

                                </button>

                                <button

                                    type="button"

                                    aria-pressed={language === "ar"}

                                    onClick={() => setLanguage("ar")}

                                >

                                    AR

                                </button>

                            </div>

                        </div>

                        {suggestionsLoading && (

                            <p role="status">

                                Loading suggestions...

                            </p>

                        )}

                        {suggestionsError && (

                            <div role="alert">

                                {suggestionsError}

                                <button

                                    type="button"

                                    className="df-copilot-text-button"

                                    onClick={() =>

                                        setSuggestionRetry(n => n + 1)

                                    }

                                >{uiText("Retry")}</button>

                            </div>

                        )}

                        <div className="df-copilot-suggestion-list">

                            {suggestions.map(item => (

                                <button

                                    key={item.intent}

                                    type="button"

                                    disabled={busy}

                                    dir="auto"

                                    onClick={() =>

                                        void send(item[language])

                                    }

                                >

                                    {item[language]}

                                </button>

                            ))}

                        </div>

                    </div>

                    <form

                        className="df-copilot-composer"

                        onSubmit={submit}

                    >

                        <label

                            htmlFor="df-copilot-question"

                            className="df-copilot-sr-only"

                        >

                            Financial question

                        </label>

                        <div className="df-copilot-input-box">

                            <textarea

                                id="df-copilot-question"

                                ref={inputRef}

                                value={question}

                                dir="auto"

                                maxLength={500}

                                rows={2}

                                placeholder="Ask a financial question..."

                                onChange={event =>

                                    setQuestion(event.target.value)

                                }

                                onKeyDown={event => {

                                    if (

                                        event.key === "Enter"

                                        && !event.shiftKey

                                        && !event.nativeEvent.isComposing

                                    ) {

                                        event.preventDefault();

                                        void send(question);

                                    }

                                }}

                            />

                            <button

                                type="submit"

                                className="df-copilot-send"

                                aria-label="Send question"

                                disabled={busy || !question.trim()}

                            >

                                <SendIcon />

                            </button>

                        </div>

                        <div className="df-copilot-composer-footer">

                            <span>

                                {question.length}/500

                            </span>

                            <span>

                                No financial changes are performed.

                            </span>

                        </div>

                    </form>

                    <div

                        className="df-copilot-sr-only"

                        aria-live="polite"

                    >

                        {messages.at(-1)?.role === "assistant"

                            ? messages.at(-1)?.text

                            : ""}

                    </div>

                </aside>

            )}

        </>

    );

}