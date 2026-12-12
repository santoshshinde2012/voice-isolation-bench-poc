import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import demo from "../../public/demo/runs/enterprise-demo.json";
import type { RunDocument } from "../domain/types";
import { DetailsView } from "./DetailsView";

describe("benchmark details", () => {
  it("groups all technical sections behind two collapsed categories with direct links", () => {
    const html = renderToStaticMarkup(createElement(DetailsView, { run: demo as RunDocument }));

    expect(html.match(/<details name=/g)).toHaveLength(2);
    expect(html).toContain("<summary>Benchmark analysis</summary>");
    expect(html).toContain("<summary>Deployment planning</summary>");
    expect(html).not.toMatch(/<details[^>]*\bopen\b/);
    expect(html).toContain("<dt>Ranking limit</dt><dd>100 ms</dd>");
    expect(html).toContain("<dt>8 kHz test</dt><dd>Run</dd>");
    expect(html).toContain(">Trade-offs</h3>");
    for (const view of ["findings", "table", "telephony", "architecture", "cost", "readiness"]) {
      expect(html).toContain(`href="/?run=enterprise-demo&amp;view=${view}"`);
    }
  });
});
