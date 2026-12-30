import { useCallback } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentTable, {
  documentInfo,
} from "../components/workspace/DocumentTable";
import {
  ConfidenceMiniRing,
  LifecycleBadge,
  OutcomeBadge,
  TonedIcon,
  V22Icon,
  V22LifecycleDonut,
  V22MeterBar,
  V22Sparkline,
  V22VerticalBars,
} from "../components/ui";
import type { DonutSegment, V22IconName, V22Tone } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useUiText } from "../context/LanguageContext";
import { hasPermission } from "../types/auth";
import {
  ResourceMessage,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import {
  dateLabel,
  workspaceApi,
} from "../services/workspaceService";
import type {
  DashboardCounts,
  LocalDocument,
} from "../services/workspaceService";

const RECENT_LIMIT = 10;

const KPI_CARDS: {
  key: keyof DashboardCounts;
  title: string;
  to: string;
  color: string;
  icon: V22IconName;
  tone: V22Tone;
}[] = [
  {
    key: "uploaded",
    title: "Total uploaded",
    to: "/documents",
    color: "#1D63ED",
    icon: "library",
    tone: "blue",
  },
  {
    key: "processed",
    title: "Processed Documents",
    to: "/documents?bucket=processed",
    color: "#0EA5E9",
    icon: "validation",
    tone: "cyan",
  },
  {
    key: "awaiting_review",
    title: "Pending Review",
    to: "/documents?bucket=review",
    color: "#F59E0B",
    icon: "clock",
    tone: "amber",
  },
  {
    key: "potential_duplicates",
    title: "Potential Duplicates",
    to: "/documents?bucket=duplicates",
    color: "#6366F1",
    icon: "duplicates",
    tone: "purple",
  },
];

const STAGES: {
  label: string;
  color: string;
  dotClass: string;
  statuses: string[];
  to: string;
}[] = [
  {
    label: "Approved",
    color: "#10B981",
    dotClass: "bg-emerald-500",
    statuses: ["APPROVED"],
    to: "/documents?status=APPROVED",
  },
  {
    label: "Reviewed / Processed",
    color: "#0EA5E9",
    dotClass: "bg-sky-500",
    statuses: ["REVIEWED", "PROCESSED"],
    to: "/documents?bucket=processed",
  },
  {
    label: "Pending Review",
    color: "#6366F1",
    dotClass: "bg-indigo-500",
    statuses: ["PENDING_REVIEW", "REVIEW_REQUIRED"],
    to: "/documents?bucket=review",
  },
  {
    label: "Duplicate",
    color: "#F59E0B",
    dotClass: "bg-amber-500",
    statuses: ["DUPLICATE"],
    to: "/documents?bucket=duplicates",
  },
  {
    label: "Uploaded / Processing",
    color: "#94A3B8",
    dotClass: "bg-slate-400",
    statuses: ["UPLOADED", "PROCESSING"],
    to: "/documents?status=UPLOADED",
  },
  {
    label: "Failed",
    color: "#F04438",
    dotClass: "bg-rose-500",
    statuses: ["FAILED"],
    to: "/documents?status=FAILED",
  },
];

function cumulative(docs: LocalDocument[], key: keyof DashboardCounts) {
  if (key === "potential_duplicates") {
    return [];
  }
  let total = 0;
  return [...docs].reverse().map((doc) => {
    const matches =
      key === "uploaded" ||
      (key === "processed" && doc.extraction?.outcome != null) ||
      (key === "awaiting_review" &&
        ["PENDING_REVIEW", "REVIEW_REQUIRED"].includes(doc.status));
    if (matches) total++;
    return total;
  });
}

function groupedCurrencySummary(docs: LocalDocument[]): string {
  const totals = new Map<string, number>();
  for (const doc of docs) {
    const info = documentInfo(doc);
    if (info.amount === null) continue;
    const numeric = Number(String(info.amount).replace(/,/g, ""));
    if (!Number.isFinite(numeric)) continue;
    const code = (info.currency || "").trim() || "—";
    totals.set(code, (totals.get(code) ?? 0) + numeric);
  }
  if (!totals.size) return "—";
  return [...totals.entries()]
    .map(
      ([code, sum]) =>
        `${sum.toLocaleString("en-US", {
          minimumFractionDigits: sum % 1 === 0 ? 0 : 2,
          maximumFractionDigits: 2,
        })}${code !== "—" ? ` ${code}` : ""}`,
    )
    .join(" / ");
}

function ExtractionChart({ docs }: { docs: LocalDocument[] }) {
  const uiText = useUiText();

  const extracted = [...docs]
    .reverse()
    .filter((doc) => doc.extraction?.outcome != null);

  let successes = 0;
  let partials = 0;
  let failures = 0;
  const series = extracted.map((doc, index) => {
    if (doc.extraction?.outcome === "SUCCESS") {
      successes++;
    } else if (doc.extraction?.outcome === "PARTIAL") {
      partials++;
    } else if (doc.extraction?.outcome === "FAILED") {
      failures++;
    }
    return Math.round((successes / (index + 1)) * 100);
  });

  const rate = series.length ? series[series.length - 1] : null;

  return (
    <article className="card-crisp p-6 flex flex-col justify-between">
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-[13px] font-semibold text-[#667085] block">
            {uiText("AI Extraction Success")}
          </span>
          <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-sky-50 text-[#0EA5E9] border border-sky-200 whitespace-nowrap">
            {uiText("Hybrid OCR")}
          </span>
        </div>

        <div className="mt-2 flex items-baseline gap-2.5">
          <strong className="text-[34px] font-extrabold tracking-tight text-[#101828] tabular-nums leading-none">
            {rate === null ? "—" : `${rate}%`}
          </strong>
          <span className="text-[12px] font-medium text-[#667085]">
            {uiText("Recent documents")}
          </span>
        </div>

        <V22VerticalBars
          values={series}
          emptyLabel={uiText("No extraction data yet")}
          formatTooltip={(value, index) =>
            `Extraction #${index + 1}: ${value}% cumulative success`
          }
        />
      </div>

      <div className="mt-4 pt-3 border-t border-[#F2F4F7] flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#667085]">
        {extracted.length > 0 ? (
          <div className="flex flex-wrap items-center gap-3 font-medium tabular-nums">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-500" />
              {successes} {uiText("Success")}
            </span>
            {partials > 0 && (
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-amber-500" />
                {partials} {uiText("Partial")}
              </span>
            )}
            {failures > 0 && (
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-rose-500" />
                {failures} {uiText("Failed")}
              </span>
            )}
          </div>
        ) : (
          <span className="inline-flex items-center gap-2 font-medium">
            <span className="w-2 h-2 rounded-full bg-[#0EA5E9]" />
            {uiText("Cumulative extraction success")}
          </span>
        )}
        <span className="font-semibold text-[#344054] tabular-nums">
          {extracted.length} {uiText("results")}
        </span>
      </div>
    </article>
  );
}

function LifecycleCard({ docs }: { docs: LocalDocument[] }) {
  const uiText = useUiText();

  const segments: DonutSegment[] = STAGES.map((stage) => {
    const stageDocs = docs.filter((doc) => stage.statuses.includes(doc.status));
    return {
      label: uiText(stage.label),
      count: stageDocs.length,
      color: stage.color,
      dotClass: stage.dotClass,
      valueText: groupedCurrencySummary(stageDocs),
      to: stage.to,
    };
  });

  return (
    <article className="xl:col-span-2 card-crisp p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-[15.5px] font-bold text-[#101828]">
            {uiText("Document Lifecycle Breakdown")}
          </h2>
          <p className="text-[12.5px] text-[#667085] mt-0.5">
            {uiText("Latest ")}
            {RECENT_LIMIT}
            {uiText(" visible documents")}
          </p>
        </div>
        <TonedIcon name="layers" tone="blue" />
      </div>

      <V22LifecycleDonut
        total={docs.length}
        totalLabel={uiText("Total")}
        docsLabel={uiText("Docs")}
        valueLabel={uiText("Value")}
        segments={segments}
        renderRowWrapper={(seg, children) => (
          <Link
            key={seg.label}
            to={seg.to || "/documents"}
            className="py-2.5 px-2.5 -mx-2.5 rounded-lg flex flex-wrap items-center justify-between gap-3 hover:bg-[#F8FAFC] transition-colors"
          >
            {children}
          </Link>
        )}
      />
    </article>
  );
}

function SuppliersCard({ docs }: { docs: LocalDocument[] }) {
  const uiText = useUiText();

  const groups = new Map<
    string,
    { count: number; scores: number[]; docs: LocalDocument[] }
  >();

  docs.forEach((doc) => {
    const info = documentInfo(doc);
    if (doc.document_type !== "INVOICE" || info.supplier === "—") return;

    const group = groups.get(info.supplier) ?? {
      count: 0,
      scores: [],
      docs: [],
    };
    group.count++;
    group.docs.push(doc);
    if (info.confidence !== null) {
      group.scores.push(info.confidence);
    }
    groups.set(info.supplier, group);
  });

  const suppliers = [...groups.entries()]
    .sort((a, b) => b[1].count - a[1].count)
    .slice(0, 5);
  const maxCount = Math.max(1, ...suppliers.map(([, g]) => g.count));

  return (
    <article className="card-crisp p-6 flex flex-col">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-[15.5px] font-bold text-[#101828]">
            {uiText("Top Suppliers & Confidence")}
          </h2>
          <p className="text-[12.5px] text-[#667085] mt-0.5">
            {uiText("Recent invoices")}
          </p>
        </div>
        <TonedIcon name="building" tone="cyan" />
      </div>

      <div className="mt-4 px-2.5 py-2 rounded-lg bg-[#F9FAFB] flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
        <span>{uiText("Supplier")}</span>
        <span>{uiText("AI Conf.")}</span>
      </div>

      {suppliers.length > 0 ? (
        <div className="mt-1 divide-y divide-[#F2F4F7]">
          {suppliers.map(([name, group]) => {
            const confidence = group.scores.length
              ? Math.round(
                  group.scores.reduce((a, b) => a + b, 0) / group.scores.length,
                )
              : null;
            const initials =
              name
                .split(/\s+/)
                .filter(Boolean)
                .slice(0, 2)
                .map((word) => word[0])
                .join("")
                .toUpperCase() || "SP";
            const summaryValue = groupedCurrencySummary(group.docs);

            return (
              <div key={name} className="py-3 space-y-2">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <span
                      className="dfv-avatar shrink-0"
                      data-tone="blue"
                      aria-hidden="true"
                    >
                      {initials}
                    </span>
                    <div className="min-w-0">
                      <div
                        dir="auto"
                        title={name}
                        className="text-[13.5px] font-semibold text-[#101828] truncate"
                      >
                        {name}
                      </div>
                      <div className="text-[11.5px] text-[#667085] tabular-nums truncate">
                        {summaryValue !== "—" ? (
                          <bdi>{summaryValue}</bdi>
                        ) : (
                          <>
                            {group.count} {uiText("recent invoices")}
                          </>
                        )}
                        {summaryValue !== "—" && ` · ${group.count}`}
                      </div>
                    </div>
                  </div>

                  <ConfidenceMiniRing value={confidence} />
                </div>

                <V22MeterBar
                  value={confidence ?? Math.round((group.count / maxCount) * 100)}
                  tone={
                    confidence === null
                      ? "cyan"
                      : confidence >= 80
                        ? "blue"
                        : confidence >= 50
                          ? "amber"
                          : "red"
                  }
                />
              </div>
            );
          })}
        </div>
      ) : (
        <div className="flex-1 py-10 flex flex-col items-center justify-center text-center text-[#667085]">
          <span className="w-10 h-10 rounded-xl bg-[#F2F4F7] flex items-center justify-center text-[#98A2B3] mb-2.5">
            <V22Icon name="building" size={20} />
          </span>
          <span className="text-[13px] font-medium">
            {uiText("No supplier data available")}
          </span>
        </div>
      )}
    </article>
  );
}

export default function LocalDashboardPage() {
  const uiText = useUiText();
  const { user } = useAuth();

  const load = useCallback(
    (signal: AbortSignal) => workspaceApi.dashboard(signal),
    [],
  );

  const loadRecent = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.list({ page: 1, page_size: RECENT_LIMIT }, signal),
    [],
  );

  const resource = useWorkspaceResource(load);
  const recent = useWorkspaceResource(loadRecent);

  const docs = recent.data?.items ?? [];

  function refresh() {
    resource.refresh();
    recent.refresh();
  }

  return (
    <AriesWorkspace
      active="dashboard"
      title={uiText("Dashboard")}
      action={
        <Link
          to="/upload"
          className="inline-flex items-center gap-1.5 bg-[#1D63ED] hover:bg-[#164FC4] text-white text-[13px] font-semibold px-3.5 py-2 rounded-xl shadow-xs"
        >
          <V22Icon name="plus" size={16} />
          <span>{uiText("Upload Document")}</span>
        </Link>
      }
    >
      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <div className="space-y-5">
            {/* ROW 1: ASYMMETRIC KPI GRID + AI EXTRACTION SUCCESS */}
            <section className="grid grid-cols-1 xl:grid-cols-3 gap-5">
              <div
                className="xl:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-4"
                aria-label={uiText("Document statistics")}
              >
                {KPI_CARDS.map((card) => (
                  <Link
                    key={card.key}
                    to={card.to}
                    className="card-crisp p-5 flex items-center justify-between gap-4 hover:border-[#1D63ED]/45 hover:shadow-cardHover hover:-translate-y-0.5 transition-all group"
                  >
                    <div className="min-w-0 flex-1">
                      <span className="text-[13px] font-semibold text-[#667085] block leading-snug break-words">
                        {uiText(card.title)}
                      </span>
                      <strong className="mt-1.5 block text-[30px] font-extrabold tracking-tight text-[#101828] tabular-nums leading-tight">
                        <bdi>{(resource.data?.[card.key] ?? 0).toLocaleString("en-US")}</bdi>
                      </strong>
                      <span className="mt-2 inline-flex items-center gap-1 text-[12px] font-semibold text-[#1D63ED] group-hover:underline">
                        <span>{uiText("View documents")}</span>
                        <V22Icon
                          name="chevron-right"
                          size={13}
                          className="rtl:rotate-180"
                        />
                      </span>
                    </div>

                    {card.key === "potential_duplicates" ? (
                      <TonedIcon
                        name={card.icon}
                        tone={card.tone}
                        className="!w-11 !h-11 !rounded-2xl"
                      />
                    ) : (
                      <V22Sparkline
                        id={card.key}
                        color={card.color}
                        points={cumulative(docs, card.key)}
                        ariaLabel={uiText("Recent document count")}
                      />
                    )}
                  </Link>
                ))}
              </div>

              <ExtractionChart docs={docs} />
            </section>

            {/* ROW 2: LIFECYCLE DONUT + TOP SUPPLIERS */}
            <ResourceMessage loading={recent.loading} error={recent.error}>
              <section className="grid grid-cols-1 xl:grid-cols-3 gap-5">
                <LifecycleCard docs={docs} />
                <SuppliersCard docs={docs} />
              </section>
            </ResourceMessage>

            {/* ROW 3: QUICK ACTIONS BAR */}
            <section className="card-crisp p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 mb-3.5">
                <h2 className="text-[14.5px] font-bold text-[#101828]">
                  {uiText("Quick Actions")}
                </h2>
                <button
                  type="button"
                  className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
                  onClick={refresh}
                  disabled={resource.loading}
                >
                  <V22Icon name="refresh" size={14} />
                  <span>{uiText("Refresh statistics")}</span>
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <Link className="df-btn df-btn--primary" to="/upload">
                  <V22Icon name="upload" size={15} />
                  <span>{uiText("Upload Document")}</span>
                </Link>

                <Link className="df-btn" to="/documents?bucket=review">
                  <V22Icon name="review" size={15} />
                  <span>
                    {uiText("Review Pending (")}
                    {resource.data.awaiting_review})
                  </span>
                </Link>

                <Link className="df-btn" to="/documents?bucket=duplicates">
                  <V22Icon name="duplicates" size={15} />
                  <span>{uiText("Inspect Duplicates")}</span>
                </Link>

                <Link className="df-btn" to="/documents?bucket=warnings">
                  <V22Icon name="validation" size={15} />
                  <span>
                    {uiText("Validation Issues (")}
                    {resource.data.with_warnings})
                  </span>
                </Link>

                {hasPermission(user, "exports:create") && (
                  <Link className="df-btn" to="/export">
                    <V22Icon name="export" size={15} />
                    <span>{uiText("Export Approved")}</span>
                  </Link>
                )}
              </div>
            </section>

            {/* ROW 4: SECONDARY METRICS */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {[
                {
                  label: "Approved Documents",
                  value: resource.data.approved,
                  to: "/documents?status=APPROVED",
                  icon: "validation" as const,
                  tone: "green" as const,
                },
                {
                  label: "Validation Warnings",
                  value: resource.data.with_warnings,
                  to: "/documents?bucket=warnings",
                  icon: "alert" as const,
                  tone: "amber" as const,
                },
                {
                  label: "Approval Rate",
                  value: resource.data.uploaded
                    ? `${Math.round(
                        (resource.data.approved / resource.data.uploaded) * 100,
                      )}%`
                    : "—",
                  to: "/documents?status=APPROVED",
                  icon: "activity-log" as const,
                  tone: "blue" as const,
                },
              ].map((item) => (
                <Link
                  key={item.label}
                  to={item.to}
                  className="card-crisp p-4 flex items-center gap-3.5 hover:border-[#1D63ED]/40"
                >
                  <TonedIcon
                    name={item.icon}
                    tone={item.tone}
                    className="!w-10 !h-10 !rounded-xl shrink-0"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-[12.5px] font-medium text-[#667085] leading-snug break-words">
                      {uiText(item.label)}
                    </div>
                    <strong className="text-[22px] font-extrabold text-[#101828] tabular-nums leading-tight">
                      {item.value}
                    </strong>
                  </div>
                </Link>
              ))}
            </div>

            {/* ROW 5: RECENT DOCUMENTS TABLE */}
            <section className="card-crisp overflow-hidden">
              <div className="px-6 py-4 border-b border-[#EAECF0] flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-bold text-[#101828]">
                    {uiText("Recent Documents")}
                  </h2>
                  <p className="text-[12.5px] text-[#667085] mt-0.5">
                    {uiText("Latest workspace uploads")}
                  </p>
                </div>
                <Link
                  className="text-[13px] font-semibold text-[#1D63ED] hover:underline"
                  to="/documents"
                >
                  {uiText("View all")}
                </Link>
              </div>

              <ResourceMessage loading={recent.loading} error={recent.error}>
                <DocumentTable documents={docs} compact />
              </ResourceMessage>
            </section>

            {/* ROW 6: RECENT UPLOAD ACTIVITY */}
            <section className="card-crisp p-6">
              <div className="mb-4">
                <h2 className="text-[15px] font-bold text-[#101828]">
                  {uiText("Recent Upload Activity")}
                </h2>
                <p className="text-[12.5px] text-[#667085] mt-0.5">
                  {uiText("Actual document upload records")}
                </p>
              </div>

              {docs.length > 0 ? (
                <div className="divide-y divide-[#F2F4F7]">
                  {docs.slice(0, 5).map((doc) => {
                    const info = documentInfo(doc);
                    return (
                      <Link
                        key={doc.document_id}
                        to={`/documents/${doc.document_id}`}
                        className="py-3 px-2 -mx-2 rounded-lg flex flex-wrap items-center justify-between gap-3 hover:bg-[#F8FAFC] transition-colors"
                      >
                        <div className="flex flex-wrap items-center gap-2.5 min-w-0 flex-1">
                          <span className="w-2 h-2 rounded-full bg-[#1D63ED] shrink-0" />
                          <span
                            dir="auto"
                            title={doc.file_name}
                            className="text-[13.5px] font-semibold text-[#101828] truncate max-w-[300px]"
                          >
                            {doc.file_name}
                          </span>
                          <LifecycleBadge status={doc.status} />
                          {info.outcome && <OutcomeBadge outcome={info.outcome} />}
                        </div>
                        <time
                          dateTime={doc.created_at}
                          className="text-[12px] text-[#667085] tabular-nums shrink-0"
                        >
                          {dateLabel(doc.created_at)}
                        </time>
                      </Link>
                    );
                  })}
                </div>
              ) : (
                <div className="py-6 flex items-center justify-center gap-2 text-[13px] text-[#667085]">
                  <V22Icon name="clock" size={18} className="text-[#98A2B3]" />
                  <span>{uiText("No recent uploads")}</span>
                </div>
              )}
            </section>
          </div>
        )}
      </ResourceMessage>
    </AriesWorkspace>
  );
}
