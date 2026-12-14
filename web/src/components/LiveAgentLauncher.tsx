import { useState } from "react";
import { readLiveAgentStatus, type LiveAgentMode, type LiveAgentStatus } from "../data/liveAgentStatus";
import { useCallLoad } from "../hooks/useCallLoad";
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

type ActiveCall = "demo" | "microphone" | null;

export function LiveAgentLauncher({ isStatic, onFinished }: {
  isStatic: boolean;
  onFinished: (id: string) => void;
}) {
  if (isStatic) {
    return (
      <section className="live-agent-launcher">
        <VoiceStage state="offline" title="Local workspace required"
          description="Live testing is available in the local workspace." />
      </section>
    );
  }
  return <LocalLiveTests onFinished={onFinished} />;
}

function LocalLiveTests({ onFinished }: { onFinished: (id: string) => void }) {
  const { value, loading, error, refresh } = useCallLoad(readLiveAgentStatus);
  const [mode, setMode] = useState<LiveAgentMode>("isolated");
  const [activeCall, setActiveCall] = useState<ActiveCall>(null);
  const status = error ? { destinations: [], message: "Could not check the local live agent." } : value;

  return (
    <div className="live-test-stack">
      <LiveAgentControls status={status} refreshing={loading} mode={mode} onModeChange={setMode}
        activeCall={activeCall} onActive={(busy) => setActiveCall(busy ? "microphone" : null)}
        onFinished={onFinished} onRetry={refresh} />
      <DemoCallPanel blocked={activeCall === "microphone"} onActive={(busy) => setActiveCall(busy ? "demo" : null)}
        onFinished={onFinished} />
    </div>
  );
}

export function LiveAgentControls({ status, refreshing = false, mode, onModeChange, onRetry, onFinished, activeCall, onActive }: {
  status: LiveAgentStatus | null;
  refreshing?: boolean;
  mode: LiveAgentMode;
  onModeChange: (mode: LiveAgentMode) => void;
  onRetry: () => void;
  onFinished: (id: string) => void;
  activeCall: ActiveCall;
  onActive: (active: boolean) => void;
}) {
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
            <button className="bench-button bench-primary" type="button" disabled={refreshing || !!activeCall} onClick={onRetry}>
              {refreshing ? "Checking…" : "Check again"}
            </button>
          </div>
        </VoiceStage>
        <RunnerSetup />
      </section>
    );
  }
  const details = MODE_DETAILS[active.mode];
  return (
    <fieldset className="live-agent-launcher" aria-label="Microphone call" disabled={refreshing}>
      <BrowserVoiceCall mode={active.mode} blocked={activeCall === "demo"} onActive={onActive} onFinished={onFinished} />
      <div className="live-agent-routing">
        <div className="live-agent-routing-copy">
          <p id="live-routing-label">Audio routing</p>
          <p id="live-routing-description">{details.description}</p>
        </div>
        <div className="live-agent-route-actions">
          {status.destinations.length > 1 ? (
            <div className="bench-field">
              <select aria-labelledby="live-routing-label" aria-describedby="live-routing-description"
                value={active.mode} disabled={activeCall === "microphone"} onChange={(event) => {
                  const selected = status.destinations.find((destination) => destination.mode === event.target.value);
                  if (selected) onModeChange(selected.mode);
                }}>
                {status.destinations.map((destination) => (
                  <option value={destination.mode} key={destination.mode}>{MODE_DETAILS[destination.mode].label}</option>
                ))}
              </select>
            </div>
          ) : <p className="live-agent-mode">{details.label}</p>}
          <button className="bench-button" type="button" disabled={!!activeCall}
            onClick={() => {
              // Keep the visible route selected if a preferred worker just came online.
              onModeChange(active.mode);
              onRetry();
            }}>
            {refreshing ? "Checking…" : "Refresh routes"}
          </button>
          <span className="sr-only" role="status">
            {refreshing ? "Checking available routes" : status.destinations.length === 1
              ? "One audio route available" : `${status.destinations.length} audio routes available`}
          </span>
        </div>
      </div>
    </fieldset>
  );
}
