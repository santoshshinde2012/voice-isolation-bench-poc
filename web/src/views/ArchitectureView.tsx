import type { FlowStep, RunDocument } from "../domain/types";
import { describeArtifact, ResultDownloads } from "../components/ResultDownloads";
import { SectionHead } from "../components/SectionHead";

function Stage({ step }: { step: FlowStep }) {
  return (
    <div className="result-inset result-flow-stage" data-emphasis={step.emphasis ? true : undefined}>
      <h4>{step.title}</h4>
      <p className="result-muted text-sm">{step.receives}</p>
    </div>
  );
}

function AudioRouting({ steps }: { steps: FlowStep[] }) {
  const voice = steps.findIndex((step) => step.title === "Voice activity detection and barge-in");
  const transcript = steps.findIndex((step) => step.title === "Speech-to-text");
  if (!steps.length) return <p className="result-empty">This run has no saved routing stages.</p>;
  if (voice <= 0 || transcript !== voice + 1 || transcript === steps.length - 1) {
    return <div className="result-card-grid">{steps.map((step) => <Stage step={step} key={step.title} />)}</div>;
  }
  return (
    <div className="result-flow">
      <div>
        <p className="result-flow-label">Input</p>
        {steps.slice(0, voice).map((step) => <Stage step={step} key={step.title} />)}
      </div>
      <div>
        <p className="result-flow-label">Voice and transcript paths</p>
        {steps.slice(voice, transcript + 1).map((step) => <Stage step={step} key={step.title} />)}
      </div>
      <div>
        <p className="result-flow-label">Agent</p>
        {steps.slice(transcript + 1).map((step) => <Stage step={step} key={step.title} />)}
      </div>
    </div>
  );
}

export function ArchitectureView({ run }: { run: RunDocument }) {
  const plan = run.architecture;
  if (!plan) return (
    <div className="result-stack">
      <h3 className="result-view-title">Audio routing</h3>
      <p className="result-empty">This run has no recommended pipeline to configure.</p>
    </div>
  );

  const exports = run.downloads.filter((item) => plan.downloads.includes(item.name) &&
    ["pipeline", "other"].includes(describeArtifact(item.name).group));
  return (
    <div className="result-stack">
      <section className="result-panel" aria-labelledby="audio-routing">
        <SectionHead id="audio-routing" title="Audio routing"
          subtitle={run.hero ? `${run.hero.label} · ${run.hero.placementLabel}` : undefined} />
        <AudioRouting steps={plan.steps} />
      </section>
      {exports.length > 0 && (
        <section className="result-panel" aria-labelledby="pipeline-exports">
          <SectionHead id="pipeline-exports" title="Pipeline downloads" level={4} />
          <ResultDownloads items={exports} />
        </section>
      )}
      {(plan.settings.length > 0 || plan.notes.length > 0) && (
        <details className="result-panel result-disclosure">
          <summary>Pipeline settings and notes</summary>
          <div className="result-disclosure-content grid gap-4">
            {plan.settings.length > 0 && (
              <dl className="result-settings">
                {plan.settings.map((item) => (
                  <div key={item.label}>
                    <dt>{item.label}</dt>
                    <dd>{item.value}</dd>
                  </div>
                ))}
              </dl>
            )}
            {plan.notes.length > 0 && (
              <ul className="result-list">
                {plan.notes.map((note) => <li key={note}>{note}</li>)}
              </ul>
            )}
          </div>
        </details>
      )}
    </div>
  );
}
