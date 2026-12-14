import { describe, expect, it } from "vitest";
import { blockSun, type Quarter } from "../src/plan";

const q = (start: string, solar: number, load: number, sell = 0.1) =>
  ({
    start,
    solar,
    load,
    excluded: 0,
    appliances: 0,
    sell,
    buy: 0.4,
    past: false,
  }) as unknown as Quarter;
const block = { start: "2026-12-15T09:00:00Z", end: "2026-12-15T09:30:00Z" };

describe("the sun covers the house", () => {
  it("covers when the sun gives at least 90 % of the use", () => {
    const s = blockSun(block, [
      q("2026-12-15T09:00:00Z", 0.08, 0.05),
      q("2026-12-15T09:15:00Z", 0.08, 0.05, 0.12),
    ]);
    expect(s?.covers).toBe(true);
    expect(s?.sell).toBeCloseTo(0.11);
  });
  it("does not cover with little sun", () => {
    expect(
      blockSun(block, [q("2026-12-15T09:00:00Z", 0.03, 0.08)])?.covers,
    ).toBe(false);
  });
  it("gives the tiny net demand in W", () => {
    const s = blockSun(block, [
      q("2026-12-15T09:00:00Z", 0.03, 0.037),
      q("2026-12-15T09:15:00Z", 0.03, 0.037),
    ]);
    expect(s?.covers).toBe(false);
    expect(s?.net_w).toBe(28);
  });
  it("is null without solar data", () => {
    expect(
      blockSun(block, [
        { ...q("2026-12-15T09:00:00Z", 0, 0.05), solar: null } as Quarter,
      ]),
    ).toBeNull();
  });
});
