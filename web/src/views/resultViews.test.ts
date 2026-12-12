import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import demo from "../../public/demo/runs/enterprise-demo.json";
import type { RunDocument } from "../domain/types";
import { ArchitectureView } from "./ArchitectureView";
import { CostView } from "./CostView";
import { FullTableView } from "./FullTableView";
import { ReadinessView } from "./ReadinessView";
import { TelephonyVadView } from "./TelephonyVadView";

const run = demo as RunDocument;

describe("detailed benchmark views", () => {
  it("keeps the raw baseline and excluded configuration evidence visible", () => {
    const html = renderToStaticMarkup(createElement(FullTableView, { run }));
    expect(html).toContain("Baseline");
    expect(html).toContain("Reason for exclusion");
    expect(html).toContain("over the latency budget");
    expect(html).toContain('href="/demo/files/summary.csv" download="summary.csv"');
  });

  it("renders separate detector and transcription inputs and direct pipeline downloads", () => {
    const html = renderToStaticMarkup(createElement(ArchitectureView, { run }));
    expect(html).toMatch(/Voice activity detection and barge-in[\s\S]*?>isolated audio</);
    expect(html).toMatch(/Speech-to-text[\s\S]*?>raw caller audio</);
    expect(html).toContain('href="/demo/files/pipeline.yaml" download="pipeline.yaml"');
  });

  it("preserves deployment verdict reasoning and distinguishes an observed zero from missing cost data", () => {
    const readiness = renderToStaticMarkup(createElement(ReadinessView, { run }));
    const cost = renderToStaticMarkup(createElement(CostView, { run }));
    expect(readiness).toContain("RNNoise (local) · Quality · conditional");
    expect(readiness).toContain("WER 24.7% on the split path");
    expect(cost).toContain("$0.00");
    expect(cost).toContain("—");
  });

  it("distinguishes disabled phone simulation from a run that recorded zero false interruptions", () => {
    const measured = renderToStaticMarkup(createElement(TelephonyVadView, { run }));
    const disabled = renderToStaticMarkup(createElement(TelephonyVadView, {
      run: {
        ...run,
        telephony: { enabled: false, title: "8 kHz telephony check is off", text: "", rows: [] },
      },
    }));
    expect(measured).toContain(">0.00<");
    expect(measured).toContain("8 kHz phone channel results");
    expect(disabled).toContain("8 kHz telephony check is off");
    expect(disabled).not.toContain("8 kHz phone channel results");
    expect(disabled).toContain("Voice detection thresholds");
  });
});
