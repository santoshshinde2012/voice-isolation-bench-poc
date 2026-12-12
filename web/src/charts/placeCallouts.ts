export interface PlotBox {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export type CalloutPrefer = "above-left" | "above-right";

export interface Anchor {
  id: string;
  x: number;
  y: number;
  text: string;
  priority: number;
  prefer?: CalloutPrefer;
  /** Label box must end before this x, so it cannot cross a budget line. */
  limitRight?: number;
}

export type TextAnchor = "start" | "end";

export interface Callout {
  id: string;
  text: string;
  x: number;
  y: number;
  anchor: TextAnchor;
  leaderX: number;
  leaderY: number;
}

export interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

const CHAR_W = 6.6;
const LINE_H = 16;

export function textBox(text: string, x: number, y: number, anchor: TextAnchor): Box {
  const width = Math.max(24, text.length * CHAR_W);
  const left = anchor === "start" ? x : x - width;
  const top = y - 12;
  return { left, top, right: left + width, bottom: top + LINE_H };
}

function inside(box: Box, plot: PlotBox): boolean {
  const pad = 2;
  return (
    box.left >= plot.left + pad &&
    box.right <= plot.right - pad &&
    box.top >= plot.top + pad &&
    box.bottom <= plot.bottom - pad
  );
}

export function boxesOverlap(a: Box, b: Box, gap = 4): boolean {
  return !(
    a.right + gap <= b.left ||
    b.right + gap <= a.left ||
    a.bottom + gap <= b.top ||
    b.bottom + gap <= a.top
  );
}

const OFFSETS: { dx: number; dy: number; anchor: TextAnchor }[] = [
  { dx: 12, dy: -16, anchor: "start" },
  { dx: -12, dy: -16, anchor: "end" },
  { dx: 14, dy: 18, anchor: "start" },
  { dx: -14, dy: 18, anchor: "end" },
  { dx: 18, dy: 2, anchor: "start" },
  { dx: -18, dy: 2, anchor: "end" },
  { dx: 12, dy: -32, anchor: "start" },
  { dx: -12, dy: -32, anchor: "end" },
  { dx: 12, dy: 34, anchor: "start" },
  { dx: -12, dy: 34, anchor: "end" },
];

const BIAS: Record<CalloutPrefer, { dx: number; dy: number; anchor: TextAnchor }[]> = {
  "above-left": [
    { dx: -16, dy: -18, anchor: "end" },
    { dx: -18, dy: -34, anchor: "end" },
    { dx: -14, dy: -8, anchor: "end" },
  ],
  "above-right": [
    { dx: 18, dy: -42, anchor: "start" },
    { dx: 22, dy: -28, anchor: "start" },
    { dx: 14, dy: -52, anchor: "start" },
  ],
};

function offsetsFor(anchor: Anchor) {
  return anchor.prefer ? [...BIAS[anchor.prefer], ...OFFSETS] : OFFSETS;
}

/** Place Raw and Recommended labels so they stay inside the plot and do not touch. */
export function placeCallouts(anchors: Anchor[], plot: PlotBox): Callout[] {
  const placed: { callout: Callout; box: Box }[] = [];
  const sorted = [...anchors].sort((a, b) => b.priority - a.priority);
  for (const anchor of sorted) {
    let chosen: { callout: Callout; box: Box } | null = null;
    for (const offset of offsetsFor(anchor)) {
      const x = anchor.x + offset.dx;
      const y = anchor.y + offset.dy;
      const box = textBox(anchor.text, x, y, offset.anchor);
      if (anchor.limitRight != null && box.right > anchor.limitRight) continue;
      if (!inside(box, plot) || placed.some((item) => boxesOverlap(item.box, box))) continue;
      chosen = {
        box,
        callout: {
          id: anchor.id,
          text: anchor.text,
          x,
          y,
          anchor: offset.anchor,
          leaderX: anchor.x,
          leaderY: anchor.y,
        },
      };
      break;
    }
    if (!chosen) {
      for (let step = 0; step < 6 && !chosen; step += 1) {
        const x = plot.left + 8 + step * 86;
        const y = plot.top + 18;
        const box = textBox(anchor.text, x, y, "start");
        if (anchor.limitRight != null && box.right > anchor.limitRight) continue;
        if (!inside(box, plot) || placed.some((item) => boxesOverlap(item.box, box))) continue;
        chosen = {
          box,
          callout: {
            id: anchor.id,
            text: anchor.text,
            x,
            y,
            anchor: "start",
            leaderX: anchor.x,
            leaderY: anchor.y,
          },
        };
      }
    }
    if (chosen) placed.push(chosen);
  }
  return placed.map((item) => item.callout);
}
