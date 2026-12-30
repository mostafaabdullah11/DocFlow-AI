import { useUiText } from "../context/LanguageContext";
import {
  useCallback,
  useRef,
  useState,
} from "react";

import {
  Link,
  useSearchParams,
} from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import {
  RiskBadge,
  SeverityBadge,
  V22Accordion,
  V22MeterBar,
} from "../components/ui";

import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import { apiRequest } from "../services/api";

import {
  errorMessage,
} from "../services/workspaceService";


type DocumentOption = {
  id: string;
  name: string;
  fixture: boolean;
};


type Signal = {
  key: string;
  code: string;
  name: string;
  severity: string;
  explanation: string;
  resolved: boolean;
};


type Duplicate = {
  candidate_id: string;
  basis: string;
  similarity_score: number;
  explanation: Record<string, unknown>;
};


type Candidate = {
  po_id: string;
  candidate_score: number;
  calibrated_confidence: number;
  reasons: string[];
  conflicts: string[];
  ambiguity_margin: number;
  evidence: unknown[];
  proposed_line_links: unknown[];
};


type Decision = {
  kind: "signal" | "duplicate" | "candidate";
  target: string;
  action: string;
  reason: string;
  actor: string;
  at: string;
};


type Analysis = {
  revision: string;

  invoice: {
    name: string;
    supplier_name: string | null;
    fixture: boolean;
  };

  risk_score: number;
  risk_level: string;

  supplier: {
    matched_name: string | null;
    similarity: number;
    is_new: boolean;
  };

  signals: Signal[];
  duplicates: Duplicate[];
  candidates: Candidate[];

  decisions: Decision[];
  history: Decision[];

  recommendation: {
    decision: string;
    why: string[];
  };

  model: {
    embedder: string;
    reason: string;
  };

  candidate_count: number;
  analysed_count: number;
  skipped_invalid_documents: number;

  limitations: string[];
};


type Version = {
  version: number;
  action: string;
  gross: string;
  quantity: string;
  actor: string;
  reason: string;
  at: string | null;
};


type Posting = {
  key: string;
  kind: string;
  invoice: string;
  quantity: string;
  gross: string;
  reason: string;
  actor: string;
  at: string;
};


type Order = {
  id: string;
  number: string;
  supplier: string;
  currency: string;

  gross: string;
  quantity: string;
  invoiced: string;
  remaining: string;

  order_status: string;
  invoicing_status: string;
  execution_status: string;
  payment_status: string;
  document_status: string;

  revision: string;
  version: number;

  history: Version[];
  provenance: string[];
  postings: Posting[];
};


type Orders = {
  orders: Order[];
  loaded: boolean;
  mode: string;
};


type Change = {
  revision: string;
  action: "AMEND" | "CANCEL";
  gross: string | null;
  quantity: string | null;
  reason: string;
};


type Preview = {
  previous_gross: string;
  previous_quantity: string;
  proposed_gross: string;
  proposed_quantity: string;
  remaining: string;
  remaining_quantity: string;
  applied: boolean;
};


function request<T>(
  path: string,
  signal?: AbortSignal,
  body?: object,
) {
  return apiRequest<T>(
    `/operations${path}`,
    {
      requiresAuth: true,
      signal,
      method: body ? "POST" : "GET",
      body,
    },
  );
}


const pct = (v: number) =>
  `${(v * 100).toFixed(1)}%`;


const money = (v: string) =>
  Number(v).toLocaleString(
    "en-US",
    {
      maximumFractionDigits: 3,
    },
  );


function useOperation(
  refresh: () => void,
) {
  const lock = useRef(false);

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");

  const [message, setMessage] = useState("");


  async function run(
    task: () => Promise<unknown>,
    reload = true,
    reloadOnError = true,
  ) {

    if (lock.current) return;

    lock.current = true;

    setBusy(true);
    setError("");
    setMessage("");

    try {
      await task();

      if (reload) {
        setMessage("Operation completed.");
        refresh();
      }

    } catch (e) {

      setError(errorMessage(e));

      if (reload && reloadOnError) {
        refresh();
      }

    } finally {

      lock.current = false;
      setBusy(false);

    }
  }


  return {
    busy,
    error,
    message,
    run,
  };
}


function Feedback({
  error,
  message,
}: {
  error: string;
  message: string;
}) {

  return (
    <>
      {error && (
        <p role="alert">
          {error}
        </p>
      )}

      {message && (
        <p role="status">
          {message}
        </p>
      )}
    </>
  );
}


function IntelligenceDetail({
  id,
}: {
  id: string;
}) {
  const uiText = useUiText();


  const load = useCallback(
    (signal: AbortSignal) =>
      request<Analysis>(
        `/intelligence/documents/${encodeURIComponent(id)}`,
        signal,
      ),
    [id],
  );


  const resource =
    useWorkspaceResource(load);

  const operation =
    useOperation(resource.refresh);

  const [reason, setReason] =
    useState("");

  const data = resource.data;


  const reviewed = (
    kind: Decision["kind"],
    target: string,
  ) =>
    data?.decisions.find(
      d =>
        d.kind === kind
        && d.target === target,
    );


  function decide(
    kind: Decision["kind"],
    target: string,
    action: string,
  ) {

    if (!data) return;

    void operation.run(async () => {

      await request(
        `/intelligence/documents/${encodeURIComponent(id)}/decisions`,
        undefined,
        {
          revision: data.revision,
          kind,
          target,
          action,
          reason: reason.trim(),
        },
      );

      setReason("");
    });
  }


  const disabled =
    operation.busy
    || reason.trim().length < 10;


  return (
    <>

      <Feedback {...operation} />

      <button
        type="button"
        disabled={
          operation.busy
          || resource.loading
        }
        onClick={resource.refresh}
      >
        Refresh analysis
      </button>


      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {data && (

          <fieldset
            className="operations-fieldset"
            disabled={operation.busy}
          >

            <article className="operations-detail">

              <h3>
                {data.invoice.name}
              </h3>

              <Link to={`/documents/${id}`}>
                Open original invoice
              </Link>

              <p>
                {
                  data.invoice.fixture
                    ? "Test document"
                    : "Workspace document"
                }

                {" · "}

                {data.model.embedder}
              </p>

              <p>
                {data.model.reason}
              </p>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3>
                  Risk: {data.risk_score}/100 — {data.risk_level}
                </h3>
                <RiskBadge level={data.risk_level} />
              </div>

              <V22MeterBar
                value={data.risk_score}
                max={100}
                tone={
                  data.risk_score >= 70
                    ? "red"
                    : data.risk_score >= 40
                      ? "amber"
                      : "green"
                }
              />

              <progress
                className="sr-only"
                aria-label="Risk score"
                max={100}
                value={data.risk_score}
              />

              <p>
                Risk signals are review indicators,
                not proof of fraud.
              </p>

              <p>
                Supplier:
                {" "}
                {data.invoice.supplier_name ?? "Missing"}
                {" · "}

                {
                  data.supplier.is_new
                    ? "No confirmed match"

                    : `Suggested: ${data.supplier.matched_name} (${pct(data.supplier.similarity)})`
                }
              </p>


              <label>
                Review reason (at least 10 characters)

                <textarea
                  value={reason}
                  dir="auto"
                  maxLength={500}
                  onChange={e =>
                    setReason(e.target.value)
                  }
                />

              </label>

            </article>


            <h3>
              Anomaly signals
            </h3>

            {!data.signals.length && (
              <p>
                No signals from the available evidence.
              </p>
            )}


            {data.signals.map(s => (

              <article
                className="operations-detail"
                key={s.key}
              >

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>
                    {s.code}
                    {" · "}
                    {s.name}
                    {" · "}
                    {s.severity}
                  </strong>
                  <SeverityBadge severity={s.severity} />
                </div>

                <p>
                  {s.explanation}
                </p>

                {reviewed("signal", s.key) ? (

                  <p>
                    Reviewed:
                    {" "}
                    {reviewed("signal", s.key)?.action}
                  </p>

                ) : (

                  <div className="operations-controls">

                    <button
                      disabled={disabled}
                      onClick={() =>
                        decide(
                          "signal",
                          s.key,
                          "RESOLVE",
                        )
                      }
                    >
                      Resolve
                    </button>

                    <button
                      disabled={disabled}
                      onClick={() =>
                        decide(
                          "signal",
                          s.key,
                          "DISMISS",
                        )
                      }
                    >{uiText("Dismiss")}</button>

                  </div>

                )}

              </article>

            ))}


            <h3>
              Duplicate candidates
            </h3>

            {!data.duplicates.length && (
              <p>
                No duplicates found in the available evidence.
              </p>
            )}


            {data.duplicates.map(d => (

              <article
                className="operations-detail"
                key={d.candidate_id}
              >

                <Link to={`/documents/${d.candidate_id}`}>
                  Compare original document
                </Link>

                <div className="space-y-1.5">
                  <p className="font-medium tabular-nums">
                    {d.basis}
                    {" · "}
                    {pct(d.similarity_score)}
                  </p>
                  <V22MeterBar
                    value={Math.round(d.similarity_score * 100)}
                    max={100}
                    tone={d.similarity_score >= 0.85 ? "red" : "amber"}
                  />
                </div>

                <dl>
                  {Object.entries(
                    d.explanation,
                  ).map(([key, value]) => (

                    <div key={key}>
                      <dt>{key}</dt>
                      <dd>{String(value)}</dd>
                    </div>

                  ))}
                </dl>


                {reviewed(
                  "duplicate",
                  d.candidate_id,
                ) ? (

                  <p>
                    Reviewed:
                    {" "}
                    {
                      reviewed(
                        "duplicate",
                        d.candidate_id,
                      )?.action
                    }
                  </p>

                ) : (

                  <div className="operations-controls">

                    <button
                      disabled={disabled}
                      onClick={() =>
                        decide(
                          "duplicate",
                          d.candidate_id,
                          "RESOLVE",
                        )
                      }
                    >
                      Resolve
                    </button>

                    <button
                      disabled={disabled}
                      onClick={() =>
                        decide(
                          "duplicate",
                          d.candidate_id,
                          "DISMISS",
                        )
                      }
                    >{uiText("Dismiss")}</button>

                  </div>

                )}

              </article>

            ))}


            <h3>
              Ranked PO suggestions
            </h3>

            <p>
              {data.analysed_count}{uiText(" of ")}{data.candidate_count}
              {" "}candidate orders analysed. Advisory result:
              {" "}
              {data.recommendation.decision}.
            </p>

            <p>
              {data.recommendation.why.join(" · ")}
            </p>

            <p>
              Accepting a suggestion records a local
              human decision only; it does not post
              an allocation or approve payment.
            </p>

            {!data.candidates.length && (
              <p>No candidate purchase orders.</p>
            )}


            {data.candidates.map(c => (

              <article
                className="operations-detail"
                key={c.po_id}
              >

                <Link to={`/documents/${c.po_id}`}>
                  Open candidate purchase order
                </Link>

                <div className="space-y-1.5">
                  <p className="font-medium tabular-nums">
                    Score {pct(c.candidate_score)}

                    {" · Confidence "}

                    {pct(c.calibrated_confidence)}

                    {" · Lead "}

                    {pct(c.ambiguity_margin)}
                  </p>
                  <V22MeterBar
                    value={Math.round(c.calibrated_confidence * 100)}
                    max={100}
                    tone={c.calibrated_confidence >= 0.8 ? "green" : "blue"}
                  />
                </div>

                <p>
                  Reasons:
                  {" "}
                  {c.reasons.join(", ") || "None"}
                </p>

                <p>
                  Conflicts:
                  {" "}
                  {c.conflicts.join(", ") || "None detected"}
                </p>


                <V22Accordion title="Evidence and line links">
                  <pre
                    className="text-[11.5px] font-mono text-[#475467]"
                    style={{
                      whiteSpace: "pre-wrap",
                      overflowWrap: "anywhere",
                    }}
                  >
                    {JSON.stringify(
                      {
                        evidence: c.evidence,
                        lines: c.proposed_line_links,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </V22Accordion>


                {reviewed(
                  "candidate",
                  c.po_id,
                ) ? (

                  <p>
                    Reviewed:
                    {" "}
                    {
                      reviewed(
                        "candidate",
                        c.po_id,
                      )?.action
                    }
                  </p>

                ) : (

                  <div className="operations-controls">

                    <button
                      disabled={
                        disabled

                        || !!c.conflicts.length

                        || data.decisions.some(
                          d =>
                            d.kind === "candidate"
                            && d.action === "ACCEPT",
                        )
                      }
                      onClick={() =>
                        decide(
                          "candidate",
                          c.po_id,
                          "ACCEPT",
                        )
                      }
                    >
                      Accept suggestion
                    </button>

                    <button
                      disabled={disabled}
                      onClick={() =>
                        decide(
                          "candidate",
                          c.po_id,
                          "DISMISS",
                        )
                      }
                    >{uiText("Dismiss")}</button>

                  </div>

                )}

              </article>

            ))}


            <h3>
              Review history
            </h3>

            {data.history.map((d, i) => (

              <p key={`${d.at}:${i}`}>

                {d.at}
                {" · "}
                {d.actor}
                {" · "}
                {d.kind}
                {" · "}
                {d.action}
                {" · "}
                {d.reason}

              </p>

            ))}


            <h3>
              Evidence limitations
            </h3>

            <p>
              Invalid documents excluded:
              {" "}
              {data.skipped_invalid_documents}
            </p>

            <ul>
              {data.limitations.map(l => (
                <li key={l}>{l}</li>
              ))}
            </ul>

          </fieldset>

        )}

      </ResourceMessage>
    </>
  );
}


function Intelligence({
  id,
  select,
}: {
  id: string;
  select: (id: string) => void;
}) {
  const uiText = useUiText();


  const load = useCallback(
    (signal: AbortSignal) =>
      request<DocumentOption[]>(
        "/intelligence/documents",
        signal,
      ),
    [],
  );

  const resource =
    useWorkspaceResource(load);


  return (

    <section className="aries-panel operations-panel">

      <h2>Invoice intelligence</h2>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          <>

            <label>{uiText("Invoice")}<select
                value={id}
                onChange={e =>
                  select(e.target.value)
                }
              >

                <option value="">
                  Select an invoice
                </option>

                {resource.data.map(d => (

                  <option
                    key={d.id}
                    value={d.id}
                  >
                    {d.name}

                    {d.fixture ? " (test)" : ""}

                  </option>

                ))}

              </select>

            </label>


            {!resource.data.length && (

              <p>
                Upload a document or load
                test documents from Dashboard.
              </p>

            )}


            {id && (

              resource.data.some(d => d.id === id)

                ? <IntelligenceDetail
                    key={id}
                    id={id}
                  />

                : <p role="alert">
                    Invoice unavailable.
                  </p>

            )}

          </>

        )}

      </ResourceMessage>
    </section>

  );
}


function OrderDetail({
  order,
  refresh,
}: {
  order: Order;
  refresh: () => void;
}) {

  const [action, setAction] =
    useState<Change["action"]>("AMEND");

  const [gross, setGross] =
    useState(order.gross);

  const [quantity, setQuantity] =
    useState(order.quantity);

  const [reason, setReason] =
    useState("");

  const [fromVersion, setFromVersion] =
    useState(1);

  const [toVersion, setToVersion] =
    useState(order.version);


  const from = order.history.find(
    v => v.version === fromVersion,
  );

  const to = order.history.find(
    v => v.version === toVersion,
  );


  const [proposal, setProposal] =
    useState<{
      input: Change;
      result: Preview;
    } | null>(null);


  const operation = useOperation(refresh);

  const path =
    `/order-history/${encodeURIComponent(order.id)}`;


  function preview() {

    setProposal(null);

    const input: Change = {
      revision: order.revision,

      action,

      gross:
        action === "AMEND"
          ? gross
          : null,

      quantity:
        action === "AMEND"
          ? quantity
          : null,

      reason: reason.trim(),
    };


    void operation.run(
      async () => setProposal({
        input,

        result: await request<Preview>(
          `${path}/preview`,
          undefined,
          input,
        ),
      }),

      false,
    );
  }


  function apply() {

    if (
      !proposal
      || proposal.input.revision !== order.revision
    ) {
      return;
    }

    const input = proposal.input;

    setProposal(null);

    void operation.run(
      () => request(
        `${path}/apply`,
        undefined,
        input,
      ),
      true,
      false,
    );
  }


  return (

    <article className="operations-detail">

      <h3>
        {order.number} · V{order.version}
      </h3>

      <p>
        {order.supplier}
        {" · "}
        {order.currency}
        {" · "}
        {order.order_status}
      </p>

      <p>
        Gross {money(order.gross)}

        {" · Invoiced "}

        {money(order.invoiced)}

        {" · Remaining "}

        {money(order.remaining)}
      </p>

      <p>
        Invoicing: {order.invoicing_status}

        {" · Execution: "}

        {order.execution_status}

        {" · Payment: "}

        {order.payment_status}

        {" · Documents: "}

        {order.document_status}
      </p>


      <h3>
        Immutable version history
      </h3>


      <div className="operations-scroll">

        <table>

          <thead>
            <tr>
              <th>Version</th>
              <th>Action</th>
              <th>Gross</th>
              <th>Quantity</th>
              <th>Reason</th>
              <th>Actor</th>
              <th>Time</th>
            </tr>
          </thead>


          <tbody>

            {order.history.map(v => (

              <tr key={v.version}>

                <td>V{v.version}</td>
                <td>{v.action}</td>
                <td>{money(v.gross)}</td>
                <td>{v.quantity}</td>
                <td>{v.reason}</td>
                <td>{v.actor}</td>
                <td>{v.at ?? "Fixture"}</td>

              </tr>

            ))}

          </tbody>
        </table>
      </div>


      {order.history.length > 1 && (

        <div className="operations-detail">

          <h3>
            Compare versions
          </h3>


          <div className="operations-controls">

            <label>
              From version

              <select
                value={fromVersion}
                onChange={e =>
                  setFromVersion(
                    Number(e.target.value),
                  )
                }
              >

                {order.history.map(v => (

                  <option
                    key={v.version}
                    value={v.version}
                  >
                    V{v.version}
                  </option>

                ))}

              </select>

            </label>


            <label>
              To version

              <select
                value={toVersion}
                onChange={e =>
                  setToVersion(
                    Number(e.target.value),
                  )
                }
              >

                {order.history.map(v => (

                  <option
                    key={v.version}
                    value={v.version}
                  >
                    V{v.version}
                  </option>

                ))}

              </select>

            </label>

          </div>


          {from && to && (

            <p>

              Gross:
              {" "}
              {money(from.gross)}
              {" → "}
              {money(to.gross)}
              {" "}
              {order.currency}

              {" · Quantity: "}

              {from.quantity}
              {" → "}
              {to.quantity}

              {" · "}

              {from.action}
              {" → "}
              {to.action}

            </p>

          )}

        </div>

      )}


      <h3>
        Posting timeline
      </h3>

      {order.postings.map(p => (

        <p key={p.key}>

          {p.at}
          {" · "}
          {p.kind}
          {" · "}
          {p.invoice}
          {" · "}
          {money(p.gross)}
          {" "}
          {order.currency}
          {" · "}
          {p.actor}
          {" · "}
          {p.reason}

        </p>

      ))}


      {!order.postings.length && (
        <p>No ledger postings.</p>
      )}


      <p>
        Ledger references:
        {" "}
        {order.provenance.join(", ") || "None"}
      </p>


      <Feedback {...operation} />


      {order.order_status !== "CANCELLED" && (

        <fieldset
          disabled={operation.busy}
          className="operations-fieldset"
        >

          <h3>
            Review a change
          </h3>


          <label>
            Action

            <select
              value={action}
              onChange={e => {

                setAction(
                  e.target.value as Change["action"],
                );

                setProposal(null);
              }}
            >

              <option value="AMEND">
                Amend order
              </option>

              <option value="CANCEL">
                Cancel order
              </option>

            </select>

          </label>


          {action === "AMEND" && (

            <div className="operations-controls">

              <label>
                New gross

                <input
                  inputMode="decimal"
                  value={gross}
                  onChange={e => {

                    setGross(e.target.value);

                    setProposal(null);
                  }}
                />

              </label>


              <label>
                New quantity

                <input
                  inputMode="decimal"
                  value={quantity}
                  onChange={e => {

                    setQuantity(e.target.value);

                    setProposal(null);
                  }}
                />

              </label>

            </div>

          )}


          <label>
            Change reason

            <textarea
              dir="auto"
              maxLength={500}
              value={reason}
              onChange={e => {

                setReason(e.target.value);

                setProposal(null);
              }}
            />

          </label>


          <button
            disabled={
              reason.trim().length < 10
            }
            onClick={preview}
          >
            Preview change
          </button>


          {proposal && (

            <div className="operations-detail">

              <p>
                Before → after gross:

                {" "}
                {money(proposal.result.previous_gross)}
                {" → "}
                {money(proposal.result.proposed_gross)}
              </p>

              <p>
                Quantity:

                {" "}
                {proposal.result.previous_quantity}

                {" → "}

                {proposal.result.proposed_quantity}
              </p>

              <p>
                Remaining after change:

                {" "}
                {money(proposal.result.remaining)}
                {" "}
                {order.currency}
              </p>

              <p>
                Not applied yet. This changes
                the synthetic ledger only.
              </p>

              <button onClick={apply}>

                Confirm {
                  proposal.input.action === "CANCEL"
                    ? "cancellation"
                    : "amendment"
                }

              </button>

            </div>

          )}

        </fieldset>

      )}

    </article>

  );
}


function OrderHistory({
  params,
  update,
}: {
  params: URLSearchParams;
  update: (key: string, value: string) => void;
}) {
  const uiText = useUiText();


  const load = useCallback(
    (signal: AbortSignal) =>
      request<Orders>(
        "/order-history",
        signal,
      ),
    [],
  );


  const resource =
    useWorkspaceResource(load);

  const operation =
    useOperation(resource.refresh);


  const query = params.get("q") ?? "";

  const status =
    params.get("status") ?? "ALL";

  const currency =
    params.get("currency") ?? "ALL";

  const selected =
    params.get("order") ?? "";

  const sort =
    params.get("sort") ?? "number";

  const invoicing =
    params.get("invoicing") ?? "ALL";


  const all =
    resource.data?.orders ?? [];


  const found = all.filter(

    o =>
      (
        status === "ALL"
        || o.order_status === status
      )

      && (
        currency === "ALL"
        || o.currency === currency
      )

      && (
        invoicing === "ALL"
        || o.invoicing_status === invoicing
      )

      && `${o.number} ${o.supplier} ${o.id} ${o.postings.map(p => p.invoice).join(" ")}`

        .toLowerCase()

        .includes(
          query.trim().toLowerCase(),
        ),

  ).sort(

    (a, b) =>
      sort === "version"

        ? b.version - a.version
          || a.number.localeCompare(b.number)

        : sort === "remaining"
          && currency !== "ALL"

          ? Number(b.remaining)
            - Number(a.remaining)
            || a.number.localeCompare(b.number)

          : a.number.localeCompare(b.number),

  );


  const pageCount =
    Math.max(
      1,
      Math.ceil(found.length / 10),
    );


  const page = Math.max(
    1,
    Math.min(
      pageCount,
      Math.floor(
        Number(params.get("page")),
      ) || 1,
    ),
  );


  const order = all.find(
    o => o.id === selected,
  );


  return (

    <section className="aries-panel operations-panel">

      <h2>
        Order search and version history
      </h2>

      <p className="operations-warning">
        Synthetic ledger only.
        No delivery or payment is verified.
      </p>


      <Feedback {...operation} />


      <button
        disabled={
          operation.busy
          || resource.loading
        }
        onClick={resource.refresh}
      >
        Refresh orders
      </button>


      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          !resource.data.loaded ? (

            <button
              disabled={operation.busy}
              onClick={() =>
                void operation.run(
                  () => request(
                    "/financial/fixtures",
                    undefined,
                    {},
                  ),
                )
              }
            >
              Load financial test scenario
            </button>

          ) : (

            <>

              <div className="operations-controls">

                <label>
                  Search orders

                  <input
                    value={query}
                    onChange={e =>
                      update("q", e.target.value)
                    }
                  />

                </label>


                <label>
                  Order status

                  <select
                    value={status}
                    onChange={e =>
                      update("status", e.target.value)
                    }
                  >

                    <option value="ALL">{uiText("All")}</option>

                    <option value="ACTIVE">{uiText("Active")}</option>

                    <option value="CANCELLED">
                      Cancelled
                    </option>

                  </select>

                </label>


                <label>
                  Currency

                  <select
                    value={currency}
                    onChange={e =>
                      update("currency", e.target.value)
                    }
                  >

                    <option value="ALL">
                      All currencies
                    </option>

                    {[
                      ...new Set(
                        all.map(o => o.currency),
                      ),
                    ].map(c => (

                      <option key={c}>
                        {c}
                      </option>

                    ))}

                  </select>

                </label>


                <label>
                  Invoicing status

                  <select
                    value={invoicing}
                    onChange={e =>
                      update("invoicing", e.target.value)
                    }
                  >

                    <option value="ALL">{uiText("All")}</option>

                    {[
                      ...new Set(
                        all.map(o => o.invoicing_status),
                      ),
                    ].map(v => (

                      <option key={v}>
                        {v}
                      </option>

                    ))}

                  </select>

                </label>


                <label>
                  Sort

                  <select
                    value={sort}
                    onChange={e =>
                      update("sort", e.target.value)
                    }
                  >

                    <option value="number">
                      Order number
                    </option>

                    <option value="version">
                      Latest version
                    </option>

                    <option
                      value="remaining"
                      disabled={currency === "ALL"}
                    >
                      Remaining (select currency)
                    </option>

                  </select>

                </label>

              </div>


              <div className="operations-scroll">

                <table>

                  <thead>
                    <tr>
                      <th>Order</th>
                      <th>{uiText("Supplier")}</th>
                      <th>Currency</th>
                      <th>Version</th>
                      <th>{uiText("Status")}</th>
                      <th>Remaining</th>
                    </tr>
                  </thead>

                  <tbody>

                    {found.slice(
                      (page - 1) * 10,
                      page * 10,
                    ).map(o => (

                      <tr key={o.id}>

                        <td>
                          <button
                            className="operations-link"
                            onClick={() =>
                              update("order", o.id)
                            }
                          >
                            {o.number}
                          </button>
                        </td>

                        <td>{o.supplier}</td>

                        <td>{o.currency}</td>

                        <td>V{o.version}</td>

                        <td>{o.order_status}</td>

                        <td>{money(o.remaining)}</td>

                      </tr>

                    ))}

                  </tbody>

                </table>

              </div>


              {!found.length && (
                <p>
                  No orders match the filters.
                </p>
              )}


              <div className="local-pagination">

                <button
                  type="button"
                  className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                  disabled={page <= 1}
                  onClick={() =>
                    update(
                      "page",
                      String(page - 1),
                    )
                  }
                >{uiText("Previous page")}</button>

                <span className="tabular-nums">{uiText("Page ")}{page} / {pageCount}
                </span>

                <button
                  type="button"
                  className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                  disabled={page >= pageCount}
                  onClick={() =>
                    update(
                      "page",
                      String(page + 1),
                    )
                  }
                >{uiText("Next page")}</button>

              </div>


              {order ? (

                <OrderDetail
                  key={`${order.id}:${order.revision}`}
                  order={order}
                  refresh={resource.refresh}
                />

              ) : selected && (

                <p role="alert">
                  Order unavailable.
                </p>

              )}

            </>

          )

        )}

      </ResourceMessage>

    </section>

  );
}


export default function OrderIntelligencePage() {

  const [params, setParams] =
    useSearchParams();


  function update(
    key: string,
    value: string,
  ) {

    setParams(old => {

      const next =
        new URLSearchParams(old);

      if (value) {
        next.set(key, value);
      } else {
        next.delete(key);
      }

      if ([
        "q",
        "currency",
        "status",
        "invoicing",
        "sort",
      ].includes(key)) {

        next.delete("page");
      }

      if (
        key === "currency"
        && value === "ALL"
        && next.get("sort") === "remaining"
      ) {

        next.delete("sort");
      }

      return next;

    });

  }


  const tab =
    params.get("view") === "orders"
      ? "orders"
      : "risk";


  return (

    <AriesWorkspace
      active="intelligence"
      title="Order Intelligence"
      description="Review invoice evidence and track purchase order versions."
    >

      <WorkspaceNotice />


      <div className="financial-operations">

        <nav
          className="operations-tabs"
          aria-label="Order intelligence navigation"
        >

          <button
            aria-pressed={tab === "risk"}
            onClick={() =>
              update("view", "risk")
            }
          >
            Risk and matching
          </button>

          <button
            aria-pressed={tab === "orders"}
            onClick={() =>
              update("view", "orders")
            }
          >
            Order history
          </button>

          <Link to="/operations">
            Financial Operations
          </Link>

        </nav>


        {tab === "risk" ? (

          <Intelligence
            id={
              params.get("document") ?? ""
            }
            select={id =>
              update("document", id)
            }
          />

        ) : (

          <OrderHistory
            params={params}
            update={update}
          />

        )}

      </div>

    </AriesWorkspace>

  );
}