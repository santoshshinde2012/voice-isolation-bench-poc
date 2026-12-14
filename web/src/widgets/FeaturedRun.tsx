import { WorkspaceIcon } from "../components/WorkspaceIcon";
import type { LibraryEntry } from "../domain/runSummary";
import { RunLink } from "./RunLink";
import { SignalRibbon } from "./SignalRibbon";
import "./featured-run.css";

export function FeaturedRun({ entry, onNavigate, hasAudio }: {
  entry: LibraryEntry;
  onNavigate: (view: string) => void;
  hasAudio: boolean;
}) {
  const { run, title, day, time, recordings, demo } = entry;
  return (
    <section className="feature-panel" aria-labelledby="feature-title">
      <SignalRibbon />
      <div className="feature-copy">
        <p className="feature-label">
          <WorkspaceIcon name={demo ? "flask" : "history"} size={16} />
          {demo ? "Sample benchmark" : "Latest benchmark"}
        </p>
        <h3 id="feature-title">{title}</h3>
        <p className="feature-meta">
          <span>{recordings}</span>
          {day && <time dateTime={run.created} title={time}>{day}</time>}
          {run.recommendedPlacement && <span>{run.recommendedPlacement}</span>}
        </p>
        <div className="feature-actions">
          <RunLink runId={run.id} className="bench-button feature-primary" onNavigate={onNavigate}>
            View results <WorkspaceIcon name="arrow" size={16} />
          </RunLink>
          {hasAudio && <RunLink runId={run.id} view="listen" className="bench-button" onNavigate={onNavigate}>
            <WorkspaceIcon name="headphones" size={17} /> Compare audio
          </RunLink>}
        </div>
      </div>
    </section>
  );
}
