import type { Kpi } from "../domain/types";

export function KpiCard({ label, value, unit, delta, tone, measured }: Kpi & { measured: boolean }) {
  return (
    <div className="outcome-card">
      <dt>{label}</dt>
      <dd className="metric-value" data-unmeasured={!measured || undefined}>
        {measured ? <>{value}{unit && <span>{unit}</span>}</> : "Not measured"}
      </dd>
      {measured && delta && <dd className="metric-delta" data-tone={tone}>{delta}</dd>}
    </div>
  );
}
