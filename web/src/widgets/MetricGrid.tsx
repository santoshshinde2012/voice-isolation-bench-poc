import { KpiCard } from "../components/KpiCard";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { isMeasuredKpi, transcriptCaveat } from "../domain/benchmarkEvidence";
import type { RunDocument } from "../domain/types";
import { RunLink } from "./RunLink";
import "./outcomes.css";

export function MetricGrid({ run, onNavigate }: {
  run: RunDocument;
  onNavigate?: (view: string) => void;
}) {
  if (!run.kpis.length) return null;
  const pseudo = transcriptCaveat(run);
  return (
    <section aria-labelledby="measured-outcomes" className="overview-metrics">
      <header className="widget-heading">
        <h3 id="measured-outcomes">Key metrics</h3>
        <RunLink runId={run.id} view="findings" onNavigate={onNavigate}>
          Evidence and limits <WorkspaceIcon name="arrow" size={15} />
        </RunLink>
      </header>
      <dl className="outcome-grid">
        {run.kpis.map((kpi) => (
          <KpiCard key={kpi.label} {...kpi} measured={isMeasuredKpi(kpi)}
            label={kpi.label === "WER" ? (pseudo ? "Pseudo-WER" : "Word error rate") : kpi.label} />
        ))}
      </dl>
      {pseudo && <p className="metric-note">Pseudo-WER compares against the raw transcript when a reference is missing.</p>}
    </section>
  );
}
