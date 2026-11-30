import {
  useCallback,
  useState,
} from "react";

import {
  Link,
} from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import {
  useAuth,
} from "../context/AuthContext";

import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  errorMessage,
  isLiveWorkspace,
  workspaceApi,
} from "../services/workspaceService";

import type {
  DashboardCounts,
} from "../services/workspaceService";


const CARDS: {
  key: keyof DashboardCounts;
  title: string;
  description: string;
  path: string;
  symbol: string;
}[] = [

  {
    key: "uploaded",
    title: "Total uploaded",
    description: "All workspace documents",
    path: "/documents",
    symbol: "▤",
  },

  {
    key: "processed",
    title: "Processed",
    description: "Documents that reached the review workflow",
    path: "/documents?bucket=processed",
    symbol: "✓",
  },

  {
    key: "awaiting_review",
    title: "Awaiting review",
    description: "Documents awaiting human review",
    path: "/documents?bucket=review",
    symbol: "◷",
  },

  {
    key: "approved",
    title: "Approved",
    description: "Documents eligible for export",
    path: "/documents?status=APPROVED",
    symbol: "✓",
  },

  {
    key: "potential_duplicates",
    title: "Potential duplicates",
    description: "Flagged duplicate invoices",
    path: "/documents?bucket=duplicates",
    symbol: "▣",
  },

  {
    key: "with_warnings",
    title: "Validation warnings",
    description: "Documents with validation warnings",
    path: "/documents?bucket=warnings",
    symbol: "!",
  },

];


export default function LocalDashboardPage() {

  const { user, isAdmin } = useAuth();

  const load = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.dashboard(signal),
    [],
  );

  const resource =
    useWorkspaceResource(load);

  const [busy, setBusy] =
    useState(false);

  const [message, setMessage] =
    useState("");

  const [error, setError] =
    useState("");


  async function createSamples() {

    if (
      busy
      || isLiveWorkspace
    ) return;

    setBusy(true);
    setMessage("");
    setError("");

    try {

      const result =
        await workspaceApi.seed();

      setMessage(result.message);

      resource.refresh();

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy(false);

    }
  }


  return (
    <AriesWorkspace
      active="dashboard"
      title="Dashboard"
      description="Monitor your document processing workspace."
      action={
        <Link
          className="aries-btn aries-btn--primary"
          to="/upload"
        >
          Upload Document
        </Link>
      }
    >

      <WorkspaceNotice />

      <section className="local-welcome">

        <div>

          <div className="aries-eyebrow">
            COMPANY OVERVIEW
          </div>

          <h2>
            Welcome, {user?.full_name ?? "User"}
          </h2>

          <p>
            Manage documents, review financial
            warnings and track workspace activity.
          </p>

        </div>

        <Link
          className="aries-btn aries-btn--outline"
          to="/export"
        >
          Export documents
        </Link>

      </section>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          <section
            className="local-kpi-grid"
            aria-label="Document statistics"
          >

            {CARDS.map(card => (

              <Link
                key={card.key}
                to={card.path}
                className="local-kpi-card"
              >

                <div className="local-kpi-icon">
                  {card.symbol}
                </div>

                <span>
                  {card.title}
                </span>

                <strong>
                  {resource.data?.[card.key] ?? 0}
                </strong>

                <small>
                  {card.description}
                </small>

                <span className="local-card-link">
                  View documents →
                </span>

              </Link>

            ))}

          </section>

        )}

      </ResourceMessage>

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">
              WORKSPACE TOOLS
            </span>

            <h3>Quick actions</h3>

            <p>
              Access the available document tools.
            </p>

          </div>

        </div>

        <div className="local-actions">

          <Link
            to="/documents"
            className="aries-btn aries-btn--outline"
          >
            Browse documents
          </Link>

          <Link
            to="/export"
            className="aries-btn aries-btn--outline"
          >
            Export CSV / Excel
          </Link>

          <button
            type="button"
            className="aries-btn aries-btn--outline"
            onClick={resource.refresh}
            disabled={resource.loading}
          >
            Refresh statistics
          </button>

          {isAdmin && !isLiveWorkspace && (

            <button
              type="button"
              className="aries-btn aries-btn--primary"
              disabled={busy}
              onClick={createSamples}
            >
              {busy
                ? "Creating..."
                : "Load test documents"}
            </button>

          )}

        </div>

        {message && (

          <div
            className="local-message local-message--success"
            role="status"
          >
            {message}
          </div>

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

    </AriesWorkspace>
  );
}