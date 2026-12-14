import { DataTable, type Column } from "../components/DataTable";
import { ScorecardTable } from "../components/ScorecardTable";
import { SectionHead } from "../components/SectionHead";
import { StatusBadge } from "../components/StatusBadge";
import { LatencyChart } from "../charts/LatencyChart";
import type { CapacityRow, ComplianceRow, LatencyDetail, RunDocument } from "../domain/types";

const LATENCY: Column<LatencyDetail>[] = [
  { key: "label", header: "Deployment", width: "19%", rowHeader: true, render: (row) => row.label },
  { key: "p95", header: "Total p95 (ms)", width: "11%", align: "right", render: (row) => row.totalP95Ms || "—" },
  { key: "p50", header: "Total p50 (ms)", width: "11%", align: "right", render: (row) => row.totalP50Ms || "—" },
  { key: "algo", header: "Frame + model", width: "11%", align: "right", render: (row) => row.algorithmicMs || "—" },
  { key: "compute", header: "Compute p95", width: "11%", align: "right", render: (row) => row.computeP95Ms || "—" },
  { key: "net", header: "Network p95", width: "11%", align: "right", render: (row) => row.networkP95Ms || "—" },
  { key: "share", header: "Share of budgets", width: "14%", render: (row) => row.share || "—" },
  { key: "verdict", header: "Verdict", width: "7.5rem", render: (row) => <StatusBadge status={row.verdict} /> },
];

const CAPACITY: Column<CapacityRow>[] = [
  { key: "label", header: "Deployment", width: "17%", rowHeader: true, render: (row) => row.label },
  { key: "usd", header: "USD / month", width: "11%", align: "right", render: (row) => row.usdPerMonth || "—" },
  { key: "cores", header: "vCPU", width: "8%", align: "right", render: (row) => row.cores || "—" },
  { key: "peak", header: "Peak streams", width: "10%", align: "right", render: (row) => row.peakStreams || "—" },
  { key: "streams", header: "Streams / core", width: "11%", align: "right", render: (row) => row.streamsPerCore || "—" },
  { key: "minutes", header: "Audio min / month", width: "12%", align: "right", render: (row) => row.minutes || "—" },
  { key: "rtf", header: "RTF p50", width: "9%", align: "right", render: (row) => row.rtfP50 || "—" },
  { key: "basis", header: "Basis", width: "22%", render: (row) => row.basis },
];

export function ReadinessView({ run }: { run: RunDocument }) {
  const hasLatency = run.latencyBars.length > 0 || run.latencyDetail.length > 0;
  return (
    <div className="result-stack">
      <section className="result-callout" aria-labelledby="deployment-fit">
        <SectionHead id="deployment-fit" title="Deployment readiness" />
        <p className="result-copy">{run.readinessHeadline || "This run has no deployment assessment."}</p>
        {run.complianceNote && (
          <details className="result-secondary">
            <summary>Network and requirements</summary>
            <p className="result-muted text-sm">{run.complianceNote}</p>
          </details>
        )}
      </section>
      {run.scorecards.length > 0 && (
        <section className="result-panel" aria-labelledby="readiness-scorecard">
          <SectionHead id="readiness-scorecard" title="Deployment scorecard" level={4} />
          <ScorecardTable cards={run.scorecards} showEvidence />
        </section>
      )}
      {hasLatency && (
        <section className="result-panel" aria-labelledby="readiness-latency">
          <SectionHead id="readiness-latency" title="Added latency by deployment (p95)" level={4} />
          {run.latencyBars.length > 0 && <LatencyChart bars={run.latencyBars} voiceBudgetMs={run.voiceBudgetMs} />}
          {run.latencyDetail.length > 0 && (
            <details className="result-secondary mt-3">
              <summary>Latency breakdown</summary>
              <DataTable label="Detailed deployment latency (milliseconds)" columns={LATENCY}
                rows={run.latencyDetail} rowKey={(row) => row.label} layout="fit" />
            </details>
          )}
        </section>
      )}
      <ComplianceGate rows={run.complianceRows} />
      {run.capacity.length > 0 && (
        <details className="result-panel result-disclosure">
          <summary>Capacity and operating cost</summary>
          <div className="result-disclosure-content">
            <DataTable label="Estimated deployment capacity" columns={CAPACITY} rows={run.capacity}
              rowKey={(row, index) => `${row.label}-${row.minutes}-${index}`} layout="fit" />
          </div>
        </details>
      )}
      {(run.assumptions.length > 0 || run.sources.length > 0) && (
        <details className="result-panel result-disclosure">
          <summary>Assumptions and sources</summary>
          <div className="result-disclosure-content grid gap-3">
            {run.assumptions.length > 0 && (
              <ul className="result-list">
                {run.assumptions.map((item) => <li key={item}>{item}</li>)}
              </ul>
            )}
            {run.sources.length > 0 && (
              <ul className="result-list">
                {run.sources.map((item) => (
                  <li key={item}>
                    <a className="result-source" href={item} target="_blank" rel="noreferrer">{item}</a>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </details>
      )}
    </div>
  );
}

function ComplianceGate({ rows }: { rows: ComplianceRow[] }) {
  if (!rows.length) return null;
  const requirements = new Map(rows.flatMap((row) => row.cells.map((cell) => [cell.name, cell.label] as const)));
  const columns: Column<ComplianceRow>[] = [
    { key: "deployment", header: "Deployment", minWidth: 150, rowHeader: true, render: (row) => row.label },
    ...Array.from(requirements, ([name, label]): Column<ComplianceRow> => ({
      key: name,
      header: label,
      minWidth: 166,
      render: (row) => {
        const cell = row.cells.find((item) => item.name === name);
        if (!cell) return <StatusBadge status="not measured" />;
        return (
          <div className="grid justify-items-start gap-1.5">
            <StatusBadge status={cell.status} />
            {cell.note && <span className="result-muted text-xs">{cell.note}</span>}
          </div>
        );
      },
    })),
  ];
  return (
    <details className="result-panel result-disclosure">
      <summary>Compliance and data residency</summary>
      <div className="result-disclosure-content">
        <DataTable label="Deployment compliance requirements" columns={columns} rows={rows} rowKey={(row) => row.label} />
      </div>
    </details>
  );
}
