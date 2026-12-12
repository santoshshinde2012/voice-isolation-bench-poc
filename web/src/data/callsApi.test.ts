import { afterEach, describe, expect, it, vi } from "vitest";
import { callNotesHref, readCall, readCalls } from "./callsApi";

afterEach(() => vi.unstubAllGlobals());

describe("call records", () => {
  it("uses same-origin, uncached calls and URLs safe for provider identifiers", async () => {
    const id = "call+example";
    const index = { calls: [{ id, startedAt: "2026-12-12T10:00:00Z", endedAt: null, status: "in_progress", summary: null }] };
    const detail = { ...index.calls[0], transcript: [] };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(Response.json(index))
      .mockResolvedValueOnce(Response.json(detail));
    vi.stubGlobal("fetch", fetchMock);
    const { signal } = new AbortController();

    await expect(readCalls(signal)).resolves.toEqual(index.calls);
    await expect(readCall(id, signal)).resolves.toEqual(detail);
    expect(fetchMock).toHaveBeenNthCalledWith(1, "/api/calls", { signal, cache: "no-store" });
    expect(fetchMock).toHaveBeenNthCalledWith(2, "/api/calls/call%2Bexample", { signal, cache: "no-store" });
    expect(callNotesHref(id)).toBe("/api/calls/call%2Bexample/notes.md");
  });
});
