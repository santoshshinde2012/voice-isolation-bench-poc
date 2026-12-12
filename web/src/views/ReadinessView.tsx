import { DataTable, type Column } from "../components/DataTable";
import { ScorecardTable } from "../components/ScorecardTable";
import { SectionHead } from "../components/SectionHead";
import { StatusBadge } from "../components/StatusBadge";
import { LatencyChart } from "../charts/LatencyChart";
import type { CapacityRow, ComplianceRow, LatencyDetail, RunDocument } from "../domain/types";

const LATENCY: Column<LatencyDetail>[] = [
  { key: "label", header: "Deployment", render: (row) => <span className="font-semibold">{row.label}</span> },
  { key: "algo", header: "Frame + model ms", align: "right", render: (row) => row.algorithmicMs },
  { key: "compute", header: "Compute p95 ms", align: "right", render: (row) => row.computeP95Ms },
  { key: "net", header: "Network p95 ms", align: "right", render: (row) => row.networkP95Ms },
  { key: "p50", header: "Total p50 ms", align: "right", render: (row) => row.totalP50Ms },
  { key: "p95", header: "Total p95 ms", align: "right", render: (row) => row.totalP95Ms },
  { key: "share", header: "Share of budgets", render: (row) => row.share },
  { key: "verdict", header: "Verdict", render: (row) => <StatusBadge status={row.verdict} /> },
];

const CAPACITY: Column<CapacityRow>[] = [
  { key: "label", header: "Deployment", render: (row) => <span className="font-semibold">{row.label}</span> },
  { key: "rtf", header: "RTF p50", align: "right", render: (row) => row.rtfP50 },
  { key: "streams", header: "Streams / core", align: "right", render: (row) => row.streamsPerCore },
  { key: "minutes", header: "Minutes / month", align: "right", render: (row) => row.minutes },
  { key: "peak", header: "Peak streams", align: "right", render: (row) => row.peakStreams },
  { key: "cores", header: "vCPU at peak", align: "right", render: (row) => row.cores },
  { key: "usd", header: "USD / month", align: "right", render: (row) => row.usdPerMonth },
  { key: "basis", header: "Basis", render: (row) => row.basis },
];

export function ReadinessView({ run }: { run: RunDocument }) {
  return (
    <div className="flex flex-col gap-3">
      <section className="rounded-xl border border-line bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <SectionHead title="Latency budget" subtitle="Isolation stage, p95. Dashed lines: 300 ms and 500 ms." />
        <p className="mb-2 text-[13px] leading-snug text-body">{run.readinessHeadline}</p>
        <LatencyChart bars={run.latencyBars} />
      </section>
      {run.scorecards.length ? (
        <section className="rounded-xl border border-line bg-white px-3 py-3">
          <SectionHead title="Scorecard" subtitle={run.complianceNote} />
          <ScorecardTable cards={run.scorecards} />
        </section>
      ) : null}
      <section className="rounded-xl border border-line bg-white px-3 py-3">
        <SectionHead title="Latency detail" subtitle="Frame, compute, and network" />
        <DataTable columns={LATENCY} rows={run.latencyDetail} rowKey={(row) => row.label} />
      </section>
      <section className="rounded-xl border border-line bg-white px-3 py-3">
        <SectionHead title="Capacity and unit economics" subtitle="Estimates, not quotes" />
        <DataTable
          columns={CAPACITY}
          rows={run.capacity}
          rowKey={(row, index) => `${row.label}-${row.minutes}-${index}`}
        />
      </section>
      <ComplianceGate rows={run.complianceRows} />
      <details className="rounded-xl border border-line bg-white px-3 py-2 text-[13px] text-body">
        <summary className="cursor-pointer font-semibold text-ink">Assumptions and sources</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {run.assumptions.map((item) => (
            <li key={item}>{item}</li>
          ))}
          {run.sources.map((item) => (
            <li key={item}>
              <a className="text-navy underline" href={item} target="_blank" rel="noreferrer">
                {item}
              </a>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function ComplianceGate({ rows }: { rows: ComplianceRow[] }) {
  if (!rows.length) return null;
  const headers = rows[0]?.cells.map((cell) => cell.label) ?? [];
  return (
    <section className="rounded-xl border border-line bg-white px-3 py-3">
      <SectionHead title="Compliance and data residency" subtitle="Hover a badge for the reason" />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] border-separate border-spacing-0 text-[13px]">
          <thead>
            <tr>
              {["Deployment", ...headers].map((header) => (
                <th key={header} className="whitespace-nowrap border-b border-line bg-surface px-2.5 py-2 text-left text-[12px] font-semibold text-[#334155]">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <td className="border-b border-[#EEF2F6] px-2.5 py-2 font-semibold">{row.label}</td>
                {row.cells.map((cell) => (
                  <td key={cell.name} className="border-b border-[#EEF2F6] px-2.5 py-2">
                    <div className="flex flex-col items-start gap-1">
                      <StatusBadge status={cell.status} />
                      <span className="max-w-[180px] text-[11px] leading-snug text-muted">{cell.note}</span>
                    </div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
