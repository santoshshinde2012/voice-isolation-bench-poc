import { useEffect, useRef, useState } from "react";
import { playDemoCall, readDemoRoutes, type DemoRoute } from "../data/demoCall";
import type { LiveAgentMode } from "../data/liveAgentStatus";
import { useCallLoad } from "../hooks/useCallLoad";
import { DemoRoutePicker } from "../widgets/DemoRoutePicker";
import { DemoTranscript } from "../widgets/DemoTranscript";
import { WorkspaceIcon } from "./WorkspaceIcon";

type Phase = "idle" | "playing" | "notes" | "error";

export function DemoCallPanel({ blocked, onActive, onFinished }: {
  blocked: boolean;
  onActive: (active: boolean) => void;
  onFinished: (id: string) => void;
}) {
  const { value: routes, loading, refresh } = useCallLoad(readDemoRoutes);
  const [mode, setMode] = useState<LiveAgentMode>("split");
  const [phase, setPhase] = useState<Phase>("idle");
  const [saved, setSaved] = useState(0);
  const run = useRef<AbortController | null>(null);
  const actions = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (phase === "playing") actions.current?.scrollIntoView({ block: "start" });
  }, [phase]);

  useEffect(() => {
    const end = () => run.current?.abort();
    window.addEventListener("pagehide", end);
    return () => {
      window.removeEventListener("pagehide", end);
      end();
      // Finalize the stored transcript, but never redirect after leaving this page.
      run.current = null;
    };
  }, []);

  if (loading) return <section className="demo-call" aria-busy="true"><p role="status" className="demo-call-lede">Loading the demo call…</p></section>;
  if (!routes?.length) {
    return (
      <section className="demo-call" aria-label="Demo call">
        <div className="demo-call-actions">
          <p role="alert">Could not load the demo call. Check the local workspace and try again.</p>
          <button className="bench-button" type="button" onClick={refresh}>Retry demo</button>
        </div>
      </section>
    );
  }
  const route = routes.find((item) => item.mode === mode) ?? routes[0];
  const busy = phase === "playing" || phase === "notes";

  async function play(selected: DemoRoute) {
    if (run.current || blocked) return;
    const controller = new AbortController();
    run.current = controller;
    onActive(true);
    setSaved(0);
    setPhase("playing");
    try {
      const id = await playDemoCall(selected, controller.signal,
        (count) => { if (run.current === controller) setSaved(count); },
        () => { if (run.current === controller) setPhase("notes"); },
      );
      if (run.current === controller) {
        setPhase("idle");
        onFinished(id);
      }
    } catch {
      if (run.current === controller) setPhase("error");
    } finally {
      if (run.current === controller) {
        run.current = null;
        onActive(false);
      }
    }
  }

  function stop() {
    setPhase("notes");
    run.current?.abort();
  }

  const message = blocked ? "End the microphone call to play the demo."
    : phase === "error" ? "The demo stopped unexpectedly. Check Calls for saved turns or try again."
    : phase === "notes" ? "Writing notes from the saved transcript…"
    : phase === "playing" ? `Playing ${route.label}. End early to review the turns saved so far.`
    : "Find the transcript, notes and action items in Calls.";

  return (
    <section className="demo-call" aria-labelledby="demo-call-title">
      <div className="demo-call-head">
        <div>
          <h3 id="demo-call-title">Demo call</h3>
          <p className="demo-call-lede">Compare three routes on a scripted call with a TV in the background. The event counts are illustrative.</p>
        </div>
        <span className="demo-call-cost"><WorkspaceIcon name="audio" size={14} /> No microphone · No keys · $0</span>
      </div>
      <DemoRoutePicker routes={routes} mode={route.mode} disabled={busy}
        onChange={(next) => { setMode(next); setPhase("idle"); setSaved(0); }} />
      <div className="demo-call-actions" ref={actions}>
        <button className={`bench-button${phase === "playing" ? " voice-stage-end" : " bench-primary"}`} type="button"
          disabled={blocked || phase === "notes"} onClick={phase === "playing" ? stop : () => void play(route)}>
          {phase !== "playing" && <WorkspaceIcon name="audio" size={17} />}
          {phase === "playing" ? "End demo call" : phase === "notes" ? "Writing notes…" : "Play demo call"}
        </button>
        <p role="status">{message}</p>
      </div>
      {(busy || (phase === "error" && saved > 0)) && (
        <DemoTranscript route={route} saved={saved} playing={phase === "playing"} />
      )}
    </section>
  );
}
