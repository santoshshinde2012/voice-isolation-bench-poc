import type { Scorecard } from "../domain/types";
import { StatusBadge } from "./StatusBadge";

export function ScorecardTable({ cards }: { cards: Scorecard[] }) {
  const dims = cards[0]?.dims.map((dim) => dim.name) ?? [];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] border-separate border-spacing-0 text-[13px]">
        <thead>
          <tr>
            {["Deployment", ...dims, "Overall"].map((header) => (
              <th
                key={header}
                className="whitespace-nowrap border-b border-line bg-surface px-2.5 py-2 text-left text-[12px] font-semibold text-[#334155]"
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cards.map((card) => (
            <tr key={card.deployment} className={card.recommended ? "bg-[#F5F9FF]" : undefined}>
              <td className="border-b border-[#EEF2F6] px-2.5 py-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold text-ink">{card.label}</span>
                  {card.recommended ? (
                    <span className="rounded-full border border-[#BFDBFE] bg-[#EFF6FF] px-2 py-0.5 text-[11px] font-semibold text-navy">
                      Best fit
                    </span>
                  ) : null}
                </div>
              </td>
              {card.dims.map((dim) => (
                <td key={dim.name} className="border-b border-[#EEF2F6] px-2.5 py-2 text-center">
                  <StatusBadge status={dim.status} title={dim.note} />
                </td>
              ))}
              <td className="border-b border-[#EEF2F6] px-2.5 py-2 text-center">
                <StatusBadge status={card.overall} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
