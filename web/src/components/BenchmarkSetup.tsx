import { validateRecordings } from "../domain/benchmarkDraft";
import type { Catalog, FormState } from "../domain/types";
import { BenchmarkSettings, Field } from "../widgets/BenchmarkSettings";
import { RecordingInput } from "../widgets/RecordingInput";
import { KrispSelection } from "./KrispSelection";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./benchmark-setup.css";

export function BenchmarkSetup({
  catalog, form, busy, files, onChange, onFiles, onRun, onPreset,
}: {
  catalog: Catalog;
  form: FormState;
  busy: boolean;
  files: File[];
  onChange: (form: FormState) => void;
  onFiles: (files: File[]) => void;
  onRun: () => void;
  onPreset: (name: string) => void;
}) {
  const inputError = validateRecordings(files, catalog.maxRecordings);
  const patch = (partial: Partial<FormState>) => onChange({ ...form, ...partial });

  return (
    <div className="benchmark-setup">
      <form className="composer-form" onSubmit={(event) => {
        event.preventDefault();
        if (!inputError && !busy) onRun();
      }} onInvalidCapture={(event) => {
        const disclosure = (event.target as HTMLElement).closest("details");
        if (disclosure) disclosure.open = true;
      }}>
        <fieldset className="composer-fieldset composer-surface" disabled={busy}>
          <RecordingInput files={files} onFiles={onFiles} maxRecordings={catalog.maxRecordings}
            busy={busy} inputError={inputError} />
          <div className="composer-configuration">
            <Field label="Call environment">
              <select value={form.scenario} onChange={(event) => patch({ scenario: event.target.value })}>
                {catalog.scenarios.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </Field>
            <KrispSelection status={catalog.krisp} value={form.krisp} busy={busy} onChange={(krisp) => patch({ krisp })} />
          </div>
          <BenchmarkSettings catalog={catalog} form={form} patch={patch} />
          <footer className="composer-toolbar">
            <button className="bench-button bench-primary composer-submit" type="submit" disabled={Boolean(inputError)}>
              {busy ? "Running benchmark…" : "Run benchmark"} {!busy && <WorkspaceIcon name="arrow" size={16} />}
            </button>
          </footer>
        </fieldset>
      </form>
      {catalog.presets.length > 0 && (
        <details className="composer-disclosure composer-presets">
          <summary>Use sample recordings <span className="composer-chevron" aria-hidden="true" /></summary>
          <p className="composer-preset-note">
            Select a set to run it with its saved settings. {form.krisp === "live"
              ? "Live Krisp is enabled and may use API credits."
              : form.krisp === "off" ? "Krisp is off." : "Krisp will use existing output only."}
          </p>
          <ul className="composer-disclosure-body">
            {catalog.presets.map((preset) => (
              <li key={preset.name}>
                <button type="button" disabled={busy} aria-label={`Run ${preset.label}`} onClick={() => onPreset(preset.name)}>
                  <span><strong>{preset.label}</strong><small>{preset.detail}</small></span>
                  <WorkspaceIcon name="arrow" size={16} />
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
