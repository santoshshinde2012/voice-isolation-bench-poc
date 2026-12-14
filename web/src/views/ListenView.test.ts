import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import demo from "../../public/demo/runs/enterprise-demo.json";
import type { RunDocument } from "../domain/types";
import { ListenView } from "./ListenView";

const run = demo as RunDocument;

describe("listening comparison", () => {
  it("keeps the original and recommendation prominent and preserves other versions and transcript annotations", () => {
    const file = run.listen[0];
    const html = renderToStaticMarkup(createElement(ListenView, {
      run: {
        ...run,
        listen: [{
          ...file,
          players: [...file.players, {
            option: "rnnoise", label: "RNNoise", role: "other", recommended: false, url: "/demo/alternate.wav",
          }],
        }],
      },
    }));

    expect(html).toContain('aria-label="Original audio player"');
    expect(html).toContain('aria-label="Krisp Voice Isolation player"');
    expect(html).toContain('download="call-01-raw.wav"');
    expect(html).toContain('download="call-01-krisp.wav"');
    expect(html).toContain("<summary>Other audio versions</summary>");
    expect(html).toContain('preload="none" src="/demo/alternate.wav"');
    expect(html).toContain("synthetic tones");
    expect(html).toContain("Keep the same position");
    expect(html).toContain("Split path");
    expect(html).toContain("Bystander word ");
    expect(html).toContain("Dropped word ");
  });
});
