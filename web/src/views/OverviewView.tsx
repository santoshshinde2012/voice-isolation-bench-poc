import type { RunDocument } from "../domain/types";
import { MetricGrid } from "../widgets/MetricGrid";
import { Ranking } from "../widgets/Ranking";
import { Recommendation } from "../widgets/Recommendation";
import "../components/result-views.css";

export function OverviewView({ run, onNavigate }: {
  run: RunDocument;
  onNavigate?: (id: string) => void;
}) {
  const warning = run.insightPills.find((item) => item.level === "warn" && item.text);
  return (
    <div className="overview-stack">
      <Recommendation run={run} onNavigate={onNavigate} />
      <MetricGrid run={run} onNavigate={onNavigate} />
      {warning && (
        <details className="overview-caution">
          <summary>{warning.title}</summary>
          <p>{warning.text}</p>
        </details>
      )}
      <Ranking run={run} onNavigate={onNavigate} />
    </div>
  );
}
