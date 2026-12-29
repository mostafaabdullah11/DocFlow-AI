import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import ExtractionEvidencePanel from "./ExtractionEvidencePanel";
import { boxStyle } from "../../services/extractionEvidence";
import type { Evidence } from "../../services/extractionEvidence";
import { ResourceMessage, useWorkspaceResource } from "./WorkspaceUI";
import {
  downloadBlob,
  errorMessage,
  isLiveWorkspace,
  workspaceApi,
} from "../../services/workspaceService";
import type { LocalDocument } from "../../services/workspaceService";
import { TonedIcon, V22Icon } from "../ui";

function PreviewImage({
  documentId,
  filename,
  page,
  zoom,
  evidence,
  selected,
}: {
  documentId: string;
  filename: string;
  page: number;
  zoom: number;
  evidence: Evidence[];
  selected: string | null;
}) {
  const [url, setUrl] = useState("");

  const load = useCallback(
    (signal: AbortSignal) => workspaceApi.preview(documentId, page, signal),
    [documentId, page],
  );

  const preview = useWorkspaceResource(load);

  useEffect(() => {
    setUrl("");
    if (!preview.data) {
      return;
    }
    const objectUrl = URL.createObjectURL(preview.data);
    setUrl(objectUrl);
    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [preview.data]);

  return (
    <ResourceMessage loading={preview.loading} error={preview.error}>
      {url && (
        <div className="evidence-image" style={{ width: `${zoom}%` }}>
          <img src={url} alt={`${filename}, page ${page}`} />
          {evidence
            .filter((item) => item.page === page)
            .map((item) => (
              <span
                key={item.id}
                aria-hidden="true"
                className={`evidence-box${
                  selected === item.id ? " evidence-box--selected" : ""
                }`}
                style={boxStyle(item.bbox)}
              />
            ))}
        </div>
      )}
    </ResourceMessage>
  );
}

export default function DocumentViewer({
  document,
  showEvidence = false,
  onEvidenceSelect,
}: {
  document: LocalDocument;
  showEvidence?: boolean;
  onEvidenceSelect?: (item: Evidence | null) => void;
}) {
  const uiText = useUiText();
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const location = useLocation();

  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  const count = document.page_count ?? 0;
  const canPreview = count > 0;
  const currentPage = Math.min(page, Math.max(1, count));
  const reviewPath = `/documents/${document.document_id}/review`;

  async function download() {
    if (downloading) return;
    setDownloading(true);
    setError("");

    try {
      const blob = await workspaceApi.original(document.document_id);
      downloadBlob(blob, document.file_name);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="space-y-4">
      <section className="card-crisp df-review-viewer overflow-hidden">
        {/* TOP HEADER */}
        <div className="px-5 py-3.5 border-b border-[#EAECF0] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <TonedIcon name="file" tone="blue" />
            <div className="min-w-0">
              <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED] block">
                {uiText("ORIGINAL FILE")}
              </span>
              <h3 className="text-[14.5px] font-bold text-[#101828] truncate">
                {uiText("Document preview")}
              </h3>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isLiveWorkspace && location.pathname !== reviewPath && (
              <Link
                className="df-btn df-btn--primary !min-h-[34px] !px-3 !text-[12px]"
                to={reviewPath}
              >
                <V22Icon name="review" size={14} />
                <span>{uiText("AI processing & review")}</span>
              </Link>
            )}

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={downloading}
              onClick={download}
            >
              <V22Icon name="download" size={14} />
              <span>
                {uiText(downloading ? "Downloading..." : "Download original")}
              </span>
            </button>
          </div>
        </div>

        {/* PAGE & ZOOM TOOLBAR */}
        {canPreview && (
          <div className="df-review-toolbar">
            <div className="df-review-tools">
              <button
                type="button"
                aria-label={uiText("Previous page")}
                disabled={currentPage <= 1}
                onClick={() => setPage(Math.max(1, currentPage - 1))}
              >
                ‹
              </button>

              <span className="px-2 text-[12px] font-semibold text-[#344054] tabular-nums">
                {uiText("Page ")}
                {currentPage}
                {uiText(" of ")}
                {count}
              </span>

              <button
                type="button"
                aria-label={uiText("Next page")}
                disabled={currentPage >= count}
                onClick={() => setPage(Math.min(count, currentPage + 1))}
              >
                ›
              </button>
            </div>

            <div className="df-review-tools">
              <button
                type="button"
                aria-label="Zoom out"
                disabled={zoom <= 50}
                onClick={() => setZoom((value) => Math.max(50, value - 25))}
              >
                −
              </button>

              <button
                type="button"
                title="Reset zoom"
                onClick={() => setZoom(100)}
                className="tabular-nums !px-2.5"
              >
                {zoom}%
              </button>

              <button
                type="button"
                aria-label="Zoom in"
                disabled={zoom >= 250}
                onClick={() => setZoom((value) => Math.min(250, value + 25))}
              >
                +
              </button>
            </div>
          </div>
        )}

        {/* PREVIEW CANVAS */}
        <div className="p-4 bg-[#F8FAFC] min-h-[280px] max-h-[640px] overflow-auto flex items-start justify-center">
          {canPreview ? (
            <PreviewImage
              key={`${document.document_id}:${currentPage}:${document.updated_at}`}
              documentId={document.document_id}
              filename={document.file_name}
              page={currentPage}
              zoom={zoom}
              evidence={evidence}
              selected={selected}
            />
          ) : (
            <div className="py-14 px-6 text-center text-[13px] text-[#667085] max-w-xs">
              <span className="mx-auto w-10 h-10 rounded-xl bg-white border border-[#EAECF0] flex items-center justify-center text-[#98A2B3] mb-3">
                <V22Icon name="file" size={20} />
              </span>
              {uiText(
                "Preview is unavailable. The original stored file can still be downloaded.",
              )}
            </div>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="m-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
          >
            {error}
          </div>
        )}
      </section>

      {showEvidence && (
        <ExtractionEvidencePanel
          key={`${document.document_id}:${document.updated_at}`}
          id={document.document_id}
          selected={selected}
          onEvidence={setEvidence}
          onSelect={(item) => {
            setSelected(item?.id ?? null);
            if (item) setPage(item.page);
            onEvidenceSelect?.(item);
          }}
        />
      )}
    </div>
  );
}
