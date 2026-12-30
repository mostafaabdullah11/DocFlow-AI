import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useUiText } from "../../context/LanguageContext";
import { errorMessage } from "../../services/workspaceService";
import { LifecycleBadge, V22Icon } from "../ui";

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
  return null;
}

export function StatusPill({ status }: { status: string }) {
  return <LifecycleBadge status={status} />;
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
        className="card-crisp py-10 px-6 flex items-center justify-center gap-3 text-[13.5px] font-medium text-[#667085]"
        role="status"
      >
        <span
          className="w-4 h-4 rounded-full border-2 border-[#D0D5DD] border-t-[#1D63ED] spinner shrink-0"
          aria-hidden="true"
        />
        <span>{uiText("Loading...")}</span>
      </div>
    );
  }

  if (error) {
    return (
      <div
        className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3.5 flex items-start gap-2.5 text-[13px] font-medium text-rose-800"
        role="alert"
      >
        <V22Icon name="alert" size={17} className="text-rose-600 shrink-0 mt-0.5" />
        <span>{error}</span>
      </div>
    );
  }

  return <>{children}</>;
}
