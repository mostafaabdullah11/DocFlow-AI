import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { REASON_TEXT, baseCode, describeReason, reasonText } from "./reasonCodes";

// The backend contract (ai/schemas.py) is the source of truth. It is present in
// a repository checkout (CI, local) but not inside the frontend-only Docker
// build context used by `make frontend-test`, where the sync checks are skipped.
const CONTRACT = resolve(__dirname, "../../../ai/schemas.py");
const hasContract = existsSync(CONTRACT);

function closedList(): string[] {
    const source = readFileSync(CONTRACT, "utf-8");
    const block = source.match(/REASON_CODES\s*=\s*\(([\s\S]*?)\n\)/);
    expect(block, "REASON_CODES tuple not found in ai/schemas.py").not.toBeNull();
    return [...block![1].matchAll(/"([A-Z_]+)"/g)].map((m) => m[1]);
}

describe("extraction reason codes", () => {
    it.skipIf(!hasContract)("has user-facing text for every code of the closed contract list", () => {
        const codes = closedList();
        expect(codes.length).toBeGreaterThanOrEqual(40);
        expect(codes.filter((code) => !(code in REASON_TEXT))).toEqual([]);
    });

    it.skipIf(!hasContract)("does not describe codes that the contract no longer emits", () => {
        const codes = new Set(closedList());
        expect(Object.keys(REASON_TEXT).filter((code) => !codes.has(code))).toEqual([]);
    });

    it("strips qualifiers such as RANKER_OVERRIDE:total_amount", () => {
        expect(baseCode("RANKER_OVERRIDE:total_amount")).toBe("RANKER_OVERRIDE");
        expect(reasonText("RANKER_OVERRIDE:total_amount")?.tone).toBe("warning");
    });

    it("falls back to the legacy map, then to readable text", () => {
        expect(describeReason("OCR_UNCERTAIN", { OCR_UNCERTAIN: "OCR produced uncertain text." }))
            .toBe("OCR produced uncertain text.");
        expect(describeReason("SOMETHING_NEW")).toBe("something new");
    });

    it("marks review-worthy codes as warnings", () => {
        for (const code of ["ARITHMETIC_MISMATCH", "FIELD_CONFLICT", "NO_EVIDENCE", "MISSING", "OCR_WORD_CONF_LOW"]) {
            expect(REASON_TEXT[code].tone).toBe("warning");
        }
    });
});
