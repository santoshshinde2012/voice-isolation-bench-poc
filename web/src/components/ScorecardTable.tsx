import type { Scorecard } from "../domain/types";
import { DataTable, type Column } from "./DataTable";
import { StatusBadge } from "./StatusBadge";

export function ScorecardTable({ cards, showEvidence = false }: {
  cards: Scorecard[];
  showEvidence?: boolean;
}) {
  const dimensions = [...new Set(cards.flatMap((card) => card.dims.map((dim) => dim.name)))];
  const columns: Column<Scorecard>[] = [
    {
      key: "deployment",
      header: "Deployment",
      rowHeader: true,
      minWidth: 160,
      render: (card) => (
        <div className="grid justify-items-start gap-1">
          <span>{card.label}</span>
          {card.recommended && <span className="result-indicator" data-tone="accent">Best fit</span>}
        </div>
      ),
    },
    {
      key: "overall",
      header: "Overall",
      render: (card) => <StatusBadge status={card.overall} />,
    },
    ...dimensions.map((name): Column<Scorecard> => ({
      key: name,
      header: name,
      render: (card) => {
        const dim = card.dims.find((item) => item.name === name);
        if (!dim) return <StatusBadge status="not measured" />;
        if (showEvidence && dim.note) {
          return (
            <details className="result-evidence">
              <summary aria-label={`${card.label} · ${name} · ${dim.status}`}>
                <StatusBadge status={dim.status} />
              </summary>
              <p>{dim.note}</p>
            </details>
          );
        }
        return <StatusBadge status={dim.status} title={dim.note} />;
      },
    })),
  ];
  return <DataTable label="Deployment readiness scorecard" columns={columns} rows={cards}
    rowKey={(card) => card.deployment} highlight={(card) => card.recommended} />;
}
