import { describe, expect, it } from "vitest";
import { flexAt, flexBars, type FlexBlock, type Quarter } from "../src/plan";

const q = (start: string) => ({ start }) as unknown as Quarter;
const quarters = Array.from({ length: 8 }, (_, i) =>
  q(new Date(Date.UTC(2026, 11, 19, 22, i * 15)).toISOString()),
);
const block = (start: string, end: string): FlexBlock => ({
  key: "evcc_garage",
  name: "Laadpaal garage",
  planned_by: "evcc",
  start,
  end,
  kw: 11,
  kwh: 8.25,
  cost: 2.41,
  battery: "hold",
});

describe("fixed blocks from the flexible load API in the plan", () => {
  it("places a block on the time axis", () => {
    const [b] = flexBars(quarters, [
      block("2026-12-19T22:15:00Z", "2026-12-19T23:00:00Z"),
    ]);
    expect(b.left).toBe(1);
    expect(b.width).toBe(3);
    expect(b.row).toBe(0);
  });

  it("puts overlapping blocks on their own row and skips blocks outside", () => {
    const bars = flexBars(quarters, [
      block("2026-12-19T22:00:00Z", "2026-12-19T23:00:00Z"),
      block("2026-12-19T22:30:00Z", "2026-12-19T23:30:00Z"),
      block("2026-12-20T05:00:00Z", "2026-12-20T06:00:00Z"),
    ]);
    expect(bars.map((b) => b.row)).toEqual([0, 1]);
  });

  it("finds the blocks of a quarter for the tooltip", () => {
    const f = [block("2026-12-19T22:15:00Z", "2026-12-19T23:00:00Z")];
    expect(flexAt(quarters[0], f)).toHaveLength(0);
    expect(flexAt(quarters[1], f)).toHaveLength(1);
    expect(flexAt(quarters[4], f)).toHaveLength(0);
  });
});

describe("a block with gaps (#766)", () => {
  it("draws and finds each part", () => {
    const b: FlexBlock = {
      ...block("2026-12-19T22:00:00Z", "2026-12-19T24:00:00Z"),
      blocks: [
        {
          start: "2026-12-19T22:00:00Z",
          end: "2026-12-19T22:30:00Z",
          power_w: 11000,
        },
        {
          start: "2026-12-19T23:15:00Z",
          end: "2026-12-19T23:45:00Z",
          power_w: 11000,
        },
      ],
    };
    expect(flexBars(quarters, [b]).map((x) => [x.left, x.width])).toEqual([
      [0, 2],
      [5, 2],
    ]);
    expect(flexAt(quarters[3], [b])).toHaveLength(0);
    expect(flexAt(quarters[5], [b])).toHaveLength(1);
  });
});
