import { useEffect, useRef, useState } from "react";
import type { BenchmarkDataSource } from "./data/BenchmarkDataSource";
import { availableKrispMode, newBenchmarkDraft } from "./domain/benchmarkDraft";
import type { Catalog, FormState, RunDocument, RunSummary } from "./domain/types";
import { readWorkspaceRoute, workspaceHref, type WorkspaceRoute } from "./domain/workspaceRoute";
import { AppHeader } from "./components/AppHeader";
import { BenchmarkSetup } from "./components/BenchmarkSetup";
import { KrispNotice } from "./components/KrispNotice";
import { LiveAgentLauncher } from "./components/LiveAgentLauncher";
import { RunLibrary } from "./components/RunLibrary";
import { WorkspaceIcon } from "./components/WorkspaceIcon";
import { TabNav } from "./components/TabNav";
import { CallsView } from "./views/CallsView";
import { TABS } from "./views/registry";

const OVERVIEW = TABS[0].id;

function toSummary(document: RunDocument): RunSummary {
  return {
    id: document.id,
    created: document.created,
    headline: document.headline,
    scenario: document.scenario,
    fileCount: document.fileCount,
    recommendedLabel: document.hero?.label ?? "",
    recommendedPlacement: document.hero?.placementLabel ?? "",
    score: document.hero?.score ?? null,
  };
}

function describeError(error: unknown) {
  return error instanceof Error ? error.message : "An unexpected error occurred. Try again.";
}

export function App({ source }: { source: BenchmarkDataSource }) {
  const mainHeading = useRef<HTMLHeadingElement>(null);
  const sectionHeading = useRef<HTMLDivElement>(null);
  const routeSearch = useRef(location.search);
  const targetFocus = useRef<"page" | "section" | null>(null);
  const [route, setRoute] = useState(() => readWorkspaceRoute(location.search));
  const [railExpanded, setRailExpanded] = useState(() => window.matchMedia("(min-width: 1080px)").matches);
  const [sequence, setSequence] = useState(0);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [run, setRun] = useState<RunDocument | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [search, setSearch] = useState("");
  const [scenarioFilter, setScenarioFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [scoring, setScoring] = useState(false);
  const [scoreError, setScoreError] = useState<string | null>(null);
  const [startupError, setStartupError] = useState<string | null>(null);
  const [lookupError, setLookupError] = useState<{ id: string; message: string } | null>(null);

  const screen = route.screen === "setup" && source.mode === "static" ? "library" : route.screen;
  const requestedId = route.screen === "results" ? route.runId : null;
  const callId = route.screen === "calls" ? route.callId : undefined;
  const benchmarkScreen = screen !== "calls" && screen !== "live-test";
  const selectedRun = requestedId && run?.id === requestedId ? run : null;
  const savedRunId = run?.id;
  const resultError = !selectedRun && lookupError?.id === requestedId ? lookupError.message : null;
  const active = TABS.find((item) => route.screen === "results" && item.id === route.view) ?? TABS[0];

  useEffect(() => {
    function restoreRoute() {
      if (routeSearch.current === location.search) return;
      routeSearch.current = location.search;
      targetFocus.current = "page";
      setRoute(readWorkspaceRoute(location.search));
    }
    window.addEventListener("popstate", restoreRoute);
    return () => window.removeEventListener("popstate", restoreRoute);
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const [choices, history] = await Promise.allSettled([source.catalog(), source.listRuns()]);
      if (cancelled) return;
      const problems = [];
      if (choices.status === "fulfilled") {
        setCatalog(choices.value);
        setForm((current) => {
          if (!current) return newBenchmarkDraft(choices.value);
          if (current.krisp !== "off" && current.krisp !== availableKrispMode(choices.value.krisp)) {
            return { ...current, krisp: "off" };
          }
          return current;
        });
      } else {
        problems.push(describeError(choices.reason));
      }
      if (history.status === "fulfilled") {
        setRuns((current) => {
          const known = new Set(history.value.map((item) => item.id));
          return [...current.filter((item) => !known.has(item.id)), ...history.value];
        });
      } else {
        problems.push(describeError(history.reason));
      }
      setStartupError(problems.length ? problems.join(" ") : null);
      setLoading(false);
    })();
    return () => { cancelled = true; };
  }, [source, sequence]);

  useEffect(() => {
    if (!requestedId || requestedId === savedRunId) return;
    let cancelled = false;
    void source.getRun(requestedId).then(
      (document) => { if (!cancelled) setRun(document); },
      (err: unknown) => { if (!cancelled) setLookupError({ id: requestedId, message: describeError(err) }); },
    );
    return () => { cancelled = true; };
  }, [source, requestedId, savedRunId, sequence]);

  useEffect(() => {
    if (targetFocus.current === "page") mainHeading.current?.focus({ preventScroll: true });
    if (targetFocus.current === "section") sectionHeading.current?.focus();
    targetFocus.current = null;
  }, [route]);

  function navigate(next: WorkspaceRoute, focus: "page" | "section" = "page") {
    const href = workspaceHref(next);
    if (href === location.pathname + location.search) return;
    if (next.screen === "results" && next.runId !== requestedId) setLookupError(null);
    targetFocus.current = focus;
    window.history.pushState(null, "", href);
    routeSearch.current = location.search;
    setRoute(next);
    if (focus === "page") window.scrollTo(0, 0);
  }

  function selectTab(view: string, focusSection = false) {
    if (!selectedRun || view === active.id) return;
    const next: WorkspaceRoute = { screen: "results", runId: selectedRun.id, view };
    if (focusSection) {
      navigate(next, "section");
    } else {
      window.history.pushState(null, "", workspaceHref(next));
      routeSearch.current = location.search;
      setRoute(next);
      window.scrollTo(0, 0);
    }
  }

  async function score(action: () => Promise<RunDocument>, uploaded = false) {
    if (scoring) return;
    setScoring(true);
    setScoreError(null);
    try {
      const document = await action();
      setRuns((current) => [toSummary(document), ...current.filter((item) => item.id !== document.id)]);
      if (uploaded) {
        setFiles([]);
        setForm((current) => current && { ...current, transcripts: "" });
      }
      if (readWorkspaceRoute(location.search).screen === "setup") {
        setRun(document);
        navigate({ screen: "results", runId: document.id, view: OVERVIEW });
      }
    } catch (err) {
      setScoreError(describeError(err));
    } finally {
      setScoring(false);
    }
  }

  function retry() {
    setLoading(true);
    setLookupError(null);
    setSequence((value) => value + 1);
  }

  const demo = selectedRun?.id === "enterprise-demo" || source.mode === "static";
  const scenario = selectedRun &&
    (catalog?.scenarios.find((item) => item.id === selectedRun.scenario)?.label ?? selectedRun.scenario.replaceAll("_", " "));
  const opening = screen === "results" && !selectedRun && !resultError;

  return (
    <div className="workspace" data-rail-expanded={railExpanded}>
      <AppHeader route={route} canStart={source.mode === "live" && Boolean(catalog && form)}
        showLocalTools={source.mode === "live"}
        busy={scoring} expanded={railExpanded}
        onToggle={() => setRailExpanded((value) => !value)} onNavigate={navigate} />
      <main className="workspace-main" data-screen={screen} id="main-content" tabIndex={-1}>
        <div className="workspace-intro">
          <div className="workspace-title">
            {screen === "results" && (
              <button className="workspace-back" type="button" onClick={() => navigate({ screen: "library" })}>
                <WorkspaceIcon name="back" size={16} /> Benchmarks
              </button>
            )}
            {screen === "calls" && callId && (
              <button className="workspace-back" type="button" onClick={() => navigate({ screen: "calls" })}>
                <WorkspaceIcon name="back" size={16} /> Calls
              </button>
            )}
            <h2 ref={mainHeading} tabIndex={-1}>
              {screen === "library" ? "Benchmarks"
                : screen === "setup" ? "New benchmark"
                : screen === "live-test" ? "Live test"
                : screen === "calls" ? (callId ? "Call details" : "Calls")
                : scenario ? `${scenario} benchmark` : "Benchmark results"}
            </h2>
            {selectedRun && (
              <dl className="run-context">
                <div><dt className="sr-only">Recording count</dt><dd>{selectedRun.fileCount} {selectedRun.fileCount === 1 ? "recording" : "recordings"}</dd></div>
                {(demo || (selectedRun.krisp && selectedRun.krisp.mode !== "not_included")) && (
                  <div><dt className="sr-only">Krisp</dt><dd>{demo ? "Saved Krisp demo" : <>Krisp <KrispNotice run={selectedRun} /></>}</dd></div>
                )}
              </dl>
            )}
          </div>
          {screen === "library" && source.mode === "live" && catalog && form && (
            <button className="bench-button bench-primary" type="button" disabled={scoring}
              onClick={() => navigate({ screen: "setup" })}>
              <WorkspaceIcon name="plus" size={17} /> New benchmark
            </button>
          )}
        </div>
        {benchmarkScreen && startupError && (
          <div className="workspace-message workspace-error" role="alert">
            <span>{startupError}</span>
            <button type="button" className="bench-button" disabled={loading || scoring} onClick={retry}>Reload workspace</button>
          </div>
        )}
        {(resultError || (screen === "setup" && scoreError)) && (
          <div className="workspace-message workspace-error" role="alert">
            <strong>{resultError ? "Could not open this benchmark." : "Could not complete the benchmark."}</strong>
            <span>{resultError || scoreError}</span>
            {resultError && <button className="bench-button" type="button" onClick={retry}>Try again</button>}
          </div>
        )}
        {benchmarkScreen && (loading || opening || (screen === "setup" && scoring)) && (
          <div className="workspace-message" role="status">
            <span className="bench-spinner" aria-hidden="true" />
            <div>
              <strong>{screen === "setup" && scoring ? "Benchmark in progress" : opening ? "Opening benchmark" : "Loading workspace"}</strong>
              {screen === "setup" && scoring && <p>Results will open when the benchmark finishes.</p>}
            </div>
          </div>
        )}
        {screen === "library" && !loading && (
          <RunLibrary runs={runs} scenarios={catalog?.scenarios ?? []} search={search} scenario={scenarioFilter}
            onSearch={setSearch} onScenario={setScenarioFilter}
            onOpen={(runId, view = OVERVIEW) => navigate({ screen: "results", runId, view })} />
        )}
        {screen === "live-test" && <LiveAgentLauncher isStatic={source.mode === "static"}
          onFinished={(id) => navigate({ screen: "calls", callId: id })} />}
        {screen === "calls" && (
          <CallsView isStatic={source.mode === "static"} callId={callId}
            onStartLiveTest={() => navigate({ screen: "live-test" })}
            onOpen={(id) => navigate({ screen: "calls", callId: id })} />
        )}
        {screen === "setup" && catalog && form && (
          <BenchmarkSetup catalog={catalog} form={form} busy={loading || scoring} files={files}
            onFiles={setFiles} onChange={setForm}
            onRun={() => void score(() => source.runUploads({ files, form }), true)}
            onPreset={(name) => void score(() => source.runPreset(name, form.krisp))} />
        )}
        {selectedRun && (
          <div className="results-layout">
            <TabNav tabs={TABS} active={active.id} runId={selectedRun.id} onChange={selectTab} />
            <div className="result-view" ref={sectionHeading} tabIndex={-1} aria-label={active.label}>
              {active.inDetails && (
                <button className="workspace-back result-back" type="button" onClick={() => selectTab("details", true)}>
                  <WorkspaceIcon name="back" size={15} /> All details
                </button>
              )}
              <div key={`${selectedRun.id}:${active.id}`}>
                {active.render(selectedRun, (id) => selectTab(id, true))}
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
