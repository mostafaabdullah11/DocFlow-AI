
import { apiRequest } from "./api";

export interface Evidence {
  id: string;
  reviewRow?: number;
  currentRun?: boolean;
  target: "FIELD" | "LINE_ITEM";
  field_name: string;
  page: number;
  bbox: number[];
  source_text: string | null;
  method: string | null;
  confidence: number | string | null;
  raw_confidence: number | string | null;
  reasons: string[];
}

export interface FieldDetail {
  confidence?: number | string | null;
  raw_confidence?: number | string | null;
  method?: string | null;
  reasons?: string[];
}

export interface ExtractionRun {
  attempt: number;
  outcome?: string;
  method?: string;
  is_mock?: boolean;
  ai_payload?: {
    items?: { line_no?: number }[];
  } | null;
  extraction_v2?: {
    language?: string;
    fields?: Record<string, FieldDetail>;
  } | null;
}

export interface ExtractionHistory {
  language: string | null;
  latest_attempt: number;
  items: ExtractionRun[];
}

export interface Correction {
  id: string;
  field_name: string;
  ai_value: unknown;
  human_value: unknown;
  corrected_at: string;
}

const path = (id: string) =>
  `/documents/${encodeURIComponent(id)}/extraction`;

export const extractionApi = {
  history: (id: string, signal: AbortSignal) =>
    apiRequest<ExtractionHistory>(
      `${path(id)}/history`,
      {
        requiresAuth: true,
        signal,
        cache: "no-store",
      },
    ),

  evidence: (
    id: string,
    run: number | undefined,
    signal: AbortSignal,
  ) =>
    apiRequest<{ items: Evidence[] }>(
      `${path(id)}/evidence${
        run === undefined
          ? ""
          : `?extraction_run=${run}`
      }`,
      {
        requiresAuth: true,
        signal,
        cache: "no-store",
      },
    ),

  corrections: (id: string, signal: AbortSignal) =>
    apiRequest<{ items: Correction[] }>(
      `${path(id)}/corrections`,
      {
        requiresAuth: true,
        signal,
        cache: "no-store",
      },
    ),
};

export function boxStyle(bbox: number[]) {
  if (
    !Array.isArray(bbox)
    || bbox.length !== 4
    || !bbox.every(
      (value) =>
        Number.isFinite(value)
        && value >= 0
        && value <= 1,
    )
  ) {
    return undefined;
  }

  const [x0, y0, x1, y1] = bbox;

  if (x1 <= x0 || y1 <= y0) {
    return undefined;
  }

  return {
    left: `${x0 * 100}%`,
    top: `${y0 * 100}%`,
    width: `${(x1 - x0) * 100}%`,
    height: `${(y1 - y0) * 100}%`,
  };
}

export function confidenceLabel(
  value: number | string | null | undefined,
) {
  if (
    value == null
    || (
      typeof value === "string"
      && value.trim() === ""
    )
  ) {
    return "Not scored";
  }

  const n = Number(value);

  return Number.isFinite(n) && n >= 0 && n <= 1
    ? `${Math.round(n * 100)}%`
    : "Not scored";
}
