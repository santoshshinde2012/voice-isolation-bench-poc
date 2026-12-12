import { useEffect, useId, useRef, useState } from "react";
import type { Group, ScatterPoint } from "../domain/types";
import { placeCallouts } from "./placeCallouts";
import "./charts.css";

type AxisKey = "latencyMs" | "werPct" | "bystanderPerMin" | "falseBargeInsPerMin";

interface Axis {
  key: AxisKey;
  label: string;
  unit: string;
  shortLabel?: string;
}

interface PlotPoint {
  point: ScatterPoint;
  x: number;
  y: number;
}

const DELAY = { key: "latencyMs", label: "Added latency", shortLabel: "Latency", unit: "ms" } satisfies Axis;
const WER = { key: "werPct", label: "Word error rate", shortLabel: "WER", unit: "%" } satisfies Axis;
const INTERRUPTIONS = { key: "falseBargeInsPerMin", label: "False barge-ins", unit: "/ min" } satisfies Axis;
const BYSTANDERS = { key: "bystanderPerMin", label: "Bystander words", unit: "/ min" } satisfies Axis;

const SERIES: Record<Group, { label: string; color: string; order: number }> = {
  recommended: { label: "Recommended", color: "#09665c", order: 4 },
  raw: { label: "Raw audio", color: "#23324b", order: 3 },
  local: { label: "Local filter", color: "#477aaf", order: 1 },
  cloud: { label: "Cloud API", color: "#8258a6", order: 2 },
  excluded: { label: "Unranked", color: "#64748b", order: 0 },
};

const precise = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
const axisNumber = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const LOG_TICKS = [0, 5, 20, 100, 500, 2_000, 10_000, 50_000];
const COMPACT_LOG_TICKS = [0, 10, 100, 1_000, 10_000];

function measured(value: number | null): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

function metric(value: number | null, unit: string) {
  if (!measured(value)) return "Not measured";
  return `${precise.format(value)}${unit === "%" ? "" : " "}${unit}`;
}

function axisTitle(axis: Axis, log = false) {
  const unit = axis.unit === "/ min" ? "per min" : axis.unit;
  return `${axis.shortLabel ?? axis.label} (${unit}${log ? ", log" : ""})`;
}

function Marker({ group }: { group: Group }) {
  const { color } = SERIES[group];
  switch (group) {
    case "recommended":
      return <path d="M0 -7 L7 0 L0 7 L-7 0Z" fill={color} stroke="white" strokeWidth="1.4" />;
    case "raw":
      return <rect x="-5" y="-5" width="10" height="10" rx="1" fill={color} stroke="white" strokeWidth="1.3" />;
    case "cloud":
      return <path d="M0 -6 L6 5 H-6Z" fill={color} stroke="white" strokeWidth="1.2" />;
    case "excluded":
      return <path d="M-4 -4 L4 4 M4 -4 L-4 4" stroke={color} strokeWidth="2" strokeLinecap="round" />;
    default:
      return <circle r="5" fill={color} stroke="white" strokeWidth="1.2" />;
  }
}

function linearTicks(peak: number) {
  const target = Math.max(peak / 4, 0.25);
  const base = 10 ** Math.floor(Math.log10(target));
  const step = (target <= base ? 1 : target <= 2 * base ? 2 : target <= 5 * base ? 5 : 10) * base;
  const intervals = Math.max(1, Math.ceil(peak / step));
  return Array.from({ length: intervals + 1 }, (_, index) => index * step);
}

function ScatterPlot({ points, xAxis, yAxis, log = false, budget }: {
  points: PlotPoint[];
  xAxis: Axis;
  yAxis: Axis;
  log?: boolean;
  budget?: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(460);
  const [pinned, setPinned] = useState<string>();
  const [preview, setPreview] = useState<string>();

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const update = () => {
      if (element.clientWidth > 0) setWidth(element.clientWidth);
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const defaultPoint = points.find(({ point }) => point.group === "recommended") ?? points[0];
  const selected = points.find(({ point }) => point.id === pinned) ?? defaultPoint;
  const focused = points.find(({ point }) => point.id === preview) ?? selected;
  const compact = width < 340;
  const height = compact ? 194 : 228;
  const plot = { left: 38, right: width - 17, top: 25, bottom: height - 38 };
  const xPeak = Math.max(1, budget ?? 0, ...points.map(({ x }) => x)) * 1.1;
  const yPeak = Math.max(1, ...points.map(({ y }) => y)) * 1.18;
  const logTicks = compact ? COMPACT_LOG_TICKS : LOG_TICKS;
  const xTicks = log ? logTicks : linearTicks(xPeak);
  const yTicks = linearTicks(yPeak);
  const xMax = log ? xPeak : xTicks[xTicks.length - 1];
  const yMax = yTicks[yTicks.length - 1];
  const projectX = (value: number) => {
    const fraction = log ? Math.log1p(value) / Math.log1p(xMax) : value / xMax;
    return plot.left + fraction * (plot.right - plot.left);
  };
  const projectY = (value: number) => plot.bottom - value / yMax * (plot.bottom - plot.top);
  const located = points.map((entry) => ({ ...entry, cx: projectX(entry.x), cy: projectY(entry.y) }));
  const painted = [...located].sort((a, b) => SERIES[a.point.group].order - SERIES[b.point.group].order);
  const callouts = compact ? [] : placeCallouts(
    located.flatMap(({ point, cx, cy }) => {
      const label = point.group === "recommended" ? "Recommended" : point.group === "raw" ? "Raw" : null;
      return label ? [{ id: point.id, text: label, x: cx, y: cy, priority: SERIES[point.group].order }] : [];
    }),
    plot,
  );
  const budgetX = budget === undefined ? undefined : projectX(budget);

  return (
    <>
      <div ref={host} className="tradeoff-plot">
        <svg viewBox={`0 0 ${width} ${height}`} role="group"
          aria-label={`${yAxis.label} versus ${xAxis.label}. Focus a point for its measurements.`}>
          {budgetX !== undefined && (
            <rect x={plot.left} y={plot.top} width={budgetX - plot.left} height={plot.bottom - plot.top} className="chart-budget-fill" />
          )}
          <text x={plot.left} y={13} className="chart-axis-name">{axisTitle(yAxis)}</text>
          {yTicks.map((tick) => (
            <g key={tick}>
              <line x1={plot.left} x2={plot.right} y1={projectY(tick)} y2={projectY(tick)} className="chart-gridline" />
              <text x={plot.left - 8} y={projectY(tick)} textAnchor="end" dominantBaseline="middle"
                className="chart-tick">{axisNumber.format(tick)}</text>
            </g>
          ))}
          {xTicks.filter((tick) => tick <= xMax).map((tick) => (
            <g key={tick}>
              <line x1={projectX(tick)} x2={projectX(tick)} y1={plot.top} y2={plot.bottom + 4} className="chart-gridline" />
              <text x={projectX(tick)} y={plot.bottom + 18} textAnchor="middle" className="chart-tick">{axisNumber.format(tick)}</text>
            </g>
          ))}
          {budgetX !== undefined && (
            <line x1={budgetX} x2={budgetX} y1={plot.top} y2={plot.bottom} className="chart-budget-line" />
          )}
          <text x={(plot.left + plot.right) / 2} y={height - 3} textAnchor="middle" className="chart-axis-name">
            {axisTitle(xAxis, log)}
          </text>
          {painted.map(({ point, cx, cy, x, y }) => (
            <g key={point.id} className="chart-mark" transform={`translate(${cx} ${cy})`} tabIndex={0} role="button"
              aria-label={`${point.label}, ${point.placementLabel}. ${xAxis.label} ${metric(x, xAxis.unit)}, ${yAxis.label} ${metric(y, yAxis.unit)}`}
              aria-pressed={selected.point.id === point.id}
              data-active={focused.point.id === point.id ? "" : undefined}
              onFocus={() => setPreview(point.id)} onBlur={() => setPreview(undefined)}
              onPointerEnter={() => setPreview(point.id)} onPointerLeave={() => setPreview(undefined)}
              onClick={() => setPinned(point.id)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setPinned(point.id);
                }
              }}>
              <circle r={10} fill="transparent" />
              <circle r={10} className="chart-mark-ring" />
              <Marker group={point.group} />
            </g>
          ))}
          <g aria-hidden="true" className="chart-callouts">
            {callouts.map((callout) => (
              <g key={callout.id}>
                <line x1={callout.leaderX} y1={callout.leaderY}
                  x2={callout.x + (callout.anchor === "start" ? -2 : 2)} y2={callout.y - 4} />
                <text x={callout.x} y={callout.y} textAnchor={callout.anchor}>{callout.text}</text>
              </g>
            ))}
          </g>
        </svg>
      </div>
      <div className="chart-readout">
        <div>
          <strong>{focused.point.label}</strong>
          <p>{focused.point.placementLabel}{focused.point.rank != null ? ` · Rank ${focused.point.rank}` : " · Unranked"}</p>
        </div>
        <dl>
          <div><dt>{xAxis.shortLabel ?? xAxis.label}</dt><dd>{metric(focused.x, xAxis.unit)}</dd></div>
          <div><dt>{yAxis.shortLabel ?? yAxis.label}</dt><dd>{metric(focused.y, yAxis.unit)}</dd></div>
        </dl>
        {focused.point.excludedReason && <p className="chart-readout-note">{focused.point.excludedReason}</p>}
      </div>
    </>
  );
}

function ChartCard({ title, points, xAxis, yAxis, log, budget, budgetKind }: {
  title: string;
  points: ScatterPoint[];
  xAxis: Axis;
  yAxis: Axis;
  log?: boolean;
  budget?: number;
  budgetKind?: "ranking" | "voice";
}) {
  const titleId = useId();
  const measuredPoints = points.flatMap((point) => {
    const x = point[xAxis.key];
    const y = point[yAxis.key];
    return measured(x) && measured(y) ? [{ point, x, y }] : [];
  });
  const missing = points.length - measuredPoints.length;
  return (
    <section className="tradeoff-card" aria-labelledby={titleId}>
      <div className="chart-card-head">
        <h4 id={titleId}>{title}</h4>
        {budget !== undefined && measuredPoints.length > 0 && (
          <span className="chart-limit-label">
            {precise.format(budget)} ms {budgetKind === "voice" ? "voice budget" : "ranking limit"}
          </span>
        )}
      </div>
      {measuredPoints.length ? (
        <ScatterPlot points={measuredPoints} xAxis={xAxis} yAxis={yAxis} log={log} budget={budget} />
      ) : <p className="chart-empty">No configuration has both measurements for this plot.</p>}
      {missing > 0 && measuredPoints.length > 0 && (
        <p className="chart-coverage">{missing} of {points.length} configurations lack chart data.</p>
      )}
    </section>
  );
}

function ChartData({ points, accuracy }: { points: ScatterPoint[]; accuracy: Axis }) {
  const axes = [accuracy, DELAY, INTERRUPTIONS, BYSTANDERS];
  return (
    <details className="chart-data">
      <summary>View chart data</summary>
      <div className="chart-data-scroll" tabIndex={0} role="region" aria-label="Trade-off chart data">
        <table>
          <caption className="sr-only">Measurements by voice-isolation configuration</caption>
          <thead>
            <tr>
              <th scope="col">Configuration</th>
              {axes.map((axis) => <th key={axis.key} scope="col">{axis.label}</th>)}
              <th scope="col">Ranking</th>
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.id}>
                <th scope="row">{point.label}<span>{point.placementLabel}</span></th>
                {axes.map((axis) => <td key={axis.key}>{metric(point[axis.key], axis.unit)}</td>)}
                <td>{point.rank != null ? `Rank ${point.rank}` : point.excludedReason ?? "Unranked"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function TradeoffCharts({ points, voiceBudgetMs, rankingBudgetMs, pseudoWer = false }: {
  points: ScatterPoint[];
  voiceBudgetMs: number;
  rankingBudgetMs?: number | null;
  pseudoWer?: boolean;
}) {
  const titleId = useId();
  const accuracy = pseudoWer ? { ...WER, label: "Pseudo-WER", shortLabel: "Pseudo-WER" } : WER;
  const usesRankingBudget = rankingBudgetMs !== undefined;
  const budget = usesRankingBudget ? rankingBudgetMs : voiceBudgetMs;
  const shownBudget = budget != null && Number.isFinite(budget) && budget > 0 ? budget : undefined;
  const legend = (Object.keys(SERIES) as Group[]).filter((group) => points.some((point) => point.group === group));
  return (
    <section id="tradeoffs" className="tradeoffs" aria-labelledby={titleId}>
      <header className="tradeoffs-header">
        <h3 id={titleId}>Trade-offs</h3>
        {legend.length > 0 && (
          <ul className="chart-legend" aria-label="Chart key">
            {legend.map((group) => (
              <li key={group}>
                <svg width={16} height={16} viewBox="-8 -8 16 16" aria-hidden="true"><Marker group={group} /></svg>
                {SERIES[group].label}
              </li>
            ))}
          </ul>
        )}
      </header>
      {points.length ? (
        <>
          <div className="tradeoff-cards">
            <ChartCard title={pseudoWer ? "Agreement and latency" : "Accuracy and latency"}
              points={points} xAxis={DELAY} yAxis={accuracy} log budget={shownBudget} budgetKind={usesRankingBudget ? "ranking" : "voice"} />
            <ChartCard title="Interruptions and crosstalk"
              points={points} xAxis={INTERRUPTIONS} yAxis={BYSTANDERS} />
          </div>
          <ChartData points={points} accuracy={accuracy} />
        </>
      ) : <p className="chart-empty">No configurations are available for this run.</p>}
    </section>
  );
}
