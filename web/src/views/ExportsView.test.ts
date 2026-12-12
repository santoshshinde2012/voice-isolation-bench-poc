import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import demo from "../../public/demo/runs/enterprise-demo.json";
import type { RunDocument } from "../domain/types";
import { ExportsView } from "./ExportsView";

const run = demo as RunDocument;

describe("benchmark downloads", () => {
  it("groups saved demo artifacts and downloads every available comparison recording", () => {
    const markup = renderToStaticMarkup(createElement(ExportsView, { run }));
    expect(markup).toContain("Report and charts");
    expect(markup).toContain("Measurement data");
    expect(markup).toContain("Pipeline and integrations");
    expect(markup).toContain('href="/demo/files/report.md" download="report.md"');
    expect(markup).toContain('href="/demo/files/summary.csv" download="summary.csv"');
    expect(markup).toContain('href="/demo/files/pipeline.yaml" download="pipeline.yaml"');
    expect(markup).toContain('href="/demo/audio/call-01/raw.wav" download="call-01-raw.wav"');
    expect(markup).toContain('href="/demo/audio/call-01/krisp.wav" download="call-01-krisp.wav"');
  });

  it("keeps unfamiliar files available and states when comparison audio is unavailable", () => {
    const markup = renderToStaticMarkup(createElement(ExportsView, {
      run: { ...run, downloads: [{ name: "future.log", url: "/demo/files/future.log" }], listen: [] },
    }));
    expect(markup).toContain("Additional files");
    expect(markup).toContain('href="/demo/files/future.log" download="future.log"');
    expect(markup).toContain("No audio files were saved for this run.");
    expect(markup).not.toContain("Pipeline and integrations");
  });
});
