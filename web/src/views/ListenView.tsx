import { useRef, useState } from "react";
import { DEMO_ID } from "../domain/runSummary";
import type { RunDocument } from "../domain/types";
import { RecordingPlayer } from "../widgets/RecordingPlayer";
import { TranscriptComparison } from "../widgets/TranscriptComparison";
import "./listen-view.css";

export function ListenView({ run }: { run: RunDocument }) {
  const [index, setIndex] = useState(0);
  const [sync, setSync] = useState(false);
  const players = useRef<HTMLDivElement>(null);
  const file = run.listen[index];
  if (!file) {
    return <section className="bench-panel">
      <h3 className="type-section">Listening comparison</h3>
      <p className="text-body mt-1">No saved recordings.</p>
    </section>;
  }

  const mainPlayers = file.players.filter((player) => player.role === "raw" || player.recommended);
  const comparisonPlayers = mainPlayers.length === 2 ? mainPlayers : file.players;
  const otherPlayers = mainPlayers.length === 2
    ? file.players.filter((player) => player.role !== "raw" && !player.recommended)
    : [];

  function pauseOtherPlayers(playing: HTMLAudioElement) {
    players.current?.querySelectorAll("audio").forEach((audio) => {
      if (audio === playing || audio.paused) return;
      if (sync && (!Number.isFinite(playing.duration) || audio.currentTime < playing.duration)) playing.currentTime = audio.currentTime;
      audio.pause();
    });
  }

  return (
    <div className="listen-view">
      <header className="listen-header">
        <div>
          <h3>Listening comparison</h3>
          {run.listen.length === 1 && <p>{file.file}</p>}
        </div>
        {run.listen.length > 1 && (
          <label className="bench-field">
            <span>Recording</span>
            <select value={index} onChange={(event) => setIndex(Number(event.target.value))}>
              {run.listen.map((item, position) => <option key={item.stem} value={position}>{item.file}</option>)}
            </select>
          </label>
        )}
      </header>
      {run.id === DEMO_ID && (
        <p className="listen-sample-note">The demo uses synthetic tones. The sample transcripts illustrate speech errors separately.</p>
      )}
      {file.players.length > 0 ? (
        <div className="listen-player-stack" ref={players} key={file.stem}>
          {file.players.filter((player) => player.url).length > 1 && (
            <label className="listen-sync">
              <input type="checkbox" checked={sync} onChange={(event) => setSync(event.target.checked)} />
              Keep the same position when switching during playback
            </label>
          )}
          <div className="listen-grid">
            {comparisonPlayers.map((player) => <RecordingPlayer key={player.option} player={player} stem={file.stem} onPlay={pauseOtherPlayers} />)}
          </div>
          {otherPlayers.length > 0 && (
            <details className="listen-alternatives" onToggle={(event) => {
              if (!event.currentTarget.open) event.currentTarget.querySelectorAll("audio").forEach((audio) => audio.pause());
            }}>
              <summary>Other audio versions</summary>
              <div className="listen-grid">
                {otherPlayers.map((player) => <RecordingPlayer key={player.option} player={player} stem={file.stem} onPlay={pauseOtherPlayers} preload="none" />)}
              </div>
            </details>
          )}
        </div>
      ) : <p className="bench-panel text-body">No saved audio for this recording.</p>}
      <TranscriptComparison diffs={file.diffs} points={run.points} />
    </div>
  );
}
