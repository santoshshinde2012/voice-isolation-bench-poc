import { useState } from "react";
import { DataTable, type Column } from "../components/DataTable";
import { SectionHead } from "../components/SectionHead";
import type { RunDocument, TelephonyRow, VadRow, VadViewModel } from "../domain/types";

const TELEPHONY: Column<TelephonyRow>[] = [
  {
    key: "label",
    header: "Configuration",
    rowHeader: true,
    minWidth: 170,
    render: (row) => (
      <div className="grid gap-0.5">
        {row.label}
        <span className="result-muted text-xs font-normal">{row.placementLabel}</span>
      </div>
    ),
  },
  { key: "rank", header: "Rank", align: "right", render: (row) => row.rank || "—" },
  { key: "wer", header: "Word error (%)", align: "right", render: (row) => row.werPct || "—" },
  { key: "fbi", header: "False barge-ins / min", align: "right", render: (row) => row.falseBargeInsPerMin || "—" },
  { key: "by", header: "Bystander words / min", align: "right", render: (row) => row.bystanderPerMin || "—" },
  { key: "miss", header: "Missed speech (%)", align: "right", render: (row) => row.missPct || "—" },
  { key: "delay", header: "Turn delay (ms)", align: "right", render: (row) => row.turnDelayMs || "—" },
  { key: "score", header: "Score", align: "right", render: (row) => row.score || "—" },
];

const VAD: Column<VadRow>[] = [
  { key: "label", header: "Audio stream", rowHeader: true, minWidth: 145, render: (row) => row.label },
  { key: "threshold", header: "Threshold", align: "right", render: (row) => row.threshold || "—" },
  {
    key: "role",
    header: "Threshold result",
    render: (row) => (
      <div className="flex flex-wrap gap-1">
        {row.configured === "yes" && <span className="result-indicator">Configured</span>}
        {row.best === "yes" && <span className="result-indicator" data-tone="accent">Lowest cost</span>}
      </div>
    ),
  },
  { key: "miss", header: "Missed speech (%)", align: "right", render: (row) => row.missPct || "—" },
  { key: "fbi", header: "False barge-ins / min", align: "right", render: (row) => row.falseBargeInsPerMin || "—" },
  { key: "cost", header: "Sweep cost score", align: "right", render: (row) => row.cost || "—" },
];

function ThresholdSweep({ vad }: { vad: VadViewModel }) {
  const [stream, setStream] = useState("");
  const [fullSweep, setFullSweep] = useState(false);
  const streams = [...new Set(vad.rows.map((row) => row.label))];
  const streamRows = stream ? vad.rows.filter((row) => row.label === stream) : vad.rows;
  const highlights = streamRows.filter((row) => row.configured === "yes" || row.best === "yes");
  const canSummarize = highlights.length > 0 && highlights.length < streamRows.length;
  const rows = canSummarize && !fullSweep ? highlights : streamRows;
  return (
    <section className="result-panel" aria-labelledby="threshold-sweep">
      <SectionHead id="threshold-sweep" title="Voice detection thresholds" level={4} />
      {vad.rows.length > 0 && (
        <div className="result-toolbar">
          {streams.length > 1 && (
            <label>
              Audio stream
              <select value={stream} onChange={(event) => setStream(event.target.value)}>
                <option value="">All streams</option>
                {streams.map((label) => <option key={label} value={label}>{label}</option>)}
              </select>
            </label>
          )}
          {canSummarize && (
            <label>
              Thresholds
              <select value={fullSweep ? "all" : "summary"} onChange={(event) => setFullSweep(event.target.value === "all")}>
                <option value="summary">Configured and lowest cost</option>
                <option value="all">All thresholds</option>
              </select>
            </label>
          )}
        </div>
      )}
      <DataTable label="Voice activity detection threshold results" columns={VAD} rows={rows}
        rowKey={(row, index) => `${row.label}-${row.threshold}-${index}`} highlight={(row) => row.best === "yes"}
        emptyMessage="This run has no recorded threshold sweep." />
      {vad.rows.length > 0 && vad.intro && (
        <details className="result-secondary">
          <summary>How thresholds are scored</summary>
          <p className="result-muted text-sm">{vad.intro}</p>
        </details>
      )}
    </section>
  );
}

export function TelephonyVadView({ run }: { run: RunDocument }) {
  return (
    <div className="result-stack">
      <section className="result-panel" aria-labelledby="telephony-verdict">
        <SectionHead id="telephony-verdict" title={run.telephony.title || "8 kHz phone audio"} />
        {run.telephony.text && <p className="result-copy">{run.telephony.text}</p>}
        {run.telephony.enabled && (
          <div className="mt-4">
            <p className="result-muted mb-2 text-sm">8 kHz G.711 simulation</p>
            <DataTable label="8 kHz phone channel results" columns={TELEPHONY} rows={run.telephony.rows}
              rowKey={(row, index) => `${row.label}-${row.placementLabel}-${index}`}
              highlight={(row) => row.rank === "1"} emptyMessage="There are no saved 8 kHz measurements for this run." />
          </div>
        )}
      </section>
      <ThresholdSweep key={run.id} vad={run.vad} />
    </div>
  );
}
