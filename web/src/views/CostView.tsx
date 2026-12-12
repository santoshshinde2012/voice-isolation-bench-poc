import { KpiCard } from "../components/KpiCard";
import { DataTable, type Column } from "../components/DataTable";
import { SectionHead } from "../components/SectionHead";
import type { CostLine, RunDocument } from "../domain/types";

const KIND: Record<string, string> = {
  local: "bg-[#CCFBF1] text-[#115E59]",
  api: "bg-[#EFF6FF] text-navy",
  reference: "bg-[#F1F5F9] text-[#334155]",
};

const COLUMNS: Column<CostLine>[] = [
  { key: "name", header: "Option", render: (row) => <span className="font-semibold">{row.name}</span> },
  {
    key: "kind",
    header: "Kind",
    render: (row) => (
      <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${KIND[row.kind] ?? KIND.reference}`}>
        {row.kind}
      </span>
    ),
  },
  { key: "rtf", header: "RTF", align: "right", render: (row) => row.rtf || "—" },
  { key: "cores", header: "CPU cores at peak", align: "right", render: (row) => row.cores || "—" },
  { key: "usd", header: "USD / month", align: "right", render: (row) => row.usdPerMonth || "—" },
  { key: "note", header: "Basis", render: (row) => row.note },
];

export function CostView({ run }: { run: RunDocument }) {
  if (!run.costs.cards.length) {
    return <p className="rounded-xl border border-line bg-white p-4 text-[13px] text-body">{run.costs.footnote}</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-3 gap-2.5">
        {run.costs.cards.map((card, index) => (
          <KpiCard
            key={card.label}
            label={card.label}
            value={card.value}
            unit={card.unit}
            delta={card.note}
            tone={index === 2 ? "good" : "flat"}
          />
        ))}
      </div>
      <section className="rounded-xl border border-line bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <SectionHead
          title="Cost comparison"
          subtitle={`${run.monthlyHours.toLocaleString("en-US")} audio hours per month`}
        />
        <DataTable columns={COLUMNS} rows={run.costs.rows} rowKey={(row) => row.name} />
        <p className="mt-2 text-[12px] leading-snug text-muted">{run.costs.footnote}</p>
      </section>
    </div>
  );
}
