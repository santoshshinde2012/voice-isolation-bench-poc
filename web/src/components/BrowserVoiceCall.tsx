import { useEffect, useRef, useState, type ReactNode } from "react";
import { openBrowserCall, type BrowserCall } from "../data/browserCall";
import type { LiveAgentMode } from "../data/liveAgentStatus";
import { WorkspaceIcon } from "./WorkspaceIcon";

interface Attempt {
  controller: AbortController;
  call?: BrowserCall;
  ending: boolean;
}

export function VoiceStage({ state, title, description, children }: {
  state: string;
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <section className="voice-stage" data-state={state} aria-label="Voice call">
      <div className="voice-stage-signal" aria-hidden="true">
        <span /><span /><span /><span /><span />
      </div>
      <div className="voice-stage-copy">
        <h3 aria-live="polite" aria-atomic="true">{title}</h3>
        {description && <p>{description}</p>}
      </div>
      {children}
    </section>
  );
}

export function BrowserVoiceCall({ mode, onActive, onFinished }: {
  mode: LiveAgentMode;
  onActive: (active: boolean) => void;
  onFinished: (id: string) => void;
}) {
  const audio = useRef<HTMLAudioElement>(null);
  const attempt = useRef<Attempt | null>(null);
  const [phase, setPhase] = useState<"idle" | "starting" | "active" | "ending">("idle");
  const [speaking, setSpeaking] = useState(false);
  const [callerSpeaking, setCallerSpeaking] = useState(false);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => () => {
    const current = attempt.current;
    attempt.current = null;
    current?.controller.abort();
    if (current?.call) void current.call.close();
  }, []);

  async function end(current: Attempt) {
    if (current.ending || !current.call) return;
    current.ending = true;
    setPhase("ending");
    await current.call.close();
    if (attempt.current !== current) return;
    attempt.current = null;
    if (audio.current) audio.current.srcObject = null;
    setPhase("idle");
    onActive(false);
    onFinished(current.call.id);
  }

  async function start() {
    if (attempt.current) return;
    const current: Attempt = { controller: new AbortController(), ending: false };
    attempt.current = current;
    setError("");
    setAudioBlocked(false);
    setSpeaking(false);
    setCallerSpeaking(false);
    setPhase("starting");
    onActive(true);
    try {
      const call = await openBrowserCall(mode, {
        onTrackStarted(track, participant) {
          const player = audio.current;
          if (attempt.current !== current || !player || track.kind !== "audio" || participant?.local)
            return;
          player.srcObject = new MediaStream([track]);
          void player.play().catch(() => {
            if (attempt.current === current && !current.ending) setAudioBlocked(true);
          });
        },
        onBotStartedSpeaking() { if (attempt.current === current) setSpeaking(true); },
        onBotStoppedSpeaking() { if (attempt.current === current) setSpeaking(false); },
        onBotInterrupted() { if (attempt.current === current) setSpeaking(false); },
        onUserStartedSpeaking() { if (attempt.current === current) setCallerSpeaking(true); },
        onUserStoppedSpeaking() { if (attempt.current === current) setCallerSpeaking(false); },
        onDisconnected() { if (attempt.current === current) void end(current); },
        onBotDisconnected() { if (attempt.current === current) void end(current); },
      }, current.controller.signal);
      if (attempt.current !== current) {
        void call.close();
        return;
      }
      current.call = call;
      setPhase("active");
    } catch (failure) {
      if (attempt.current !== current) return;
      attempt.current = null;
      if (audio.current) audio.current.srcObject = null;
      setPhase("idle");
      onActive(false);
      if (!current.controller.signal.aborted) {
        setError(failure instanceof DOMException && failure.name === "NotAllowedError"
          ? "Allow microphone access, then try again."
          : "Could not connect the voice call. Check the local runner and microphone, then try again.");
      }
    }
  }

  function cancel() {
    const current = attempt.current;
    if (!current) return;
    if (current.call) {
      void end(current);
      return;
    }
    current.controller.abort();
    if (audio.current) audio.current.srcObject = null;
    setPhase("ending");
  }

  const state = phase === "active" ? callerSpeaking ? "caller" : speaking ? "speaking" : "listening" : phase;
  const stateTitle = {
    idle: "Talk with the voice agent",
    starting: "Connecting…",
    ending: "Ending call…",
    caller: "You’re speaking",
    speaking: "Assistant speaking",
    listening: "Listening",
  }[state];
  const needsPlayback = audioBlocked && phase === "active";

  return (
    <VoiceStage state={state} title={stateTitle}
      description={phase === "idle" ? "Your transcript and notes appear in Calls after you hang up." : undefined}>
      <audio ref={audio} autoPlay />
      <div className="voice-stage-action">
        {needsPlayback && (
          <button className="bench-button bench-primary" type="button" onClick={() => {
            void audio.current?.play().then(() => setAudioBlocked(false), () => undefined);
          }}>Play assistant audio</button>
        )}
        <button className={`bench-button${phase === "idle" ? " bench-primary" : phase === "active" ? " voice-stage-end" : ""}`}
          type="button" onClick={phase === "idle" ? () => void start() : cancel} disabled={phase === "ending"}>
          {phase === "idle" && <WorkspaceIcon name="audio" size={18} />}
          {phase === "idle" ? "Start call" : phase === "starting" ? "Cancel" : "End call"}
        </button>
      </div>
      {error && <p className="workspace-message workspace-error" role="alert">{error}</p>}
    </VoiceStage>
  );
}
