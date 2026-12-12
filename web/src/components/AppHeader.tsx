import type { MouseEvent } from "react";
import { workspaceHref, type WorkspaceRoute } from "../domain/workspaceRoute";
import { BrandMark } from "./BrandMark";
import { WorkspaceIcon } from "./WorkspaceIcon";

export function AppHeader({
  route, canStart, showLocalTools, busy, expanded, onToggle, onNavigate,
}: {
  route: WorkspaceRoute;
  canStart: boolean;
  showLocalTools: boolean;
  busy: boolean;
  expanded: boolean;
  onToggle: () => void;
  onNavigate: (route: WorkspaceRoute) => void;
}) {
  function follow(event: MouseEvent<HTMLAnchorElement>, next: WorkspaceRoute) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onNavigate(next);
  }

  return (
    <>
      <a className="skip-link" href="#main-content">Skip to workspace</a>
      <aside className="workspace-header" aria-label="Workspace navigation">
        <div className="workspace-brand">
          <a className="workspace-wordmark" href={workspaceHref({ screen: "library" })}
            aria-label="Voice Isolation Picker home" title="Voice Isolation Picker"
            onClick={(event) => follow(event, { screen: "library" })}>
            <BrandMark />
            <h1 className="workspace-brand-name">Voice Isolation <span>Picker</span></h1>
          </a>
          <button className="rail-toggle" type="button" aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
            aria-expanded={expanded} aria-controls="workspace-navigation"
            title={expanded ? "Collapse sidebar" : "Expand sidebar"}
            onClick={onToggle}><WorkspaceIcon name="sidebar" size={18} /></button>
        </div>
        <nav className="workspace-actions" aria-label="Workspace" id="workspace-navigation">
          {showLocalTools && (
            <div className="rail-group">
              <p className="rail-group-name">Voice</p>
              <a className="rail-item rail-live" href={workspaceHref({ screen: "live-test" })}
                aria-label="Live test" title="Live test"
                aria-current={route.screen === "live-test" ? "page" : undefined}
                onClick={(event) => follow(event, { screen: "live-test" })}>
                <WorkspaceIcon name="audio" size={18} /><span className="rail-label">Live test</span>
              </a>
              <a className="rail-item rail-calls" href={workspaceHref({ screen: "calls" })}
                aria-label="Calls" title="Calls"
                aria-current={route.screen === "calls" ? "page" : undefined}
                onClick={(event) => follow(event, { screen: "calls" })}>
                <WorkspaceIcon name="phone" size={18} /><span className="rail-label">Calls</span>
              </a>
            </div>
          )}
          <div className="rail-group">
            <p className="rail-group-name">Benchmarks</p>
            <a className="rail-item" href={workspaceHref({ screen: "library" })}
              aria-label="Browse benchmarks" title="Browse benchmarks"
              aria-current={route.screen === "library" ? "page" : route.screen === "results" ? "location" : undefined}
              onClick={(event) => follow(event, { screen: "library" })}>
              <WorkspaceIcon name="library" size={18} /><span className="rail-label">Browse benchmarks</span>
              <span className="rail-label-short">Browse</span>
            </a>
            {canStart && (
              <button className="rail-item rail-compose" type="button" disabled={busy}
                aria-current={route.screen === "setup" ? "page" : undefined}
                aria-label="New benchmark" title="New benchmark" onClick={() => onNavigate({ screen: "setup" })}>
                <WorkspaceIcon name="plus" size={18} /><span className="rail-label">New benchmark</span>
                <span className="rail-label-short">New run</span>
              </button>
            )}
          </div>
        </nav>
      </aside>
    </>
  );
}
