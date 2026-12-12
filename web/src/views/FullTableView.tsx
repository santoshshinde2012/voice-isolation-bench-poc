import { DataTable, type Column } from "../components/DataTable";
import { SectionHead } from "../components/SectionHead";
import type { RunDocument, TableRow } from "../domain/types";

function num(key: keyof TableRow, header: string): Column<TableRow> {
  return { key, header, align: "right", minWidth: 72, render: (row) => row[key] || "—" };
}

const COLUMNS: Column<TableRow>[] = [
  {
    key: "rank",
    header: "Rank",
    minWidth: 56,
    render: (row) =>
      row.rank ? (
        <span className={`mono inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1.5 text-[12px] font-medium ${row.rank === "1" ? "bg-navy text-white" : "bg-surface text-ink"}`}>
          {row.rank}
        </span>
      ) : (
        "—"
      ),
  },
  { key: "label", header: "Option", minWidth: 160, render: (row) => <span className="font-semibold">{row.label}</span> },
  { key: "placement", header: "Placement", minWidth: 120, render: (row) => row.placementLabel },
  num("score", "Score"),
  num("werPct", "WER %"),
  num("bystanderPerMin", "Bystander words/min"),
  num("falseBargeInsPerMin", "False barge-ins/min"),
  num("falseTriggersPerMin", "False triggers/min"),
  num("missPct", "Missed %"),
  num("turnDelayMs", "Delay ms"),
  num("shortTurnDropPct", "Short turns dropped %"),
  num("onsetLossDb", "Onset loss dB"),
  num("hallucPerMin", "Silence words/min"),
  num("digitalSilencePct", "Digital silence %"),
  num("rtf", "RTF"),
  num("latencyMs", "Est. ms"),
  { key: "excluded", header: "Not ranked because", minWidth: 220, render: (row) => row.excludedReason || "—" },
];

export function FullTableView({ run }: { run: RunDocument }) {
  return (
    <section className="rounded-xl border border-line bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <SectionHead title="Every configuration" subtitle="Scroll sideways for the full metric set. Nothing is clipped." />
      <DataTable
        columns={COLUMNS}
        rows={run.rows}
        rowKey={(row) => `${row.option}-${row.placement}`}
        highlight={(row) => row.group === "recommended"}
      />
      {run.downloads.length ? (
        <div className="mt-3 flex flex-wrap gap-2">
          {run.downloads.map((item) => (
            <a
              key={item.name}
              href={item.url}
              className="rounded-full border border-line bg-surface px-3 py-1 text-[12px] font-medium text-navy"
            >
              {item.name}
            </a>
          ))}
        </div>
      ) : null}
    </section>
  );
}
