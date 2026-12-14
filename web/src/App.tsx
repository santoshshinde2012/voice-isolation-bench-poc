import { useState } from "react";
import type { BenchmarkDataSource } from "./data/BenchmarkDataSource";
import { DEMO_ID } from "./domain/runSummary";
import { readWorkspaceRoute, type WorkspaceRoute } from "./domain/workspaceRoute";
import { useBenchmarkDraft } from "./hooks/useBenchmarkDraft";
import { useBenchmarks, useRun } from "./hooks/useBenchmarks";
import { useWorkspaceRoute } from "./hooks/useWorkspaceRoute";
import { AppHeader } from "./components/AppHeader";
import { BenchmarkSetup } from "./components/BenchmarkSetup";
import { LiveAgentLauncher } from "./components/LiveAgentLauncher";
import { RunLibrary } from "./components/RunLibrary";
import { TabNav } from "./components/TabNav";
import { WorkspaceIcon } from "./components/WorkspaceIcon";
import { WorkspaceIntro } from "./components/WorkspaceIntro";
import { CallsView } from "./views/CallsView";
import { TABS } from "./views/registry";

export function App({ source }: { source: BenchmarkDataSource }) {
  const { route, navigate, openRun, mainHeading, sectionHeading } = useWorkspaceRoute();
  const [expanded, setExpanded] = useState(() => window.matchMedia("(min-width: 1080px)").matches);
  const [search, setSearch] = useState("");
  const [scenarioFilter, setScenarioFilter] = useState("");
  const local = source.mode === "live";
  const page: WorkspaceRoute = route.screen === "setup" && !local ? { screen: "library" } : route;
  const { screen } = page;
  const library = useBenchmarks(source);
  const { catalog, runs, loading } = library;
  const requestedId = screen === "results" ? page.runId : screen === "library" ? runs[0]?.id : undefined;
  const { selected, setRun, error, retry } = useRun(source, requestedId);
  const draft = useBenchmarkDraft(catalog, local ? source : null, (run) => {
    library.add(run);
    if (readWorkspaceRoute(location.search).screen === "setup") {
      setRun(run);
      openRun(run.id);
    }
  });
  const canStart = local && Boolean(catalog && draft.form);
  const active = TABS.find((item) => screen === "results" && item.id === page.view) ?? TABS[0];
  const opening = screen === "results" && !selected && !error;
  const startup = screen === "library" || screen === "setup";

  return (
    <div className="workspace" data-rail-expanded={expanded}>
      <AppHeader route={page} canStart={canStart} showLocalTools={local} hasDemo={runs.some((run) => run.id === DEMO_ID)}
        busy={draft.scoring} expanded={expanded} onToggle={() => setExpanded(!expanded)} onNavigate={navigate} />
      <main className="workspace-main" data-screen={screen} id="main-content" tabIndex={-1}>
        <WorkspaceIntro route={page} heading={mainHeading} run={selected} scenarios={catalog?.scenarios ?? []}
          local={local} canStart={canStart} scoring={draft.scoring} onNavigate={navigate} />
        {startup && library.error && (
          <div className="workspace-message workspace-error" role="alert">
            <span>{library.error}</span>
            <button type="button" className="bench-button" disabled={loading || draft.scoring} onClick={library.retry}>Reload workspace</button>
          </div>
        )}
        {screen === "results" && error && (
          <div className="workspace-message workspace-error" role="alert">
            <strong>Could not open this benchmark.</strong>
            <span>{error}</span>
            <button className="bench-button" type="button" onClick={retry}>Try again</button>
          </div>
        )}
        {screen === "setup" && draft.error && (
          <div className="workspace-message workspace-error" role="alert">
            <strong>Could not complete the benchmark.</strong><span>{draft.error}</span>
          </div>
        )}
        {((startup && loading) || opening || (screen === "setup" && draft.scoring)) && (
          <div className="workspace-message" role="status">
            <span className="bench-spinner" aria-hidden="true" />
            <div>
              <strong>{draft.scoring ? "Benchmark in progress" : opening ? "Opening benchmark" : "Loading workspace"}</strong>
              {screen === "setup" && draft.scoring && <p>Results will open when the benchmark finishes.</p>}
            </div>
          </div>
        )}
        {screen === "library" && !loading && (
          <RunLibrary runs={runs} scenarios={catalog?.scenarios ?? []} featured={selected}
            search={search} scenario={scenarioFilter} onSearch={setSearch} onScenario={setScenarioFilter} onOpen={openRun} />
        )}
        {screen === "live-test" && <LiveAgentLauncher isStatic={!local}
          onFinished={(id) => navigate({ screen: "calls", callId: id })} />}
        {screen === "calls" && (
          <CallsView isStatic={!local} callId={page.callId} onStartLiveTest={() => navigate({ screen: "live-test" })}
            onOpen={(id) => navigate({ screen: "calls", callId: id })} />
        )}
        {screen === "setup" && catalog && draft.form && (
          <BenchmarkSetup catalog={catalog} form={draft.form} busy={loading || draft.scoring} files={draft.files}
            onFiles={draft.setFiles} onChange={draft.setForm}
            onRun={() => void draft.submit()} onPreset={(name) => void draft.submit(name)} />
        )}
        {screen === "results" && selected && (
          <div className="results-layout">
            <TabNav tabs={TABS} active={active.id} runId={selected.id}
              onChange={(view) => openRun(selected.id, view, "tab")} />
            <section className="result-view" ref={sectionHeading} tabIndex={-1} aria-label={active.label}>
              {active.inDetails && (
                <button className="workspace-back result-back" type="button" onClick={() => openRun(selected.id, "details", "section")}>
                  <WorkspaceIcon name="back" size={15} /> All details
                </button>
              )}
              <div key={`${selected.id}:${active.id}`}>
                {active.render(selected, (id) => openRun(selected.id, id, "section"))}
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
