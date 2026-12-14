import type { LiveAgentMode } from "./liveAgentStatus";

export interface DemoTurn {
  speaker: "caller" | "assistant";
  text: string;
  pauseMs: number;
  bystanderWords: number;
  clippedWords: number;
  falseBargeIn: boolean;
  leaked: string;
}

export interface DemoRouteMetrics {
  turns: number;
  falseBargeIns: number;
  bystanderWords: number;
  clippedWords: number;
  turnStartDelayMs: number;
}

export interface DemoRoute {
  mode: LiveAgentMode;
  label: string;
  metrics: DemoRouteMetrics;
  turns: DemoTurn[];
}

const ROOT = "/api/demo-calls";
const REQUEST_TIMEOUT_MS = 8000;

async function checked(response: Response, message: string): Promise<Response> {
  if (!response.ok) throw new Error(message);
  return response;
}

export async function readDemoRoutes(signal: AbortSignal): Promise<DemoRoute[]> {
  const response = await checked(await fetch(ROOT, { signal, cache: "no-store" }), "Demo calls are unavailable.");
  return ((await response.json()) as { routes: DemoRoute[] }).routes;
}

export async function startDemoCall(mode: LiveAgentMode, signal?: AbortSignal): Promise<string> {
  const response = await checked(await fetch(ROOT, {
    method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }),
  }), "Could not start the demo call.");
  return ((await response.json()) as { id: string }).id;
}

function callRoot(id: string) {
  return `${ROOT}/${encodeURIComponent(id)}`;
}

export async function appendDemoTurn(id: string, index: number, signal?: AbortSignal): Promise<void> {
  await checked(await fetch(`${callRoot(id)}/turns/${index}`, { method: "POST", signal }), "The demo call stopped.");
}

export async function endDemoCall(id: string): Promise<void> {
  await checked(await fetch(`${callRoot(id)}/end`, {
    method: "POST", keepalive: true, signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  }), "Could not finish the demo call.");
}

function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    function done() {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    }
    const timer = setTimeout(done, ms);
    signal.addEventListener("abort", done, { once: true });
  });
}

/** Stop at a turn boundary so a pending write cannot race the final notes. */
export async function playDemoCall(
  route: DemoRoute,
  signal: AbortSignal,
  onTurnSaved: (count: number) => void,
  onSaving: () => void,
): Promise<string> {
  signal.throwIfAborted();
  // Let the start request return its ID even if End was pressed in the meantime.
  const id = await startDemoCall(route.mode, AbortSignal.timeout(REQUEST_TIMEOUT_MS));
  try {
    for (const [index, turn] of route.turns.entries()) {
      if (signal.aborted) break;
      await pause(turn.pauseMs, signal);
      if (signal.aborted) break;
      await appendDemoTurn(id, index, AbortSignal.timeout(REQUEST_TIMEOUT_MS));
      onTurnSaved(index + 1);
    }
    onSaving();
  } finally {
    await endDemoCall(id);
  }
  return id;
}

/** Split a turn so the words that leaked in from the background can be highlighted. */
export function markLeaked(turn: Pick<DemoTurn, "text" | "leaked">): { text: string; leaked: boolean }[] {
  const at = turn.leaked ? turn.text.indexOf(turn.leaked) : -1;
  if (at < 0) return [{ text: turn.text, leaked: false }];
  return [
    { text: turn.text.slice(0, at), leaked: false },
    { text: turn.leaked, leaked: true },
    { text: turn.text.slice(at + turn.leaked.length), leaked: false },
  ].filter((part) => part.text);
}
