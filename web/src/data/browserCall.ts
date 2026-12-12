import type { RTVIEventCallbacks } from "@pipecat-ai/client-js";
import type { LiveAgentMode } from "./liveAgentStatus";

export interface BrowserCall {
  id: string;
  close: () => Promise<void>;
}

function checkResponse(response: Response) {
  if (!response.ok) throw new Error("The local voice worker could not start the call.");
}

export async function openBrowserCall(
  mode: LiveAgentMode,
  callbacks: RTVIEventCallbacks,
  signal: AbortSignal,
): Promise<BrowserCall> {
  const [{ PipecatClient }, { SmallWebRTCTransport }] = await Promise.all([
    import("@pipecat-ai/client-js"),
    import("@pipecat-ai/small-webrtc-transport"),
  ]);
  signal.throwIfAborted();
  const client = new PipecatClient({
    transport: new SmallWebRTCTransport({ iceServers: [], waitForICEGathering: true }),
    enableMic: true,
    enableCam: false,
    callbacks,
  });
  let sessionRoot: string | undefined;
  let closing: Promise<void> | undefined;
  function close() {
    if (closing) return closing;
    client.tracks().local.audio?.stop();
    closing = (async () => {
      try {
        if (sessionRoot) await fetch(`${sessionRoot}/end`, {
          method: "POST", keepalive: true, signal: AbortSignal.timeout(8000),
        });
      } catch {
        // Closing the peer also lets the worker detect the disconnect.
      } finally {
        await client.disconnect().catch(() => undefined);
      }
    })();
    return closing;
  }
  try {
    await client.initDevices();
    signal.throwIfAborted();
    if (!client.tracks().local.audio) {
      throw new Error("Allow microphone access, then start the call again.");
    }
    const root = `/api/live-agent/${mode}`;
    const response = await fetch(`${root}/start`, { method: "POST", signal });
    checkResponse(response);
    const data: { sessionId?: unknown } = await response.json();
    if (typeof data.sessionId !== "string") throw new Error("The worker did not return a call ID.");
    const id = data.sessionId;
    sessionRoot = `${root}/sessions/${encodeURIComponent(id)}`;
    const connecting = AbortSignal.any([signal, AbortSignal.timeout(30000)]);
    connecting.throwIfAborted();
    let onAbort = () => {};
    const interrupted = new Promise<never>((_, reject) => {
      onAbort = () => reject(connecting.reason);
      connecting.addEventListener("abort", onAbort, { once: true });
    });
    try {
      await Promise.race([
        interrupted,
        client.connect({
          webrtcRequestParams: { endpoint: new URL(`${sessionRoot}/api/offer`, window.location.origin) },
        }),
      ]);
      connecting.throwIfAborted();
    } finally {
      connecting.removeEventListener("abort", onAbort);
    }
    return { id, close };
  } catch (error) {
    await close();
    throw error;
  }
}
