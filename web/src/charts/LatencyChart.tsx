import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { LatencyBar } from "../domain/types";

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
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-[12px] text-ink shadow-[0_8px_24px_rgba(15,23,42,0.08)]">
      <div className="font-semibold">{label}</div>
      {payload.map((item) => (
        <div key={item.name} className="num mt-0.5">
          {item.name}: {Number(item.value).toFixed(0)} ms
        </div>
      ))}
      <div className="num mt-1 font-semibold">Total p95 {total.toFixed(0)} ms</div>
    </div>
  );
}

export function LatencyChart({ bars }: { bars: LatencyBar[] }) {
  const peak = bars.reduce((max, bar) => Math.max(max, bar.totalP95Ms), 0);
  const yMax = Math.max(560, Math.ceil(peak / 50) * 50);
  return (
    <div className="h-[250px]">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={bars} margin={{ top: 16, right: 12, bottom: 4, left: 8 }} barCategoryGap="28%">
          <CartesianGrid stroke="#EEF2F6" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fill: "#334155", fontSize: 12 }}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={false}
            interval={0}
          />
          <YAxis
            domain={[0, yMax]}
            ticks={[0, 100, 200, 300, 400, 500]}
            tick={{ fill: "#64748B", fontSize: 11 }}
            axisLine={{ stroke: "#E2E8F0" }}
            tickLine={{ stroke: "#E2E8F0" }}
            width={40}
          />
          <Tooltip content={<Tip />} cursor={{ fill: "rgba(15, 63, 125, 0.04)" }} />
          <Legend
            verticalAlign="bottom"
            iconType="circle"
            wrapperStyle={{ fontSize: 12, color: "#475569", paddingTop: 4 }}
          />
          <ReferenceLine y={300} stroke="#0F3F7D" strokeDasharray="4 4" />
          <ReferenceLine y={500} stroke="#94A3B8" strokeDasharray="4 4" />
          <Bar dataKey="algorithmicMs" name="Frame + model" stackId="latency" fill="#0F3F7D" isAnimationActive={false} />
          <Bar dataKey="computeP95Ms" name="Compute p95" stackId="latency" fill="#0D9488" isAnimationActive={false} />
          <Bar dataKey="networkP95Ms" name="Network p95" stackId="latency" fill="#F59E0B" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
