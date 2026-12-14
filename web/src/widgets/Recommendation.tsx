import { WorkspaceIcon } from "../components/WorkspaceIcon";
import type { RunDocument } from "../domain/types";
import { RunLink } from "./RunLink";
import { SignalRibbon } from "./SignalRibbon";
import "./featured-run.css";

function RelativeScore({ value }: { value: number }) {
  return <dl className="recommendation-score">
    <dt>Relative score <span className="sr-only">out of 1</span></dt>
    <dd>
      <svg aria-hidden="true" viewBox="0 0 100 100" fill="none" strokeWidth="5">
        <circle cx="50" cy="50" r="46" stroke="#e9e6fd" />
        <circle cx="50" cy="50" r="46" stroke="var(--bench-accent)" strokeLinecap="round"
          transform="rotate(-90 50 50)" pathLength="1" strokeDasharray={`${value} 1`} />
      </svg>
      {value.toFixed(3)}
    </dd>
  </dl>;
}

export function Recommendation({ run, onNavigate }: { run: RunDocument; onNavigate?: (view: string) => void }) {
  const { hero } = run;
  const baseline = [run.points, run.rows].some((rows) =>
    rows.some((row) => row.group === "recommended" && row.option === "raw"));
  const audio = run.listen.some(({ players }) => players.some(({ url }) => url));

  return (
    <section className="recommendation feature-panel" aria-labelledby="recommendation-title">
      <SignalRibbon />
      <div className="recommendation-content">
        {hero && <p className="recommendation-label"><WorkspaceIcon name="check" size={16} />Recommendation</p>}
        <h3 id="recommendation-title">
          {hero ? (baseline ? "Keep raw audio" : `Use ${hero.label}`) : "No recommendation"}
        </h3>
        {hero && !baseline && hero.placementLabel && (
          <p className="recommendation-placement">{hero.placementLabel}</p>
        )}
        <p className="recommendation-copy">
          {hero ? (baseline ? "Send the original audio to voice detection and transcription." : hero.meaning) : run.headline}
        </p>
        <div className="feature-actions">
          {audio && <RunLink runId={run.id} view="listen" onNavigate={onNavigate} className="bench-button feature-primary">
            <WorkspaceIcon name="headphones" size={17} /> Compare audio
          </RunLink>}
          <RunLink runId={run.id} view={hero && run.architecture ? "architecture" : "findings"}
            onNavigate={onNavigate} className="bench-button">
            {hero && run.architecture ? "Audio routing" : "Review findings"} <WorkspaceIcon name="arrow" size={16} />
          </RunLink>
        </div>
      </div>
      {hero?.score != null && <RelativeScore value={hero.score} />}
    </section>
  );
}
