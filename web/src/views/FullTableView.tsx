import { useState } from "react";
import { DataTable, type Column } from "../components/DataTable";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { transcriptCaveat } from "../domain/benchmarkEvidence";
import type { RunDocument, TableRow } from "../domain/types";

function metric(key: keyof TableRow, header: string): Column<TableRow> {
  return { key, header, align: "right", render: (row) => row[key] || "—" };
}

const CONFIGURATION: Column<TableRow> = {
  key: "configuration",
  header: "Configuration",
  rowHeader: true,
  sticky: true,
  minWidth: 182,
  render: (row) => (
    <div className="grid justify-items-start gap-0.5">
      <span>{row.label}</span>
      <span className="result-muted text-xs font-normal">{row.placementLabel}</span>
      {(row.option === "raw" || row.group === "recommended") && <div className="mt-0.5 flex flex-wrap gap-1">
        {row.option === "raw" && <span className="result-indicator">Baseline</span>}
        {row.group === "recommended" && <span className="result-indicator" data-tone="accent">Recommended</span>}
      </div>}
    </div>
  ),
};

const RANK = metric("rank", "Rank");
const SCORE = metric("score", "Score");
const WORD_ERROR = metric("werPct", "Word error (%)");
const FALSE_INTERRUPTIONS = metric("falseBargeInsPerMin", "False barge-ins / min");
const BYSTANDER_WORDS = metric("bystanderPerMin", "Bystander words / min");
const LATENCY = metric("latencyMs", "Added latency (ms)");

const TRANSCRIPT = [
  WORD_ERROR,
  BYSTANDER_WORDS,
  metric("hallucPerMin", "Words in silence / min"),
  metric("digitalSilencePct", "Digital silence (%)"),
];

const TURNS = [
  FALSE_INTERRUPTIONS,
  metric("falseTriggersPerMin", "False triggers / min"),
  metric("missPct", "Missed speech (%)"),
  metric("turnDelayMs", "Turn delay (ms)"),
  metric("shortTurnDropPct", "Short turns dropped (%)"),
  metric("onsetLossDb", "Onset loss (dB)"),
];

const EXCLUSION: Column<TableRow> = {
  key: "excluded",
  header: "Reason for exclusion",
  minWidth: 220,
  render: (row) => row.excludedReason || "—",
};

const METRICS = {
  summary: [SCORE, WORD_ERROR, FALSE_INTERRUPTIONS, BYSTANDER_WORDS, LATENCY],
  transcript: TRANSCRIPT,
  turns: TURNS,
  all: [SCORE, ...TRANSCRIPT, ...TURNS, metric("rtf", "Real-time factor"), LATENCY],
};

export function FullTableView({ run }: { run: RunDocument }) {
  const [metrics, setMetrics] = useState<keyof typeof METRICS>("summary");
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const search = query.trim().toLowerCase();
  const rows = run.rows.filter((row) => {
    const match = `${row.label} ${row.placementLabel}`.toLowerCase().includes(search);
    return match && (
      !status ||
      (status === "ranked" && row.group !== "excluded") ||
      (status === "excluded" && row.group === "excluded")
    );
  });
  const pseudo = transcriptCaveat(run);
  const csv = run.downloads.find((item) => item.name === "summary.csv");
  const columns = [
    CONFIGURATION,
    RANK,
    ...METRICS[metrics].map((column) => pseudo && column.key === "werPct" ? { ...column, header: "Pseudo-WER (%)" } : column),
    ...(rows.some((row) => row.group === "excluded") ? [EXCLUSION] : []),
  ];
  return (
    <div className="result-stack">
      <section className="result-panel" aria-labelledby="configuration-comparison">
        <header className="result-compare-heading">
          <h3 className="result-view-title" id="configuration-comparison">Compare configurations</h3>
          {csv && (
            <a className="result-inline-action" href={csv.url} download={csv.name}>
              <WorkspaceIcon name="download" size={16} /> Download CSV
            </a>
          )}
        </header>
        {run.rows.length > 0 && (
          <>
            <div className="result-toolbar">
              <label>
                Configuration
                <input type="search" value={query} placeholder="Option or placement"
                  onChange={(event) => setQuery(event.target.value)} />
              </label>
              <label>
                Metrics
                <select value={metrics} onChange={(event) => setMetrics(event.target.value as keyof typeof METRICS)}>
                  <option value="summary">Decision metrics</option>
                  <option value="transcript">Transcription quality</option>
                  <option value="turns">Voice activity and interruptions</option>
                  <option value="all">All measurements</option>
                </select>
              </label>
              <label>
                Ranking
                <select value={status} onChange={(event) => setStatus(event.target.value)}>
                  <option value="">Any rank</option>
                  <option value="ranked">Ranked</option>
                  <option value="excluded">Excluded</option>
                </select>
              </label>
            </div>
            <p className="result-muted mb-2 text-xs" role="status">{rows.length} of {run.rows.length} configurations</p>
          </>
        )}
        {pseudo && <p className="evidence-note mb-3">{pseudo}</p>}
        <DataTable label="Configuration benchmark results" columns={columns}
          rows={rows} rowKey={(row) => `${row.option}-${row.placement}`}
          highlight={(row) => row.group === "recommended"}
          emptyMessage={run.rows.length ? "No configurations match these filters." : "This run has no saved configuration measurements."} />
      </section>
    </div>
  );
}
