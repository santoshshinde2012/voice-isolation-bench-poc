import type { Level, RunDocument } from "../domain/types";

const BORDER: Record<Level, string> = {
  warn: "border-l-[#F59E0B]",
  info: "border-l-navy",
  ok: "border-l-[#16A34A]",
};

const PILL: Record<Level, string> = {
  warn: "bg-[#FEF3C7] text-[#92400E]",
  info: "bg-[#EFF6FF] text-navy",
  ok: "bg-[#DCFCE7] text-[#166534]",
};

export function FindingsView({ run }: { run: RunDocument }) {
  return (
    <div className="flex flex-col gap-3">
      <section className="flex flex-col gap-2">
        {run.findings.map((item) => (
          <article key={item.code} className={`rounded-xl border border-line border-l-[3px] bg-white px-3 py-2.5 ${BORDER[item.level]}`}>
            <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${PILL[item.level]}`}>{item.title}</span>
            <p className="mt-1.5 text-[13px] leading-snug text-[#334155]">{item.text}</p>
          </article>
        ))}
      </section>
      <section className="rounded-xl border border-line bg-white px-4 py-3">
        <h3 className="text-[15px] font-bold text-ink">Why this option</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] text-body">
          {run.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </section>
      <details className="rounded-xl border border-line bg-white px-4 py-3 text-[13px] text-body">
        <summary className="cursor-pointer font-semibold text-ink">Caveats</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {run.caveats.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}
