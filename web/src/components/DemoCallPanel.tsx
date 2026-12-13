import { useEffect, useRef, useState } from "react";
import { appendDemoTurn, endDemoCall, markLeaked, readDemoRoutes, startDemoCall, type DemoRoute, type DemoTurn } from "../data/demoCall";
import type { LiveAgentMode } from "../data/liveAgentStatus";
import { WorkspaceIcon } from "./WorkspaceIcon";

const ROUTE_HINTS: Record<LiveAgentMode, string> = {
  raw: "Original audio for voice detection and transcription.",
  isolated: "Krisp cleans the audio before every step.",
  split: "Clean audio for voice detection, original audio for transcription.",
};

const METRICS: { key: keyof DemoRoute["metrics"]; label: string; unit?: string }[] = [
  { key: "falseBargeIns", label: "False barge-ins" },
  { key: "bystanderWords", label: "Bystander words" },
  { key: "clippedWords", label: "Clipped words" },
  { key: "turnStartDelayMs", label: "Turn-start delay", unit: "ms" },
];

type Phase = "idle" | "playing" | "notes" | "error";

function wait(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => { clearTimeout(timer); reject(signal.reason); }, { once: true });
  });
}

function TurnText({ turn }: { turn: DemoTurn }) {
  return <p>{markLeaked(turn).map((part, index) => part.leaked
    ? <mark key={index} title="Background speech in the transcript">{part.text}</mark>
    : <span key={index}>{part.text}</span>)}</p>;
}

function TurnEvents({ turn }: { turn: DemoTurn }) {
  const events = [
    turn.falseBargeIn && "False barge-in",
    turn.bystanderWords > 0 && `+${turn.bystanderWords} bystander words`,
    turn.clippedWords > 0 && `${turn.clippedWords} word clipped`,
  ].filter(Boolean) as string[];
  if (!events.length) return null;
  return <div className="demo-turn-events">{events.map((event) => <span key={event}>{event}</span>)}</div>;
}

export function DemoCallPanel({ onFinished }: { onFinished: (id: string) => void }) {
  const [routes, setRoutes] = useState<DemoRoute[] | null>(null);
  const [mode, setMode] = useState<LiveAgentMode>("split");
  const [phase, setPhase] = useState<Phase>("idle");
  const [heard, setHeard] = useState<DemoTurn[]>([]);
  const [next, setNext] = useState<DemoTurn | null>(null);
  const [message, setMessage] = useState("");
  const run = useRef<AbortController | null>(null);
  const transcript = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    void readDemoRoutes(controller.signal).then(
      (value) => { if (!controller.signal.aborted) setRoutes(value); },
      () => { if (!controller.signal.aborted) setRoutes([]); },
    );
    return () => { controller.abort(); run.current?.abort(); };
  }, []);

  useEffect(() => {
    const list = transcript.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [heard, next]);

  if (!routes) return <section className="demo-call" aria-busy="true"><p className="demo-call-lede">Loading the demo call…</p></section>;
  if (!routes.length) return null;
  const route = routes.find((item) => item.mode === mode) ?? routes[0];
  const busy = phase === "playing" || phase === "notes";
  const live = {
    falseBargeIns: heard.filter((turn) => turn.falseBargeIn).length,
    bystanderWords: heard.reduce((sum, turn) => sum + turn.bystanderWords, 0),
    clippedWords: heard.reduce((sum, turn) => sum + turn.clippedWords, 0),
  };

  async function play() {
    if (run.current) return;
    const controller = new AbortController();
    run.current = controller;
    setHeard([]);
    setMessage("");
    setPhase("playing");
    let id: string | undefined;
    try {
      id = await startDemoCall(route.mode, controller.signal);
      for (const [index, turn] of route.turns.entries()) {
        setNext(turn);
        await wait(turn.pauseMs, controller.signal);
        await appendDemoTurn(id, index, controller.signal);
        setHeard((current) => [...current, turn]);
      }
      setNext(null);
      setPhase("notes");
      await wait(700, controller.signal);
      await endDemoCall(id);
      run.current = null;
      onFinished(id);
    } catch {
      setNext(null);
      run.current = null;
      if (controller.signal.aborted && id) {
        setPhase("notes");
        try {
          await endDemoCall(id);
          onFinished(id);
          return;
        } catch { /* fall through to the error below */ }
      }
      setPhase("error");
      setMessage("The demo call stopped before its notes were written. Try again.");
    }
  }

  return (
    <section className="demo-call" aria-labelledby="demo-call-title">
      <div className="demo-call-head">
        <div>
          <h3 id="demo-call-title">Demo call</h3>
          <p className="demo-call-lede">A scripted intake call with a TV playing in the room. Pick a route, play the call, and see what that route hears.</p>
        </div>
        <span className="demo-call-cost"><WorkspaceIcon name="audio" size={14} /> No microphone · No keys · $0</span>
      </div>

      <fieldset className="demo-routes" disabled={busy}>
        <legend className="sr-only">Demo call route</legend>
        {routes.map((item) => (
          <label key={item.mode} className="demo-route" data-selected={item.mode === route.mode}>
            <input type="radio" name="demo-route" value={item.mode} checked={item.mode === route.mode}
              onChange={() => setMode(item.mode)} />
            <strong>{item.label}</strong>
            <span>{ROUTE_HINTS[item.mode]}</span>
          </label>
        ))}
      </fieldset>

      <div className="demo-compare" role="region" aria-label="Same call on each route">
        <table>
          <thead>
            <tr><th scope="col">Same call</th>{routes.map((item) => <th scope="col" key={item.mode} data-selected={item.mode === route.mode}>{item.label}</th>)}</tr>
          </thead>
          <tbody>
            {METRICS.map((metric) => (
              <tr key={metric.key}>
                <th scope="row">{metric.label}</th>
                {routes.map((item) => (
                  <td key={item.mode} data-selected={item.mode === route.mode}>
                    {item.metrics[metric.key]}{metric.unit ? ` ${metric.unit}` : ""}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {(phase !== "idle" || heard.length > 0) && (
        <div className="demo-live">
          <dl className="demo-telemetry" aria-live="off">
            <div><dt>Turns</dt><dd>{heard.length} / {route.turns.length}</dd></div>
            <div><dt>False barge-ins</dt><dd data-alert={live.falseBargeIns > 0}>{live.falseBargeIns}</dd></div>
            <div><dt>Bystander words</dt><dd data-alert={live.bystanderWords > 0}>{live.bystanderWords}</dd></div>
            <div><dt>Clipped words</dt><dd data-alert={live.clippedWords > 0}>{live.clippedWords}</dd></div>
            <div><dt>Turn-start delay</dt><dd>{route.metrics.turnStartDelayMs} ms</dd></div>
          </dl>
          <ol className="demo-transcript" ref={transcript} aria-live="polite" aria-label="Live transcript">
            {heard.map((turn, index) => (
              <li key={index} data-speaker={turn.speaker} data-barge-in={turn.falseBargeIn}>
                <strong>{turn.speaker === "caller" ? "Caller" : "Assistant"}</strong>
                <TurnText turn={turn} />
                <TurnEvents turn={turn} />
              </li>
            ))}
            {next && phase === "playing" && (
              <li className="demo-turn-pending" data-speaker={next.speaker} aria-hidden="true">
                <strong>{next.speaker === "caller" ? "Caller" : "Assistant"}</strong>
                <p><span className="demo-dots"><i /><i /><i /></span></p>
              </li>
            )}
          </ol>
        </div>
      )}

      <div className="demo-call-actions">
        <button className={`bench-button${phase === "playing" ? " voice-stage-end" : " bench-primary"}`} type="button"
          disabled={phase === "notes"} onClick={phase === "playing" ? () => run.current?.abort() : () => void play()}>
          {phase !== "playing" && <WorkspaceIcon name="audio" size={17} />}
          {phase === "playing" ? "End demo call" : phase === "notes" ? "Writing notes…" : "Play demo call"}
        </button>
        <p role="status">{phase === "notes" ? "Writing structured notes from the saved transcript…"
          : message || "Turns are saved as text in Calls, with notes and action items after the call."}</p>
      </div>
    </section>
  );
}
