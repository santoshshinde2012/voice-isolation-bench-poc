import { useState } from "react";
import { describeArtifact, DownloadTile, ResultDownloads } from "../components/ResultDownloads";
import { DEMO_ID } from "../domain/runSummary";
import type { DownloadLink, RunDocument } from "../domain/types";

const FILE_GROUPS = [
  { id: "report", title: "Report and charts" },
  { id: "pipeline", title: "Pipeline and integrations" },
  { id: "data", title: "Measurement data" },
  { id: "other", title: "Additional files" },
] as const;

function DownloadAudio({ run }: { run: RunDocument }) {
  const recordings = run.listen.filter((file) => file.players.some((player) => player.url));
  const [stem, setStem] = useState(recordings[0]?.stem ?? "");
  const recording = recordings.find((file) => file.stem === stem) ?? recordings[0];

  return (
    <section className="result-panel result-download-group" aria-labelledby="download-audio">
      <div className="result-download-heading">
        <h4 id="download-audio">Audio recordings</h4>
        {recordings.length > 1 && (
          <label className="result-recording-select">
            <span className="sr-only">Recording to download</span>
            <select className="result-inline-select" value={recording.stem}
              onChange={(event) => setStem(event.target.value)}>
              {recordings.map((file) => <option key={file.stem} value={file.stem}>{file.file}</option>)}
            </select>
          </label>
        )}
      </div>
      {recordings.length === 1 && <p className="result-recording-name">{recording.file}{run.id === DEMO_ID && " · Synthetic demo tones"}</p>}
      {recording ? (
        <ul className="result-downloads">
          {recording.players.flatMap((player) => player.url ? (
            <li key={player.option}>
              <DownloadTile item={{ name: `${recording.stem}-${player.option}.wav`, url: player.url }} title={player.label} />
            </li>
          ) : [])}
        </ul>
      ) : <p className="result-muted text-sm">No audio files were saved for this run.</p>}
    </section>
  );
}

function DownloadGroup({ id, title, items }: { id: string; title: string; items: DownloadLink[] }) {
  return (
    <section className="result-panel result-download-group" aria-labelledby={`download-${id}`}>
      <div className="result-download-heading"><h4 id={`download-${id}`}>{title}</h4></div>
      <ResultDownloads items={items} />
    </section>
  );
}

export function ExportsView({ run }: { run: RunDocument }) {
  const groups = FILE_GROUPS.map((group) => ({
    ...group,
    items: run.downloads.filter(({ name }) => describeArtifact(name).group === group.id),
  })).filter((group) => group.items.length > 0);

  const report = groups.find((group) => group.id === "report");

  return (
    <section className="result-stack" aria-labelledby="downloads">
      <h3 className="result-view-title" id="downloads">Downloads</h3>
      {!groups.length && <p className="result-muted text-sm">No reports or configuration files were saved for this run.</p>}
      <div className="result-download-grid">
        {report && <DownloadGroup {...report} />}
        <DownloadAudio key={run.id} run={run} />
        {groups.filter((group) => group.id !== "report").map((group) => <DownloadGroup key={group.id} {...group} />)}
      </div>
    </section>
  );
}
