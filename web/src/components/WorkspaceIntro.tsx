import { useEffect, type Ref } from "react";
import { DEMO_ID, environmentLabel, recordingCount } from "../domain/runSummary";
import type { NamedChoice, RunDocument } from "../domain/types";
import type { WorkspaceRoute } from "../domain/workspaceRoute";
import { KrispNotice } from "./KrispNotice";
import { WorkspaceIcon } from "./WorkspaceIcon";

const descriptions = {
  library: "Compare voice isolation methods across your recordings.",
  setup: "Add call recordings or use a sample set to compare isolation methods.",
  "live-test": "Try a microphone call or play a scripted demo to compare audio routes.",
  calls: "Review transcripts, notes and action items from your calls.",
};

export function WorkspaceIntro({ route, heading, run, scenarios, local, canStart, scoring, onNavigate }: {
  route: WorkspaceRoute;
  heading: Ref<HTMLHeadingElement>;
  run: RunDocument | null;
  scenarios: NamedChoice[];
  local: boolean;
  canStart: boolean;
  scoring: boolean;
  onNavigate: (route: WorkspaceRoute) => void;
}) {
  const { screen } = route;
  const detail = screen === "calls" && route.callId;
  const title = screen === "library" ? "Benchmarks"
    : screen === "setup" ? "New benchmark"
    : screen === "live-test" ? "Live test"
    : screen === "calls" ? (detail ? "Call details" : "Calls")
    : run ? `${environmentLabel(run.scenario, scenarios)} benchmark` : "Benchmark results";
  const back = detail ? "calls" : screen === "results" || screen === "setup" ? "library" : null;
  const demo = run?.id === DEMO_ID;
  useEffect(() => { document.title = `${title} · Voice Isolation Picker`; }, [title]);

  return (
    <div className="workspace-intro">
      <div className="workspace-title">
        {back && <button className="workspace-back" type="button" onClick={() => onNavigate({ screen: back })}>
          <WorkspaceIcon name="back" size={16} /> {detail ? "Calls" : "Benchmarks"}
        </button>}
        <h2 ref={heading} tabIndex={-1}>{title}</h2>
        {screen !== "results" && !detail && (local || screen === "library") && (
          <p className="workspace-description">{descriptions[screen]}</p>
        )}
        {screen === "results" && run && (
          <dl className="run-context">
            <div><dt className="sr-only">Recording count</dt><dd>{recordingCount(run.fileCount)}</dd></div>
            {(demo || (run.krisp && run.krisp.mode !== "not_included")) && (
              <div><dt className="sr-only">Krisp</dt><dd>{demo ? "Saved Krisp demo" : <>Krisp <KrispNotice run={run} /></>}</dd></div>
            )}
          </dl>
        )}
      </div>
      {screen === "library" && canStart && (
        <button className="bench-button bench-primary" type="button" onClick={() => onNavigate({ screen: "setup" })}>
          <WorkspaceIcon name={scoring ? "clock" : "plus"} size={18} /> {scoring ? "Run in progress" : "New benchmark"}
        </button>
      )}
    </div>
  );
}
