export const LIVE_AGENT_MODES = ["raw", "isolated", "split"] as const;
export type LiveAgentMode = typeof LIVE_AGENT_MODES[number];

export interface LiveAgentDestination {
  mode: LiveAgentMode;
  url: string;
}

export interface LiveAgentStatus {
  destinations: LiveAgentDestination[];
  message?: string;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localClientUrl(value: unknown): string | undefined {
  if (typeof value !== "string") return;
  try {
    const url = new URL(value);
    const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (loopback && (url.protocol === "http:" || url.protocol === "https:") &&
        !url.username && !url.password && (url.pathname === "/client" || url.pathname === "/client/")) {
      return url.href;
    }
  } catch {
    // Invalid metadata has no launch destination.
  }
}

export function parseLiveAgentStatus(payload: unknown): LiveAgentStatus {
  if (!isObject(payload)) return { destinations: [] };

  const modeUrls = payload.modeUrls;
  const message = typeof payload.message === "string" ? payload.message : undefined;
  if (payload.available !== true || !isObject(modeUrls)) return { destinations: [], message };

  const destinations = LIVE_AGENT_MODES.flatMap((mode) => {
    const url = localClientUrl(modeUrls[mode]);
    return url ? [{ mode, url }] : [];
  });
  return { destinations, message };
}

export async function readLiveAgentStatus(signal: AbortSignal): Promise<LiveAgentStatus> {
  const response = await fetch("/api/live-agent", { signal, cache: "no-store" });
  if (!response.ok) throw new Error("The live agent status is unavailable.");
  return parseLiveAgentStatus(await response.json());
}
