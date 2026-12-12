import { useCallback, useEffect, useState, type MouseEvent, type ReactNode } from "react";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { CallsApiError, callNotesHref, readCall, readCalls, type CallDetail, type CallIndexEntry, type CallStatus } from "../data/callsApi";
import { workspaceHref } from "../domain/workspaceRoute";
import "./calls-view.css";

const STATUS: Record<CallStatus, string> = {
  in_progress: "In progress",
  summarizing: "Preparing notes",
  complete: "Complete",
  failed: "Notes unavailable",
  no_transcript: "No speech captured",
};

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
const REFRESH_DELAY_MS = 4000;

function isPending(call: CallIndexEntry | CallDetail) {
  return call.status === "in_progress" || call.status === "summarizing";
}

function displayDate(value: string, formatter: Intl.DateTimeFormat): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : formatter.format(date);
}

function CallStatusBadge({ status, announce = false }: { status: CallStatus; announce?: boolean }) {
  return <span className="call-status" data-status={status} aria-live={announce ? "polite" : undefined}>{STATUS[status]}</span>;
}

interface CallLoadState<T> {
  value: T | null;
  error: unknown;
  loading: boolean;
  refresh: () => void;
}

function useCallLoad<T>(reader: (signal: AbortSignal) => Promise<T>, shouldRefresh?: (value: T) => boolean): CallLoadState<T> {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let nextRead: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const nextValue = await reader(controller.signal);
        if (controller.signal.aborted) return;
        setValue(nextValue);
        setLoading(false);
        if (!shouldRefresh || shouldRefresh(nextValue)) nextRead = setTimeout(() => void load(), REFRESH_DELAY_MS);
      } catch (failure) {
        if (controller.signal.aborted) return;
        setError(failure);
        setLoading(false);
      }
    }

    void load();
    return () => {
      clearTimeout(nextRead);
      controller.abort();
    };
  }, [reader, revision, shouldRefresh]);

  return {
    value, error, loading,
    refresh() {
      setError(null);
      setLoading(true);
      setRevision((previous) => previous + 1);
    },
  };
}

function RefreshButton({ loading, onRefresh }: { loading: boolean; onRefresh: () => void }) {
  return <button className="bench-button" type="button" onClick={onRefresh} disabled={loading}>Refresh</button>;
}

export function CallHistory({ load, onOpen, onStartLiveTest }: {
  load: CallLoadState<CallIndexEntry[]>;
  onOpen: (id: string) => void;
  onStartLiveTest?: () => void;
}) {
  const { value: calls, error, loading, refresh } = load;
  if (!calls && loading) return <p className="workspace-message" role="status">Loading calls…</p>;
  return (
    <section className="calls-stack" aria-label="Call history">
      <div className="calls-toolbar">
        <h3>Recent calls</h3>
        <RefreshButton loading={loading} onRefresh={refresh} />
      </div>
      {Boolean(error) && <p className="workspace-message workspace-error" role="alert">Could not load call history. Check the local workspace and try again.</p>}
      {calls && (calls.length ? (
        <ul className="call-list">
          {calls.map((call) => (
            <li key={call.id}>
              <a href={workspaceHref({ screen: "calls", callId: call.id })} className="call-list-link"
                onClick={(event) => follow(event, () => onOpen(call.id))}>
                <span className="call-list-icon"><WorkspaceIcon name="phone" size={19} /></span>
                <div className="call-list-content">
                  {call.summary && <p>{call.summary}</p>}
                  <time dateTime={call.startedAt}>{displayDate(call.startedAt, dateFormat)}</time>
                </div>
                <CallStatusBadge status={call.status} />
                <span className="call-list-arrow"><WorkspaceIcon name="arrow" size={16} /></span>
              </a>
            </li>
          ))}
        </ul>
      ) : (
        <section className="bench-panel calls-empty">
          <span className="call-list-icon"><WorkspaceIcon name="phone" size={23} /></span>
          <h4>No calls yet</h4>
          <p>Calls you make in the browser or to your configured phone number appear here.</p>
          <a className="bench-button bench-primary" href={workspaceHref({ screen: "live-test" })}
            onClick={onStartLiveTest ? (event) => follow(event, onStartLiveTest) : undefined}>
            Start a live test <WorkspaceIcon name="arrow" size={16} />
          </a>
        </section>
      ))}
    </section>
  );
}

function Transcript({ call }: { call: CallDetail }) {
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
                <time dateTime={utterance.timestamp}>{displayDate(utterance.timestamp, timeFormat)}</time>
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

function Notes({ summary }: { summary: NonNullable<CallDetail["summary"]> }) {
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

export function CallDetails({ load }: { load: CallLoadState<CallDetail> }) {
  const { value: call, error, loading, refresh } = load;
  if (!call && loading) return <p className="workspace-message" role="status">Loading call…</p>;
  return (
    <div className="calls-stack">
      <div className="calls-toolbar calls-detail-toolbar">
        <div className="call-meta">
          {call && (
            <>
              <time dateTime={call.startedAt}>{displayDate(call.startedAt, dateFormat)}</time>
              <CallStatusBadge status={call.status} announce />
            </>
          )}
        </div>
        <div className="call-actions">
          {call?.summary && (
            <a className="bench-button bench-primary" href={callNotesHref(call.id)} download="call-notes.md">
              <WorkspaceIcon name="download" size={16} /> Download notes
            </a>
          )}
          {(!call || isPending(call) || Boolean(error)) && (
            <RefreshButton loading={loading} onRefresh={refresh} />
          )}
        </div>
      </div>
      {Boolean(error) && (
        <p className="workspace-message workspace-error" role="alert">
          {error instanceof CallsApiError && error.status === 404 ? "This call could not be found." : "Could not load this call."}
        </p>
      )}
      {call && (
        <>
          {(call.failureMessage || call.status === "failed") && (
            <p className="workspace-message workspace-error" role="status">{call.failureMessage || "Call notes could not be generated."}</p>
          )}
          {call.summary && <Notes summary={call.summary} />}
          <Transcript call={call} />
        </>
      )}
    </div>
  );
}

function CallList({ onOpen, onStartLiveTest }: { onOpen: (id: string) => void; onStartLiveTest?: () => void }) {
  const load = useCallLoad(readCalls);
  return <CallHistory load={load} onOpen={onOpen} onStartLiveTest={onStartLiveTest} />;
}

function CallRecord({ id }: { id: string }) {
  const reader = useCallback((signal: AbortSignal) => readCall(id, signal), [id]);
  const load = useCallLoad(reader, isPending);
  return <CallDetails load={load} />;
}

function follow(event: MouseEvent<HTMLAnchorElement>, navigate: () => void) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  navigate();
}

export function CallsView({ isStatic, callId, onOpen, onStartLiveTest }: {
  isStatic: boolean;
  callId?: string;
  onOpen: (id: string) => void;
  onStartLiveTest?: () => void;
}) {
  if (isStatic) {
    return <p className="bench-panel">Call history is available in the local workspace.</p>;
  }
  return callId ? <CallRecord key={callId} id={callId} /> : <CallList onOpen={onOpen} onStartLiveTest={onStartLiveTest} />;
}
