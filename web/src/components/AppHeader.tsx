import { workspaceHref, type WorkspaceRoute } from "../domain/workspaceRoute";
import { DEMO_ID } from "../domain/runSummary";
import { WorkspaceGuide } from "../widgets/WorkspaceGuide";
import { BrandMark } from "./BrandMark";
import { WorkspaceIcon, type IconName } from "./WorkspaceIcon";

interface Destination {
  route: WorkspaceRoute;
  label: string;
  icon: IconName;
}

const LIBRARY: Destination = { route: { screen: "library" }, label: "Benchmarks", icon: "grid" };
const LOCAL: Destination[] = [
  { route: { screen: "live-test" }, label: "Live test", icon: "mic" },
  { route: { screen: "calls" }, label: "Calls", icon: "phone" },
];
const SAMPLE: Destination[] = [
  { route: { screen: "results", runId: DEMO_ID, view: "overview" }, label: "Krisp demo", icon: "flask" },
  { route: { screen: "results", runId: DEMO_ID, view: "listen" }, label: "Listen", icon: "headphones" },
  { route: { screen: "results", runId: DEMO_ID, view: "downloads" }, label: "Downloads", icon: "download" },
];

export function AppHeader({
  route, canStart, showLocalTools, busy, expanded, hasDemo, onToggle, onNavigate,
}: {
  route: WorkspaceRoute;
  canStart: boolean;
  showLocalTools: boolean;
  busy: boolean;
  expanded: boolean;
  hasDemo?: boolean;
  onToggle: () => void;
  onNavigate: (route: WorkspaceRoute) => void;
}) {
  const shortcuts = !hasDemo ? [] : showLocalTools ? SAMPLE.slice(0, 1) : SAMPLE;
  const sampleView = route.screen === "results" && route.runId === DEMO_ID &&
    shortcuts.some(({ route: next }) => next.screen === "results" && next.view === route.view);

  function link({ route: next, label, icon }: Destination) {
    const current = next.screen === "results"
      ? sampleView && next.view === route.view
      : route.screen === next.screen;
    const browsing = next.screen === "library" && route.screen === "results" && !sampleView;
    return (
      <a key={label} className="rail-item" href={workspaceHref(next)} aria-label={label} title={label}
        aria-current={current ? "page" : browsing ? "location" : undefined}
        onClick={(event) => {
          if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          onNavigate(next);
        }}>
        <WorkspaceIcon name={icon} size={19} /><span className="rail-label">{label}</span>
      </a>
    );
  }

  return <>
    <a className="skip-link" href="#main-content">Skip to workspace</a>
    <aside className="workspace-header" aria-label="Workspace navigation">
      <div className="workspace-brand">
        <a className="workspace-wordmark" href={workspaceHref({ screen: "library" })}
          aria-label="Voice Isolation Picker home" title="Voice Isolation Picker"
          onClick={(event) => {
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            onNavigate({ screen: "library" });
          }}>
          <BrandMark />
          <h1 className="workspace-brand-name">Voice Isolation <span>Picker</span></h1>
        </a>
        <button className="rail-toggle" type="button" aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
          aria-expanded={expanded} aria-controls="workspace-navigation"
          title={expanded ? "Collapse sidebar" : "Expand sidebar"}
          onClick={onToggle}><WorkspaceIcon name="sidebar" size={18} /></button>
      </div>
      <nav className="workspace-actions" aria-label="Workspace" id="workspace-navigation">
        <div className="rail-group">
          <p className="rail-group-name">Workspace</p>
          {link(LIBRARY)}
          {showLocalTools && LOCAL.map(link)}
        </div>
        {(canStart || hasDemo) && <div className="rail-group rail-shortcuts">
          <p className="rail-group-name">{showLocalTools ? "Quick access" : "Sample benchmark"}</p>
          {canStart && (
            <button className="rail-item rail-compose" type="button"
              aria-current={route.screen === "setup" ? "page" : undefined}
              aria-label="New benchmark" title="New benchmark" onClick={() => onNavigate({ screen: "setup" })}>
              <WorkspaceIcon name={busy ? "clock" : "plus"} size={19} />
              <span className="rail-label">{busy ? "Run in progress" : "New benchmark"}</span>
              <span className="rail-label-short">{busy ? "Running" : "New run"}</span>
            </button>
          )}
          {shortcuts.map(link)}
        </div>}
      </nav>
      <div className="rail-footer">
        <WorkspaceGuide local={showLocalTools} />
        <p className="rail-mode" data-local={showLocalTools} title={showLocalTools ? "Local workspace" : "Read-only demo"}>
          <span className="rail-label">{showLocalTools ? "Local workspace" : "Read-only demo"}</span>
        </p>
      </div>
    </aside>
  </>;
}
