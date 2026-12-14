import { WorkspaceIcon, type IconName } from "../components/WorkspaceIcon";
import type { LibraryEntry } from "../domain/runSummary";
import { RunLink } from "./RunLink";

const ICONS = new Map<string, IconName>([["call_center", "headset"], ["phone", "phone"], ["open_office", "office"]]);

export function RunRow({ entry, onNavigate }: { entry: LibraryEntry; onNavigate: (view: string) => void }) {
  const { run, title, demo, recordings, day, time } = entry;
  return (
    <li className="run-library-row">
      <RunLink className="run-library-open" runId={run.id} onNavigate={onNavigate}>
        <div className="run-library-item">
          <span className="run-library-icon" data-kind={demo ? "demo" : run.scenario}>
            <WorkspaceIcon name={demo ? "flask" : ICONS.get(run.scenario) ?? "audio"} size={19} />
          </span>
          <div><h3>{title}</h3><p>{recordings}</p></div>
        </div>
        <span className="run-library-option">
          <span className="sr-only">Recommendation </span>{run.recommendedLabel || "No recommendation"}
        </span>
        <span className="run-library-placement">
          <span className="sr-only">Placement </span>
          {run.recommendedPlacement ? <span className="placement-label">{run.recommendedPlacement}</span> : "—"}
        </span>
        <time dateTime={run.created}>{day}<span>{time}</span></time>
        <span className="run-library-arrow"><WorkspaceIcon name="right" size={16} /></span>
      </RunLink>
      <RunLink className="run-library-download" runId={run.id} view="downloads"
        label={`Downloads for ${title}, ${day} ${time}`} onNavigate={onNavigate}>
        <WorkspaceIcon name="download" size={17} />
      </RunLink>
    </li>
  );
}
