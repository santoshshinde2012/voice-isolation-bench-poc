import { afterEach, describe, expect, it, vi } from "vitest";
import { appendDemoTurn, endDemoCall, markLeaked, playDemoCall, readDemoRoutes, startDemoCall, type DemoRoute } from "./demoCall";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("demo call client", () => {
  it("starts, appends turns in order and ends through same-origin JSON calls", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(Response.json({ routes: [{ mode: "split" }] }))
      .mockResolvedValueOnce(Response.json({ id: "demo+1" }, { status: 201 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(Response.json({ id: "demo+1" }));
    vi.stubGlobal("fetch", fetchMock);
    const { signal } = new AbortController();

    await expect(readDemoRoutes(signal)).resolves.toEqual([{ mode: "split" }]);
    await expect(startDemoCall("split", signal)).resolves.toBe("demo+1");
    await appendDemoTurn("demo+1", 0, signal);
    await endDemoCall("demo+1");
    expect(fetchMock).toHaveBeenNthCalledWith(1, "/api/demo-calls", { signal, cache: "no-store" });
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ method: "POST", body: JSON.stringify({ mode: "split" }) });
    expect(fetchMock.mock.calls[2][0]).toBe("/api/demo-calls/demo%2B1/turns/0");
    expect(fetchMock.mock.calls[3][0]).toBe("/api/demo-calls/demo%2B1/end");
  });

  it("reports a stopped call instead of failing silently", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 409 })));
    await expect(appendDemoTurn("demo-1", 3)).rejects.toThrow("The demo call stopped.");
  });

  it("marks only the words that leaked in from the background", () => {
    expect(markLeaked({ text: "Thursday, please. Weather update. And call me.", leaked: "Weather update." })).toEqual([
      { text: "Thursday, please. ", leaked: false },
      { text: "Weather update.", leaked: true },
      { text: " And call me.", leaked: false },
    ]);
    expect(markLeaked({ text: "Yes, it's 411 038.", leaked: "" })).toEqual([{ text: "Yes, it's 411 038.", leaked: false }]);
  });
});

const route: DemoRoute = {
  mode: "split", label: "Krisp split path",
  metrics: { turns: 2, falseBargeIns: 0, bystanderWords: 0, clippedWords: 0, turnStartDelayMs: 113 },
  turns: ["Hello", "Goodbye"].map((text) => ({
    speaker: "caller", text, pauseMs: 1000, bystanderWords: 0, clippedWords: 0, falseBargeIn: false, leaked: "",
  })),
};

describe("scripted demo playback", () => {
  it("reports committed turns and writes the notes once after the last turn", async () => {
    vi.useFakeTimers();
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json({ id: "demo" }))
      .mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", request);
    const saved = vi.fn();
    const saving = vi.fn();
    const playback = playDemoCall(route, new AbortController().signal, saved, saving);
    await vi.advanceTimersByTimeAsync(1000);
    expect(saved.mock.calls).toEqual([[1]]);
    expect(saving).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1000);
    await expect(playback).resolves.toBe("demo");
    expect(saved.mock.calls).toEqual([[1], [2]]);
    expect(saving).toHaveBeenCalledOnce();
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      "/api/demo-calls", "/api/demo-calls/demo/turns/0", "/api/demo-calls/demo/turns/1", "/api/demo-calls/demo/end",
    ]);
  });

  it("finalizes a session even if the user exits before the server returns the ID", async () => {
    const stop = new AbortController();
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json({ id: "demo" }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", request);
    const saved = vi.fn();
    const playback = playDemoCall(route, stop.signal, saved, vi.fn());
    stop.abort();
    await expect(playback).resolves.toBe("demo");
    expect(saved).not.toHaveBeenCalled();
    expect(request).toHaveBeenCalledTimes(2);
    expect(request).toHaveBeenLastCalledWith("/api/demo-calls/demo/end", expect.objectContaining({ keepalive: true }));
  });

  it("interrupts the next pause immediately and preserves previous turns", async () => {
    vi.useFakeTimers();
    const stop = new AbortController();
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json({ id: "demo" }))
      .mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", request);
    const saved = vi.fn();
    const playback = playDemoCall(route, stop.signal, saved, vi.fn());
    await vi.advanceTimersByTimeAsync(1100);
    stop.abort();
    await expect(playback).resolves.toBe("demo");
    expect(saved.mock.calls).toEqual([[1]]);
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      "/api/demo-calls", "/api/demo-calls/demo/turns/0", "/api/demo-calls/demo/end",
    ]);
  });

  it("finalizes after a failed turn while reporting the original failure", async () => {
    vi.useFakeTimers();
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json({ id: "demo" }))
      .mockResolvedValueOnce(new Response(null, { status: 409 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", request);
    const saved = vi.fn();
    const playback = playDemoCall(route, new AbortController().signal, saved, vi.fn());
    const failed = expect(playback).rejects.toThrow("The demo call stopped.");
    await vi.runAllTimersAsync();
    await failed;
    expect(saved).not.toHaveBeenCalled();
    expect(request.mock.calls[2][0]).toBe("/api/demo-calls/demo/end");
  });
});
