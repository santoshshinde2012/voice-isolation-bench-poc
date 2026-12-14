import { useState } from "react";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import type { PlayerView } from "../domain/types";

export function RecordingPlayer({ player, stem, onPlay, preload = "metadata" }: {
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
