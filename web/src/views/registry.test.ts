import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TabNav } from "../components/TabNav";
import { TABS } from "./registry";

describe("section navigation", () => {
  it("limits primary navigation to the workflow and keeps the detailed views linkable", () => {
    expect(TABS.filter((tab) => !tab.inDetails).map((tab) => tab.id)).toEqual([
      "overview", "listen", "downloads", "details",
    ]);
    expect(TABS.filter((tab) => tab.inDetails).map((tab) => tab.id)).toEqual([
      "findings", "table", "telephony", "architecture", "cost", "readiness",
    ]);
    expect(new Set(TABS.map((tab) => tab.id)).size).toBe(TABS.length);
    const html = renderToStaticMarkup(createElement(TabNav, {
      tabs: TABS, active: "architecture", runId: "enterprise-demo", onChange: () => {},
    }));
    expect(html).toContain('view=details" aria-current="page">Details');
    expect(html).not.toContain("view=architecture");
  });
});

describe("saved benchmark", () => {
  it("renders every results view with the bundled demo document", async () => {
    const { default: demo } = await import("../../public/demo/runs/enterprise-demo.json");
    const run = demo as import("../domain/types").RunDocument;
    for (const tab of TABS) {
      expect(renderToStaticMarkup(tab.render(run, () => {})).trim(), tab.label).not.toBe("");
    }
  });
});
