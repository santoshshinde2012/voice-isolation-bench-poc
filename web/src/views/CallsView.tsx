import { useCallback, type MouseEvent } from "react";
import { WorkspaceIcon } from "../components/WorkspaceIcon";
import { CallsApiError, callNotesHref, readCall, readCalls, type CallDetail, type CallIndexEntry, type CallStatus } from "../data/callsApi";
import { workspaceHref } from "../domain/workspaceRoute";
import { useCallLoad, type CallLoadState } from "../hooks/useCallLoad";
import { CallNotes, CallTimestamp, CallTranscript } from "../widgets/CallRecord";
import "./calls-view.css";

const STATUS: Record<CallStatus, string> = {
  in_progress: "In progress",
  summarizing: "Preparing notes",
  complete: "Complete",
  failed: "Notes unavailable",
  no_transcript: "No speech captured",
};

const watchForNewCalls = () => true;

function isPending(call: CallIndexEntry | CallDetail) {
  return call.status === "in_progress" || call.status === "summarizing";
}

function CallStatusBadge({ status, announce = false }: { status: CallStatus; announce?: boolean }) {
  return <span className="call-status" data-status={status} aria-live={announce ? "polite" : undefined}>{STATUS[status]}</span>;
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
                  <CallTimestamp value={call.startedAt} />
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
          <p>Demo calls, microphone calls and incoming phone calls appear here.</p>
          <a className="bench-button bench-primary" href={workspaceHref({ screen: "live-test" })}
            onClick={onStartLiveTest ? (event) => follow(event, onStartLiveTest) : undefined}>
            Start a live test <WorkspaceIcon name="arrow" size={16} />
          </a>
        </section>
      ))}
    </section>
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
              <CallTimestamp value={call.startedAt} />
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
          {call.summary && <CallNotes summary={call.summary} />}
          <CallTranscript call={call} />
        </>
      )}
    </div>
  );
}

function CallList({ onOpen, onStartLiveTest }: { onOpen: (id: string) => void; onStartLiveTest?: () => void }) {
  const load = useCallLoad(readCalls, watchForNewCalls);
  return <CallHistory load={load} onOpen={onOpen} onStartLiveTest={onStartLiveTest} />;
}

function CallRecordLoader({ id }: { id: string }) {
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
  return callId ? <CallRecordLoader key={callId} id={callId} /> : <CallList onOpen={onOpen} onStartLiveTest={onStartLiveTest} />;
}
