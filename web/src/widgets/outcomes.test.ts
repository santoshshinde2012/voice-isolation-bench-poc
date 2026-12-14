import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import demo from "../../public/demo/runs/enterprise-demo.json";
import { toSummary } from "../domain/runSummary";
import type { RunDocument } from "../domain/types";
import { OverviewView } from "../views/OverviewView";
import { MetricGrid } from "./MetricGrid";
import { Ranking } from "./Ranking";

const sample = demo as RunDocument;

describe("benchmark outcome widgets", () => {
  it("keeps a run with no usable metrics accessible without suggesting a pipeline", () => {
    const run = {
      ...sample, hero: null, architecture: null, kpis: [], headline: "No option could be ranked.",
      points: sample.points.map((point) => ({ ...point, rank: null, score: null })),
    };
    const html = renderToStaticMarkup(createElement(OverviewView, { run }));
    expect(toSummary(run).score).toBeNull();
    expect(html).toContain("No recommendation");
    expect(html).toContain(run.headline);
    expect(html).toContain("Review findings");
    expect(html).not.toContain("Audio routing");
    expect(html).not.toContain("Relative score");
    expect(html).toContain("Compare all");
  });

  it("orders eligible scores by rank and preserves a measured zero", () => {
    const best = sample.points[0];
    const points = [
      { ...best, rank: 2, score: 0, id: "zero", label: "Baseline" },
      { ...best, id: "blocked", label: "Too slow", excludedReason: "Over budget" },
      best,
    ];
    const html = renderToStaticMarkup(createElement(Ranking, { run: { ...sample, points } }));
    expect(html.indexOf(best.label)).toBeLessThan(html.indexOf("Baseline"));
    expect(html).toContain("0.000");
    expect(html).not.toContain("Too slow");
  });

  it("distinguishes missing measurements and pseudo references", () => {
    const kpis = [sample.kpis[0], { ...sample.kpis[1], value: "n/a", delta: "not applicable" }];
    const run = { ...sample, kpis, caveats: ["Pseudo-WER uses a raw transcript."] };
    const html = renderToStaticMarkup(createElement(MetricGrid, { run }));
    expect(html).toContain("Pseudo-WER");
    expect(html).toContain("Not measured");
    expect(html).not.toContain("not applicable");
  });
});
