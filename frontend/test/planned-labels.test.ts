import { describe, expect, it } from "vitest";
import { flexBars, type FlexBlock, type Quarter } from "../src/plan";

const q = (start: string) => ({ start }) as unknown as Quarter;
const quarters = Array.from({ length: 24 }, (_, i) =>
  q(new Date(Date.UTC(2027, 0, 2, 10, i * 15)).toISOString()),
);
const at = (h: number, m: number) =>
  new Date(Date.UTC(2027, 0, 2, h, m)).toISOString();
const part = (h1: number, m1: number, h2: number, m2: number, w: number) => ({
  start: at(h1, m1),
  end: at(h2, m2),
  power_w: w,
});
const load = (blocks: FlexBlock["blocks"]): FlexBlock => ({
  key: "airco",
  name: "Airco",
  planned_by: null,
  start: blocks![0].start,
  end: blocks![blocks!.length - 1].end,
  kw: 0.2,
  kwh: 0.33,
  cost: 0.05,
  battery: "free",
  blocks,
});

describe("labels of planned loads", () => {
  it("makes touching parts of one load a single bar with one label", () => {
    const bars = flexBars(
      quarters,
      [],
      [
        load([
          part(10, 0, 10, 30, 2),
          part(10, 30, 11, 0, 138),
          part(11, 0, 11, 15, 246),
          part(11, 15, 12, 0, 15),
        ]),
      ],
    );
    expect(bars).toHaveLength(1);
    expect(bars[0].left).toBe(0);
    expect(bars[0].width).toBe(8);
    expect(bars[0].label).toBe(true);
  });

  it("labels only the first part of a load with a gap", () => {
    const bars = flexBars(
      quarters,
      [],
      [load([part(10, 0, 10, 30, 2000), part(12, 0, 13, 0, 2000)])],
    );
    expect(bars.map((b) => [b.left, b.width, b.label])).toEqual([
      [0, 2, true],
      [8, 4, false],
    ]);
  });

  it("merges parts given out of order", () => {
    const bars = flexBars(
      quarters,
      [],
      [load([part(10, 30, 11, 0, 1), part(10, 0, 10, 30, 1)])],
    );
    expect(bars).toHaveLength(1);
    expect(bars[0].width).toBe(4);
  });
});
