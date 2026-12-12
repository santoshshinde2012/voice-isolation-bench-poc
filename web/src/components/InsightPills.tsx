import type { Level } from "../domain/types";

const LEVEL: Record<Level, string> = {
  warn: "bg-[#FEF3C7] text-[#92400E]",
  info: "bg-[#EFF6FF] text-navy",
  ok: "bg-[#DCFCE7] text-[#166534]",
};

export function InsightPills({
  pills,
}: {
  pills: { level: Level; title: string; text: string }[];
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {pills.map((pill) => (
        <span
          key={pill.title}
          title={pill.text}
          className={`rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${LEVEL[pill.level]}`}
        >
          {pill.title}
        </span>
      ))}
    </div>
  );
}
