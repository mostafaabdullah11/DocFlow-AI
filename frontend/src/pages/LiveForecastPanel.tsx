import { useUiText } from "../context/LanguageContext";
import { useState } from "react";

import { apiRequest } from "../services/api";
import { errorMessage } from "../services/workspaceService";


type Forecast = {

    status: string;
    currency: string;
    explanation: string;
    basis: string;

    method?: string;
    backtest_smape?: number;

    history: {
        date: string;
        gross: string;
    }[];

    forecast: {
        month: string;
        forecast: number;
        lower_80: number;
        upper_80: number;
    }[];

};


export default function LiveForecastPanel() {
  const uiText = useUiText();


    const [currency, setCurrency] = useState("EGP");

    const [result, setResult] =
        useState<Forecast | null>(null);

    const [busy, setBusy] = useState(false);

    const [error, setError] = useState("");


    async function run() {

        if (busy) return;

        setBusy(true);
        setError("");
        setResult(null);

        try {

            setResult(
                await apiRequest<Forecast>(
                    "/analytics/forecast",
                    {
                        requiresAuth: true,
                        query: { currency },
                    },
                )
            );

        } catch (e) {

            setError(errorMessage(e));

        } finally {

            setBusy(false);

        }

    }


    return (
        <section className="rounded-2xl border border-[#EAECF0] bg-white p-5 mb-5">

            <h2 className="font-semibold text-lg mb-4">{uiText("Posted-ledger forecast")}</h2>

            <p className="local-muted">{uiText("Historical net postings, grouped by currency. This is not a cash flow or payment forecast.")}</p>

            <form
                className="local-form"
                onSubmit={e => {
                    e.preventDefault();
                    void run();
                }}
            >

                <label className="local-field">{uiText("Currency (ISO code)")}<input
                        required
                        pattern="[A-Z]{3}"
                        maxLength={3}
                        value={currency}
                        disabled={busy}
                        onChange={e => {
                            setCurrency(e.target.value.toUpperCase());
                            setResult(null);
                        }}
                    />

                </label>

                <button
                    className="df-btn df-btn--primary"
                    disabled={busy}
                >
                    {busy
                        ? "Calculating…"
                        : "Calculate forecast"}
                </button>

            </form>

            {error && <p role="alert">{error}</p>}

            {result && (

                <div aria-live="polite">

                    <p>
                        {result.status === "OK"
                            ? result.explanation
                            : `Insufficient data: ${result.explanation}`}
                    </p>

                    <p>{result.basis}</p>

                    {result.method && (
                        <p>{uiText("Method: ")}{result.method}
                            {" · Backtest sMAPE: "}
                            {result.backtest_smape}%
                        </p>
                    )}

                    <div className="local-table-scroll">

                        <table className="local-table">

                            <caption>{uiText("Historical posted amounts (")}{result.currency})
                            </caption>

                            <thead>
                                <tr>
                                    <th scope="col">{uiText("Month")}</th>
                                    <th scope="col">{uiText("Net posted gross")}</th>
                                </tr>
                            </thead>

                            <tbody>

                                {result.history.map(r => (
                                    <tr key={r.date}>
                                        <td>{r.date.slice(0, 7)}</td>
                                        <td>{r.gross}</td>
                                    </tr>
                                ))}

                            </tbody>

                        </table>

                    </div>

                    {result.forecast.length > 0 && (

                        <div className="local-table-scroll">

                            <table className="local-table">

                                <caption>{uiText("Three-month forecast (")}{result.currency})
                                </caption>

                                <thead>
                                    <tr>
                                        <th scope="col">{uiText("Month")}</th>
                                        <th scope="col">{uiText("Forecast")}</th>
                                        <th scope="col">{uiText("Lower 80%")}</th>
                                        <th scope="col">{uiText("Upper 80%")}</th>
                                    </tr>
                                </thead>

                                <tbody>

                                    {result.forecast.map(r => (
                                        <tr key={r.month}>
                                            <td>{r.month}</td>
                                            <td>{r.forecast.toFixed(2)}</td>
                                            <td>{r.lower_80.toFixed(2)}</td>
                                            <td>{r.upper_80.toFixed(2)}</td>
                                        </tr>
                                    ))}

                                </tbody>

                            </table>

                        </div>

                    )}

                </div>

            )}

        </section>
    );

}