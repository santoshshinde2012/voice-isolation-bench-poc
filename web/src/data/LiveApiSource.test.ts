import { afterEach, describe, expect, it, vi } from "vitest";
import { LiveApiSource } from "./LiveApiSource";

afterEach(() => vi.unstubAllGlobals());

describe("Krisp choice in browser requests", () => {
  it("sends the explicit Krisp choice with uploaded recordings and presets", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) => Response.json({}));
    vi.stubGlobal("fetch", fetchMock);
    const source = new LiveApiSource();

    await source.runUploads({
      files: [new File(["audio"], "call.wav")],
      form: { budgetMs: 100, scenario: "phone", telephony: true, monthlyHours: 0, compliance: [],
        network: "", transcripts: "", krisp: "off" },
    });
    const upload = fetchMock.mock.calls[0][1]?.body as FormData;
    expect(upload.get("krisp")).toBe("off");
    expect(upload.has("files")).toBe(true);

    await source.runPreset("mixed", "live");
    expect(fetchMock).toHaveBeenLastCalledWith("/api/presets/mixed?krisp=live", { method: "POST" });
  });
});
