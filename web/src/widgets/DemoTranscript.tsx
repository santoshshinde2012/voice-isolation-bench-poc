import { useEffect, useRef } from "react";
import { markLeaked, type DemoRoute, type DemoTurn } from "../data/demoCall";

function TurnText({ turn }: { turn: DemoTurn }) {
  return <p>{markLeaked(turn).map((part, index) => part.leaked
    ? <mark key={index} title="Background speech in the transcript">
        <span className="sr-only">Background speech </span>{part.text}
      </mark>
    : <span key={index}>{part.text}</span>)}</p>;
}

function TurnEvents({ turn }: { turn: DemoTurn }) {
  const events = [
    turn.falseBargeIn && "False barge-in",
    turn.bystanderWords > 0 && `+${turn.bystanderWords} bystander ${turn.bystanderWords === 1 ? "word" : "words"}`,
    turn.clippedWords > 0 && `${turn.clippedWords} ${turn.clippedWords === 1 ? "word" : "words"} clipped`,
  ].filter(Boolean);
  if (!events.length) return null;
  return <div className="demo-turn-events">{events.map((event) => <span key={String(event)}>{event}</span>)}</div>;
}

export function DemoTranscript({ route, saved, playing }: {
  route: DemoRoute;
  saved: number;
  playing: boolean;
}) {
  const transcript = useRef<HTMLOListElement>(null);
  const following = useRef(true);
  const heard = route.turns.slice(0, saved);
  const next = playing && route.turns[saved];
  const falseBargeIns = heard.filter((turn) => turn.falseBargeIn).length;
  const bystanderWords = heard.reduce((sum, turn) => sum + turn.bystanderWords, 0);
  const clippedWords = heard.reduce((sum, turn) => sum + turn.clippedWords, 0);

  useEffect(() => {
    const list = transcript.current;
    if (list && following.current) list.scrollTop = list.scrollHeight;
  }, [saved, next]);

  return (
    <div className="demo-live">
      <dl className="demo-telemetry">
        <div><dt>Turns</dt><dd>{saved} / {route.turns.length}</dd></div>
        <div><dt>False barge-ins</dt><dd data-alert={falseBargeIns > 0}>{falseBargeIns}</dd></div>
        <div><dt>Bystander words</dt><dd data-alert={bystanderWords > 0}>{bystanderWords}</dd></div>
        <div><dt>Clipped words</dt><dd data-alert={clippedWords > 0}>{clippedWords}</dd></div>
        <div><dt>Turn-start delay</dt><dd>{route.metrics.turnStartDelayMs} ms</dd></div>
      </dl>
      <ol className="demo-transcript" ref={transcript} aria-live="polite" aria-label="Live transcript"
        tabIndex={0} onScroll={(event) => {
          const list = event.currentTarget;
          following.current = list.scrollHeight - list.scrollTop - list.clientHeight < 12;
        }}>
        {heard.map((turn, index) => (
          <li key={index} data-speaker={turn.speaker} data-barge-in={turn.falseBargeIn}>
            <strong>{turn.speaker === "caller" ? "Caller" : "Assistant"}</strong>
            <TurnText turn={turn} />
            <TurnEvents turn={turn} />
          </li>
        ))}
        {next && (
          <li className="demo-turn-pending" data-speaker={next.speaker} aria-hidden="true">
            <strong>{next.speaker === "caller" ? "Caller" : "Assistant"}</strong>
            <p><span className="demo-dots"><i /><i /><i /></span></p>
          </li>
        )}
      </ol>
    </div>
  );
}
