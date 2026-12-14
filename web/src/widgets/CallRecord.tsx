import { useState, type ReactNode } from "react";
import type { CallDetail } from "../data/callsApi";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });

export function CallTimestamp({ value, timeOnly = false }: { value: string; timeOnly?: boolean }) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return <span>{value}</span>;
  return <time dateTime={value}>{(timeOnly ? timeFormat : dateFormat).format(date)}</time>;
}

export function CallTranscript({ call }: { call: CallDetail }) {
  const [initiallyOpen] = useState(() => !call.summary);
  return (
    <details className="bench-panel call-transcript" open={initiallyOpen}>
      <summary>Transcript</summary>
      {!call.transcript.length ? (
        <p className="text-body">{call.status === "in_progress" ? "Waiting for speech…" : "No transcript available."}</p>
      ) : (
        <ol>
          {call.transcript.map((utterance, index) => (
            <li key={index} data-speaker={utterance.speaker}>
              <div className="call-speaker">
                <strong>{utterance.speaker === "caller" ? "Caller" : "Assistant"}</strong>
                <CallTimestamp value={utterance.timestamp} timeOnly />
              </div>
              <p>{utterance.text}</p>
            </li>
          ))}
        </ol>
      )}
    </details>
  );
}

function NoteSection({ title, className, children }: { title: string; className?: string; children: ReactNode }) {
  return (
    <section className={`bench-panel call-note-section${className ? ` ${className}` : ""}`}>
      <h3>{title}</h3>
      {children}
    </section>
  );
}

export function CallNotes({ summary }: { summary: NonNullable<CallDetail["summary"]> }) {
  return (
    <div className="calls-stack">
      <NoteSection title="Summary" className="call-overview"><p>{summary.overview}</p></NoteSection>
      <div className="call-note-grid">
        <NoteSection title="Notes">
          {summary.notes.length ? <ul>{summary.notes.map((note, index) => <li key={index}>{note}</li>)}</ul> : <p>No notes captured.</p>}
        </NoteSection>
        <NoteSection title="Action items">
          {summary.actions.length ? (
            <ul className="call-action-list">
              {summary.actions.map((action, index) => (
                <li key={index}>
                  <p>{action.task}</p>
                  {(action.owner || action.dueDate) && (
                    <small>
                      {action.owner && <>Owner {action.owner}</>}
                      {action.owner && action.dueDate && " · "}
                      {action.dueDate && <>Due {action.dueDate}</>}
                    </small>
                  )}
                </li>
              ))}
            </ul>
          ) : <p>No action items captured.</p>}
        </NoteSection>
      </div>
    </div>
  );
}
