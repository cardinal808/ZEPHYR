import { describe, expect, it } from "vitest";
import { flexBars, type FlexBlock, type Quarter } from "../src/plan";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const q = (start: string) => ({ start }) as unknown as Quarter;
const quarters = Array.from({ length: 16 }, (_, i) =>
  q(new Date(Date.UTC(2026, 11, 23, 2, i * 15)).toISOString()),
);
const at = (h: number, m: number) =>
  new Date(Date.UTC(2026, 11, 23, h, m)).toISOString();
const load = (
  start: string,
  end: string,
  extra: Partial<FlexBlock> = {},
): FlexBlock => ({
  key: "boiler",
  name: "Boiler",
  planned_by: null,
  start,
  end,
  kw: 2,
  kwh: 5,
  cost: 0.94,
  battery: "free",
  ...extra,
});

describe("loads ZEPHYR plans itself in the plan", () => {
  it("places a planned load on the time axis, marked as own", () => {
    const [b] = flexBars(quarters, [], [load(at(2, 30), at(3, 30))]);
    expect(b.own).toBe(true);
    expect(b.left).toBe(2);
    expect(b.width).toBe(4);
    expect(b.row).toBe(0);
  });

  it("puts an own load on a row under a fixed block in the same quarter", () => {
    const bars = flexBars(
      quarters,
      [load(at(2, 0), at(3, 0), { key: "evcc", planned_by: "evcc" })],
      [load(at(2, 0), at(3, 0))],
    );
    expect(bars.map((b) => [b.own, b.row])).toEqual([
      [false, 0],
      [true, 1],
    ]);
  });

  it("draws every part of a plan with gaps", () => {
    const bars = flexBars(
      quarters,
      [],
      [
        load(at(2, 0), at(5, 0), {
          blocks: [
            { start: at(2, 0), end: at(2, 45), power_w: 2000 },
            { start: at(4, 0), end: at(5, 0), power_w: 2000 },
          ],
        }),
      ],
    );
    expect(bars.map((b) => [b.left, b.width, b.row])).toEqual([
      [0, 3, 0],
      [8, 4, 0],
    ]);
  });

  it("has its texts in both languages", () => {
    for (const k of ["own_title", "own_line_parts", "tip_own", "legend_own"]) {
      expect((nl.plan as Record<string, string>)[k]).toBeTruthy();
      expect((en.plan as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
