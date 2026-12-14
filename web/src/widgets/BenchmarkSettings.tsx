import { useId, type ReactNode } from "react";
import type { Catalog, FormState } from "../domain/types";

export function Field({ label, help, children }: { label: string; help?: string; children: ReactNode }) {
  return (
    <label className="bench-field">
      <span>{label}</span>
      {children}
      {help && <small>{help}</small>}
    </label>
  );
}

export function BenchmarkSettings({ catalog, form, patch }: {
  catalog: Catalog;
  form: FormState;
  patch: (partial: Partial<FormState>) => void;
}) {
  const id = useId();
  return (
    <details className="composer-disclosure composer-advanced">
      <summary>Advanced settings <span className="composer-chevron" aria-hidden="true" /></summary>
      <div className="composer-disclosure-body">
        <section className="composer-settings-group" aria-labelledby={`${id}-evaluation`}>
          <h3 id={`${id}-evaluation`}>Evaluation</h3>
          <div className="composer-fields">
            <Field label="Latency limit (ms)" help="Caps added latency in rankings. Use 0 for no limit.">
              <input type="number" min={0} step="any" defaultValue={form.budgetMs} required
                onChange={(event) => { if (Number.isFinite(event.target.valueAsNumber)) patch({ budgetMs: event.target.valueAsNumber }); }} />
            </Field>
            <label className="composer-check">
              <input type="checkbox" checked={form.telephony} onChange={(event) => patch({ telephony: event.target.checked })} />
              <span>Simulate 8 kHz phone audio</span>
            </label>
          </div>
        </section>
        <section className="composer-settings-group" aria-labelledby={`${id}-references`}>
          <h3 id={`${id}-references`}>Reference files</h3>
          <p>For <code>call.wav</code>, add <code>call.txt</code> for the transcript and <code>call.labels.txt</code> or <code>call.segments.json</code> for speaker labels.</p>
          <Field label="Paste transcripts" help="One filename and transcript per line.">
            <textarea rows={3} value={form.transcripts} placeholder="call.wav: Hello, how can I help?"
              onChange={(event) => patch({ transcripts: event.target.value })} />
          </Field>
        </section>
        <section className="composer-settings-group" aria-labelledby={`${id}-deployment`}>
          <h3 id={`${id}-deployment`}>Deployment</h3>
          <div className="composer-fields">
            <Field label="Monthly audio hours" help="Use 0 to skip volume estimates.">
              <input type="number" min={0} step="any" required defaultValue={form.monthlyHours}
                onChange={(event) => { if (Number.isFinite(event.target.valueAsNumber)) patch({ monthlyHours: event.target.valueAsNumber }); }} />
            </Field>
            <Field label="Voice agent hosting">
              <select value={form.network} onChange={(event) => patch({ network: event.target.value })}>
                {catalog.networks.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </Field>
          </div>
          <fieldset className="composer-compliance">
            <legend>Compliance requirements</legend>
            {catalog.compliance.map((item) => (
              <label key={item.id}>
                <input type="checkbox" checked={form.compliance.includes(item.id)} onChange={(event) => patch({
                  compliance: event.target.checked
                    ? [...form.compliance, item.id]
                    : form.compliance.filter((value) => value !== item.id),
                })} />
                {item.label}
              </label>
            ))}
          </fieldset>
        </section>
      </div>
    </details>
  );
}
