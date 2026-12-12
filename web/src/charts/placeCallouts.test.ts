import { describe, expect, it } from "vitest";
import { boxesOverlap, placeCallouts, textBox, type PlotBox } from "./placeCallouts";

const plot: PlotBox = { left: 40, top: 16, right: 520, bottom: 230 };

function boxes(result: ReturnType<typeof placeCallouts>) {
  return result.map((item) => textBox(item.text, item.x, item.y, item.anchor));
}

describe("placeCallouts", () => {
  it("keeps distant Raw and Recommended labels inside the plot", () => {
    const result = placeCallouts(
      [
        { id: "rec", x: 120, y: 160, text: "Recommended", priority: 2 },
        { id: "raw", x: 420, y: 60, text: "Raw", priority: 1 },
      ],
      plot,
    );
    expect(result).toHaveLength(2);
    const drawn = boxes(result);
    for (const box of drawn) {
      expect(box.left).toBeGreaterThanOrEqual(plot.left);
      expect(box.right).toBeLessThanOrEqual(plot.right);
      expect(box.top).toBeGreaterThanOrEqual(plot.top);
      expect(box.bottom).toBeLessThanOrEqual(plot.bottom);
    }
    expect(boxesOverlap(drawn[0], drawn[1])).toBe(false);
  });

  it("separates labels when the points sit on top of each other", () => {
    const result = placeCallouts(
      [
        { id: "rec", x: 200, y: 110, text: "Recommended", priority: 2 },
        { id: "raw", x: 208, y: 118, text: "Raw", priority: 1 },
      ],
      plot,
    );
    expect(result).toHaveLength(2);
    const drawn = boxes(result);
    expect(boxesOverlap(drawn[0], drawn[1])).toBe(false);
  });

  it("keeps an above-left label on the left of its point", () => {
    const result = placeCallouts(
      [
        {
          id: "rec",
          x: 240,
          y: 120,
          text: "Recommended",
          priority: 2,
          prefer: "above-left",
          limitRight: 300,
        },
      ],
      plot,
    );
    const box = textBox(result[0].text, result[0].x, result[0].y, result[0].anchor);
    expect(result[0].anchor).toBe("end");
    expect(box.right).toBeLessThanOrEqual(240);
    expect(box.right).toBeLessThan(300);
    expect(box.bottom).toBeLessThan(120);
  });

  it("does not let a label run past the right edge", () => {
    const result = placeCallouts(
      [{ id: "rec", x: 490, y: 40, text: "Recommended", priority: 2 }],
      plot,
    );
    const box = textBox(result[0].text, result[0].x, result[0].y, result[0].anchor);
    expect(box.right).toBeLessThanOrEqual(plot.right);
    expect(box.left).toBeGreaterThanOrEqual(plot.left);
  });
});
