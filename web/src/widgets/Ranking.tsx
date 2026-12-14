import { WorkspaceIcon } from "../components/WorkspaceIcon";
import type { RunDocument } from "../domain/types";
import { RunLink } from "./RunLink";

export function Ranking({ run, onNavigate }: { run: RunDocument; onNavigate?: (view: string) => void }) {
  const ranked = run.points.filter((point) => point.rank != null && point.score != null && !point.excludedReason)
    .sort((a, b) => Number(a.rank) - Number(b.rank)).slice(0, 4);
  if (!run.points.length && !run.rows.length) return null;
  return (
    <section className="ranking" aria-labelledby="ranking-title">
      <header className="widget-heading">
        <h3 id="ranking-title">{ranked.length ? "Top configurations" : "Configurations"}</h3>
        <RunLink runId={run.id} view="table" onNavigate={onNavigate}>
          Compare all <WorkspaceIcon name="arrow" size={15} />
        </RunLink>
      </header>
      {ranked.length ? <>
        <ol className="ranking-list">
          {ranked.map((point) => (
            <li key={point.id} data-best={point.group === "recommended"}>
              <span className="rank-number">{point.rank}</span>
              <span className="rank-name">{point.label}</span>
              <span className="rank-placement">{point.placementLabel}</span>
              <span className="rank-meter" aria-hidden="true"><span style={{ width: `${Number(point.score) * 100}%` }} /></span>
              <span className="rank-value"><span className="sr-only">Relative score </span>{point.score?.toFixed(3)}</span>
            </li>
          ))}
        </ol>
        <p className="metric-note">Scores are relative to this benchmark. Higher is better.</p>
      </> : <p className="metric-note">No configurations were ranked. Review the measurements and exclusions.</p>}
    </section>
  );
}
