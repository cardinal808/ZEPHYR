import { describe, expect, it } from "vitest";

import { storedCost } from "../src/now";
import en from "../src/locales/en.json";
import nl from "../src/locales/nl.json";

const sc = (
  kwh: number,
  cost: number,
  avg: number | null,
  avg_out: number | null = null,
  eta_out: number | null = null,
) => ({
  kwh,
  cost,
  avg,
  avg_out,
  eta_out,
  solar_kwh: 0,
  grid_kwh: kwh,
  solar_cost: 0,
  grid_cost: cost,
});

describe("what the energy in the battery cost", () => {
  it("total and price per kWh charged in ct/kWh", () => {
    expect(storedCost({ energy_kwh: 9, stored_cost: sc(9, 1.719, 0.191) })).toEqual({
      cost: 1.719,
      avg_ct: 19.1,
      out: null,
      partial_kwh: null,
    });
  });
  it("the estimate out of the battery with the planner's efficiency", () => {
    const r = storedCost({
      energy_kwh: 9,
      stored_cost: sc(9, 1.719, 0.191, 0.21705, 0.88),
    });
    expect(r?.out?.ct).toBeCloseTo(21.7, 1);
    expect(r?.out?.eta_pct).toBeCloseTo(88, 5);
  });
  it("says over how many kWh when the origin of part of the charge is unknown", () => {
    expect(storedCost({ energy_kwh: 8, stored_cost: sc(3, 0.6, 0.2) })?.partial_kwh).toBe(3);
  });
  it("nothing without a cost log or a price", () => {
    expect(storedCost({ energy_kwh: 5, stored_cost: null })).toBeNull();
    expect(storedCost({ energy_kwh: 5 })).toBeNull();
    expect(storedCost({ energy_kwh: 0, stored_cost: sc(0.01, 0.003, null) })).toBeNull();
  });
  it("the price out of the battery reads as an estimate", () => {
    expect(nl.battery.stored_cost_out).toContain("ca.");
    expect(en.battery.stored_cost_out).toContain("approx.");
    expect(nl.battery.stored_cost_out_title).toMatch(/^Een schatting/);
    expect(en.battery.stored_cost_out_title).toMatch(/^An estimate/);
  });
  it("the total does not read as the state of charge", () => {
    expect(nl.battery.stored_cost).toMatch(/^Kostprijs inhoud/);
    expect(en.battery.stored_cost).toMatch(/^Cost of contents/);
  });
});
