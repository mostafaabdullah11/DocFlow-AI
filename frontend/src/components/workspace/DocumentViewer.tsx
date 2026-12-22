import { useUiText } from "../../context/LanguageContext";
import ExtractionEvidencePanel from "./ExtractionEvidencePanel";
import { boxStyle } from "../../services/extractionEvidence";
import type { Evidence } from "../../services/extractionEvidence";
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  Link,
  useLocation,
} from "react-router-dom";

import {
  ResourceMessage,
  useWorkspaceResource,
} from "./WorkspaceUI";

import {
  downloadBlob,
  errorMessage,
  isLiveWorkspace,
  workspaceApi,
} from "../../services/workspaceService";

import type {
  LocalDocument,
} from "../../services/workspaceService";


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

  const [url, setUrl] =
    useState("");

  const load = useCallback(
    (signal: AbortSignal) =>

      workspaceApi.preview(
        documentId,
        page,
        signal,
      ),

    [documentId, page],
  );

  const preview =
    useWorkspaceResource(load);

  useEffect(() => {

    setUrl("");

    if (!preview.data) {
      return;
    }

    const objectUrl =
      URL.createObjectURL(
        preview.data,
      );

    setUrl(objectUrl);

    return () => {

      URL.revokeObjectURL(
        objectUrl,
      );

    };

  }, [preview.data]);

  return (
    <ResourceMessage
      loading={preview.loading}
      error={preview.error}
    >

      {url && (

        <div className="evidence-image" style={{ width: `${zoom}%` }}>
          <img src={url} alt={`${filename}, page ${page}`} />
          {evidence.filter(item => item.page === page).map(item => (
            <span key={item.id} aria-hidden="true" className={`evidence-box${selected === item.id ? " evidence-box--selected" : ""}`} style={boxStyle(item.bbox)} />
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
  const location =
    useLocation();

  const [page, setPage] =
    useState(1);

  const [zoom, setZoom] =
    useState(100);

  const [downloading, setDownloading] =
    useState(false);

  const [error, setError] =
    useState("");

  const count =
    document.page_count ?? 0;

  const canPreview =
    count > 0;

  const currentPage = Math.min(
    page,
    Math.max(1, count),
  );

  const reviewPath =
    `/documents/${document.document_id}/review`;


  async function download() {

    if (downloading) return;

    setDownloading(true);
    setError("");

    try {

      const blob =
        await workspaceApi.original(
          document.document_id,
        );

      downloadBlob(
        blob,
        document.file_name,
      );

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setDownloading(false);

    }
  }


  return (
    <section className="aries-panel local-viewer-panel">

      <div className="aries-panel-header">

        <div>

          <span className="aries-eyebrow">
            ORIGINAL FILE
          </span>

          <h3>Document preview</h3>

        </div>

        <button
          type="button"
          className="aries-btn aries-btn--outline"
          disabled={downloading}
          onClick={download}
        >
          {downloading
            ? "Downloading..."
            : "Download original"}
        </button>

      </div>

      {isLiveWorkspace
        && location.pathname !== reviewPath && (

          <div className="local-actions">

            <Link
              className="aries-btn aries-btn--primary"
              to={reviewPath}
            >
              AI processing & review
            </Link>

          </div>

        )}

      {canPreview && (

        <div className="local-viewer-toolbar">

          <button
            type="button"
            className="local-icon-button"
            aria-label={uiText("Previous page")}
            disabled={currentPage <= 1}
            onClick={() =>
              setPage(
                Math.max(
                  1,
                  currentPage - 1,
                ),
              )
            }
          >
            ‹
          </button>

          <span>{uiText("Page ")}{currentPage}{uiText(" of ")}{count}
          </span>

          <button
            type="button"
            className="local-icon-button"
            aria-label={uiText("Next page")}
            disabled={currentPage >= count}
            onClick={() =>
              setPage(
                Math.min(
                  count,
                  currentPage + 1,
                ),
              )
            }
          >
            ›
          </button>

          <div className="local-zoom-controls">

            <button
              type="button"
              className="local-icon-button"
              aria-label="Zoom out"
              disabled={zoom <= 50}
              onClick={() =>
                setZoom(value =>
                  Math.max(
                    50,
                    value - 25,
                  )
                )
              }
            >
              −
            </button>

            <button
              type="button"
              className="local-zoom-label"
              title="Reset zoom"
              onClick={() =>
                setZoom(100)
              }
            >
              {zoom}%
            </button>

            <button
              type="button"
              className="local-icon-button"
              aria-label="Zoom in"
              disabled={zoom >= 250}
              onClick={() =>
                setZoom(value =>
                  Math.min(
                    250,
                    value + 25,
                  )
                )
              }
            >
              +
            </button>

          </div>

        </div>

      )}

      <div className="local-viewer-content">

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

          <div className="local-empty">

            Preview is unavailable.
            The original stored file can still
            be downloaded.

          </div>

        )}

      </div>

      {showEvidence && <ExtractionEvidencePanel key={`${document.document_id}:${document.updated_at}`} id={document.document_id} selected={selected}
        onEvidence={setEvidence}
        onSelect={item => { setSelected(item?.id ?? null); if (item) setPage(item.page); onEvidenceSelect?.(item); }} />}

      {error && (

        <div
          role="alert"
          className="local-message local-message--error"
        >
          {error}
        </div>

      )}

    </section>
  );
}