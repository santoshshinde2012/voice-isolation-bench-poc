import { afterEach, describe, expect, it, vi } from "vitest";
import { openBrowserCall } from "./browserCall";

const sdk = vi.hoisted(() => ({
  init: vi.fn(async () => {}),
  connect: vi.fn(async () => {}),
  disconnect: vi.fn(async () => {}),
  stop: vi.fn(),
  tracks: vi.fn(),
}));
vi.mock("@pipecat-ai/client-js", () => ({
  PipecatClient: class {
    initDevices = sdk.init;
    connect = sdk.connect;
    disconnect = sdk.disconnect;
    tracks = sdk.tracks;
  },
}));
vi.mock("@pipecat-ai/small-webrtc-transport", () => ({ SmallWebRTCTransport: class {} }));

afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

describe("browser session signaling", () => {
  it("offers and ends the same local call that will be available in history", async () => {
    const session = "c67d5538-56ec-4c9c-8cd6-ff439e6cbda5";
    sdk.tracks.mockReturnValue({ local: { audio: { stop: sdk.stop } } });
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json({ sessionId: session }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("window", { location: { origin: "http://127.0.0.1:7863" } });
    vi.stubGlobal("fetch", request);

    const call = await openBrowserCall("isolated", {}, new AbortController().signal);
    expect(call.id).toBe(session);
    expect(sdk.init).toHaveBeenCalledOnce();
    expect(sdk.connect).toHaveBeenCalledWith({
      webrtcRequestParams: {
        endpoint: new URL(`http://127.0.0.1:7863/api/live-agent/isolated/sessions/${session}/api/offer`),
      },
    });
    await call.close();
    await call.close();
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      "/api/live-agent/isolated/start",
      `/api/live-agent/isolated/sessions/${session}/end`,
    ]);
    expect(sdk.disconnect).toHaveBeenCalledOnce();
    expect(sdk.stop).toHaveBeenCalledOnce();
  });

  it("does not start a provider session before it has a microphone", async () => {
    sdk.tracks.mockReturnValue({ local: {} });
    const request = vi.fn();
    vi.stubGlobal("fetch", request);
    await expect(openBrowserCall("isolated", {}, new AbortController().signal))
      .rejects.toThrow("Allow microphone access");
    expect(request).not.toHaveBeenCalled();
    expect(sdk.disconnect).toHaveBeenCalledOnce();
  });

  it("releases a microphone granted after the user cancels the permission prompt", async () => {
    const controller = new AbortController();
    sdk.init.mockImplementationOnce(async () => { controller.abort(); });
    sdk.tracks.mockReturnValue({ local: { audio: { stop: sdk.stop } } });
    const request = vi.fn();
    vi.stubGlobal("fetch", request);
    await expect(openBrowserCall("raw", {}, controller.signal)).rejects.toThrow();
    expect(request).not.toHaveBeenCalled();
    expect(sdk.stop).toHaveBeenCalledOnce();
    expect(sdk.disconnect).toHaveBeenCalledOnce();
  });

  it("cancels a call that has not received bot-ready and releases the microphone", async () => {
    sdk.tracks.mockReturnValue({ local: { audio: { stop: sdk.stop } } });
    const controller = new AbortController();
    sdk.connect.mockImplementationOnce(() => {
      controller.abort();
      return new Promise(() => {});
    });
    const session = "c67d5538-56ec-4c9c-8cd6-ff439e6cbda5";
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json({ sessionId: session }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("window", { location: { origin: "http://127.0.0.1:7863" } });
    vi.stubGlobal("fetch", request);

    await expect(openBrowserCall("isolated", {}, controller.signal)).rejects.toThrow();
    expect(request.mock.calls[1][0]).toBe(`/api/live-agent/isolated/sessions/${session}/end`);
    expect(sdk.stop).toHaveBeenCalledOnce();
    expect(sdk.disconnect).toHaveBeenCalledOnce();
  });
});
