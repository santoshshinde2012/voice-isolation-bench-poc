import type { Kpi } from "../domain/types";
import { WorkspaceIcon, type IconName } from "./WorkspaceIcon";

const METRIC_ICONS = new Map<string, IconName>([
  ["Word error rate", "text"], ["Pseudo-WER", "text"], ["False barge-ins", "audio"],
  ["Bystander words", "users"], ["Added latency", "clock"],
]);

export function KpiCard({ label, value, unit, delta, tone, measured }: Kpi & { measured: boolean }) {
  return (
    <div className="outcome-card">
      <dt><WorkspaceIcon name={METRIC_ICONS.get(label) ?? "layers"} size={17} />{label}</dt>
      <dd className="metric-value" data-unmeasured={!measured || undefined}>
        {measured ? <>{value}{unit && <span>{unit}</span>}</> : "Not measured"}
      </dd>
      {measured && delta && <dd className="metric-delta" data-tone={tone}>{delta}</dd>}
    </div>
  );
}
