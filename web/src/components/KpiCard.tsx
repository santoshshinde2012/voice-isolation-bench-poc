import type { Tone } from "../domain/types";

const TONE: Record<Tone, string> = {
  good: "bg-[#DCFCE7] text-[#166534]",
  bad: "bg-[#FEE2E2] text-[#991B1B]",
  flat: "bg-[#F1F5F9] text-[#475569]",
};

export function KpiCard({
  label,
  value,
  unit,
  delta,
  tone,
}: {
  label: string;
  value: string;
  unit: string;
  delta: string;
  tone: Tone;
}) {
  return (
    <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
      <div className="text-[12px] font-medium text-body">{label}</div>
      <div className="num mt-1 text-[22px] font-bold leading-none tracking-tight text-ink">
        {value}
        {unit ? <span className="ml-1 text-[12px] font-medium text-muted">{unit}</span> : null}
      </div>
      <div className={`mt-2 inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${TONE[tone]}`}>
        {delta}
      </div>
    </div>
  );
}
