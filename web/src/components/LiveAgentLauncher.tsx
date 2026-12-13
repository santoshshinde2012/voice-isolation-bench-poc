import { useEffect, useState } from "react";
import { readLiveAgentStatus, type LiveAgentMode, type LiveAgentStatus } from "../data/liveAgentStatus";
import { BrowserVoiceCall, VoiceStage } from "./BrowserVoiceCall";
import { DemoCallPanel } from "./DemoCallPanel";
import "./live-agent-launcher.css";

const MODE_DETAILS: Record<LiveAgentMode, { label: string; description: string }> = {
  raw: { label: "Raw audio", description: "Original microphone audio for voice detection and transcription." },
  isolated: { label: "Krisp isolation", description: "Krisp filters microphone audio before voice detection and transcription." },
  split: { label: "Krisp split path", description: "Krisp filters voice detection. Transcription uses original audio." },
};

function RunnerSetup() {
  return (
    <details className="live-agent-setup">
      <summary>Local runner setup</summary>
      <p>Run <code>make live-agent-setup</code>, add your provider keys to <code>.env</code>, then start a mode.</p>
      <dl>
        <div><dt>Raw audio</dt><dd><code>make live-agent</code></dd></div>
        <div><dt>Krisp isolation</dt><dd><code>make live-agent MODE=isolated</code></dd></div>
        <div><dt>Krisp split path</dt><dd><code>make live-agent MODE=split</code></dd></div>
      </dl>
    </details>
  );
}

export function LiveAgentLauncher({ isStatic, onFinished }: {
  isStatic: boolean;
  onFinished: (id: string) => void;
}) {
  const [status, setStatus] = useState<LiveAgentStatus | null>(null);
  const [mode, setMode] = useState<LiveAgentMode>("isolated");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (isStatic) return;
    const controller = new AbortController();
    void readLiveAgentStatus(controller.signal).then(
      (response) => { if (!controller.signal.aborted) setStatus(response); },
      () => {
        if (!controller.signal.aborted) {
          setStatus({ destinations: [], message: "Could not check the local live agent." });
        }
      },
    );
    return () => controller.abort();
  }, [isStatic, attempt]);

  return (
    <div className="live-test-stack">
      <LiveAgentControls isStatic={isStatic} status={status} mode={mode}
        onModeChange={setMode} onFinished={onFinished} onRetry={() => {
          setStatus(null);
          setAttempt((previous) => previous + 1);
        }} />
      {!isStatic && <DemoCallPanel onFinished={onFinished} />}
    </div>
  );
}

export function LiveAgentControls({ isStatic, status, mode, onModeChange, onRetry, onFinished }: {
  isStatic: boolean;
  status: LiveAgentStatus | null;
  mode: LiveAgentMode;
  onModeChange: (mode: LiveAgentMode) => void;
  onRetry: () => void;
  onFinished: (id: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  if (isStatic) {
    return (
      <section className="live-agent-launcher">
        <VoiceStage state="offline" title="Local workspace required"
          description="Live testing is available in the local workspace." />
      </section>
    );
  }
  if (!status) {
    return <div className="live-agent-launcher"><VoiceStage state="starting" title="Checking the local agent…" /></div>;
  }

  const active = status.destinations.find((destination) => destination.mode === mode) ?? status.destinations[0];
  if (!active) {
    return (
      <section className="live-agent-launcher">
        <VoiceStage state="offline" title="Voice agent is offline"
          description={status.message || "Start the local runner for a microphone call, or play the $0 demo call below."}>
          <div className="voice-stage-action">
            <button className="bench-button bench-primary" type="button" onClick={onRetry}>Check again</button>
          </div>
        </VoiceStage>
        <RunnerSetup />
      </section>
    );
  }
  const details = MODE_DETAILS[active.mode];
  return (
    <section className="live-agent-launcher">
      <BrowserVoiceCall mode={active.mode} onActive={setBusy} onFinished={onFinished} />
      <div className="live-agent-routing">
        <div className="live-agent-routing-copy">
          <p id="live-routing-label">Audio routing</p>
          <p id="live-routing-description">{details.description}</p>
        </div>
        {status.destinations.length > 1 ? (
          <div className="bench-field">
            <select aria-labelledby="live-routing-label" aria-describedby="live-routing-description"
              value={active.mode} disabled={busy} onChange={(event) => {
                const selected = status.destinations.find((destination) => destination.mode === event.target.value);
                if (selected) onModeChange(selected.mode);
              }}>
              {status.destinations.map((destination) => (
                <option value={destination.mode} key={destination.mode}>{MODE_DETAILS[destination.mode].label}</option>
              ))}
            </select>
          </div>
        ) : <p className="live-agent-mode">{details.label}</p>}
      </div>
    </section>
  );
}
