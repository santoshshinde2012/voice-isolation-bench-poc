import { useId, useState, type DragEvent, type ReactNode } from "react";
import { isRecording, validateRecordings } from "../domain/benchmarkDraft";
import type { Catalog, FormState } from "../domain/types";
import { KrispSelection } from "./KrispSelection";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./benchmark-setup.css";

function Field({ label, help, children }: { label: string; help?: string; children: ReactNode }) {
  return (
    <label className="bench-field">
      <span>{label}</span>
      {children}
      {help && <small>{help}</small>}
    </label>
  );
}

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
  const id = useId();
  const [dragging, setDragging] = useState(false);
  const inputError = validateRecordings(files, catalog.maxRecordings);
  const hasUploadError = files.length > 0 && inputError;
  const recordingCount = files.filter(isRecording).length;
  const referenceCount = files.length - recordingCount;
  const patch = (partial: Partial<FormState>) => onChange({ ...form, ...partial });

  function hasDraggedFiles(event: DragEvent) {
    return event.dataTransfer.types.includes("Files");
  }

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
          <section className="composer-recordings" aria-labelledby={`${id}-recordings`} data-dragging={dragging && !busy}
            onDragOver={(event) => {
              if (!hasDraggedFiles(event)) return;
              event.preventDefault();
              event.dataTransfer.dropEffect = busy ? "none" : "copy";
              if (!busy) setDragging(true);
            }}
            onDragLeave={(event) => {
              if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) {
                setDragging(false);
              }
            }}
            onDrop={(event) => {
              if (!hasDraggedFiles(event)) return;
              event.preventDefault();
              setDragging(false);
              if (!busy && event.dataTransfer.files.length) {
                onFiles([...files, ...Array.from(event.dataTransfer.files)]);
              }
            }}>
            <div className="composer-prompt">
              <span className="composer-audio-icon"><WorkspaceIcon name="audio" size={22} /></span>
              <div>
                <h3 id={`${id}-recordings`}>{dragging ? "Drop files to attach" : "Call recordings"}</h3>
                <p id={`${id}-formats`}>
                  Drop WAV, FLAC, OGG, or MP3 files. 40 MB total{catalog.maxRecordings != null && `, up to ${catalog.maxRecordings} recordings`}.
                </p>
              </div>
              <label className="bench-button composer-attach">
                <span aria-hidden="true">+</span>
                {files.length ? "Add files" : "Choose files"}
                <input type="file" multiple accept=".wav,.flac,.ogg,.mp3,.txt,.json" className="sr-only"
                  aria-describedby={`${id}-formats${hasUploadError ? ` ${id}-error` : ""}`}
                  onChange={(event) => {
                    onFiles([...files, ...Array.from(event.target.files ?? [])]);
                    event.target.value = "";
                  }} />
              </label>
            </div>
            {files.length > 0 && (
              <div className="composer-attachments">
                <p className="composer-attachment-count" role="status">
                  {recordingCount} {recordingCount === 1 ? "recording" : "recordings"}
                  {referenceCount > 0 && ` · ${referenceCount} reference ${referenceCount === 1 ? "file" : "files"}`}
                </p>
                <ul aria-label="Attached files">
                  {files.map((file, index) => (
                    <li key={`${file.name}:${index}`}>
                      <span title={file.name}>{file.name}</span>
                      <button type="button" aria-label={`Remove ${file.name}`}
                        onClick={() => onFiles(files.filter((_, position) => position !== index))}>
                        <span aria-hidden="true">×</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {hasUploadError && <p id={`${id}-error`} className="composer-error" role="alert">{inputError}</p>}
          </section>
          <div className="composer-configuration">
            <Field label="Call environment">
              <select value={form.scenario} onChange={(event) => patch({ scenario: event.target.value })}>
                {catalog.scenarios.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </Field>
            <KrispSelection status={catalog.krisp} value={form.krisp} busy={busy} onChange={(krisp) => patch({ krisp })} />
          </div>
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
                <p>Attach TXT transcripts and TXT or JSON speaker labels with matching filenames.</p>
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
          <ul className="composer-disclosure-body">
            {catalog.presets.map((preset) => (
              <li key={preset.name}>
                <button type="button" disabled={busy} onClick={() => onPreset(preset.name)}>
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
