import { SectionHead } from "../components/SectionHead";
import type { RunDocument } from "../domain/types";

export function FindingsView({ run }: { run: RunDocument }) {
  const cautions = run.findings.filter((item) => item.level === "warn");
  const observations = run.findings.filter((item) => item.level !== "warn");

  return (
    <section className="result-stack" aria-labelledby="findings-title">
      <h3 id="findings-title" className="result-view-title">Evidence and limits</h3>
      {run.reasons.length > 0 && (
        <section className="result-callout" aria-labelledby="findings-evidence">
          <SectionHead id="findings-evidence" title={run.hero ? "Why this ranked first" : "Benchmark findings"} level={4} />
          <ul className="result-list">
            {run.reasons.map((reason) => <li key={reason}>{reason}</li>)}
          </ul>
        </section>
      )}
      {cautions.length > 0 && (
        <section className="result-panel" aria-labelledby="findings-cautions">
          <SectionHead id="findings-cautions" title="Review before deployment" level={4} />
          <ul className="result-findings-list">
            {cautions.map((item) => (
              <li key={item.code}>
                <h5>{item.title}</h5>
                <p className="result-muted text-sm">{item.text}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {observations.length > 0 && (
        <section className="result-panel" aria-labelledby="run-findings">
          <SectionHead id="run-findings" title="Observations" level={4} />
          <div className="result-findings-list">
            {observations.map((item) => (
              <details key={item.code} className="result-secondary">
                <summary>{item.title}</summary>
                <p className="result-muted text-sm">{item.text}</p>
              </details>
            ))}
          </div>
        </section>
      )}
      {run.caveats.length > 0 && (
        <section className="result-panel" aria-labelledby="findings-caveats">
          <SectionHead id="findings-caveats" title="Run limits" level={4} />
          <ul className="result-list">
            {run.caveats.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </section>
      )}
      {!run.reasons.length && !run.findings.length && !run.caveats.length && (
        <p className="result-empty">This run has no saved findings.</p>
      )}
    </section>
  );
}
