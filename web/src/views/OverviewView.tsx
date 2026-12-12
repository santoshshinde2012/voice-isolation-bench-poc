import { KpiCard } from "../components/KpiCard";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { isMeasuredKpi, transcriptCaveat } from "../domain/benchmarkEvidence";
import type { RunDocument } from "../domain/types";
import { workspaceHref } from "../domain/workspaceRoute";
import "../components/result-views.css";

export function OverviewView({ run, onNavigate }: {
  run: RunDocument;
  onNavigate?: (id: string) => void;
}) {
  const hero = run.hero;
  const transcriptNote = transcriptCaveat(run);
  const bypass = run.points.some((point) => point.group === "recommended" && point.option === "raw") ||
    run.rows.some((row) => row.group === "recommended" && row.option === "raw");
  const warning = run.insightPills.find((item) => item.level === "warn" && item.text);
  const hasAudio = run.listen.some(({ players }) => players.some(({ url }) => url));

  function metricLabel(label: string) {
    if (label !== "WER") return label;
    return transcriptNote ? "Pseudo-WER" : "Word error rate";
  }

  return (
    <div className="overview-stack">
      <section className="recommendation" aria-labelledby="recommendation-title">
        <div className="recommendation-layout">
          <div className="recommendation-content">
            {hero && <p className="recommendation-label">Recommendation</p>}
            <h3 id="recommendation-title">
              {hero ? (bypass ? "Keep raw audio" : `Use ${hero.label}`) : "No recommendation"}
            </h3>
            {hero && !bypass && hero.placementLabel && (
              <p className="recommendation-placement">{hero.placementLabel}</p>
            )}
            <p className="recommendation-copy">
              {hero ? (bypass ? "Send the original audio to voice detection and transcription." : hero.meaning) : run.headline}
            </p>
            {hasAudio && (
              <a className="recommendation-action" href={workspaceHref({ screen: "results", runId: run.id, view: "listen" })}
                onClick={(event) => {
                  if (!onNavigate || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                  event.preventDefault();
                  onNavigate("listen");
                }}>
                Compare audio <WorkspaceIcon name="arrow" size={16} />
              </a>
            )}
          </div>
          {hero?.score != null && (
            <dl className="recommendation-score">
              <dt>Relative score <span className="sr-only">out of 1</span></dt>
              <dd>{hero.score.toFixed(3)} <span aria-hidden="true">/ 1</span></dd>
            </dl>
          )}
        </div>
      </section>
      {run.kpis.length > 0 && (
        <section aria-labelledby="measured-outcomes" className="overview-metrics">
          <h3 id="measured-outcomes" className="result-view-title">Key metrics</h3>
          <dl className="outcome-grid">
            {run.kpis.map((kpi) => (
              <KpiCard key={kpi.label} {...kpi} label={metricLabel(kpi.label)} measured={isMeasuredKpi(kpi)} />
            ))}
          </dl>
          {transcriptNote && <p className="metric-note">Pseudo-WER compares against the raw transcript when a reference is missing.</p>}
        </section>
      )}
      {warning && (
        <details className="overview-caution">
          <summary>{warning.title}</summary>
          <p>{warning.text}</p>
        </details>
      )}
    </div>
  );
}
