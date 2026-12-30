import { useCallback, useEffect, useState } from "react";
import { useUiText } from "../../context/LanguageContext";
import { useWorkspaceResource } from "./WorkspaceUI";
import {
  boxStyle,
  confidenceLabel,
  extractionApi,
} from "../../services/extractionEvidence";
import type { Evidence } from "../../services/extractionEvidence";
import { isLiveWorkspace } from "../../services/workspaceService";
import IntelligencePanel from "./IntelligencePanel";
import { describeReason } from "../../utils/reasonCodes";
import { TonedIcon, V22Accordion, V22Icon } from "../ui";

const reasons: Record<string, string> = {
  NO_EVIDENCE: "No source location found. Verify the value manually.",
  OCR_QUALITY: "The score considers OCR text quality.",
  GEMINI_UNAVAILABLE: "The optional Gemini extraction service was unavailable.",
  UNREADABLE_DOCUMENT: "The document could not be read reliably.",
  INCOMPLETE_TEXT: "Some document text could not be recovered.",
  UNRESOLVED_CONFLICT: "Extraction methods returned conflicting values.",
  AMOUNT_MISMATCH: "Extracted financial amounts are inconsistent.",
  MISSING_CORE_FIELD: "A required document field is missing.",
  INCOMPLETE_LINE_ITEM: "A line item has incomplete extracted information.",
  LINE_ITEM_SKIPPED: "A line item could not be extracted reliably.",
  NO_LINE_ITEMS: "No line items were detected.",
  DOCUMENT_TYPE_MISMATCH:
    "The detected document type differs from the expected type.",
  HEADER_VALIDATION_FAILED: "A document header failed validation.",
  OCR_UNCERTAIN: "OCR produced uncertain text.",
  LOW_CONFIDENCE: "The extracted value requires additional verification.",
  NO_USABLE_DATA: "No usable structured data was extracted.",
};

function display(value: unknown) {
  return value == null
    ? "—"
    : typeof value === "string"
      ? value
      : JSON.stringify(value);
}

function ReasonList({ codes }: { codes?: string[] }) {
  if (!codes?.length) {
    return <span className="text-[12px] text-[#667085]">No reason codes</span>;
  }

  return (
    <ul className="ps-4 list-disc space-y-1 text-[12px] text-[#475467]">
      {codes.map((code, index) => (
        <li key={`${code}-${index}`}>
          <strong className="font-semibold text-[#101828]">{code}</strong>
          {" — "}
          {describeReason(code, reasons)}
        </li>
      ))}
    </ul>
  );
}

type EvidenceProps = {
  id: string;
  selected: string | null;
  onSelect: (item: Evidence | null) => void;
  onEvidence: (items: Evidence[]) => void;
};

export default function ExtractionEvidencePanel({
  id,
  selected,
  onSelect,
  onEvidence,
}: EvidenceProps) {
  const uiText = useUiText();

  const [run, setRun] = useState<number>();
  const [showAll, setShowAll] = useState(true);
  const [showIntelligence, setShowIntelligence] = useState(false);

  const history = useWorkspaceResource(
    useCallback((signal) => extractionApi.history(id, signal), [id]),
  );

  const corrections = useWorkspaceResource(
    useCallback((signal) => extractionApi.corrections(id, signal), [id]),
  );

  const evidence = useWorkspaceResource(
    useCallback(
      async (signal) => {
        const response = await extractionApi.evidence(id, run, signal);
        return response.items.filter(
          (item) =>
            boxStyle(item.bbox) &&
            Number.isInteger(item.page) &&
            item.page > 0,
        );
      },
      [id, run],
    ),
  );

  useEffect(() => {
    if (!evidence.data) {
      onEvidence([]);
      return;
    }
    onEvidence(
      showAll
        ? evidence.data
        : evidence.data.filter((item) => item.id === selected),
    );
  }, [evidence.data, selected, showAll, onEvidence]);

  const current = history.data?.items.find(
    (item) => item.attempt === (run ?? history.data?.latest_attempt),
  );

  const language =
    current?.extraction_v2?.language ??
    (run === undefined ? history.data?.language : null);

  const languageLabel =
    language === "ar"
      ? "Arabic"
      : language === "en"
        ? "English"
        : language === "mixed"
          ? "Mixed Arabic / English"
          : "Unknown";

  function selectEvidence(item: Evidence) {
    const currentRun =
      run === undefined || run === history.data?.latest_attempt;
    const source = current?.ai_payload?.items;
    const match = /^items\[(\d+)\]$/.exec(item.field_name);
    const lines = source?.map((row) => row.line_no);
    const row =
      match &&
      lines?.every((n) => typeof n === "number" && Number.isInteger(n)) &&
      new Set(lines).size === lines.length
        ? [...lines]
            .sort((a, b) => Number(a) - Number(b))
            .indexOf(Number(match[1]))
        : -1;

    onSelect({
      ...item,
      currentRun,
      reviewRow: currentRun && row >= 0 ? row : undefined,
    });
  }

  return (
    <div className="space-y-4">
      <section
        className="card-crisp p-5 space-y-4"
        aria-label="AI extraction evidence"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
              EXPLAINABLE AI
            </span>
            <h3 className="text-[15px] font-bold text-[#101828] mt-0.5">
              AI extraction evidence
            </h3>
            <p className="text-[12px] text-[#667085] mt-0.5">
              Source evidence from an extraction run, not proof that a value is
              correct.
            </p>
          </div>
          <TonedIcon name="sparkles" tone="blue" />
        </div>

        <div className="flex flex-wrap items-end justify-between gap-3 pt-1">
          <label className="flex-1 min-w-[180px] block">
            <span className="block text-[11.5px] font-semibold text-[#344054] mb-1">
              Extraction run
            </span>
            <select
              value={run ?? "latest"}
              onChange={(event) => {
                onEvidence([]);
                onSelect(null);
                setRun(
                  event.target.value === "latest"
                    ? undefined
                    : Number(event.target.value),
                );
              }}
              className="w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[12.5px] font-medium text-[#101828]"
            >
              <option value="latest">Latest run</option>
              {history.data?.items.map((item) => (
                <option key={item.attempt} value={item.attempt}>
                  Run {item.attempt}
                  {" · "}
                  {item.outcome ?? "Unknown"}
                </option>
              ))}
            </select>
          </label>

          <label className="inline-flex items-center gap-2 text-[12.5px] font-medium text-[#344054] pb-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(event) => setShowAll(event.target.checked)}
              className="rounded border-[#D0D5DD] text-[#1D63ED]"
            />
            <span>Show all evidence</span>
          </label>
        </div>

        {history.loading && (
          <p role="status" className="text-[12.5px] text-[#667085]">
            Loading extraction history…
          </p>
        )}

        {history.error && (
          <p
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[12.5px] text-rose-800 flex items-center justify-between gap-2"
          >
            <span>Extraction history unavailable.</span>
            <button
              type="button"
              onClick={history.refresh}
              className="font-semibold underline"
            >
              {uiText("Retry history")}
            </button>
          </p>
        )}

        <p className="text-[12px] font-medium text-[#475467] bg-[#F8FAFC] border border-[#EAECF0] rounded-lg px-3 py-2">
          Language: {languageLabel}
          {" · "}
          {current?.is_mock
            ? uiText("Mock extraction")
            : (current?.method ?? "Method unavailable")}
        </p>

        {current?.extraction_v2?.fields && (
          <V22Accordion title={uiText("Field scores and reason codes")}>
            <div className="space-y-2.5">
              {Object.entries(current.extraction_v2.fields).map(
                ([name, detail]) => (
                  <div
                    key={name}
                    className="rounded-lg border border-[#EAECF0] bg-white p-3 space-y-1 text-[12px]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <strong className="font-semibold text-[#101828]">
                        {name}
                      </strong>
                      <span className="text-[#475467] font-medium">
                        Calibrated: {confidenceLabel(detail.confidence)}
                        {" · Raw: "}
                        {confidenceLabel(detail.raw_confidence)}
                      </span>
                    </div>
                    <span className="block text-[#667085]">
                      {detail.method ?? "Method unavailable"}
                    </span>
                    <ReasonList codes={detail.reasons} />
                    {!evidence.loading &&
                      !evidence.error &&
                      evidence.data &&
                      !evidence.data.some(
                        (item) => item.field_name === name,
                      ) && (
                        <p className="text-[#667085] italic">
                          No source location found — please verify manually.
                        </p>
                      )}
                  </div>
                ),
              )}
            </div>
          </V22Accordion>
        )}

        {evidence.loading && (
          <p role="status" className="text-[12.5px] text-[#667085]">
            Loading evidence…
          </p>
        )}

        {evidence.error && (
          <p
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[12.5px] text-rose-800 flex items-center justify-between gap-2"
          >
            <span>Evidence unavailable.</span>
            <button
              type="button"
              onClick={evidence.refresh}
              className="font-semibold underline"
            >
              Retry evidence
            </button>
          </p>
        )}

        {!evidence.loading && !evidence.error && !evidence.data?.length && (
          <div className="rounded-lg border border-dashed border-[#D0D5DD] bg-[#F8FAFC] p-3.5 text-[12.5px] text-[#667085] space-y-1">
            <p className="font-medium text-[#344054]">
              No valid source boxes available for this run.
            </p>
            <p>No source location found — please verify manually.</p>
          </div>
        )}

        {!!evidence.data?.length && (
          <div className="space-y-2 max-h-[260px] overflow-y-auto pe-1">
            {evidence.data.map((item) => {
              const isSelected = selected === item.id;
              return (
                <button
                  type="button"
                  key={item.id}
                  aria-pressed={isSelected}
                  onClick={() => selectEvidence(item)}
                  className="df-choice-card !rounded-xl w-full text-start p-3 block space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <strong className="text-[12.5px] font-bold text-[#101828]">
                      {item.field_name}
                      {" · Page "}
                      {item.page}
                    </strong>
                    <small className="text-[11px] font-semibold text-[#1D63ED]">
                      Show on page
                    </small>
                  </div>

                  <span className="block text-[11.5px] text-[#475467]">
                    Calibrated: {confidenceLabel(item.confidence)}
                    {" · Raw: "}
                    {confidenceLabel(item.raw_confidence)}
                  </span>

                  <span className="block text-[11px] text-[#667085]">
                    {item.reasons?.join(", ") || "No reason codes"}
                  </span>

                  <bdi
                    dir="auto"
                    className="block text-[12.5px] font-medium text-[#101828] bg-[#F8FAFC] rounded px-2 py-1 border border-[#F2F4F7] truncate"
                  >
                    {item.source_text || "Source text unavailable"}
                  </bdi>
                </button>
              );
            })}
          </div>
        )}

        <V22Accordion title={uiText("Field correction history")}>
          <div className="space-y-2 text-[12px]">
            {corrections.loading && (
              <p role="status" className="text-[#667085]">
                Loading corrections…
              </p>
            )}

            {corrections.error && (
              <p
                role="alert"
                className="text-rose-700 flex items-center justify-between gap-2"
              >
                <span>Corrections unavailable.</span>
                <button
                  type="button"
                  onClick={corrections.refresh}
                  className="font-semibold underline"
                >
                  Retry corrections
                </button>
              </p>
            )}

            {!corrections.loading &&
              !corrections.error &&
              !corrections.data?.items.length && (
                <p className="text-[#667085]">No recorded corrections.</p>
              )}

            {corrections.data?.items.map((item) => (
              <div
                key={item.id}
                className="rounded-lg border border-[#EAECF0] bg-white p-3 space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <strong className="font-semibold text-[#101828]">
                    {item.field_name}
                  </strong>
                  <small className="text-[#667085]">{item.corrected_at}</small>
                </div>
                <span className="block text-[#667085]">
                  Human correction recorded
                </span>
                <div className="flex flex-wrap gap-3 pt-1">
                  <span className="text-[#475467]">
                    AI:{" "}
                    <bdi dir="auto" className="font-mono text-rose-700">
                      {display(item.ai_value)}
                    </bdi>
                  </span>
                  <span className="text-[#475467]">
                    Human:{" "}
                    <bdi dir="auto" className="font-mono text-emerald-700 font-semibold">
                      {display(item.human_value)}
                    </bdi>
                  </span>
                </div>
              </div>
            ))}
          </div>
        </V22Accordion>
      </section>

      {isLiveWorkspace && (
        <>
          <button
            type="button"
            className="df-btn w-full !justify-center !min-h-[40px]"
            aria-expanded={showIntelligence}
            onClick={() => setShowIntelligence((previous) => !previous)}
          >
            <V22Icon name="sparkles" size={15} className="text-[#1D63ED]" />
            <span>
              {showIntelligence
                ? "Hide AI Intelligence"
                : "✦ Open AI Intelligence"}
            </span>
          </button>

          {showIntelligence && <IntelligencePanel key={id} id={id} />}
        </>
      )}
    </div>
  );
}
