import { describe, expect, it } from "vitest";
import { limitPayload } from "../src/reservation";
import { plannerEtaParts } from "../src/set-meter";

describe("reservation limit per set", () => {
  it("sends W for all sets together", () => {
    expect(
      limitPayload({ battery: "limit", battery_max_charge_w: 2400 }),
    ).toEqual({ battery_max_charge_w: 2400 });
  });
  it("sends A per set: W ÷ 230 to 0.1 A", () => {
    expect(
      limitPayload({
        battery: "limit",
        battery_max_charge_w: 800,
        limit_per_set: true,
      }),
    ).toEqual({
      battery_max_charge_a: 3.5,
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
