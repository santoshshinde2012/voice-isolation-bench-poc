import type { LatencyBar } from "../domain/types";
import "./charts.css";

const STAGES = [
  { key: "algorithmicMs", label: "Frame + model", color: "model" },
  { key: "computeP95Ms", label: "Compute p95", color: "compute" },
  { key: "networkP95Ms", label: "Network p95", color: "network" },
] as const;

const precise = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });

export function LatencyChart({ bars, voiceBudgetMs = 300 }: {
  bars: LatencyBar[];
  voiceBudgetMs?: number;
}) {
  if (!bars.length) {
    return <p className="chart-empty">No deployment latency estimates are available for this run.</p>;
  }

  const budgets = [...new Set([voiceBudgetMs, 500])].filter((budget) => budget > 0 && Number.isFinite(budget));
  const maximum = Math.max(...bars.map(({ totalP95Ms }) => totalP95Ms), ...budgets);
  const scale = Math.ceil(maximum * 1.08 / 50) * 50;
  const position = (value: number) => `${100 * value / scale}%`;

  return (
    <div className="latency-visual">
      <div className="latency-intro">
        <ul className="chart-legend" aria-label="Estimated isolation latency components">
          {STAGES.map((stage) => (
            <li key={stage.key}><span className={`latency-stage-${stage.color}`} aria-hidden="true" />{stage.label}</li>
          ))}
        </ul>
        <span className="chart-limit-label">
          <span aria-hidden="true">{budgets.map((value) => precise.format(value)).join(" / ")} ms {budgets.length > 1 ? "budgets" : "budget"}</span>
          <span className="sr-only">Voice budgets at {budgets.map((value) => `${precise.format(value)} ms`).join(" and ")}</span>
        </span>
      </div>
      <ul className="latency-bars" aria-label="Estimated p95 isolation latency by deployment">
        {bars.map((bar) => (
          <li className="latency-row" key={bar.label}>
            <span className="latency-row-label">{bar.label}</span>
            <div className="latency-track" aria-hidden="true">
              {STAGES.map(({ key, color }) => (
                <span key={key} className={`latency-stage-${color}`} style={{ width: position(bar[key]) }} />
              ))}
              {budgets.map((budget) => <span key={budget} className="latency-limit" style={{ left: position(budget) }} />)}
            </div>
            <strong className="latency-total"><span className="sr-only">Total p95 </span>{precise.format(bar.totalP95Ms)} ms</strong>
            <span className="sr-only">
              {STAGES.map(({ key, label }) => `${label}: ${precise.format(bar[key])} ms`).join(". ")}.
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
