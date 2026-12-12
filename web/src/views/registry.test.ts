import { describe, expect, it } from "vitest";
import { TABS } from "./registry";

describe("section navigation", () => {
  it("keeps every product section on one row of unique tabs", () => {
    expect(TABS.map((tab) => tab.label)).toEqual([
      "Overview",
      "Cost at Scale",
      "Readiness",
      "Architecture",
      "Listen",
      "Telephony & VAD",
      "Findings",
      "Full Table",
    ]);
    expect(new Set(TABS.map((tab) => tab.id)).size).toBe(TABS.length);
  });
});
