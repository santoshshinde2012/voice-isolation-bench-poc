import { afterEach, describe, expect, it, vi } from "vitest";
import { appendDemoTurn, endDemoCall, markLeaked, readDemoRoutes, startDemoCall } from "./demoCall";

afterEach(() => vi.unstubAllGlobals());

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
