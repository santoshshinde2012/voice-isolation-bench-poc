import { DataTable, type Column } from "../components/DataTable";
import { SectionHead } from "../components/SectionHead";
import type { CostLine, RunDocument } from "../domain/types";

const BILLING: Record<string, string> = {
  local: "Local compute",
  api: "Metered API",
  reference: "Price reference",
};

const COLUMNS: Column<CostLine>[] = [
  { key: "name", header: "Option", width: "20%", rowHeader: true, render: (row) => row.name },
  {
    key: "kind",
    header: "Billing model",
    width: "18%",
    render: (row) => (
      <span className="result-indicator" data-tone={row.kind === "local" ? "accent" : undefined}>
        {BILLING[row.kind] ?? row.kind}
      </span>
    ),
  },
  { key: "usd", header: "USD / month", width: "14%", align: "right", render: (row) => row.usdPerMonth || "—" },
  { key: "cores", header: "Peak vCPU", width: "13%", align: "right", render: (row) => row.cores || "—" },
  { key: "rtf", header: "Real-time factor", width: "12%", align: "right", render: (row) => row.rtf || "—" },
  { key: "note", header: "Basis", width: "23%", render: (row) => row.note },
];

export function CostView({ run }: { run: RunDocument }) {
  const { cards, rows, footnote } = run.costs;
  const volume = run.monthlyHours > 0 ? `${run.monthlyHours.toLocaleString()} audio hours / month` : undefined;
  return (
    <div className="result-stack">
      <section className="result-panel" aria-labelledby="cost-comparison">
        <SectionHead id="cost-comparison" title="Cost estimate" subtitle={!cards.length ? volume : undefined} />
        {cards.length > 0 && (
          <dl className="result-card-grid result-cost-cards">
            {cards.map((card) => (
              <div key={card.label} className="result-inset grid gap-1">
                <dt className="result-muted text-sm font-medium">{card.label}</dt>
                <dd className="result-cost-value">
                  {card.value} {card.unit && <span className="result-muted text-xs font-medium tracking-normal">{card.unit}</span>}
                </dd>
                {card.note && <dd className="result-muted text-xs">{card.note}</dd>}
              </div>
            ))}
          </dl>
        )}
        <DataTable label="Monthly isolation cost estimates" columns={COLUMNS} rows={rows}
          rowKey={(row) => row.name} highlight={(row) => row.name === run.hero?.label}
          layout="fit" emptyMessage={footnote || undefined} />
        {rows.length > 0 && footnote && (
          <details className="result-secondary">
            <summary>How costs are estimated</summary>
            <p className="result-muted text-sm">{footnote}</p>
          </details>
        )}
      </section>
    </div>
  );
}
