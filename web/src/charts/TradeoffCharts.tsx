import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  CartesianGrid,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ScatterPoint } from "../domain/types";
import { placeCallouts, type Anchor } from "./placeCallouts";

type AxisKey = "latencyMs" | "werPct" | "bystanderPerMin" | "falseBargeInsPerMin";

const FILL: Record<ScatterPoint["group"], string> = {
  recommended: "#0F3F7D",
  raw: "#334155",
  local: "#0D9488",
  cloud: "#0F3F7D",
  excluded: "#94A3B8",
};

function domainMax(values: number[], floor: number, pad: number): number {
  const peak = values.reduce((max, value) => Math.max(max, value), 0);
  return Math.max(floor, peak * pad);
}

function ticks(max: number, step: number): number[] {
  const out: number[] = [];
  for (let value = 0; value <= max + step * 0.01; value += step) out.push(Math.round(value * 10) / 10);
  if (out[out.length - 1] < max) out.push(Math.round(max));
  return out;
}

function Tip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: ScatterPoint }[];
}) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  const lines = [
    point.rank ? `Rank ${point.rank}` : point.excludedReason || "Not ranked",
    `WER ${point.werPct ?? "n/a"}%`,
    `Added latency ${point.latencyMs ?? "n/a"} ms`,
    `False barge-ins ${point.falseBargeInsPerMin ?? "n/a"} / min`,
    `Bystander words ${point.bystanderPerMin ?? "n/a"} / min`,
    point.score == null ? "Score n/a" : `Score ${point.score.toFixed(3)}`,
  ];
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-[12px] text-ink shadow-[0_8px_24px_rgba(15,23,42,0.08)]">
      <div className="font-semibold">{point.label}</div>
      <div className="text-muted">{point.placementLabel}</div>
      {lines.map((line) => (
        <div key={line} className="num mt-0.5">
          {line}
        </div>
      ))}
    </div>
  );
}

function Dot({
  cx,
  cy,
  payload,
}: {
  cx?: number;
  cy?: number;
  payload?: ScatterPoint;
}) {
  if (cx == null || cy == null || !payload) return <g />;
  const recommended = payload.group === "recommended";
  const raw = payload.group === "raw";
  if (recommended) {
    return (
      <circle cx={cx} cy={cy} r={7} fill="#0F3F7D" stroke="#0D9488" strokeWidth={2.5} />
    );
  }
  if (raw) {
    return <rect x={cx - 5} y={cy - 5} width={10} height={10} rx={1.5} fill="#334155" />;
  }
  if (payload.group === "excluded") {
    return (
      <g stroke="#94A3B8" strokeWidth={1.6}>
        <line x1={cx - 4} y1={cy - 4} x2={cx + 4} y2={cy + 4} />
        <line x1={cx - 4} y1={cy + 4} x2={cx + 4} y2={cy - 4} />
      </g>
    );
  }
  return <circle cx={cx} cy={cy} r={5} fill={FILL[payload.group]} stroke="#FFFFFF" strokeWidth={1.5} />;
}

function ScatterPane({
  points,
  xKey,
  yKey,
  xMax,
  yMax,
  xStep,
  yStep,
  budget,
}: {
  points: ScatterPoint[];
  xKey: AxisKey;
  yKey: AxisKey;
  xMax: number;
  yMax: number;
  xStep: number;
  yStep: number;
  budget?: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [height, setHeight] = useState(0);

  useLayoutEffect(() => {
    const el = host.current;
    if (!el) return;
    const apply = () => {
      setWidth(el.clientWidth);
      setHeight(el.clientHeight);
    };
    apply();
    const observer = new ResizeObserver(apply);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const plotLeft = 46;
  const plotTop = 8;
  const plotRight = Math.max(plotLeft + 1, width - 8);
  const plotBottom = Math.max(plotTop + 1, height - 28);
  const anchors: Anchor[] = [];
  for (const point of points) {
    const recommended = point.group === "recommended";
    const raw = point.group === "raw";
    if (!recommended && !raw) continue;
    const xValue = point[xKey];
    const yValue = point[yKey];
    if (xValue == null || yValue == null) continue;
    anchors.push({
      id: point.id,
      x: plotLeft + (xValue / xMax) * (plotRight - plotLeft),
      y: plotBottom - (yValue / yMax) * (plotBottom - plotTop),
      text: recommended ? "Recommended" : "Raw",
      priority: recommended ? 2 : 1,
    });
  }
  const callouts =
    width > 40
      ? placeCallouts(anchors, { left: 4, top: 12, right: width - 4, bottom: height - 6 })
      : [];

  return (
    <div ref={host} className="relative h-[228px]">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 8, bottom: 28, left: 4 }}>
          <CartesianGrid stroke="#EEF2F6" />
          {budget ? (
            <ReferenceArea x1={0} x2={budget} fill="#0D9488" fillOpacity={0.08} ifOverflow="hidden" />
          ) : null}
          {budget ? (
            <ReferenceLine x={budget} stroke="#0F3F7D" strokeDasharray="4 4" ifOverflow="extendDomain" />
          ) : null}
          <XAxis
            type="number"
            dataKey={xKey}
            domain={[0, xMax]}
            ticks={ticks(xMax, xStep)}
            tick={{ fill: "#64748B", fontSize: 11 }}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={{ stroke: "#E2E8F0" }}
          />
          <YAxis
            type="number"
            dataKey={yKey}
            domain={[0, yMax]}
            ticks={ticks(yMax, yStep)}
            width={42}
            tick={{ fill: "#64748B", fontSize: 11 }}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={{ stroke: "#E2E8F0" }}
          />
          <Tooltip content={<Tip />} cursor={{ stroke: "#E2E8F0" }} />
          <Scatter
            data={points}
            isAnimationActive={false}
            shape={(props: unknown) => <Dot {...(props as object)} />}
          />
        </ScatterChart>
      </ResponsiveContainer>
      <svg className="pointer-events-none absolute inset-0 h-full w-full overflow-visible">
        {callouts.map((item) => (
          <g key={item.id}>
            <line
              x1={item.leaderX}
              y1={item.leaderY}
              x2={item.anchor === "start" ? item.x - 2 : item.x + 2}
              y2={item.y - 4}
              stroke="#94A3B8"
              strokeWidth={1}
            />
            <text
              x={item.x}
              y={item.y}
              textAnchor={item.anchor}
              fontSize={11}
              fontWeight={600}
              fill="#0F172A"
              fontFamily="Inter, ui-sans-serif, system-ui"
            >
              {item.text}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

function ChartFrame({
  title,
  subtitle,
  children,
  legend,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  legend: { label: string; className: string }[];
}) {
  return (
    <div className="rounded-xl border border-line bg-white px-3 pb-2 pt-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="mb-1 flex items-baseline justify-between gap-3 px-1">
        <h3 className="text-[14px] font-bold text-ink">{title}</h3>
        <p className="text-right text-[11px] leading-snug text-muted">{subtitle}</p>
      </div>
      {children}
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 px-1 text-[11px] text-body">
        {legend.map((item) => (
          <span key={item.label} className="inline-flex items-center gap-1.5">
            <i className={`inline-block h-2.5 w-2.5 rounded-full ${item.className}`} />
            {item.label}
          </span>
        ))}
      </div>
    </div>
  );
}

const LEGEND = [
  { label: "Recommended", className: "bg-navy ring-2 ring-teal" },
  { label: "Raw", className: "bg-[#334155] rounded-[2px]" },
  { label: "Local filter", className: "bg-teal" },
  { label: "Cloud API", className: "bg-navy" },
];

export function TradeoffCharts({
  points,
  voiceBudgetMs,
}: {
  points: ScatterPoint[];
  voiceBudgetMs: number;
}) {
  const latency = points.filter((point) => point.latencyChart);
  const quality = points.filter((point) => point.qualityChart);
  const xLatency = domainMax(
    latency.map((point) => point.latencyMs ?? 0),
    Math.max(380, voiceBudgetMs + 80),
    1.05,
  );
  const yWer = domainMax(
    latency.map((point) => point.werPct ?? 0),
    40,
    1.18,
  );
  const xBy = domainMax(
    quality.map((point) => point.bystanderPerMin ?? 0),
    20,
    1.22,
  );
  const yFbi = domainMax(
    quality.map((point) => point.falseBargeInsPerMin ?? 0),
    4,
    1.28,
  );
  return (
    <div id="tradeoffs" className="grid grid-cols-2 gap-3">
      <ChartFrame
        title="WER vs added latency"
        subtitle="Lower left is better · dashed line is 300 ms"
        legend={LEGEND}
      >
        <ScatterPane
          points={latency}
          xKey="latencyMs"
          yKey="werPct"
          xMax={xLatency}
          yMax={yWer}
          xStep={100}
          yStep={10}
          budget={voiceBudgetMs}
        />
      </ChartFrame>
      <ChartFrame
        title="Bystander words vs false barge-ins"
        subtitle="Lower left is better"
        legend={LEGEND}
      >
        <ScatterPane
          points={quality}
          xKey="bystanderPerMin"
          yKey="falseBargeInsPerMin"
          xMax={xBy}
          yMax={yFbi}
          xStep={xBy > 40 ? 15 : 5}
          yStep={1}
        />
      </ChartFrame>
    </div>
  );
}
