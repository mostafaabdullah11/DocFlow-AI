import { useState } from "react";
import { useUiText } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import { TonedIcon, V22HorizontalBars, V22Icon } from "../components/ui";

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
  const [result, setResult] = useState<Forecast | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run() {
    if (busy) return;

    setBusy(true);
    setError("");
    setResult(null);

    try {
      setResult(
        await apiRequest<Forecast>("/analytics/forecast", {
          requiresAuth: true,
          query: { currency },
        }),
      );
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-crisp p-6 space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
            {uiText("PREDICTIVE ANALYTICS")}
          </span>
          <h2 className="text-[17px] font-bold text-[#101828] mt-0.5">
            {uiText("Posted-ledger forecast")}
          </h2>
          <p className="text-[12.5px] text-[#667085] mt-0.5">
            {uiText(
              "Historical net postings, grouped by currency. This is not a cash flow or payment forecast.",
            )}
          </p>
        </div>
        <TonedIcon name="activity-log" tone="cyan" />
      </div>

      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void run();
        }}
      >
        <label className="local-field min-w-[180px]">
          <span>{uiText("Currency (ISO code)")}</span>
          <input
            required
            pattern="[A-Z]{3}"
            maxLength={3}
            value={currency}
            disabled={busy}
            onChange={(e) => {
              setCurrency(e.target.value.toUpperCase());
              setResult(null);
            }}
          />
        </label>

        <button
          type="submit"
          className="df-btn df-btn--primary !min-h-[40px]"
          disabled={busy}
        >
          <V22Icon name="sparkles" size={15} />
          <span>{uiText(busy ? "Calculating…" : "Calculate forecast")}</span>
        </button>
      </form>

      {error && (
        <p role="alert" className="local-message local-message--error">
          {error}
        </p>
      )}

      {result && (
        <div aria-live="polite" className="space-y-4 pt-2">
          <div className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4 space-y-1 text-[13px]">
            <p className="font-semibold text-[#101828]">
              {result.status === "OK"
                ? result.explanation
                : `Insufficient data: ${result.explanation}`}
            </p>
            <p className="text-[#475467]">{result.basis}</p>
            {result.method && (
              <p className="text-[12px] text-[#667085]">
                {uiText("Method: ")}
                {result.method}
                {" · Backtest sMAPE: "}
                {result.backtest_smape}%
              </p>
            )}
          </div>

          {(result.history.length > 0 || result.forecast.length > 0) && (
            <div className="rounded-xl border border-[#EAECF0] bg-[#FCFCFD] p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-bold uppercase tracking-wider text-[#667085]">
                  {uiText("Monthly trajectory")}
                </span>
                <span className="px-2 py-0.5 rounded-md bg-blue-50 text-[#1D63ED] border border-blue-200 text-[11px] font-bold">
                  {result.currency}
                </span>
              </div>
              <V22HorizontalBars
                rows={[
                  ...result.history.slice(-6).map((r) => ({
                    label: r.date.slice(0, 7),
                    value: Number(r.gross) || 0,
                    color: "#0EA5E9",
                  })),
                  ...result.forecast.map((r) => ({
                    label: `${r.month} (Forecast)`,
                    value: r.forecast,
                    color: "#1D63ED",
                  })),
                ]}
                formatValue={(v) =>
                  `${v.toLocaleString("en-US", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })} ${result.currency}`
                }
              />
            </div>
          )}

          <div className="local-table-scroll">
            <table className="local-table">
              <caption className="px-4 py-2.5 text-start text-[12.5px] font-bold text-[#344054] border-b border-[#EAECF0]">
                {uiText("Historical posted amounts (")}
                {result.currency})
              </caption>

              <thead>
                <tr>
                  <th scope="col">{uiText("Month")}</th>
                  <th scope="col" className="text-end">{uiText("Net posted gross")}</th>
                </tr>
              </thead>

              <tbody>
                {result.history.map((r) => (
                  <tr key={r.date}>
                    <td className="tabular-nums">{r.date.slice(0, 7)}</td>
                    <td className="text-end font-semibold tabular-nums">
                      <bdi>{r.gross}</bdi>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {result.forecast.length > 0 && (
            <div className="local-table-scroll">
              <table className="local-table">
                <caption className="px-4 py-2.5 text-start text-[12.5px] font-bold text-[#1D63ED] border-b border-[#EAECF0]">
                  {uiText("Three-month forecast (")}
                  {result.currency})
                </caption>

                <thead>
                  <tr>
                    <th scope="col">{uiText("Month")}</th>
                    <th scope="col" className="text-end">{uiText("Forecast")}</th>
                    <th scope="col" className="text-end">{uiText("Lower 80%")}</th>
                    <th scope="col" className="text-end">{uiText("Upper 80%")}</th>
                  </tr>
                </thead>

                <tbody>
                  {result.forecast.map((r) => (
                    <tr key={r.month}>
                      <td className="tabular-nums">{r.month}</td>
                      <td className="text-end font-bold text-[#1D63ED] tabular-nums">
                        <bdi>{r.forecast.toFixed(2)}</bdi>
                      </td>
                      <td className="text-end tabular-nums">
                        <bdi>{r.lower_80.toFixed(2)}</bdi>
                      </td>
                      <td className="text-end tabular-nums">
                        <bdi>{r.upper_80.toFixed(2)}</bdi>
                      </td>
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
