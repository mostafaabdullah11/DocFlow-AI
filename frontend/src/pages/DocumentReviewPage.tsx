import type { Evidence } from "../services/extractionEvidence";
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import { Link, useParams } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentViewer from "../components/workspace/DocumentViewer";

import {
  ResourceMessage,
  StatusPill,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  DuplicateIdentity,
  fieldIssues,
  issueStyle,
  IssueHint,
  OcrTextPanel,
} from "../components/workspace/ReviewExtras";

import {
  useUnsavedChanges,
} from "../hooks/useUnsavedChanges";

import { useAuth } from "../context/AuthContext";

import {
  errorMessage,
  statusLabel,
  workspaceApi,
} from "../services/workspaceService";

import type {
  DocumentChecks,
  LocalDocument,
} from "../services/workspaceService";

import { workflowApi } from "../services/workflowService";

import type {
  ComparisonResult,
  EditableData,
  EditableItem,
  POCandidate,
  SavedMatch,
  WorkflowStatus,
} from "../services/workflowService";

import "../styles/workflow.css";


type HeaderField = Exclude<keyof EditableData, "items">;

type WorkspaceData = {
  document: LocalDocument;
  status: WorkflowStatus;
  checks: DocumentChecks;
  candidates: POCandidate[];
  matches: SavedMatch[];
};

const ITEM_FIELDS: (keyof EditableItem)[] = [
  "description",
  "quantity",
  "unit_price",
  "line_total",
];

const ITEM_LABELS = {
  description: "Description",
  quantity: "Quantity",
  unit_price: "Unit price",
  line_total: "Line total",
};

const EMPTY_ITEM: EditableItem = {
  description: null,
  quantity: null,
  unit_price: null,
  line_total: null,
};


function initialData(document: LocalDocument): EditableData {

  const invoice = document.extraction?.invoice;
  const po = document.extraction?.purchase_order;
  const data = invoice ?? po;

  return {
    number: invoice?.invoice_number ?? po?.po_number ?? null,
    ...(invoice ? { po_reference: invoice.po_reference ?? null } : {}),
    supplier_name: data?.supplier_name ?? null,
    business_date: invoice?.invoice_date ?? po?.order_date ?? null,
    currency: data?.currency ?? null,
    subtotal: invoice?.subtotal ?? null,
    tax_amount: invoice?.tax_amount ?? null,
    discount_amount: invoice?.discount_amount ?? null,
    total_amount: data?.total_amount ?? null,
    items: data?.line_items.map(item => ({ ...item })) ?? [],
  };

}


function Confidence({
  value,
}: {
  value: number | undefined;
}) {

  const level =
    value === undefined
      ? "none"
      : value >= 0.8
        ? "high"
        : value >= 0.5
          ? "medium"
          : "low";

  return (

    <small className={`wf-confidence wf-confidence--${level}`}>

      {value === undefined
        ? "Not scored"
        : `${Math.round(value * 100)}%`}

    </small>

  );

}


function SectionTitle({
  eyebrow,
  title,
}: {
  eyebrow: string;
  title: string;
}) {

  return (

    <div className="aries-panel-header">

      <div>

        <span className="aries-eyebrow">
          {eyebrow}
        </span>

        <h3>{title}</h3>

      </div>

    </div>

  );

}


function ComparisonTable({
  match,
}: {
  match: SavedMatch;
}) {

  const payload =
    match.differences as Partial<ComparisonResult> | null;

  const rows = Array.isArray(payload?.comparisons)
    ? payload.comparisons
    : [];

  return (

    <div className="wf-match">

      <div className="local-check-heading">

        <strong>
          {match.po_number ?? "Purchase order"}
        </strong>

        <StatusPill status={match.result} />

      </div>

      {match.stale && (

        <div className="local-notice">

          <strong>Outdated comparison</strong>

          <span>
            Document data has changed.
            Run matching again.
          </span>

        </div>

      )}

      {rows.length ? (

        <div className="local-table-scroll">

          <table className="local-table wf-comparison">

            <thead>

              <tr>
                <th>Field</th>
                <th>Invoice</th>
                <th>Purchase Order</th>
                <th>Difference</th>
              </tr>

            </thead>

            <tbody>

              {rows.map((row, index) => (

                <tr
                  key={`${row.field}-${index}`}
                  className={row.matched ? "" : "wf-difference"}
                >

                  <td>{row.field}</td>

                  <td>{row.invoice ?? "—"}</td>

                  <td>{row.purchase_order ?? "—"}</td>

                  <td>
                    {row.matched
                      ? "Match"
                      : row.difference ?? "Different"}
                  </td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>

      ) : (

        <p className="local-muted">
          This comparison was stored using a previous database format.
        </p>

      )}

    </div>

  );

}


function ReviewWorkspace({
  value,
  refresh,
}: {
  value: WorkspaceData;
  refresh: () => void;
}) {

  const {
    document,
    status,
    checks,
    candidates,
    matches,
  } = value;

  const { isAdmin } = useAuth();
  const [selectedEvidence, setSelectedEvidence] = useState<Evidence | null>(null);

  const [draft, setDraft] =
    useState(() => initialData(document));

  const [dirty, setDirty] =
    useState(false);

  const [itemsStructureChanged, setItemsStructureChanged] =
    useState(false);

  const [note, setNote] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [selectedPO, setSelectedPO] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState("");

  const id = document.document_id;
  const revision = document.updated_at;

  const isInvoice =
    document.document_type === "INVOICE";

  const locked =
    document.status === "APPROVED"
    || document.status === "DUPLICATE";

  const processing =
    document.status === "PROCESSING";

  const canEdit =
    !locked && !processing && !busy;

  const unsaved =
    dirty
    || !!note.trim()
    || !!decisionNote.trim();

  useUnsavedChanges(unsaved || !!busy);

  const failed =
    document.extraction?.outcome === "FAILED"
    || status.outcome === "FAILED";

  const scores = new Map(
    document.extraction?.confidences.map(item => [
      item.field,
      item.score,
    ]) ?? [],
  );


  useEffect(() => {

    if (
      unsaved
      || busy
      || !["UPLOADED", "PROCESSING"].includes(document.status)
    ) {
      return;
    }

    let active = true;
    let polling = false;

    const controller = new AbortController();

    const poll = async () => {

      if (polling || !active || window.document.hidden) return;

      polling = true;

      try {

        const current = await workflowApi.status(
          id,
          controller.signal,
        );

        if (!active) return;

        setPollError("");

        if (
          current.updated_at !== revision
          || current.status !== document.status
        ) {

          active = false;

          refresh();

        }

      } catch (reason) {

        if (active) {
          setPollError(errorMessage(reason));
        }

      } finally {

        polling = false;

      }

    };

    const interval = window.setInterval(() => {

      void poll();

    }, 2500);

    return () => {

      active = false;

      window.clearInterval(interval);

      controller.abort();

    };

  }, [
    id,
    revision,
    document.status,
    unsaved,
    busy,
    refresh,
  ]);


  const discard = () =>
    !unsaved
    || window.confirm("Discard unsaved changes?");


  function updateHeader(
    field: HeaderField,
    value: string,
  ) {

    setDraft(current => ({
      ...current,
      [field]: value || null,
    }));

    setDirty(true);

  }


  function updateItem(
    index: number,
    field: keyof EditableItem,
    value: string,
  ) {

    setDraft(current => ({

      ...current,

      items: current.items.map((item, i) =>

        i === index
          ? { ...item, [field]: value || null }
          : item,

      ),

    }));

    setDirty(true);

  }


  async function execute(
    action: string,
    task: () => Promise<unknown>,
  ) {

    if (busy) return;

    setBusy(action);

    setError("");

    try {

      await task();

      setDirty(false);

      setNote("");

      setDecisionNote("");

      refresh();

    } catch (reason) {

      setError(errorMessage(reason));

    } finally {

      setBusy("");

    }

  }


  function save() {

    if (!note.trim()) {

      setError(
        "Enter a note explaining the manual verification or correction.",
      );

      return;

    }

    if (
      decisionNote.trim()
      && !window.confirm(
        "Saving verified data will discard the unused decision note. Continue?",
      )
    ) {
      return;
    }

    void execute(
      "save",
      () => workflowApi.save(
        id,
        revision,
        draft,
        note.trim(),
      ),
    );

  }


  function startProcessing(retry: boolean) {

    if (
      !discard()
      || (
        retry
        && !window.confirm(
          "Reprocessing may replace existing extracted data. Continue?",
        )
      )
    ) {
      return;
    }

    void execute(
      "processing",
      () => retry
        ? workflowApi.reprocess(id)
        : workflowApi.process(id),
    );

  }


  function acknowledge(
    issueId: string,
    severity: string,
  ) {

    if (
      severity === "ERROR"
      && !decisionNote.trim()
    ) {

      setError(
        "An acknowledgement reason is required.",
      );

      return;

    }

    void execute(
      `issue-${issueId}`,
      () => workspaceApi.acknowledge(
        issueId,
        decisionNote.trim(),
      ),
    );

  }


  function resolveDuplicate(
    flagId: string,
    resolution: "CONFIRMED" | "DISMISSED",
  ) {

    if (!decisionNote.trim()) {

      setError(
        "A duplicate resolution reason is required.",
      );

      return;

    }

    if (
      resolution === "CONFIRMED"
      && !window.confirm(
        "Confirm this document as a duplicate?",
      )
    ) {
      return;
    }

    void execute(
      `duplicate-${flagId}`,
      () => workspaceApi.resolve(
        flagId,
        resolution,
        decisionNote.trim(),
      ),
    );

  }


  const fields: {
    key: HeaderField;
    label: string;
    type?: string;
    confidenceKey?: string;
  }[] = [

      {
        key: "number",
        label: isInvoice ? "Invoice number" : "PO number",
        confidenceKey: isInvoice ? "invoice_number" : "po_number",
      },

      {
        key: "supplier_name",
        label: "Supplier",
      },

      {
        key: "business_date",
        label: "Document date",
        type: "date",
        confidenceKey: isInvoice ? "invoice_date" : "order_date",
      },

      {
        key: "currency",
        label: "Currency",
      },

      ...(isInvoice ? [

        {
          key: "po_reference" as const,
          label: "PO reference",
        },

        {
          key: "subtotal" as const,
          label: "Subtotal",
        },

        {
          key: "tax_amount" as const,
          label: "Tax amount",
        },

        {
          key: "discount_amount" as const,
          label: "Discount amount",
        },

      ] : []),

      {
        key: "total_amount",
        label: "Total amount",
      },

    ];


  const blockActions =
    locked
    || processing
    || dirty
    || !!busy
    || !!note.trim();


  return (

    <>

      <section className="aries-panel wf-status-panel">

        <div>

          <span className="aries-eyebrow">
            PROCESSING STATUS
          </span>

          <h3>{document.file_name}</h3>

          <div className="local-actions">

            <StatusPill status={document.status} />

            {status.outcome && (
              <StatusPill status={status.outcome} />
            )}

            {document.extraction?.method && (

              <span className="aries-tag">
                {statusLabel(document.extraction.method)}
              </span>

            )}

          </div>

        </div>


        <div className="local-actions">

          <button
            type="button"
            className="aries-btn aries-btn--outline"
            disabled={!!busy}
            onClick={() => {
              if (discard()) refresh();
            }}
          >
            Refresh
          </button>

          {document.status === "UPLOADED" && (

            <button
              type="button"
              className="aries-btn aries-btn--primary"
              disabled={!!busy}
              onClick={() => startProcessing(false)}
            >
              Start extraction
            </button>

          )}

          {!locked
            && document.status !== "UPLOADED"
            && (

              <button
                type="button"
                className="aries-btn aries-btn--outline"
                disabled={!!busy}
                onClick={() => startProcessing(true)}
              >

                {processing
                  ? "Retry stalled processing"
                  : "Reprocess document"}

              </button>

            )}

        </div>


        {processing && (

          <div className="local-notice" role="status">

            <span className="local-spinner" />

            Extraction in progress.
            Status refreshes automatically.

          </div>

        )}

        {pollError && (

          <div
            className="local-message local-message--error"
            role="alert"
          >
            {pollError}
          </div>

        )}

        {status.is_mock && (

          <div className="local-notice">

            <strong>Mock extraction</strong>

            <span>
              These values are development data,
              not real OCR results. Verify against
              the original file and save before approval.
            </span>

          </div>

        )}

        {failed && (

          <div className="local-notice">

            <strong>Extraction failed</strong>

            <span>
              {status.message
                ?? "Enter document information manually."}
            </span>

          </div>

        )}

        {status.manual_edit && (

          <div className="local-notice">

            <strong>Human-verified data</strong>

            <span>
              {status.manual_edit.note}
            </span>

          </div>

        )}

        {status.approved_at && (

          <p className="local-muted">
            Approved at{" "}
            {new Date(status.approved_at).toLocaleString()}
          </p>

        )}

        {error && (

          <div
            className="local-message local-message--error"
            role="alert"
          >
            {error}
          </div>

        )}

      </section>


      <div className="local-details-grid">

        <div className="local-details-column">

          <DocumentViewer document={document} showEvidence onEvidenceSelect={setSelectedEvidence} />

          <OcrTextPanel
            id={id}
            revision={revision}
          />

        </div>


        <div className="local-details-column">

          <section className="aries-panel">

            <SectionTitle
              eyebrow="EXTRACTED INFORMATION"
              title="Review and correct fields"
            />

            {locked && (

              <div className="local-notice">

                <strong>Read-only document</strong>

                <span>
                  Approved and confirmed duplicate
                  documents cannot be edited.
                </span>

              </div>

            )}

            {dirty && (

              <div className="local-notice">
                Unsaved changes. Validation highlights refer
                to the last saved data; save to recalculate.
              </div>

            )}

            <div className="wf-fields">

              {fields.map(field => {

                const key =
                  field.confidenceKey ?? field.key;

                const issues =
                  fieldIssues(checks.issues, key);

                return (

                  <label
                    key={field.key}
                    className={`local-field${selectedEvidence?.currentRun && selectedEvidence.target === "FIELD" && [key, field.key].includes(selectedEvidence.field_name) ? " evidence-field-selected" : ""}`}
                  >

                    <span className="wf-label">

                      {field.label}

                      <Confidence
                        value={
                          dirty
                            ? undefined
                            : scores.get(key)
                        }
                      />

                    </span>

                    <input
                      dir="auto"
                      aria-label={field.label}
                      aria-invalid={
                        issues.some(i => i.severity === "ERROR")
                      }
                      style={issueStyle(issues)}
                      type={field.type ?? "text"}
                      value={draft[field.key] ?? ""}
                      disabled={!canEdit}
                      maxLength={
                        field.key === "currency"
                          ? 3
                          : undefined
                      }
                      inputMode={
                        [
                          "subtotal",
                          "tax_amount",
                          "discount_amount",
                          "total_amount",
                        ].includes(field.key)
                          ? "decimal"
                          : undefined
                      }
                      onChange={event => updateHeader(
                        field.key,
                        field.key === "currency"
                          ? event.target.value.toUpperCase()
                          : event.target.value,
                      )}
                    />

                    <IssueHint issues={issues} />

                  </label>

                );

              })}

            </div>

          </section>


          <section className="aries-panel">

            <SectionTitle
              eyebrow="ITEM DETAILS"
              title="Line items"
            />

            {itemsStructureChanged && (

              <p className="local-muted">
                Save the changed item list to
                recalculate row-specific validation highlights.
              </p>

            )}

            <IssueHint
              issues={checks.issues.filter(
                i => i.field_key === "line_items"
                  || i.field_key === "items",
              )}
            />

            <div className="wf-items">

              {draft.items.map((item, index) => (

                <div
                  key={index}
                  className={`wf-item${!itemsStructureChanged && selectedEvidence?.currentRun && selectedEvidence.reviewRow === index ? " evidence-field-selected" : ""}`}
                >

                  <div className="wf-item-header">

                    <strong>Item {index + 1}</strong>

                    <button
                      type="button"
                      className="local-danger-button"
                      disabled={!canEdit}
                      onClick={() => {

                        setDraft(current => ({

                          ...current,

                          items: current.items.filter(
                            (_, i) => i !== index,
                          ),

                        }));

                        setDirty(true);

                        setItemsStructureChanged(true);

                      }}
                    >
                      Remove
                    </button>

                  </div>


                  <div className="wf-fields">

                    {ITEM_FIELDS.map(field => {

                      const issues =
                        itemsStructureChanged
                          ? []
                          : fieldIssues(
                            checks.issues,
                            field,
                            index,
                          );

                      const score =
                        dirty ? undefined

                          : scores.get(`items[${index}].${field}`)
                          ?? scores.get(`items.${index}.${field}`)
                          ?? scores.get(`line_items[${index}].${field}`)
                          ?? scores.get(`line_items.${index}.${field}`);

                      return (

                        <label
                          key={field}
                          className="local-field"
                        >

                          <span className="wf-label">

                            {ITEM_LABELS[field]}

                            <Confidence value={score} />

                          </span>

                          <input
                            dir="auto"
                            aria-label={`${ITEM_LABELS[field]} item ${index + 1}`}
                            aria-invalid={
                              issues.some(i => i.severity === "ERROR")
                            }
                            style={issueStyle(issues)}
                            value={item[field] ?? ""}
                            disabled={!canEdit}
                            inputMode={
                              field === "description"
                                ? "text"
                                : "decimal"
                            }
                            onChange={event => updateItem(
                              index,
                              field,
                              event.target.value,
                            )}
                          />

                          <IssueHint issues={issues} />

                        </label>

                      );

                    })}

                  </div>

                </div>

              ))}

              {!draft.items.length && (

                <div className="local-empty">
                  No line items available.
                </div>

              )}

            </div>


            <button
              type="button"
              className="aries-btn aries-btn--outline"
              disabled={
                !canEdit
                || draft.items.length >= 500
              }
              onClick={() => {

                setDraft(current => ({

                  ...current,

                  items: [
                    ...current.items,
                    { ...EMPTY_ITEM },
                  ],

                }));

                setDirty(true);

                setItemsStructureChanged(true);

              }}
            >
              + Add line item
            </button>


            <div className="local-form">

              <label className="local-field">

                <span>Manual verification note</span>

                <textarea
                  rows={3}
                  value={note}
                  maxLength={500}
                  disabled={!canEdit}
                  onChange={event => setNote(event.target.value)}
                  placeholder="Describe the correction or confirm that you verified the data..."
                />

              </label>

              <button
                type="button"
                className="aries-btn aries-btn--primary"
                disabled={!canEdit}
                onClick={save}
              >

                {busy === "save"
                  ? "Saving..."
                  : "Save verified data"}

              </button>

            </div>

          </section>


          {!!document.extraction?.warnings.length && (

            <section className="aries-panel">

              <SectionTitle
                eyebrow="AI OUTPUT"
                title="Extraction warnings"
              />

              <div className="local-check-list">

                {document.extraction.warnings.map(
                  (warning, index) => (

                    <article
                      key={index}
                      className="local-check local-check--warning"
                    >

                      <strong>
                        {statusLabel(warning.code)}
                      </strong>

                      <p>{warning.message}</p>

                    </article>

                  ),
                )}

              </div>

            </section>

          )}

        </div>

      </div>


      <section className="aries-panel">

        <SectionTitle
          eyebrow="FINANCIAL VALIDATION"
          title="Validation issues and duplicate decisions"
        />

        <label className="local-field">

          <span>Decision note</span>

          <textarea
            value={decisionNote}
            maxLength={500}
            rows={3}
            disabled={
              locked
              || processing
              || !!busy
            }
            onChange={event =>
              setDecisionNote(event.target.value)
            }
          />

        </label>

        <button
          type="button"
          className="aries-btn aries-btn--outline"
          disabled={
            blockActions
            || !!decisionNote.trim()
          }
          onClick={() => void execute(
            "checks",
            () => workspaceApi.refreshChecks(id),
          )}
        >
          Run financial checks
        </button>


        <div className="local-check-list">

          {checks.issues.map(issue => (

            <article
              key={issue.id}
              className={`local-check local-check--${issue.severity.toLowerCase()}`}
            >

              <div className="local-check-heading">

                <strong>
                  {issue.rule_code} · {issue.field_key}
                </strong>

                <span className="aries-tag">
                  {issue.severity}
                </span>

              </div>

              <p>{issue.message}</p>

              {issue.acknowledged ? (

                <p className="local-muted">

                  Acknowledged

                  {issue.note
                    ? `: ${issue.note}`
                    : ""}

                </p>

              ) : (

                <button
                  type="button"
                  className="aries-btn aries-btn--outline"
                  disabled={blockActions}
                  onClick={() => acknowledge(
                    issue.id,
                    issue.severity,
                  )}
                >
                  Acknowledge
                </button>

              )}

            </article>

          ))}

          {!checks.issues.length && (

            <p className="local-muted">
              No stored validation issues.
              Complete the document data and run
              checks before approval.
            </p>

          )}


          {checks.duplicates.map(flag => (

            <article
              key={flag.id}
              className="local-check local-check--warning"
            >

              <div className="local-check-heading">

                <strong>Potential duplicate</strong>

                <StatusPill status={flag.resolution} />

              </div>

              <p>{flag.matched_file_name}</p>

              <DuplicateIdentity
                id={flag.matched_document_id}
              />

              <Link
                className="local-document-link"
                to={`/documents/${flag.matched_document_id}`}
              >
                View matched document
              </Link>

              <p>
                {flag.basis.map(statusLabel).join(", ")}
              </p>

              {flag.resolution === "UNRESOLVED" && (

                <div className="local-actions">

                  <button
                    type="button"
                    className="aries-btn aries-btn--outline"
                    disabled={blockActions}
                    onClick={() => resolveDuplicate(
                      flag.id,
                      "DISMISSED",
                    )}
                  >
                    Dismiss
                  </button>

                  <button
                    type="button"
                    className="local-danger-button"
                    disabled={blockActions}
                    onClick={() => resolveDuplicate(
                      flag.id,
                      "CONFIRMED",
                    )}
                  >
                    Confirm duplicate
                  </button>

                </div>

              )}

              {flag.note && (

                <p className="local-muted">
                  {flag.note}
                </p>

              )}

            </article>

          ))}

        </div>

      </section>


      {isInvoice && (

        <section className="aries-panel">

          <SectionTitle
            eyebrow="INVOICE–PO MATCHING"
            title="Compare with a purchase order"
          />

          {!locked && (

            <div className="wf-match-controls">

              <label className="local-field">

                <span>
                  Purchase order from same supplier
                </span>

                <select
                  value={selectedPO}
                  disabled={
                    processing
                    || unsaved
                    || !!busy
                  }
                  onChange={event =>
                    setSelectedPO(event.target.value)
                  }
                >

                  <option value="">
                    Select purchase order
                  </option>

                  {candidates.map(po => (

                    <option
                      key={po.document_id}
                      value={po.document_id}
                    >

                      {po.po_number ?? "Unknown PO"}

                      {" — "}

                      {po.total_amount ?? "Unknown amount"}

                      {" "}

                      {po.currency ?? ""}

                    </option>

                  ))}

                </select>

              </label>

              <button
                type="button"
                className="aries-btn aries-btn--primary"
                disabled={
                  !selectedPO
                  || unsaved
                  || processing
                  || !!busy
                }
                onClick={() => void execute(
                  "match",
                  () => workflowApi.match(
                    id,
                    selectedPO,
                    revision,
                  ),
                )}
              >
                Compare documents
              </button>

            </div>

          )}

          {!candidates.length && !locked && (

            <p className="local-muted">
              No eligible purchase orders were found
              for the current saved supplier.
            </p>

          )}


          {matches.map(match => (

            <div key={match.id}>

              <ComparisonTable match={match} />

              <div className="local-actions">

                <Link
                  className="aries-btn aries-btn--outline"
                  to={`/documents/${match.po_document_id}`}
                >
                  Open purchase order
                </Link>

                {!locked && (

                  <button
                    type="button"
                    className="local-danger-button"
                    disabled={
                      processing
                      || unsaved
                      || !!busy
                    }
                    onClick={() => {

                      if (
                        window.confirm(
                          "Remove this saved PO comparison?",
                        )
                      ) {

                        void execute(
                          "remove-match",
                          () => workflowApi.removeMatch(
                            id,
                            match.id,
                            revision,
                          ),
                        );

                      }

                    }}
                  >
                    Remove comparison
                  </button>

                )}

              </div>

            </div>

          ))}

        </section>

      )}


      <section className="aries-panel">

        <SectionTitle
          eyebrow="HUMAN REVIEW"
          title="Review and approval"
        />

        <p className="local-muted">
          Required fields must be complete.
          Unacknowledged financial errors and unresolved
          duplicate flags prevent approval.
        </p>

        {unsaved && (

          <div className="local-notice">
            Save your changes or clear unused notes
            before review or approval.
          </div>

        )}

        <div className="local-actions">

          <button
            type="button"
            className="aries-btn aries-btn--outline"
            disabled={
              document.status !== "PENDING_REVIEW"
              || unsaved
              || !!busy
            }
            onClick={() => void execute(
              "review",
              () => workflowApi.review(
                id,
                revision,
              ),
            )}
          >
            Mark reviewed
          </button>

          {isAdmin && (

            <button
              type="button"
              className="aries-btn aries-btn--primary"
              disabled={
                document.status !== "REVIEWED"
                || unsaved
                || !!busy
              }
              onClick={() => {

                if (
                  window.confirm(
                    "Approve this document? It will become read-only and eligible for export.",
                  )
                ) {

                  void execute(
                    "approve",
                    () => workflowApi.approve(
                      id,
                      revision,
                    ),
                  );

                }

              }}
            >
              Approve document
            </button>

          )}

        </div>

        {!isAdmin && (

          <p className="local-muted">
            Only a company administrator
            can approve documents.
          </p>

        )}

        {document.status === "APPROVED" && (

          <div className="local-message local-message--success">
            Document approved successfully.
            It is now available for export.
          </div>

        )}

        {error && (

          <p className="local-message local-message--error">
            {error}
          </p>

        )}

      </section>

    </>

  );

}


export default function DocumentReviewPage() {

  const {
    id = "",
  } = useParams<{ id: string }>();

  const load = useCallback(
    async (
      signal: AbortSignal,
    ): Promise<WorkspaceData> => {

      if (!id) {

        throw new Error(
          "Document ID is missing.",
        );

      }

      const [
        document,
        status,
        checks,
      ] = await Promise.all([

        workspaceApi.get(id, signal),

        workflowApi.status(id, signal),

        workspaceApi.checks(id, signal),

      ]);

      const [
        candidates,
        matches,
      ] = document.document_type === "INVOICE"

          ? await Promise.all([

            workflowApi.candidates(id, signal),

            workflowApi.matches(id, signal),

          ])

          : [[], []];

      return {
        document,
        status,
        checks,
        candidates,
        matches,
      };

    },
    [id],
  );

  const resource = useWorkspaceResource(load);

  return (

    <AriesWorkspace
      active="documents"
      title="AI Processing & Review"
      description="Verify extraction, compare purchase orders and approve documents."
      action={

        <Link
          className="aries-btn aries-btn--outline"
          to={`/documents/${id}`}
        >
          Back to document
        </Link>

      }
    >

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          <ReviewWorkspace
            key={`${resource.data.document.document_id}:${resource.data.document.updated_at}`}
            value={resource.data}
            refresh={resource.refresh}
          />

        )}

      </ResourceMessage>

      {resource.error && (

        <button
          type="button"
          className="aries-btn aries-btn--outline"
          onClick={resource.refresh}
        >
          Retry
        </button>

      )}

    </AriesWorkspace>

  );

}