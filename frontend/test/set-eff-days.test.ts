import { describe, expect, it } from "vitest";
import {
  setEffCounts,
  togetherSet,
  type BatteryDaysSet,
  type BatteryDaysView,
} from "../src/sets";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const set = (days: number | null | undefined): BatteryDaysSet => ({
  id: "a",
  number: 1,
  name: null,
  efficiency: 0.94,
  efficiency_days: days,
  efficiency_meter: 0.77,
  standby_w: 9,
});
const week = (
  extra: Partial<BatteryDaysView["week"]>,
): BatteryDaysView["week"] => ({
  solar_battery: 0,
  grid_battery: 0,
  charged: 0,
  delivered: 0,
  cycles: null,
  efficiency: 0.79,
  grid_price: null,
  ...extra,
});

describe("efficiency per set: days and together", () => {
  it("does not count a set figure over 3 days as a weekly figure", () => {
    expect(setEffCounts(set(3))).toBe(false);
    expect(setEffCounts(set(5))).toBe(true);
    // An older backend without days: as before.
    expect(setEffCounts(set(undefined))).toBe(true);
    expect(nl.sets.eff_set_few).toContain("{n}");
    expect(en.sets.eff_set_few).toContain("{n}");
  });

  it("takes together from the sets, not from the cost log", () => {
    expect(
      togetherSet(week({ efficiency_sets: 0.86, efficiency_sets_n: 2 }), 3),
    ).toEqual({ key: "eff_set_n", set: 0.86, n: 2 });
    expect(
      togetherSet(week({ efficiency_sets: 0.86, efficiency_sets_n: 3 }), 3).key,
    ).toBe("eff_set");
  });

  it("shows a dash when no set counts", () => {
    expect(
      togetherSet(week({ efficiency_sets: null, efficiency_sets_n: 0 }), 3).set,
    ).toBeNull();
  });
});
