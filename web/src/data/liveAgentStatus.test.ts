import { describe, expect, it } from "vitest";
import { parseLiveAgentStatus } from "./liveAgentStatus";

describe("live agent status", () => {
  it("shows only the explicitly available loopback clients", () => {
    const modeUrls = {
      raw: "http://127.0.0.1:7862/client",
      isolated: "http://localhost:7863/client/",
      split: "http://[::1]:7864/client",
    };
    expect(parseLiveAgentStatus({ available: true, modeUrls }).destinations).toEqual([
      { mode: "raw", url: modeUrls.raw },
      { mode: "isolated", url: modeUrls.isolated },
      { mode: "split", url: modeUrls.split },
    ]);
    expect(parseLiveAgentStatus({ available: false, modeUrls }).destinations).toEqual([]);
  });

  it("rejects external, authenticated, and non-client URLs", () => {
    const modeUrls = {
      raw: "https://localhost.example.com/client",
      isolated: "http://localhost@127.0.0.1:7862/client",
      split: "http://127.0.0.1:7862/api/offer",
    };
    expect(parseLiveAgentStatus({ available: true, modeUrls }).destinations).toEqual([]);
    expect(parseLiveAgentStatus(null).destinations).toEqual([]);
  });
});
