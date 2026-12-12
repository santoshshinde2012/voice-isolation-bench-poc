import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { LatencyBar } from "../domain/types";

const FONT = "Inter, sans-serif";
const MONO = '"JetBrains Mono", monospace';

function Tip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: { name: string; value: number; color: string }[];
  label?: string;
}) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((sum, item) => sum + (Number(item.value) || 0), 0);
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-[13px] text-[#334155] shadow-[0_8px_24px_rgba(15,23,42,0.08)]" style={{ fontFamily: FONT }}>
      <div className="type-name">{label}</div>
      {payload.map((item) => (
        <div key={item.name} className="num mt-0.5">
          {item.name}: {Number(item.value).toFixed(0)} ms
        </div>
      ))}
      <div className="mono mt-1 text-[12px] font-medium text-ink">Total p95 {total.toFixed(0)} ms</div>
    </div>
  );
}

export function LatencyChart({ bars }: { bars: LatencyBar[] }) {
  const peak = bars.reduce((max, bar) => Math.max(max, bar.totalP95Ms), 0);
  const xMax = Math.max(560, Math.ceil((peak * 1.12) / 20) * 20);
  return (
    <div className="h-[248px]" style={{ fontFamily: FONT }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          layout="vertical"
          data={bars}
          margin={{ top: 8, right: 64, bottom: 4, left: 4 }}
          barCategoryGap="22%"
        >
          <CartesianGrid stroke="#EEF2F6" horizontal={false} />
          <XAxis
            type="number"
            domain={[0, xMax]}
            ticks={[0, 300, 500].filter((tick) => tick <= xMax)}
            tick={{ fill: "#475569", fontSize: 11.5, fontFamily: FONT, fontWeight: 500 }}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={{ stroke: "#E2E8F0" }}
          />
          <YAxis
            type="category"
            dataKey="label"
            width={92}
            tick={{ fill: "#0F172A", fontSize: 12, fontFamily: FONT, fontWeight: 600 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip content={<Tip />} cursor={{ fill: "rgba(15, 63, 125, 0.04)" }} />
          <Legend verticalAlign="bottom" iconType="square" wrapperStyle={{ fontSize: 12, fontFamily: FONT, color: "#334155", paddingTop: 4 }} />
          <ReferenceLine x={300} stroke="#0F3F7D" strokeDasharray="4 4" />
          <ReferenceLine x={500} stroke="#94A3B8" strokeDasharray="4 4" />
          <Bar dataKey="algorithmicMs" name="Frame + model" stackId="latency" fill="#0F3F7D" isAnimationActive={false} />
          <Bar dataKey="computeP95Ms" name="Compute p95" stackId="latency" fill="#0D9488" isAnimationActive={false} />
          <Bar dataKey="networkP95Ms" name="Network p95" stackId="latency" fill="#F59E0B" radius={[0, 3, 3, 0]} isAnimationActive={false}>
            <LabelList
              dataKey="totalP95Ms"
              content={(props) => {
                const x = Number(props.x ?? 0);
                const y = Number(props.y ?? 0);
                const width = Number(props.width ?? 0);
                const height = Number(props.height ?? 0);
                const value = Number(props.value ?? 0);
                return (
                  <text
                    x={x + width + 8}
                    y={y + height / 2}
                    dominantBaseline="middle"
                    fill="#0F172A"
                    fontFamily={MONO}
                    fontSize={12}
                    fontWeight={500}
                  >
                    {Math.round(value)} ms
                  </text>
                );
              }}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
