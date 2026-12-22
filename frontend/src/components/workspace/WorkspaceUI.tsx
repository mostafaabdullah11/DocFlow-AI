import { useUiText } from "../../context/LanguageContext";

import {
  useCallback,
  useEffect,
  useState,
} from "react";

import type { ReactNode } from "react";

import {
  errorMessage,
  isLiveWorkspace,
  statusLabel,
} from "../../services/workspaceService";

import "../../styles/workspace.css";

export function useWorkspaceResource<T>(
  loader: (signal: AbortSignal) => Promise<T>,
) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setLoading(true);
    setError("");
    setData(null);

    Promise.resolve()
      .then(() => loader(controller.signal))
      .then((result) => {
        if (active) {
          setData(result);
        }
      })
      .catch((reason) => {
        if (active && !controller.signal.aborted) {
          setError(errorMessage(reason));
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [loader, version]);

  const refresh = useCallback(() => {
    setVersion((value) => value + 1);
  }, []);

  return {
    data,
    loading,
    error,
    refresh,
  };
}

export function WorkspaceNotice() {
  const uiText = useUiText();

  if (isLiveWorkspace) {
    return null;
  }

  return (
    <div className="local-notice">
      <strong>{uiText("Development workspace")}</strong>

      <span>{uiText("Documents and accounts are stored temporarily in memory. Data is cleared when the backend restarts.")}</span>
    </div>
  );
}

export function StatusPill({
  status,
}: {
  status: string;
}) {
  const uiText = useUiText();
  return (
    <span
      className={`local-status local-status--${status.toLowerCase()}`}
    >
      {uiText(statusLabel(status))}
    </span>
  );
}

export function ResourceMessage({
  loading,
  error,
  children,
}: {
  loading: boolean;
  error: string;
  children?: ReactNode;
}) {
  const uiText = useUiText();

  if (loading) {
    return (
      <div
        className="local-empty"
        role="status"
      >
        <span className="local-spinner" />{uiText("Loading...")}</div>
    );
  }

  if (error) {
    return (
      <div
        className="local-message local-message--error"
        role="alert"
      >
        {error}
      </div>
    );
  }

  return <>{children}</>;
}
