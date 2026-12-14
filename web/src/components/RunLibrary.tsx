import { useMemo, useState } from "react";
import { environmentLabel, filterEntries, libraryEntries } from "../domain/runSummary";
import type { NamedChoice, RunDocument, RunSummary } from "../domain/types";
import { FeaturedRun } from "../widgets/FeaturedRun";
import { MetricGrid } from "../widgets/MetricGrid";
import { Ranking } from "../widgets/Ranking";
import { RunRow } from "../widgets/RunRow";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./run-library.css";

export function RunLibrary({
  runs, scenarios, search, scenario, onSearch, onScenario, onOpen, featured,
}: {
  runs: RunSummary[];
  scenarios: NamedChoice[];
  search: string;
  scenario: string;
  onSearch: (query: string) => void;
  onScenario: (scenario: string) => void;
  onOpen: (id: string, view?: string) => void;
  featured?: RunDocument | null;
}) {
  const [oldestFirst, setOldestFirst] = useState(false);
  const entries = useMemo(() => libraryEntries(runs, scenarios), [runs, scenarios]);
  const environments = [...new Set([...runs.map((run) => run.scenario), scenario])]
    .filter(Boolean)
    .map((id) => ({ id, label: environmentLabel(id, scenarios) }))
    .sort((first, second) => first.label.localeCompare(second.label));
  const hasFilters = Boolean(search.trim() || scenario);
  const shown = filterEntries(entries, search, scenario, oldestFirst);
  const latest = entries[0];
  const sample = entries.length === 1 && latest.demo && featured && !hasFilters ? featured : null;
  const openFeatured = (view: string) => onOpen(latest.run.id, view);

  return (
    <div className="run-library">
      {latest && <FeaturedRun entry={latest} onNavigate={openFeatured}
        hasAudio={Boolean(featured?.listen.some((file) => file.players.some((player) => player.url)))} />}
      {sample ? <>
        <MetricGrid run={sample} onNavigate={openFeatured} />
        <Ranking run={sample} onNavigate={openFeatured} />
      </> : <section aria-labelledby="saved-title" className="saved-library">
        <div className="run-library-controls">
          <h3 id="saved-title">Saved benchmarks <span>{runs.length}</span></h3>
          {runs.length > 0 && <>
            <label className="run-library-search">
              <WorkspaceIcon name="search" size={17} />
              <span className="sr-only">Search saved benchmarks</span>
              <input type="search" value={search} onChange={(event) => onSearch(event.target.value)}
                placeholder="Search runs" />
            </label>
            {(environments.length > 1 || scenario) && (
              <label className="run-library-environment">
                <WorkspaceIcon name="filter" size={16} />
                <span className="sr-only">Filter by call environment</span>
                <select value={scenario} onChange={(event) => onScenario(event.target.value)}>
                  <option value="">All environments</option>
                  {environments.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
                </select>
                <WorkspaceIcon name="down" size={15} />
              </label>
            )}
          </>}
        </div>
        {hasFilters && <p className="run-library-count" role="status">{shown.length} of {runs.length} benchmarks</p>}
        {shown.length > 0 ? (
          <div className="run-library-list">
            <div className="run-library-columns">
              <span>Benchmark</span><span>Recommendation</span><span>Placement</span>
              <button type="button" aria-label={oldestFirst ? "Sort newest first" : "Sort oldest first"}
                data-ascending={oldestFirst} onClick={() => setOldestFirst(!oldestFirst)}>
                Created <WorkspaceIcon name="sort" size={14} />
              </button>
            </div>
            <ul>
              {shown.map((entry) => (
                <RunRow key={entry.run.id} entry={entry} onNavigate={(view) => onOpen(entry.run.id, view)} />
              ))}
            </ul>
          </div>
        ) : (
          <div className="run-library-empty">
            <WorkspaceIcon name={runs.length ? "search" : "library"} size={25} />
            <h3>{runs.length ? "No matching benchmarks" : "No saved benchmarks"}</h3>
            {runs.length > 0
              ? <button type="button" className="bench-button" onClick={() => { onSearch(""); onScenario(""); }}>Clear filters</button>
              : <p>Completed benchmarks will appear here.</p>}
          </div>
        )}
      </section>}
    </div>
  );
}
