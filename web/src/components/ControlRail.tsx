import type { ReactNode } from "react";
import type { Catalog, FormState, RunSummary } from "../domain/types";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-[12px] font-medium text-[#334155]">
      <span className="mb-1 block">{label}</span>
      {children}
    </label>
  );
}

const inputClass =
  "h-8 w-full rounded-lg border border-[#CBD5E1] bg-white px-2 text-[12.5px] text-ink";

export function ControlRail({
  catalog,
  runs,
  activeRunId,
  form,
  busy,
  fileCount,
  notice,
  onChange,
  onFiles,
  onRun,
  onPreset,
  onSelectRun,
}: {
  catalog: Catalog;
  runs: RunSummary[];
  activeRunId: string;
  form: FormState;
  busy: boolean;
  fileCount: number;
  notice: string | null;
  onChange: (form: FormState) => void;
  onFiles: (files: File[]) => void;
  onRun: () => void;
  onPreset: (name: string) => void;
  onSelectRun: (id: string) => void;
}) {
  const patch = (partial: Partial<FormState>) => onChange({ ...form, ...partial });
  return (
    <aside className="flex w-[300px] shrink-0 flex-col gap-3 overflow-y-auto border-r border-line bg-surface px-3 py-3">
      <section>
        <p className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.1em] text-muted">
          <span className="text-navy">01</span> · Quick samples
        </p>
        <div className="flex flex-col gap-1.5">
          {catalog.presets.map((preset) => (
            <button
              key={preset.name}
              type="button"
              title={preset.detail}
              disabled={busy}
              onClick={() => onPreset(preset.name)}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-left text-[13px] font-medium text-[#1E293B] hover:bg-[#F1F5F9] disabled:opacity-60"
            >
              {preset.label}
            </button>
          ))}
        </div>
      </section>
      <section className="flex flex-col gap-2">
        <p className="text-[11px] font-bold uppercase tracking-[0.1em] text-muted">
          <span className="text-navy">02</span> · Upload & budget
        </p>
        <label className="flex cursor-pointer flex-col justify-center rounded-lg border border-dashed border-[#CBD5E1] bg-white px-3 py-2 text-[12.5px] text-body">
          <span className="font-medium text-ink">{fileCount ? `${fileCount} file${fileCount === 1 ? "" : "s"} selected` : "Add audio files"}</span>
          <span className="text-[11px] text-muted">WAV, FLAC, MP3, or sidecars</span>
          <input
            type="file"
            multiple
            accept="audio/*,.wav,.flac,.ogg,.mp3,.txt,.json"
            className="sr-only"
            onChange={(event) => onFiles(Array.from(event.target.files ?? []))}
          />
        </label>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Budget (ms)">
            <input
              className={`${inputClass} num`}
              type="number"
              min={0}
              value={form.budgetMs}
              onChange={(event) => patch({ budgetMs: Number(event.target.value) })}
            />
          </Field>
          <Field label="Scenario">
            <select
              className={inputClass}
              value={form.scenario}
              onChange={(event) => patch({ scenario: event.target.value })}
            >
              {catalog.scenarios.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <label className="flex h-8 items-center gap-2 rounded-lg border border-[#CBD5E1] bg-white px-2 text-[12px] text-[#334155]">
            <input
              type="checkbox"
              checked={form.telephony}
              onChange={(event) => patch({ telephony: event.target.checked })}
            />
            8 kHz check
          </label>
          <Field label="Hours / month">
            <input
              className={`${inputClass} num`}
              type="number"
              min={0}
              value={form.monthlyHours}
              onChange={(event) => patch({ monthlyHours: Number(event.target.value) })}
            />
          </Field>
        </div>
        <div>
          <p className="mb-1 text-[12px] font-medium text-[#334155]">Compliance needs</p>
          <div className="flex flex-wrap gap-1">
            {catalog.compliance.map((item) => {
              const on = form.compliance.includes(item.id);
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() =>
                    patch({
                      compliance: on
                        ? form.compliance.filter((id) => id !== item.id)
                        : [...form.compliance, item.id],
                    })
                  }
                  className={`rounded-full border px-2 py-1 text-left text-[11.5px] font-medium leading-snug ${
                    on
                      ? "border-[#BFDBFE] bg-[#EFF6FF] text-navy"
                      : "border-[#CBD5E1] bg-white text-[#334155]"
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>
        <Field label="Agent network">
          <select
            className={inputClass}
            value={form.network}
            title={catalog.networks.find((item) => item.id === form.network)?.label}
            onChange={(event) => patch({ network: event.target.value })}
          >
            {catalog.networks.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </Field>
        <details className="text-[12px] text-body">
          <summary className="cursor-pointer font-medium text-[#334155]">Reference transcripts</summary>
          <textarea
            value={form.transcripts}
            onChange={(event) => patch({ transcripts: event.target.value })}
            rows={3}
            placeholder="call.wav: hello there"
            className="mt-1 w-full rounded-lg border border-[#CBD5E1] bg-white px-2 py-1 text-[12px]"
          />
        </details>
        <button
          type="button"
          disabled={busy}
          onClick={onRun}
          className="h-10 rounded-lg bg-navy text-[14px] font-semibold text-white shadow-[0_1px_2px_rgba(15,63,125,0.25),0_4px_12px_rgba(15,63,125,0.18)] hover:bg-navy-deep disabled:opacity-60"
        >
          {busy ? "Running picker…" : "Run Picker"}
        </button>
        {notice ? <p className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-2 py-1.5 text-[12px] leading-snug text-[#92400E]">{notice}</p> : null}
      </section>
      <section>
        <p className="mb-1.5 text-[11px] font-bold uppercase tracking-[0.1em] text-muted">
          <span className="text-navy">03</span> · Saved runs
        </p>
        <label className="block text-[12px] font-medium text-[#334155]">
          <span className="mb-1 block">Open a saved run</span>
          <select
            className={inputClass}
            value={activeRunId}
            onChange={(event) => onSelectRun(event.target.value)}
          >
            {runs.map((item) => (
              <option key={item.id} value={item.id}>
                {item.recommendedLabel ? `${item.id} · ${item.recommendedLabel}` : item.id}
              </option>
            ))}
          </select>
        </label>
      </section>
    </aside>
  );
}
