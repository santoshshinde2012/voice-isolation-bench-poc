import type { MouseEvent } from "react";
import type { NamedChoice, RunSummary } from "../domain/types";
import { workspaceHref } from "../domain/workspaceRoute";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./run-library.css";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" });

function createdLabel(value: string) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormat.format(date);
}

function environmentLabel(id: string, names: ReadonlyMap<string, string>) {
  if (id === "any") return "General";
  const label = names.get(id) ?? id.replaceAll("_", " ");
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function RunLibrary({
  runs, scenarios, search, scenario, onSearch, onScenario, onOpen,
}: {
  runs: RunSummary[];
  scenarios: NamedChoice[];
  search: string;
  scenario: string;
  onSearch: (query: string) => void;
  onScenario: (scenario: string) => void;
  onOpen: (id: string, view?: string) => void;
}) {
  const names = new Map(scenarios.map((item) => [item.id, item.label]));
  const environments = [...new Set([...runs.map((run) => run.scenario), ...(scenario ? [scenario] : [])])]
    .filter(Boolean)
    .map((id) => ({ id, label: environmentLabel(id, names) }))
    .sort((first, second) => first.label.localeCompare(second.label));
  const queries = search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const hasFilters = Boolean(queries.length || scenario);
  const shown = runs.map((run) => {
    const demo = run.id === "enterprise-demo";
    const environment = environmentLabel(run.scenario, names);
    const title = demo ? "Krisp voice isolation demo"
      : run.scenario === "any" ? "General benchmark" : environment || "Benchmark";
    const date = createdLabel(run.created);
    const recordings = `${run.fileCount} ${run.fileCount === 1 ? "recording" : "recordings"}`;
    const searchText = [title, environment, names.get(run.scenario), recordings, run.id, run.headline, run.recommendedLabel,
      run.recommendedPlacement, run.created, date, demo ? "sample" : ""].join(" ").toLowerCase();
    return { run, demo, title, date, recordings, searchText };
  }).filter(({ run, searchText }) => (
    (!scenario || run.scenario === scenario) && queries.every((query) => searchText.includes(query))
  ));

  function follow(event: MouseEvent<HTMLAnchorElement>, id: string, view: string) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onOpen(id, view);
  }

  return (
    <section className="run-library" aria-label="Saved benchmarks">
      {runs.length > 0 && (
        <div className="run-library-controls">
          <label className="run-library-search">
            <WorkspaceIcon name="search" size={17} />
            <span className="sr-only">Search saved benchmarks</span>
            <input type="search" value={search} onChange={(event) => onSearch(event.target.value)}
              placeholder="Search saved benchmarks" />
          </label>
          {(environments.length > 1 || scenario) && (
            <label className="run-library-environment">
              <span className="sr-only">Filter by call environment</span>
              <select value={scenario} onChange={(event) => onScenario(event.target.value)}>
                <option value="">All environments</option>
                {environments.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
              </select>
            </label>
          )}
        </div>
      )}
      {hasFilters && <p className="run-library-count" role="status">{shown.length} of {runs.length} benchmarks</p>}
      {shown.length > 0 ? (
        <ul className="run-library-list">
          {shown.map(({ run, demo, title, date, recordings }) => (
            <li className="run-library-row" key={run.id}>
              <a className="run-library-open" href={workspaceHref({ screen: "results", runId: run.id, view: "overview" })}
                onClick={(event) => follow(event, run.id, "overview")}>
                <span className="run-library-icon"><WorkspaceIcon name="audio" size={18} /></span>
                <div className="run-library-item">
                  <h3>{title}</h3>
                  <p>
                    <span>{recordings}</span>
                    {!demo && run.recommendedLabel && (
                      <span><span className="sr-only">Recommended </span>{run.recommendedLabel}</span>
                    )}
                  </p>
                </div>
                {date && <time dateTime={run.created}>{date}</time>}
              </a>
              <a className="run-library-download" href={workspaceHref({ screen: "results", runId: run.id, view: "downloads" })}
                aria-label={`Downloads for ${title}${date ? `, ${date}` : ""}`} title="Downloads"
                onClick={(event) => follow(event, run.id, "downloads")}>
                <WorkspaceIcon name="download" size={17} /> <span>Downloads</span>
              </a>
            </li>
          ))}
        </ul>
      ) : (
        <div className="run-library-empty">
          <h3>{runs.length ? "No matching benchmarks" : "No saved benchmarks"}</h3>
          {runs.length > 0
            ? <button type="button" className="bench-button" onClick={() => { onSearch(""); onScenario(""); }}>Clear filters</button>
            : <p>Completed benchmarks will appear here.</p>}
        </div>
      )}
    </section>
  );
}
