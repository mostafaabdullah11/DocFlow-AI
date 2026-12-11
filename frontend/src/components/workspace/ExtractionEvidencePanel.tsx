import { useCallback, useState } from "react";
import { useWorkspaceResource } from "./WorkspaceUI";
import { boxStyle, confidenceLabel, extractionApi } from "../../services/extractionEvidence";
import type { Evidence } from "../../services/extractionEvidence";
import "../../styles/evidence.css";

function display(value: unknown) {
    return value == null ? "—" : typeof value === "string" ? value : JSON.stringify(value);
}
export default function ExtractionEvidencePanel({ id, selected, onSelect, onEvidence }: {
    id: string;
    selected: string | null;
    onSelect: (item: Evidence | null) => void;
    onEvidence: (items: Evidence[]) => void;
}) {
    const [run, setRun] = useState<number>();
    const history = useWorkspaceResource(useCallback(signal => extractionApi.history(id, signal), [id]));
    const corrections = useWorkspaceResource(useCallback(signal => extractionApi.corrections(id, signal), [id]));
    const evidence = useWorkspaceResource(useCallback(async signal => {
        const response = await extractionApi.evidence(id, run, signal);
        const items = response.items.filter(item => boxStyle(item.bbox) && Number.isInteger(item.page) && item.page > 0);
        if (!signal.aborted) onEvidence(items);
        return items;
    }, [id, run, onEvidence]));
    const current = history.data?.items.find(item => item.attempt === (run ?? history.data?.latest_attempt));
    const language = current?.extraction_v2?.language ?? (run === undefined ? history.data?.language : null);
    return <section className="aries-panel evidence-panel" aria-label="AI extraction evidence">
        <h3>AI extraction evidence</h3>
        <p className="local-muted">Source evidence from an extraction run, not proof that a value is correct.</p>
        <label>Extraction run <select value={run ?? "latest"} onChange={e => { onEvidence([]); onSelect(null); setRun(e.target.value === "latest" ? undefined : Number(e.target.value)); }}>
            <option value="latest">Latest run</option>
            {history.data?.items.map(item => <option key={item.attempt} value={item.attempt}>Run {item.attempt} · {item.outcome ?? "Unknown"}</option>)}
        </select></label>
        {history.loading && <p role="status">Loading extraction history…</p>}
        {history.error && <p role="alert">Extraction history unavailable. <button type="button" onClick={history.refresh}>Retry history</button></p>}
        <p>Language: {language === "ar" ? "Arabic" : language === "en" ? "English" : language === "mixed" ? "Mixed Arabic / English" : "Unknown"} · {current?.is_mock ? "Mock extraction" : current?.method ?? "Method unavailable"}</p>
        {current?.extraction_v2?.fields && <details><summary>Field scores and reason codes</summary>
            {Object.entries(current.extraction_v2.fields).map(([name, detail]) => <div key={name} className="evidence-detail"><strong>{name}</strong><span>Calibrated: {confidenceLabel(detail.confidence)} · Raw: {confidenceLabel(detail.raw_confidence)}</span><span>{detail.method ?? "Method unavailable"} · {detail.reasons?.join(", ") || "No reason codes"}</span></div>)}
        </details>}
        {evidence.loading && <p role="status">Loading evidence…</p>}
        {evidence.error && <p role="alert">Evidence unavailable. <button type="button" onClick={evidence.refresh}>Retry evidence</button></p>}
        {!evidence.loading && !evidence.error && !evidence.data?.length && <p>No valid source boxes available for this run.</p>}
        <div className="evidence-list">{evidence.data?.map(item => <button type="button" key={item.id} aria-pressed={selected === item.id} onClick={() => {
            const currentRun = run === undefined || run === history.data?.latest_attempt;
            const source = current?.ai_payload?.items;
            const match = /^items\[(\d+)\]$/.exec(item.field_name);
            const lines = source?.map(row => row.line_no);
            const row = match && lines?.every(n => typeof n === "number" && Number.isInteger(n)) && new Set(lines).size === lines.length
                ? [...lines].sort((a, b) => Number(a) - Number(b)).indexOf(Number(match[1])) : -1;
            onSelect({ ...item, currentRun, reviewRow: currentRun && row >= 0 ? row : undefined });
        }}>
            <strong>{item.field_name} · Page {item.page}</strong>
            <span>Calibrated: {confidenceLabel(item.confidence)} · Raw: {confidenceLabel(item.raw_confidence)}</span>
            <span>{item.reasons?.join(", ") || "No reason codes"}</span>
            <bdi dir="auto">{item.source_text || "Source text unavailable"}</bdi>
        </button>)}</div>
        <details><summary>Field correction history</summary>
            {corrections.loading && <p role="status">Loading corrections…</p>}
            {corrections.error && <p role="alert">Corrections unavailable. <button type="button" onClick={corrections.refresh}>Retry corrections</button></p>}
            {!corrections.loading && !corrections.error && !corrections.data?.items.length && <p>No recorded corrections.</p>}
            {corrections.data?.items.map(item => <div key={item.id} className="evidence-detail"><strong>{item.field_name}</strong><span>AI: <bdi>{display(item.ai_value)}</bdi></span><span>Human: <bdi>{display(item.human_value)}</bdi></span><small>{item.corrected_at}</small></div>)}
        </details>
    </section>;
}
