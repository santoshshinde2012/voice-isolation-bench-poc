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
import type { Group, ScatterPoint } from "../domain/types";
import { placeCallouts, type Anchor } from "./placeCallouts";

type AxisKey = "latencyMs" | "werPct" | "bystanderPerMin" | "falseBargeInsPerMin";

const FONT = "Inter, sans-serif";

const FILL: Record<Group, string> = {
  recommended: "#FBBF24",
  raw: "#334155",
  local: "#0D9488",
  cloud: "#0F3F7D",
  excluded: "#94A3B8",
};

const STROKE: Record<Group, string> = {
  recommended: "#0F3F7D",
  raw: "#FFFFFF",
  local: "#FFFFFF",
  cloud: "#FFFFFF",
  excluded: "#94A3B8",
};

interface MarkerProps {
  cx?: number;
  cy?: number;
  payload?: ScatterPoint & { group?: Group };
  group?: Group;
}

function pointGroup(props: MarkerProps): Group {
  return props.payload?.group ?? props.group ?? "local";
}

function starPoints(cx: number, cy: number, outer: number): string {
  const inner = outer * 0.42;
  const coords: string[] = [];
  for (let i = 0; i < 10; i += 1) {
    const radius = i % 2 === 0 ? outer : inner;
    const angle = -Math.PI / 2 + (i * Math.PI) / 5;
    coords.push(`${cx + radius * Math.cos(angle)},${cy + radius * Math.sin(angle)}`);
  }
  return coords.join(" ");
}

function Marker(props: MarkerProps) {
  const { cx, cy } = props;
  if (cx == null || cy == null) return <g />;
  const group = pointGroup(props);
  const fill = FILL[group];
  const stroke = STROKE[group];
  const style = { fill, stroke, ["--marker-fill" as string]: fill, ["--marker-stroke" as string]: stroke };
  if (group === "recommended") {
    return (
      <g>
        <circle cx={cx} cy={cy} r={8} fill="#FFFFFF" stroke="none" />
        <polygon className="vip-marker" points={starPoints(cx, cy, 9)} strokeWidth={1.5} style={style} />
      </g>
    );
  }
  if (group === "raw") {
    return <rect className="vip-marker" x={cx - 5} y={cy - 5} width={10} height={10} rx={1} strokeWidth={1.2} style={style} />;
  }
  if (group === "excluded") {
    return (
      <g className="vip-marker" stroke={stroke} strokeWidth={1.7} style={style}>
        <line x1={cx - 4.5} y1={cy - 4.5} x2={cx + 4.5} y2={cy + 4.5} />
        <line x1={cx - 4.5} y1={cy + 4.5} x2={cx + 4.5} y2={cy - 4.5} />
      </g>
    );
  }
  return <circle className="vip-marker" cx={cx} cy={cy} r={5.5} strokeWidth={1.4} style={style} />;
}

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

interface PlotPoint extends ScatterPoint {
  xPlot: number;
  yPlot: number;
}

function toPlot(points: ScatterPoint[], xKey: AxisKey, yKey: AxisKey, log: boolean): PlotPoint[] {
  const plotted: PlotPoint[] = [];
  for (const point of points) {
    const x = point[xKey];
    const y = point[yKey];
    if (x == null || y == null) continue;
    plotted.push({ ...point, xPlot: log ? Math.max(x, 1) : x, yPlot: y });
  }
  return plotted;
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
    <div
      className="rounded-lg border border-line bg-white px-3 py-2 text-[13px] text-[#334155] shadow-[0_8px_24px_rgba(15,23,42,0.08)]"
      style={{ fontFamily: FONT }}
    >
      <div className="type-name">{point.label}</div>
      <div className="text-[12px] text-muted">{point.placementLabel}</div>
      {lines.map((line) => (
        <div key={line} className="num mt-0.5">
          {line}
        </div>
      ))}
    </div>
  );
}

const tickStyle = { fill: "#475569", fontSize: 11.5, fontFamily: FONT, fontWeight: 500 };

function ScatterPane({
  points,
  xMax,
  yMax,
  xStep,
  yStep,
  log,
  budget,
  yMin = 0,
  recommendedPrefer = "above-left",
}: {
  points: PlotPoint[];
  xMax: number;
  yMax: number;
  xStep: number;
  yStep: number;
  log: boolean;
  budget?: number;
  yMin?: number;
  recommendedPrefer?: "above-left" | "above-right";
}) {
  const host = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [height, setHeight] = useState(0);
  const [pins, setPins] = useState<Record<string, { x: number; y: number }>>({});
  const [budgetX, setBudgetX] = useState<number | undefined>();

  useLayoutEffect(() => {
    const el = host.current;
    if (!el) return;
    const apply = () => {
      setWidth(el.clientWidth);
      setHeight(el.clientHeight);
      const next: Record<string, { x: number; y: number }> = {};
      el.querySelectorAll(".recharts-symbols").forEach((node) => {
        const id = node.getAttribute("id");
        const x = Number(node.getAttribute("cx"));
        const y = Number(node.getAttribute("cy"));
        if (id && Number.isFinite(x) && Number.isFinite(y)) next[id] = { x, y };
      });
      setPins((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next));
      const line = el.querySelector(".recharts-reference-line-line");
      const x1 = line ? Number(line.getAttribute("x1")) : Number.NaN;
      setBudgetX(Number.isFinite(x1) ? x1 : undefined);
    };
    apply();
    const observer = new ResizeObserver(apply);
    observer.observe(el);
    return () => observer.disconnect();
  }, [points, yMin, yMax, xMax, log, budget]);

  const located = points.flatMap((point) => {
    const pin = pins[point.id];
    return pin ? [{ point, x: pin.x, y: pin.y }] : [];
  });
  const paintOrder: Record<Group, number> = {
    excluded: 0,
    local: 1,
    cloud: 2,
    raw: 3,
    recommended: 4,
  };
  const painted = [...located].sort((a, b) => paintOrder[a.point.group] - paintOrder[b.point.group]);
  const anchors: Anchor[] = [];
  for (const item of located) {
    const recommended = item.point.group === "recommended";
    const raw = item.point.group === "raw";
    if (!recommended && !raw) continue;
    anchors.push({
      id: item.point.id,
      x: item.x,
      y: item.y,
      text: recommended ? "Recommended" : "Raw",
      priority: recommended ? 2 : 1,
      prefer: recommended ? recommendedPrefer : undefined,
      limitRight: recommended ? budgetX : undefined,
    });
  }
  const callouts =
    width > 40
      ? placeCallouts(anchors, { left: 8, top: 14, right: width - 6, bottom: height - 8 })
      : [];

  return (
    <div ref={host} className="relative h-[236px]" style={{ fontFamily: FONT }}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 16, right: 12, bottom: 24, left: 4 }}>
          <CartesianGrid stroke="#EEF2F6" />
          {budget ? (
            <ReferenceArea x1={log ? 1 : 0} x2={budget} fill="#0D9488" fillOpacity={0.1} ifOverflow="hidden" />
          ) : null}
          {budget ? (
            <ReferenceLine
              x={budget}
              stroke="#0F3F7D"
              strokeDasharray="4 4"
              ifOverflow="extendDomain"
              label={{ value: "300 ms", position: "insideTopRight", fill: "#0F3F7D", fontSize: 11, fontFamily: FONT, fontWeight: 600 }}
            />
          ) : null}
          <XAxis
            type="number"
            dataKey="xPlot"
            scale={log ? "log" : "auto"}
            domain={log ? [1, xMax] : [0, xMax]}
            ticks={log ? [1, 10, 100, 1000, 3000].filter((tick) => tick <= xMax) : ticks(xMax, xStep)}
            allowDataOverflow
            tick={tickStyle}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={{ stroke: "#E2E8F0" }}
          />
          <YAxis
            type="number"
            dataKey="yPlot"
            domain={[yMin, yMax]}
            allowDataOverflow
            ticks={ticks(yMax, yStep)}
            width={42}
            tick={tickStyle}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={{ stroke: "#E2E8F0" }}
          />
          <Tooltip content={<Tip />} cursor={{ stroke: "#E2E8F0" }} />
          <Scatter data={points} isAnimationActive={false} shape={Marker} />
        </ScatterChart>
      </ResponsiveContainer>
      <svg className="pointer-events-none absolute inset-0 h-full w-full overflow-visible">
        {width > 40
          ? painted.map((item) => <Marker key={item.point.id} cx={item.x} cy={item.y} payload={item.point} />)
          : null}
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
              fontSize={11.5}
              fontWeight={600}
              fill="#0F172A"
              fontFamily={FONT}
            >
              {item.text}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

function Swatch({ group }: { group: Group }) {
  const fill = FILL[group];
  const stroke = STROKE[group];
  if (group === "recommended") {
    return (
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
        <polygon points={starPoints(7, 7, 6)} fill={fill} stroke={stroke} strokeWidth={1} />
      </svg>
    );
  }
  if (group === "raw") {
    return <i className="inline-block h-2.5 w-2.5 rounded-[2px]" style={{ background: fill }} />;
  }
  if (group === "excluded") {
    return (
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
        <path d="M2 2 L10 10 M10 2 L2 10" stroke={stroke} strokeWidth={1.6} />
      </svg>
    );
  }
  return <i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: fill }} />;
}

function ChartFrame({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="min-w-0 rounded-xl border border-line bg-white px-3 pb-2 pt-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <h3 className="type-section px-1">{title}</h3>
      <p className="type-eyebrow px-1 text-muted">{subtitle}</p>
      {children}
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 px-1 text-[12px] font-medium text-[#334155]">
        {(
          [
            ["recommended", "Recommended"],
            ["raw", "Raw"],
            ["local", "Local filter"],
            ["cloud", "Cloud API"],
            ["excluded", "Not ranked"],
          ] as const
        ).map(([group, label]) => (
          <span key={group} className="inline-flex items-center gap-1.5">
            <Swatch group={group} />
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}

export function TradeoffCharts({
  points,
  voiceBudgetMs,
}: {
  points: ScatterPoint[];
  voiceBudgetMs: number;
}) {
  const latency = toPlot(
    points.filter((point) => point.werPct != null && point.latencyMs != null),
    "latencyMs",
    "werPct",
    true,
  );
  const quality = toPlot(
    points.filter((point) => point.bystanderPerMin != null && point.falseBargeInsPerMin != null),
    "falseBargeInsPerMin",
    "bystanderPerMin",
    false,
  );
  const xLatency = Math.max(4000, domainMax(latency.map((point) => point.xPlot), 3000, 1.2));
  const yWer = domainMax(latency.map((point) => point.yPlot), 40, 1.15);
  const xFbi = domainMax(quality.map((point) => point.xPlot), 4, 1.25);
  const yBy = domainMax(quality.map((point) => point.yPlot), 20, 1.18);
  return (
    <div id="tradeoffs" className="grid min-w-0 grid-cols-2 gap-3">
      <ChartFrame title="WER vs added latency" subtitle="Y: WER % · X: added latency (ms, log) · shade is inside 300 ms">
        <ScatterPane points={latency} xMax={xLatency} yMax={yWer} xStep={100} yStep={10} log budget={voiceBudgetMs} />
      </ChartFrame>
      <ChartFrame title="Bystander words vs false barge-ins" subtitle="Y: bystander words/min · X: false barge-ins/min">
        <ScatterPane
          points={quality}
          xMax={xFbi}
          yMax={yBy}
          xStep={1}
          yStep={yBy > 30 ? 10 : 5}
          log={false}
          yMin={-8}
          recommendedPrefer="above-right"
        />
      </ChartFrame>
    </div>
  );
}
