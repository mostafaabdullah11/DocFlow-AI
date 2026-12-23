import { useUiText } from "../../context/LanguageContext";
import {
    useCallback,
    useEffect,
    useState,
} from "react";

import { useWorkspaceResource } from "./WorkspaceUI";

import {

    boxStyle,

    confidenceLabel,

    extractionApi,

} from "../../services/extractionEvidence";

import type {

    Evidence,

} from "../../services/extractionEvidence";

import {

    isLiveWorkspace,

} from "../../services/workspaceService";

import IntelligencePanel from "./IntelligencePanel";

import { describeReason } from "../../utils/reasonCodes";

import "../../styles/evidence.css";

import "../../styles/intelligence.css";


const reasons: Record<string, string> = {

    NO_EVIDENCE:

        "No source location found. Verify the value manually.",

    OCR_QUALITY:

        "The score considers OCR text quality.",

    GEMINI_UNAVAILABLE:

        "The optional Gemini extraction service was unavailable.",

    UNREADABLE_DOCUMENT:

        "The document could not be read reliably.",

    INCOMPLETE_TEXT:

        "Some document text could not be recovered.",

    UNRESOLVED_CONFLICT:

        "Extraction methods returned conflicting values.",

    AMOUNT_MISMATCH:

        "Extracted financial amounts are inconsistent.",

    MISSING_CORE_FIELD:

        "A required document field is missing.",

    INCOMPLETE_LINE_ITEM:

        "A line item has incomplete extracted information.",

    LINE_ITEM_SKIPPED:

        "A line item could not be extracted reliably.",

    NO_LINE_ITEMS:

        "No line items were detected.",

    DOCUMENT_TYPE_MISMATCH:

        "The detected document type differs from the expected type.",

    HEADER_VALIDATION_FAILED:

        "A document header failed validation.",

    OCR_UNCERTAIN:

        "OCR produced uncertain text.",

    LOW_CONFIDENCE:

        "The extracted value requires additional verification.",

    NO_USABLE_DATA:

        "No usable structured data was extracted.",

};


function display(value: unknown) {

    return value == null

        ? "—"

        : typeof value === "string"

            ? value

            : JSON.stringify(value);

}


function ReasonList({
    codes,
}: {

    codes?: string[];

}) {

    if (!codes?.length) {

        return (

            <span>No reason codes</span>

        );

    }

    return (

        <ul

            style={{

                paddingInlineStart: 16,

                listStyle: "disc",

            }}

        >

            {codes.map((code, index) => (

                <li key={`${code}-${index}`}>

                    <strong>{code}</strong>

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


    const [run, setRun] =

        useState<number>();

    const [showAll, setShowAll] =

        useState(true);

    const [showIntelligence, setShowIntelligence] =

        useState(false);


    const history = useWorkspaceResource(

        useCallback(

            signal => extractionApi.history(id, signal),

            [id],

        ),

    );


    const corrections = useWorkspaceResource(

        useCallback(

            signal => extractionApi.corrections(id, signal),

            [id],

        ),

    );


    const evidence = useWorkspaceResource(

        useCallback(

            async signal => {

                const response =

                    await extractionApi.evidence(

                        id,

                        run,

                        signal,

                    );

                return response.items.filter(

                    item =>

                        boxStyle(item.bbox)

                        && Number.isInteger(item.page)

                        && item.page > 0,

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

                : evidence.data.filter(

                    item => item.id === selected,

                ),

        );

    }, [

        evidence.data,

        selected,

        showAll,

        onEvidence,

    ]);


    const current = history.data?.items.find(

        item => item.attempt === (

            run ?? history.data?.latest_attempt

        ),

    );


    const language =

        current?.extraction_v2?.language

        ?? (

            run === undefined

                ? history.data?.language

                : null

        );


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

            run === undefined

            || run === history.data?.latest_attempt;

        const source =

            current?.ai_payload?.items;

        const match =

            /^items\[(\d+)\]$/.exec(item.field_name);

        const lines =

            source?.map(row => row.line_no);

        const row =

            match

            && lines?.every(

                n =>

                    typeof n === "number"

                    && Number.isInteger(n),

            )

            && new Set(lines).size === lines.length

                ? [...lines]

                    .sort(

                        (a, b) => Number(a) - Number(b),

                    )

                    .indexOf(Number(match[1]))

                : -1;

        onSelect({

            ...item,

            currentRun,

            reviewRow:

                currentRun && row >= 0

                    ? row

                    : undefined,

        });

    }


    return (

        <>

            <section

                className="aries-panel evidence-panel"

                aria-label="AI extraction evidence"

            >

                <div className="aries-panel-header">

                    <div>

                        <span className="aries-eyebrow">

                            EXPLAINABLE AI

                        </span>

                        <h3>

                            AI extraction evidence

                        </h3>

                    </div>

                </div>

                <p className="local-muted">

                    Source evidence from an extraction run,

                    not proof that a value is correct.

                </p>

                <label>

                    Extraction run

                    <select

                        value={run ?? "latest"}

                        onChange={event => {

                            onEvidence([]);

                            onSelect(null);

                            setRun(

                                event.target.value === "latest"

                                    ? undefined

                                    : Number(event.target.value),

                            );

                        }}

                    >

                        <option value="latest">

                            Latest run

                        </option>

                        {history.data?.items.map(item => (

                            <option

                                key={item.attempt}

                                value={item.attempt}

                            >

                                Run {item.attempt}

                                {" · "}

                                {item.outcome ?? "Unknown"}

                            </option>

                        ))}

                    </select>

                </label>

                <label

                    style={{

                        display: "flex",

                        alignItems: "center",

                        gap: 8,

                        margin: "8px 0",

                    }}

                >

                    <input

                        type="checkbox"

                        checked={showAll}

                        onChange={event =>

                            setShowAll(event.target.checked)

                        }

                    />

                    Show all evidence

                </label>

                {history.loading && (

                    <p role="status">

                        Loading extraction history…

                    </p>

                )}

                {history.error && (

                    <p role="alert">

                        Extraction history unavailable.

                        <button

                            type="button"

                            onClick={history.refresh}

                        >{uiText("Retry history")}</button>

                    </p>

                )}

                <p>

                    Language: {languageLabel}

                    {" · "}

                    {

                        current?.is_mock

                            ? uiText("Mock extraction")

                            : current?.method

                                ?? "Method unavailable"

                    }

                </p>

                {current?.extraction_v2?.fields && (

                    <details>

                        <summary>

                            Field scores and reason codes

                        </summary>

                        {

                            Object.entries(

                                current.extraction_v2.fields,

                            ).map(([name, detail]) => (

                                <div

                                    key={name}

                                    className="evidence-detail"

                                >

                                    <strong>{name}</strong>

                                    <span>

                                        Calibrated:{" "}

                                        {confidenceLabel(detail.confidence)}

                                        {" · Raw: "}

                                        {confidenceLabel(detail.raw_confidence)}

                                    </span>

                                    <span>

                                        {

                                            detail.method

                                            ?? "Method unavailable"

                                        }

                                    </span>

                                    <ReasonList

                                        codes={detail.reasons}

                                    />

                                    {

                                        !evidence.loading

                                        && !evidence.error

                                        && evidence.data

                                        && !evidence.data.some(

                                            item => item.field_name === name,

                                        )

                                        && (

                                            <p className="local-muted">

                                                No source location found —

                                                please verify manually.

                                            </p>

                                        )

                                    }

                                </div>

                            ))

                        }

                    </details>

                )}

                {evidence.loading && (

                    <p role="status">

                        Loading evidence…

                    </p>

                )}

                {evidence.error && (

                    <p role="alert">

                        Evidence unavailable.

                        <button

                            type="button"

                            onClick={evidence.refresh}

                        >

                            Retry evidence

                        </button>

                    </p>

                )}

                {

                    !evidence.loading

                    && !evidence.error

                    && !evidence.data?.length

                    && (

                        <>

                            <p>

                                No valid source boxes available for this run.

                            </p>

                            <p className="local-muted">

                                No source location found —

                                please verify manually.

                            </p>

                        </>

                    )

                }

                <div className="evidence-list">

                    {evidence.data?.map(item => (

                        <button

                            type="button"

                            key={item.id}

                            aria-pressed={selected === item.id}

                            onClick={() =>

                                selectEvidence(item)

                            }

                        >

                            <strong>

                                {item.field_name}

                                {" · Page "}

                                {item.page}

                            </strong>

                            <span>

                                Calibrated:{" "}

                                {confidenceLabel(item.confidence)}

                                {" · Raw: "}

                                {confidenceLabel(item.raw_confidence)}

                            </span>

                            <span>

                                {

                                    item.reasons?.join(", ")

                                    || "No reason codes"

                                }

                            </span>

                            <bdi dir="auto">

                                {

                                    item.source_text

                                    || "Source text unavailable"

                                }

                            </bdi>

                            <small>

                                Show on page

                            </small>

                        </button>

                    ))}

                </div>

                <details>

                    <summary>

                        Field correction history

                    </summary>

                    {corrections.loading && (

                        <p role="status">

                            Loading corrections…

                        </p>

                    )}

                    {corrections.error && (

                        <p role="alert">

                            Corrections unavailable.

                            <button

                                type="button"

                                onClick={corrections.refresh}

                            >

                                Retry corrections

                            </button>

                        </p>

                    )}

                    {

                        !corrections.loading

                        && !corrections.error

                        && !corrections.data?.items.length

                        && (

                            <p>

                                No recorded corrections.

                            </p>

                        )

                    }

                    {corrections.data?.items.map(item => (

                        <div

                            key={item.id}

                            className="evidence-detail"

                        >

                            <strong>

                                {item.field_name}

                            </strong>

                            <span>

                                Human correction recorded

                            </span>

                            <span>

                                AI:{" "}

                                <bdi dir="auto">

                                    {display(item.ai_value)}

                                </bdi>

                            </span>

                            <span>

                                Human:{" "}

                                <bdi dir="auto">

                                    {display(item.human_value)}

                                </bdi>

                            </span>

                            <small>

                                {item.corrected_at}

                            </small>

                        </div>

                    ))}

                </details>

            </section>

            {isLiveWorkspace && (

                <>

                    <button

                        type="button"

                        className="df-intel-evidence-launcher"

                        aria-expanded={showIntelligence}

                        onClick={() =>

                            setShowIntelligence(previous => !previous)

                        }

                    >

                        {showIntelligence

                            ? "Hide AI Intelligence"

                            : "✦ Open AI Intelligence"}

                    </button>

                    {showIntelligence && (

                        <IntelligencePanel

                            key={id}

                            id={id}

                        />

                    )}

                </>

            )}

        </>

    );

}