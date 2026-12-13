import { describe, expect, it } from "vitest";
import { wattWarning } from "../src/settings";

describe("warning under an own value in W", () => {
  it("allows a smallest power above the model's standard", () => {
    expect(
      wattWarning(
        { key: "min_power_deliver", auto_value: 100, model_floor: 50 },
        150,
      ),
    ).toBeNull();
  });
  it("warns for a smallest power below the floor", () => {
    expect(
      wattWarning(
        { key: "min_power_charge", auto_value: 100, model_floor: 50 },
        20,
      ),
    ).toEqual({
      key: "settings.min_below_floor",
      w: 50,
    });
  });
  it("still warns for a set limit above what the sets report", () => {
    expect(
      wattWarning({ key: "max_charge_power", auto_value: 2400 }, 3000),
    ).toEqual({
      key: "settings.auto_above",
      w: 2400,
    });
    expect(
      wattWarning({ key: "max_charge_power", auto_value: 2400 }, 2000),
    ).toBeNull();
  });
});
