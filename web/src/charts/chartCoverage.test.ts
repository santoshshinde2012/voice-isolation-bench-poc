import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import demo from "../../public/demo/runs/enterprise-demo.json";
import type { RunDocument } from "../domain/types";
import { LatencyChart } from "./LatencyChart";
import { TradeoffCharts } from "./TradeoffCharts";

const run = demo as RunDocument;

describe("trade-off charts", () => {
  it("plots the zero-latency raw baseline and measurable unranked configurations", () => {
    const markup = renderToStaticMarkup(createElement(TradeoffCharts, {
      points: run.points,
      voiceBudgetMs: run.voiceBudgetMs,
      rankingBudgetMs: run.budgetMs,
    }));

    expect(markup).toContain('aria-label="Raw, No isolation. Added latency 0 ms, Word error rate 28.6%"');
    expect(markup).toContain('aria-label="noisereduce, Split path. Added latency 2,012 ms, Word error rate 27.1%"');
    expect(markup).toContain("over the latency budget");
    expect(markup).toContain("100 ms ranking limit");
  });

  it("lists missing measurements without plotting or replacing them with zeros", () => {
    const markup = renderToStaticMarkup(createElement(TradeoffCharts, {
      points: [{ ...run.points[0], werPct: null }],
      voiceBudgetMs: 300,
      rankingBudgetMs: null,
    }));

    expect(markup).toContain("No configuration has both measurements");
    expect(markup).toContain("<td>Not measured</td>");
    expect(markup).not.toContain("300 ms");
  });

  it("omits the budget marker when the ranking limit is zero", () => {
    const markup = renderToStaticMarkup(createElement(TradeoffCharts, {
      points: run.points,
      voiceBudgetMs: 300,
      rankingBudgetMs: 0,
    }));

    expect(markup).not.toContain("chart-budget-line");
    expect(markup).not.toContain("0 ms ranking limit");
  });
});

describe("deployment latency chart", () => {
  it("exposes the actual p95 total and component estimates without a mouse", () => {
    const markup = renderToStaticMarkup(createElement(LatencyChart, {
      bars: run.latencyBars,
      voiceBudgetMs: run.voiceBudgetMs,
    }));

    expect(markup).toContain("345 ms");
    expect(markup).toContain("Network p95: 300 ms");
    expect(markup).toContain("300 ms and 500 ms");
  });
});
