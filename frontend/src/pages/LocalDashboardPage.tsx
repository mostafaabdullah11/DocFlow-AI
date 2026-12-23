import { useUiText } from "../context/LanguageContext";

import { useCallback, useState } from "react";
import { Link } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import Icon from "../components/common/Icon";
import type { IconName } from "../components/common/Icon";

import DocumentTable, {
  ConfidenceRing,
  documentInfo,
} from "../components/workspace/DocumentTable";

import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";

import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  errorMessage,
  isLiveWorkspace,
  workspaceApi,
  statusLabel,
} from "../services/workspaceService";

import type {
  DashboardCounts,
  LocalDocument,
} from "../services/workspaceService";

const RECENT_LIMIT = 10;

const cards: {
  key: keyof DashboardCounts;
  title: string;
  to: string;
  color: string;
  icon: IconName;
}[] = [
  {
    key: "uploaded",
    title: "Total uploaded",
    to: "/documents",
    color: "#2563EB",
    icon: "files",
  },
  {
    key: "processed",
    title: "Processed Documents",
    to: "/documents?bucket=processed",
    color: "#0EA5E9",
    icon: "check-circle",
  },
  {
    key: "awaiting_review",
    title: "Pending Review",
    to: "/documents?bucket=review",
    color: "#F59E0B",
    icon: "clock",
  },
  {
    key: "potential_duplicates",
    title: "Potential Duplicates",
    to: "/documents?bucket=duplicates",
    color: "#6366F1",
    icon: "files",
  },
];

const stages = [
  {
    label: "Approved",
    color: "#6BCB77",
    statuses: ["APPROVED"],
  },
  {
    label: "Reviewed / Processed",
    color: "#38BDF8",
    statuses: ["REVIEWED", "PROCESSED"],
  },
  {
    label: "Pending Review",
    color: "#A5B4FC",
    statuses: ["PENDING_REVIEW", "REVIEW_REQUIRED"],
  },
  {
    label: "Duplicate",
    color: "#FB923C",
    statuses: ["DUPLICATE"],
  },
  {
    label: "Uploaded / Processing",
    color: "#94A3B8",
    statuses: ["UPLOADED", "PROCESSING"],
  },
  {
    label: "Failed",
    color: "#EF4444",
    statuses: ["FAILED"],
  },
];

function Sparkline({
  values,
  color,
  id,
}: {
  values: number[];
  color: string;
  id: string;
}) {
  const uiText = useUiText();

  if (!values.length) {
    return (
      <svg
        viewBox="0 0 116 52"
        className="df-sparkline"
        aria-hidden="true"
      >
        <path
          d="M2 46H114"
          stroke="#E2E8F0"
          strokeWidth="2"
          strokeDasharray="4 4"
        />
      </svg>
    );
  }

  const data = values.length === 1
    ? [0, ...values]
    : values;

  const max = Math.max(1, ...data);

  const points = data.map((value, index) => [
    2 + index * 112 / (data.length - 1),
    46 - value / max * 42,
  ]);

  const line = points
    .map(([x, y], index) =>
      `${index === 0 ? "M" : "L"}${x},${y}`
    )
    .join(" ");

  const area = `${line} L114,52 L2,52 Z`;

  return (
    <svg
      viewBox="0 0 116 52"
      className="df-sparkline"
      aria-label={uiText("Recent document count")}
      role="img"
    >
      <defs>
        <linearGradient
          id={`df-gradient-${id}`}
          x1="0%"
          y1="0%"
          x2="0%"
          y2="100%"
        >
          <stop offset="0%" stopColor={color} stopOpacity=".23" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>

      <path
        d={area}
        fill={`url(#df-gradient-${id})`}
      />

      <path
        d={line}
        fill="none"
        stroke={color}
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function cumulative(
  docs: LocalDocument[],
  key: keyof DashboardCounts,
) {
  if (key === "potential_duplicates") {
    return [];
  }

  let total = 0;

  return [...docs].reverse().map(doc => {
    const matches =
      key === "uploaded" ||
      (
        key === "processed" &&
        doc.extraction?.outcome != null
      ) ||
      (
        key === "awaiting_review" &&
        ["PENDING_REVIEW", "REVIEW_REQUIRED"].includes(doc.status)
      );

    if (matches) total++;

    return total;
  });
}

function ExtractionChart({
  docs,
}: {
  docs: LocalDocument[];
}) {
  const uiText = useUiText();

  const extracted = [...docs].reverse().filter(
    doc => doc.extraction?.outcome != null
  );

  let successes = 0;

  const series = extracted.map((doc, index) => {
    if (doc.extraction?.outcome === "SUCCESS") {
      successes++;
    }

    return Math.round(successes / (index + 1) * 100);
  });

  const rate = series.length
    ? series[series.length - 1]
    : null;

  return (
    <article className="df-card df-extraction-panel">

      <div className="df-card-heading-row">
        <span className="df-kpi-label">{uiText("AI Extraction Success")}</span>

        <span className="df-sky-badge">{uiText("Recent documents")}</span>
      </div>

      <strong className="df-large-metric">
        {rate === null ? "—" : `${rate}%`}
      </strong>

      <div className="df-chart-area">

        {[100, 75, 50, 25, 0].map(value => (
          <div className="df-chart-gridline" key={value}>
            <span>{value}%</span>
          </div>
        ))}

        {series.length ? (
          <div className="df-chart-bars">
            {series.map((value, index) => (
              <div
                className="df-chart-bar-slot"
                key={index}
                title={`Recent extraction ${index + 1}: cumulative ${value}% success`}
              >
                <span
                  className="df-chart-bar"
                  style={{
                    height: `${value}%`,
                    animationDelay: `${index * 35}ms`,
                  }}
                />
              </div>
            ))}
          </div>
        ) : (
          <div className="df-chart-empty">
            <Icon name="activity" size={25} />
            <span>{uiText("No extraction data yet")}</span>
          </div>
        )}
      </div>

      <div className="df-chart-foot">
        <span>
          <i />{uiText("Cumulative extraction success")}</span>

        <small>{extracted.length}{uiText(" results")}</small>
      </div>

    </article>
  );
}

function Lifecycle({
  docs,
}: {
  docs: LocalDocument[];
}) {
  const uiText = useUiText();

  const rows = stages.map(stage => ({
    ...stage,
    count: docs.filter(doc =>
      stage.statuses.includes(doc.status)
    ).length,
  }));

  const total = docs.length;

  const circumference = 2 * Math.PI * 68;

  let offset = 0;

  return (
    <article className="df-card df-lifecycle-panel">

      <div className="df-section-heading">
        <div>
          <h2>{uiText("Document Lifecycle Breakdown")}</h2>
          <p>{uiText("Latest ")}{RECENT_LIMIT}{uiText(" visible documents")}</p>
        </div>

        <span className="df-heading-icon">
          <Icon name="layers" size={18} />
        </span>
      </div>

      <div className="df-lifecycle-content">

        <div className="df-donut">

          <svg viewBox="0 0 180 180" aria-hidden="true">
            <circle
              cx="90"
              cy="90"
              r="68"
              fill="none"
              stroke="#F2F4F7"
              strokeWidth="22"
            />

            {rows.map(row => {
              const length = total
                ? row.count / total * circumference
                : 0;

              const currentOffset = offset;
              offset += length;

              if (length === 0) return null;

              return (
                <circle
                  key={row.label}
                  cx="90"
                  cy="90"
                  r="68"
                  fill="none"
                  stroke={row.color}
                  strokeWidth="22"
                  strokeDasharray={
                    `${Math.max(0, length - 2)} ${circumference}`
                  }
                  strokeDashoffset={-currentOffset}
                  transform="rotate(-90 90 90)"
                />
              );
            })}
          </svg>

          <div className="df-donut-center">
            <span>{uiText("Total")}</span>
            <strong>{total}</strong>
          </div>
        </div>

        <div className="df-lifecycle-legend">

          {rows.map(row => (
            <div className="df-lifecycle-row" key={row.label}>

              <span className="df-legend-label">
                <i style={{ backgroundColor: row.color }} />
                {row.label}
              </span>

              <strong>
                <small>{uiText("Docs")}</small> {row.count}
              </strong>

            </div>
          ))}

        </div>
      </div>

    </article>
  );
}

function Suppliers({
  docs,
}: {
  docs: LocalDocument[];
}) {
  const uiText = useUiText();

  const groups = new Map<
    string,
    { count: number; scores: number[] }
  >();

  docs.forEach(doc => {
    const info = documentInfo(doc);

    if (
      doc.document_type !== "INVOICE" ||
      info.supplier === "—"
    ) return;

    const group = groups.get(info.supplier) ?? {
      count: 0,
      scores: [],
    };

    group.count++;

    if (info.confidence !== null) {
      group.scores.push(info.confidence);
    }

    groups.set(info.supplier, group);
  });

  const suppliers = [...groups.entries()]
    .sort((a, b) => b[1].count - a[1].count)
    .slice(0, 5);

  return (
    <article className="df-card df-suppliers-panel">

      <div className="df-section-heading">
        <div>
          <h2>{uiText("Top Suppliers & Confidence")}</h2>
          <p>{uiText("Recent invoices")}</p>
        </div>
      </div>

      <div className="df-supplier-table-header">
        <span>{uiText("Supplier")}</span>
        <span>{uiText("AI Conf.")}</span>
      </div>

      {suppliers.map(([name, group]) => {
        const confidence = group.scores.length
          ? Math.round(
              group.scores.reduce((a, b) => a + b, 0) /
              group.scores.length
            )
          : null;

        return (
          <div className="df-supplier-row" key={name}>

            <div className="df-supplier-avatar">
              {name.split(/\s+/)
                .slice(0, 2)
                .map(word => word[0])
                .join("")
                .toUpperCase()}
            </div>

            <div className="df-supplier-name">
              <strong>{name}</strong>
              <small>{group.count}{uiText(" recent invoices")}</small>
            </div>

            <ConfidenceRing value={confidence} />

          </div>
        );
      })}

      {!suppliers.length && (
        <div className="df-small-empty">
          <Icon name="building" size={25} />
          <span>{uiText("No supplier data available")}</span>
        </div>
      )}

    </article>
  );
}

export default function LocalDashboardPage() {
  const uiText = useUiText();

  const { isAdmin, user } = useAuth();

  const load = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.dashboard(signal),
    [],
  );

  const loadRecent = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.list({
        page: 1,
        page_size: RECENT_LIMIT,
      }, signal),
    [],
  );

  const resource = useWorkspaceResource(load);
  const recent = useWorkspaceResource(loadRecent);

  const docs = recent.data?.items ?? [];

  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  function refresh() {
    resource.refresh();
    recent.refresh();
  }

  async function createSamples() {
    if (!isAdmin || busy || isLiveWorkspace) return;

    setBusy(true);
    setMessage("");
    setError("");

    try {
      const result = await workspaceApi.seed();
      setMessage(result.message);
      refresh();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AriesWorkspace
      active="dashboard"
      title={uiText("Dashboard")}
      action={
        <Link
          to="/upload"
          className="df-button df-button-primary"
        >
          <Icon name="plus" size={17} />
          Upload Document
        </Link>
      }
    >

      <WorkspaceNotice />

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >
        {resource.data && (
          <div className="df-dashboard">

            <section className="df-dashboard-grid">

              <div
                className="df-kpi-grid"
                aria-label={uiText("Document statistics")}
              >
                {cards.map(card => (
                  <Link
                    key={card.key}
                    className="df-card df-kpi-card"
                    to={card.to}
                  >
                    <div className="df-kpi-copy">
                      <span className="df-kpi-label">
                        {card.title}
                      </span>

                      <strong className="df-kpi-value">
                        {resource.data?.[card.key] ?? 0}
                      </strong>

                      <span className="df-kpi-link">{uiText("View documents")}<Icon name="arrow-right" size={13} />
                      </span>
                    </div>

                    {card.key === "potential_duplicates" ? (
                      <span className="df-kpi-symbol df-purple">
                        <Icon name={card.icon} size={28} />
                      </span>
                    ) : (
                      <Sparkline
                        id={card.key}
                        color={card.color}
                        values={cumulative(docs, card.key)}
                      />
                    )}
                  </Link>
                ))}
              </div>

              <ExtractionChart docs={docs} />

            </section>

            <ResourceMessage
              loading={recent.loading}
              error={recent.error}
            >
              <section className="df-dashboard-grid">
                <Lifecycle docs={docs} />
                <Suppliers docs={docs} />
              </section>
            </ResourceMessage>

            <section className="df-card df-quick-actions">

              <div className="df-section-heading">
                <h2>{uiText("Quick Actions")}</h2>
              </div>

              <div className="df-actions">

                <Link
                  className="df-button df-button-primary"
                  to="/upload"
                >
                  <Icon name="arrow-up" size={16} />{uiText("Upload Document")}</Link>

                <Link
                  className="df-button"
                  to="/documents?bucket=review"
                >{uiText("Review Pending (")}{resource.data.awaiting_review})
                </Link>

                <Link
                  className="df-button"
                  to="/documents?bucket=duplicates"
                >{uiText("Inspect Duplicates")}</Link>

                <Link
                  className="df-button"
                  to="/documents?bucket=warnings"
                >{uiText("Validation Issues (")}{resource.data.with_warnings})
                </Link>

                {hasPermission(user, "exports:create") && (
                  <Link className="df-button" to="/export">
                    <Icon name="arrow-down" size={16} />{uiText("Export Approved")}
                  </Link>
                )}

                <button
                  type="button"
                  className="df-button"
                  onClick={refresh}
                  disabled={resource.loading}
                >
                  <Icon name="refresh" size={16} />{uiText("Refresh statistics")}</button>

              </div>
            </section>

            <div className="df-secondary-grid">

              {[
                {
                  label: "Approved Documents",
                  value: resource.data.approved,
                  to: "/documents?status=APPROVED",
                  icon: "check-circle" as const,
                  tone: "green",
                },
                {
                  label: "Validation Warnings",
                  value: resource.data.with_warnings,
                  to: "/documents?bucket=warnings",
                  icon: "info" as const,
                  tone: "amber",
                },
                {
                  label: "Approval Rate",
                  value: resource.data.uploaded
                    ? `${Math.round(
                        resource.data.approved /
                        resource.data.uploaded * 100
                      )}%`
                    : "—",
                  to: "/documents?status=APPROVED",
                  icon: "activity" as const,
                  tone: "blue",
                },
              ].map(item => (
                <Link
                  className="df-card df-secondary-card"
                  to={item.to}
                  key={item.label}
                >
                  <span className={`df-heading-icon df-${item.tone}`}>
                    <Icon name={item.icon} size={20} />
                  </span>

                  <div>
                    <small>{item.label}</small>
                    <strong>{item.value}</strong>
                  </div>
                </Link>
              ))}

            </div>

            <section className="df-card df-flush-card">

              <div className="df-section-heading df-padded-heading">
                <div>
                  <h2>{uiText("Recent Documents")}</h2>
                  <p>{uiText("Latest workspace uploads")}</p>
                </div>

                <Link className="df-text-link" to="/documents">{uiText("View all")}</Link>
              </div>

              <ResourceMessage
                loading={recent.loading}
                error={recent.error}
              >
                <DocumentTable documents={docs} compact />
              </ResourceMessage>

            </section>

            <section className="df-card df-activity-panel">

              <div className="df-section-heading">
                <div>
                  <h2>{uiText("Recent Upload Activity")}</h2>
                  <p>{uiText("Actual document upload records")}</p>
                </div>
              </div>

              <div className="df-timeline">

                {docs.slice(0, 5).map(doc => (
                  <Link
                    to={`/documents/${doc.document_id}`}
                    className="df-timeline-row"
                    key={doc.document_id}
                  >
                    <i />

                    <div>
                      <strong>{doc.file_name}</strong>
                      <small>{statusLabel(doc.status)}</small>
                    </div>

                    <time dateTime={doc.created_at}>
                      {new Date(doc.created_at).toLocaleDateString()}
                    </time>
                  </Link>
                ))}

                {!docs.length && (
                  <div className="df-small-empty">
                    <Icon name="clock" size={24} />{uiText("No recent uploads")}</div>
                )}

              </div>
            </section>

          </div>
        )}
      </ResourceMessage>

      {isAdmin && !isLiveWorkspace && (
        <section className="df-development-tools">

          <span>{uiText("Development tools — temporary workspace")}</span>

          <button
            type="button"
            className="df-button"
            disabled={busy}
            onClick={createSamples}
          >
            {busy ? "Creating..." : "Load test documents"}
          </button>

          {message && (
            <p role="status" className="local-message local-message--success">
              {message}
            </p>
          )}

          {error && (
            <p role="alert" className="local-message local-message--error">
              {error}
            </p>
          )}

        </section>
      )}

    </AriesWorkspace>
  );
}
