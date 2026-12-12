import { useRef, useState } from "react";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import type { PlayerView, RunDocument } from "../domain/types";
import "./listen-view.css";

const TOKEN: Record<string, string> = {
  ok: "tok tok-ok",
  missing: "tok tok-missing",
  wrong: "tok tok-wrong",
  extra: "tok tok-extra",
  bystander: "tok tok-bystander",
  hallucination: "tok tok-hallucination",
};

const TOKEN_DESCRIPTION: Record<string, string> = {
  missing: "Dropped word",
  wrong: "Wrong word",
  extra: "Extra word",
  bystander: "Bystander word",
  hallucination: "Word in silence",
};

function RecordingPlayer({ player, stem, onPlay, preload = "metadata" }: {
  player: PlayerView;
  stem: string;
  onPlay: (audio: HTMLAudioElement) => void;
  preload?: "metadata" | "none";
}) {
  const [error, setError] = useState(false);
  const title = player.role === "raw" ? "Original audio" : player.label.replace(/ \(recommended\)$/i, "");
  return (
    <section className="bench-panel listen-player" data-role={player.role} data-recommended={player.recommended}>
      <div className="listen-player-heading">
        <div className="listen-player-icon"><WorkspaceIcon name="audio" size={19} /></div>
        <h4>{title}</h4>
        {player.recommended && <span className="listen-player-recommendation">Recommended</span>}
      </div>
      {player.url && !error
        ? <audio aria-label={`${title} player`} controls preload={preload} src={player.url}
            onError={() => setError(true)} onPlay={(event) => onPlay(event.currentTarget)} />
        : <p className="listen-audio-message" role={error ? "status" : undefined}>
          {error ? "Playback failed. Try downloading the file." : "Audio unavailable."}
        </p>}
      {player.url && (
        <a className="listen-download" href={player.url} download={`${stem}-${player.option}.wav`}
          aria-label={`Download ${title} as WAV`}>
          <WorkspaceIcon name="download" size={17} /> Download WAV
        </a>
      )}
    </section>
  );
}

export function ListenView({ run }: { run: RunDocument }) {
  const [index, setIndex] = useState(0);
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
    players.current?.querySelectorAll("audio").forEach((audio) => { if (audio !== playing) audio.pause(); });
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
      {file.players.length > 0 ? (
        <div className="listen-player-stack" ref={players} key={file.stem}>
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
      <section className="bench-panel listen-transcripts">
        <h3>Transcript comparison</h3>
        {file.diffs.length === 0
          ? <p className="text-body mt-1">No transcript comparison for this recording.</p>
          : <>
            <div className="listen-legend" aria-label="Transcript annotations" role="group">
              <span className="tok tok-missing">Dropped</span>
              <span className="tok tok-wrong">Wrong or extra</span>
              <span className="tok tok-bystander">Bystander</span>
              <span className="tok tok-hallucination">Words in silence</span>
            </div>
            <div className="listen-grid">
              {file.diffs.map((diff) => (
                <article key={diff.configId} className="listen-transcript">
                  <h4>{diff.label}</h4>
                  <p className="listen-transcript-tally">{diff.summary}</p>
                  <p className="listen-transcript-text">
                    {diff.tokens.map((token, position) => (
                      <span key={position} className={TOKEN[token.tag] ?? "tok tok-ok"}>
                        {TOKEN_DESCRIPTION[token.tag] && <span className="sr-only">{TOKEN_DESCRIPTION[token.tag]}{" "}</span>}
                        {token.text}{" "}
                      </span>
                    ))}
                  </p>
                </article>
              ))}
            </div>
          </>}
      </section>
    </div>
  );
}
