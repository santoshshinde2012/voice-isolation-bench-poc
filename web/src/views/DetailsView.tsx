import { useId } from "react";
import { TradeoffCharts } from "../charts/TradeoffCharts";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { transcriptCaveat } from "../domain/benchmarkEvidence";
import type { RunDocument } from "../domain/types";
import { workspaceHref } from "../domain/workspaceRoute";
import "./details-view.css";

const ANALYSIS_LINKS = [
  { id: "findings", label: "Evidence and limits" },
  { id: "table", label: "All configurations" },
  { id: "telephony", label: "Phone audio and voice detection" },
];

const DEPLOYMENT_LINKS = [
  { id: "architecture", label: "Audio routing" },
  { id: "cost", label: "Cost estimate" },
  { id: "readiness", label: "Deployment readiness" },
];

function DetailGroup({
  name, title, links, runId, onNavigate,
}: {
  name: string;
  title: string;
  links: ReadonlyArray<{ id: string; label: string }>;
  runId: string;
  onNavigate?: (id: string) => void;
}) {
  return (
    <details name={name}>
      <summary>{title}</summary>
      <ul>
        {links.map((item) => (
          <li key={item.id}>
            <a href={workspaceHref({ screen: "results", runId, view: item.id })}
              onClick={(event) => {
                if (!onNavigate || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                onNavigate(item.id);
              }}>
              {item.label} <WorkspaceIcon name="arrow" size={16} />
            </a>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function DetailsView({ run, onNavigate }: {
  run: RunDocument;
  onNavigate?: (id: string) => void;
}) {
  const id = useId();
  const groupName = `${id}-section`;
  const budget = run.budgetMs != null && run.budgetMs > 0 ? `${run.budgetMs} ms` : "No limit";

  return (
    <section className="result-stack result-details" aria-labelledby={id}>
      <h3 className="result-view-title" id={id}>Details</h3>
      <dl className="detail-context" aria-label="Evaluation settings">
        <div><dt>Ranking limit</dt><dd>{budget}</dd></div>
        <div><dt>8 kHz test</dt><dd>{run.telephonyCheck ? "Run" : "Off"}</dd></div>
      </dl>
      <TradeoffCharts points={run.points} voiceBudgetMs={run.voiceBudgetMs} rankingBudgetMs={run.budgetMs}
        pseudoWer={Boolean(transcriptCaveat(run))} />
      <div className="detail-groups">
        <DetailGroup name={groupName} title="Benchmark analysis" links={ANALYSIS_LINKS}
          runId={run.id} onNavigate={onNavigate} />
        <DetailGroup name={groupName} title="Deployment planning" links={DEPLOYMENT_LINKS}
          runId={run.id} onNavigate={onNavigate} />
      </div>
    </section>
  );
}
