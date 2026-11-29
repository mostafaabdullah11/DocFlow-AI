import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  ResourceMessage,
  useWorkspaceResource,
} from "./WorkspaceUI";

import {
  downloadBlob,
  errorMessage,
  workspaceApi,
} from "../../services/workspaceService";

import type {
  LocalDocument,
} from "../../services/workspaceService";


export default function DocumentViewer({
  document,
}: {
  document: LocalDocument;
}) {

  const [page, setPage] =
    useState(1);

  const [zoom, setZoom] =
    useState(100);

  const [url, setUrl] =
    useState("");

  const [downloading, setDownloading] =
    useState(false);

  const [error, setError] =
    useState("");


  const load = useCallback(
    (signal: AbortSignal) =>

      workspaceApi.preview(
        document.document_id,
        page,
        signal,
      ),

    [document.document_id, page],
  );


  const preview = useWorkspaceResource(load);


  useEffect(() => {

    setUrl("");

    if (!preview.data) {
      return;
    }

    const objectUrl = URL.createObjectURL(
      preview.data,
    );

    setUrl(objectUrl);

    return () => {

      URL.revokeObjectURL(objectUrl);

    };

  }, [preview.data]);


  async function download() {

    if (downloading) return;

    setDownloading(true);
    setError("");

    try {

      const blob = await workspaceApi.original(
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

      <div className="local-viewer-toolbar">

        <button
          type="button"
          className="local-icon-button"
          aria-label="Previous page"
          disabled={page <= 1}
          onClick={() =>
            setPage(value => value - 1)
          }
        >
          ‹
        </button>

        <span>
          Page {page} of {document.page_count}
        </span>

        <button
          type="button"
          className="local-icon-button"
          aria-label="Next page"
          disabled={page >= document.page_count}
          onClick={() =>
            setPage(value => value + 1)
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
                Math.max(50, value - 25)
              )
            }
          >
            −
          </button>

          <button
            type="button"
            className="local-zoom-label"
            title="Reset zoom"
            onClick={() => setZoom(100)}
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
                Math.min(250, value + 25)
              )
            }
          >
            +
          </button>

        </div>

      </div>

      <div className="local-viewer-content">

        <ResourceMessage
          loading={preview.loading}
          error={preview.error}
        >

          {url && (

            <img
              src={url}
              alt={
                `${document.file_name}, page ${page}`
              }
              style={{
                width: `${zoom}%`,
                maxWidth: "none",
              }}
            />

          )}

        </ResourceMessage>

      </div>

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