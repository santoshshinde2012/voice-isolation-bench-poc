export type CallStatus = "in_progress" | "summarizing" | "complete" | "failed" | "no_transcript";

export interface CallIndexEntry {
  id: string;
  startedAt: string;
  endedAt: string | null;
  status: CallStatus;
  summary: string | null;
}

export interface CallUtterance {
  speaker: "caller" | "assistant";
  text: string;
  timestamp: string;
}

export interface CallActionItem {
  task: string;
  owner: string | null;
  dueDate: string | null;
}

export interface CallSummary {
  overview: string;
  notes: string[];
  actions: CallActionItem[];
}

export interface CallDetail extends Omit<CallIndexEntry, "summary"> {
  transcript: CallUtterance[];
  summary: CallSummary | null;
  failureMessage?: string | null;
}

export class CallsApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

async function readCallJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal, cache: "no-store" });
  if (!response.ok) {
    throw new CallsApiError(response.status, "Could not load call records.");
  }
  return (await response.json()) as T;
}

export async function readCalls(signal: AbortSignal): Promise<CallIndexEntry[]> {
  return (await readCallJson<{ calls: CallIndexEntry[] }>("/api/calls", signal)).calls;
}

function callPath(id: string): string {
  return `/api/calls/${encodeURIComponent(id)}`;
}

export function readCall(id: string, signal: AbortSignal): Promise<CallDetail> {
  return readCallJson<CallDetail>(callPath(id), signal);
}

export function callNotesHref(id: string): string {
  return `${callPath(id)}/notes.md`;
}
