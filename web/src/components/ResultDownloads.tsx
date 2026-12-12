import type { DownloadLink } from "../domain/types";
import { WorkspaceIcon } from "./WorkspaceIcon";
import "./result-views.css";

type ArtifactGroup = "report" | "data" | "pipeline" | "other";

interface Artifact {
  group: ArtifactGroup;
  title: string;
}

const ARTIFACTS: Record<string, Artifact> = {
  "report.md": { group: "report", title: "Benchmark report" },
  "tradeoff.png": { group: "report", title: "Trade-off chart" },
  "enterprise.png": { group: "report", title: "Readiness chart" },
  "summary.csv": { group: "data", title: "Configuration metrics" },
  "per_file.csv": { group: "data", title: "Recording metrics" },
  "costs.csv": { group: "data", title: "Cost estimates" },
  "telephony_summary.csv": { group: "data", title: "Phone audio results" },
  "vad_sweep.csv": { group: "data", title: "Voice detection thresholds" },
  "enterprise_latency.csv": { group: "data", title: "Deployment latency" },
  "enterprise_capacity.csv": { group: "data", title: "Deployment capacity" },
  "enterprise_compliance.csv": { group: "data", title: "Compliance evidence" },
  "pipeline.yaml": { group: "pipeline", title: "Pipeline settings" },
  "pipeline.json": { group: "pipeline", title: "Pipeline settings" },
  "pipeline_example.py": { group: "pipeline", title: "Python pipeline example" },
  "livekit_agent.py": { group: "pipeline", title: "LiveKit agent" },
  "pipecat_pipeline.py": { group: "pipeline", title: "Pipecat pipeline" },
};

export function describeArtifact(name: string): Artifact {
  if (Object.hasOwn(ARTIFACTS, name)) return ARTIFACTS[name];
  return { group: "other", title: name };
}

export function DownloadTile({ item, title }: { item: DownloadLink; title: string }) {
  const extension = /\.([a-z0-9]{1,5})$/i.exec(item.name)?.[1]?.toUpperCase();
  return (
    <a className="result-download" href={item.url} download={item.name}
      title={item.name} aria-label={`Download ${title}${title !== item.name && extension ? ` (${extension})` : ""}`}>
      <strong>{title}</strong>
      {extension && <span className="result-download-format" aria-hidden="true">{extension}</span>}
      <span className="result-download-action"><WorkspaceIcon name="download" size={17} /></span>
    </a>
  );
}

export function ResultDownloads({ items }: { items: DownloadLink[] }) {
  return (
    <ul className="result-downloads">
      {items.map((item) => (
        <li key={item.name}><DownloadTile item={item} title={describeArtifact(item.name).title} /></li>
      ))}
    </ul>
  );
}
