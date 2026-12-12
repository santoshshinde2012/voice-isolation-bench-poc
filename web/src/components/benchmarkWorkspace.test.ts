import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { newBenchmarkDraft } from "../domain/benchmarkDraft";
import type { Catalog, RunSummary } from "../domain/types";
import { workspaceHref } from "../domain/workspaceRoute";
import { BenchmarkSetup } from "./BenchmarkSetup";
import { RunLibrary } from "./RunLibrary";

const noop = () => undefined;
const catalog: Catalog = {
  presets: [{ name: "sample", label: "Sample calls", detail: "4 recordings" }],
  scenarios: [{ id: "phone", label: "Phone calls" }, { id: "call_center", label: "Call center" }],
  compliance: [], networks: [], defaultNetwork: "us_hosted", defaultMonthlyHours: 0,
  voiceBudgetMs: 100, maxRecordings: 4, krisp: { status: "ready", model: "VIVA-tel" },
};
const phone: RunSummary = {
  id: "phone-run", headline: "Voice isolation benchmark", scenario: "phone", created: "2026-12-10T10:11:12Z",
  recommendedLabel: "Krisp Voice Isolation", recommendedPlacement: "Front of speech recognition", score: 84, fileCount: 1,
};
const callCenter: RunSummary = {
  ...phone, id: "center-run", scenario: "call_center", created: "2026-12-11T10:11:13Z", fileCount: 2,
};

function renderLibrary(search = "", scenario = "") {
  return renderToStaticMarkup(createElement(RunLibrary, {
    runs: [phone, callCenter], scenarios: catalog.scenarios, search, scenario,
    onSearch: noop, onScenario: noop, onOpen: noop,
  }));
}

function renderComposer(files: File[], busy = false) {
  return renderToStaticMarkup(createElement(BenchmarkSetup, {
    catalog, form: newBenchmarkDraft(catalog), files, busy,
    onChange: noop, onFiles: noop, onRun: noop, onPreset: noop,
  }));
}

function downloadLink(runId: string) {
  return workspaceHref({ screen: "results", runId, view: "downloads" }).replaceAll("&", "&amp;");
}

describe("saved benchmarks", () => {
  it("gives two runs with the same recommendation separate names, times, counts, and downloads", () => {
    const html = renderLibrary();
    expect(html).toContain("Search saved benchmarks");
    expect(html).toContain("All environments");
    expect(html).toContain("<h3>Phone calls</h3>");
    expect(html).toContain("<h3>Call center</h3>");
    expect(html).toContain(phone.created);
    expect(html).toContain(callCenter.created);
    expect(html).toContain("1 recording");
    expect(html).toContain("2 recordings");
    expect(html).toContain(downloadLink(phone.id));
    expect(html).toContain(downloadLink(callCenter.id));
  });

  it("combines the environment filter with multi-word search", () => {
    const html = renderLibrary("krisp 2 recordings", "call_center");
    expect(html).toContain("1 of 2 benchmarks");
    expect(html).toContain(downloadLink(callCenter.id));
    expect(html).not.toContain(downloadLink(phone.id));
    const empty = renderLibrary("krisp 2 recordings", "phone");
    expect(empty).toContain("No matching benchmarks");
    expect(empty).toContain("Clear filters");
  });
});

describe("benchmark composer", () => {
  it("shows call environment and Krisp before advanced settings and keeps one submit action", () => {
    const html = renderComposer([new File(["wav"], "support.wav")]);
    expect(html.indexOf("Call environment")).toBeLessThan(html.indexOf("Advanced settings"));
    expect(html.indexOf("Include Krisp")).toBeLessThan(html.indexOf("Advanced settings"));
    expect(html).toContain("support.wav");
    expect(html).toContain("Use sample recordings");
    expect(html.match(/type="submit"/g)).toHaveLength(1);
    expect(html).toMatch(/type="submit">Run benchmark/);
  });

  it("keeps submission disabled without audio and while running", () => {
    expect(renderComposer([])).toMatch(/type="submit" disabled=""/);
    const scoring = renderComposer([new File(["wav"], "support.wav")], true);
    expect(scoring).toMatch(/<fieldset class="composer-fieldset composer-surface" disabled=""/);
    expect(scoring).toContain("Running benchmark…");
  });
});
