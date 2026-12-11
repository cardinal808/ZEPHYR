import { describe, expect, it } from "vitest";

import {
  type HouseTemperature,
  houseLine,
  houseOutlook,
  housePoints,
  houseSlope,
} from "../src/house-temp";

const base: HouseTemperature = {
  mode: "heat",
  heating_limit_c: 16,
  cooling_limit_c: 22,
  fit: {
    kwh_per_degree_day: 0.8,
    kwh_per_cooling_degree_day: 0.5,
    base_kwh: { workday: 10, weekend: 12 },
    removed: ["2026-01-03"],
    active: true,
  },
  points: [
    ["2026-01-02", "workday", 5, 0, 14],
    ["2026-01-03", "weekend", 8, 1, 30],
  ],
  today_kwh: 1.2,
  tomorrow_kwh: null,
  learned_at: null,
};

describe("house temperature", () => {
  it("reads the points and marks the removed days", () => {
    expect(housePoints(base)).toEqual([
      { date: "2026-01-02", kind: "workday", x: 5, kwh: 14, removed: false },
      { date: "2026-01-03", kind: "weekend", x: 8, kwh: 30, removed: true },
    ]);
  });

  it("uses the cooling degree days when only cooling", () => {
    const cool = { ...base, mode: "cool" as const };
    expect(housePoints(cool)[1].x).toBe(1);
    expect(houseSlope(cool)).toBe(0.5);
  });

  it("draws the line per day kind", () => {
    expect(houseLine(base, "weekend", 10)).toBe(20);
    expect(houseLine({ ...base, fit: null }, "workday", 1)).toBeNull();
  });

  it("speaks of tomorrow when known, else today", () => {
    expect(houseOutlook(base)).toEqual({ day: "today", kwh: 1.2 });
    expect(houseOutlook({ ...base, tomorrow_kwh: -2 })).toEqual({
      day: "tomorrow",
      kwh: -2,
    });
    expect(houseOutlook({ ...base, today_kwh: null })).toBeNull();
  });
});
