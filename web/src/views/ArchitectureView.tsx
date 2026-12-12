import type { RunDocument } from "../domain/types";
import { SectionHead } from "../components/SectionHead";

export function ArchitectureView({ run }: { run: RunDocument }) {
  const plan = run.architecture;
  if (!plan) {
    return <p className="rounded-xl border border-line bg-white p-4 text-[13px] text-body">No pipeline plan for this run.</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <section className="rounded-xl border border-line bg-white px-3 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <SectionHead title="Audio routing" subtitle="Caller to agent, left to right" />
        <div className="grid grid-cols-[1fr_16px_1fr_16px_1fr_16px_1fr_16px_1fr] items-stretch gap-1">
          {plan.steps.map((step, index) => (
            <div key={step.title} className="contents">
              <div
                className={`flex min-h-[108px] flex-col rounded-xl border px-2.5 py-2 ${
                  step.emphasis ? "border-navy bg-[#F5F9FF]" : "border-line bg-surface"
                }`}
              >
                <span className="text-[10px] font-bold uppercase tracking-[0.08em] text-navy">Step {index + 1}</span>
                <span className="mt-1 text-[13px] font-semibold leading-snug text-ink">{step.title}</span>
                <span className="mt-auto pt-2 text-[11px] leading-snug text-body">{step.receives}</span>
              </div>
              {index < plan.steps.length - 1 ? (
                <div className="flex items-center justify-center text-[16px] font-semibold text-navy" aria-hidden="true">
                  →
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </section>
      <section className="rounded-xl border border-line bg-white px-3 py-3">
        <SectionHead title="Pipeline settings" subtitle="Tuned for the recommended configuration" />
        <div className="grid grid-cols-3 gap-2">
          {plan.settings.map((item) => (
            <div
              key={item.label}
              className={`rounded-lg border border-line bg-surface px-3 py-2 ${item.value.length > 48 ? "col-span-3" : ""}`}
            >
              <div className="text-[11px] font-medium text-muted">{item.label}</div>
              <div className="mt-0.5 text-[13px] font-semibold leading-snug text-ink">{item.value}</div>
            </div>
          ))}
        </div>
        {plan.notes.length ? (
          <>
            <h4 className="mb-1 mt-3 text-[13px] font-semibold text-ink">Why these settings</h4>
            <ul className="list-disc space-y-1 pl-5 text-[13px] text-body">
              {plan.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </>
        ) : null}
        {plan.downloads.length ? (
          <p className="mt-3 text-[12px] text-muted">
            Engineer-ready files are in Downloads: {plan.downloads.join(", ")}.
          </p>
        ) : null}
      </section>
    </div>
  );
}
