import { describe, expect, it } from "vitest";
import { limitPayload } from "../src/reservation";
import { plannerEtaParts } from "../src/set-meter";

describe("reservation limit per set", () => {
  it("sends W for all sets together", () => {
    expect(
      limitPayload({ battery: "limit", battery_max_charge_w: 2400 }),
    ).toEqual({ battery_max_charge_w: 2400 });
  });
  it("sends W per set, without rounding through A", () => {
    expect(
      limitPayload({
        battery: "limit",
        battery_max_charge_w: 800,
        limit_per_set: true,
      }),
    ).toEqual({
      battery_max_charge_w_per_set: 800,
    });
  });
  it("sends nothing without a limit", () => {
    expect(
      limitPayload({
        battery: "hold",
        battery_max_charge_w: 800,
        limit_per_set: true,
      }),
    ).toEqual({});
  });
});

describe("what the planner counts with", () => {
  it("gives charging, delivering and the round trip in %", () => {
    expect(plannerEtaParts({ eta_in: 0.95, eta_out: 0.94 })).toEqual({
      in: 95,
      out: 94,
      rte: 89,
    });
  });
});

describe("the limit of a saved reservation", () => {
  it("shows per set when the backend keeps it, else the total", async () => {
    const { savedLimit } = await import("../src/reservation");
    expect(
      savedLimit({ battery: "limit", battery_max_charge_w_per_set: 800 }),
    ).toEqual({ w: 800, perSet: true });
    expect(savedLimit({ battery: "limit", battery_max_charge_a: 3.5 })).toEqual(
      { w: 805, perSet: true },
    );
    expect(
      savedLimit({ battery: "limit", battery_max_charge_w: 2415 }),
    ).toEqual({ w: 2415, perSet: false });
    expect(savedLimit({ battery: "hold" })).toBeNull();
  });
});
