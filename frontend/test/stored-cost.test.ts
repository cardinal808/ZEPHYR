import { describe, expect, it } from "vitest";

import { storedCost } from "../src/now";

const sc = (kwh: number, cost: number, avg: number | null) => ({
  kwh,
  cost,
  avg,
  solar_kwh: 0,
  grid_kwh: kwh,
  solar_cost: 0,
  grid_cost: cost,
});

describe("what the charge in the battery cost", () => {
  it("total and average in ct/kWh", () => {
    expect(storedCost({ energy_kwh: 5, stored_cost: sc(5, 1.1, 0.22) })).toEqual({
      cost: 1.1,
      avg_ct: 22,
      partial_kwh: null,
    });
  });
  it("says over how many kWh when the origin of part of the charge is unknown", () => {
    expect(storedCost({ energy_kwh: 8, stored_cost: sc(3, 0.6, 0.2) })?.partial_kwh).toBe(3);
  });
  it("nothing without a cost log or an average", () => {
    expect(storedCost({ energy_kwh: 5, stored_cost: null })).toBeNull();
    expect(storedCost({ energy_kwh: 5 })).toBeNull();
    expect(storedCost({ energy_kwh: 0, stored_cost: sc(0.01, 0.003, null) })).toBeNull();
  });
});
