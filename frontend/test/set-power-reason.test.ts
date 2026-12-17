import { describe, expect, it } from "vitest";

import { type BatteryDaysSet, powerSensorReason } from "../src/sets";

const base: BatteryDaysSet = {
  id: "s1",
  number: 1,
  name: null,
  efficiency: null,
  efficiency_meter: 0.78,
  standby_w: null,
};

describe("powerSensorReason (OPDRACHT-set1-vermogenssensor-uit §2)", () => {
  it("says why RTE (set) and stand-by are missing", () => {
    expect(powerSensorReason({ ...base, power_sensor: "off" })).toBe(
      "eff_power_off",
    );
    expect(powerSensorReason({ ...base, power_sensor: "no_statistics" })).toBe(
      "eff_power_wait",
    );
    expect(powerSensorReason({ ...base, power_sensor: "missing" })).toBe(
      "eff_power_missing",
    );
  });

  it("says nothing when the values are there, the sensor is fine, or the backend is older", () => {
    expect(
      powerSensorReason({
        ...base,
        efficiency: 0.8,
        standby_w: 3,
        power_sensor: "off",
      }),
    ).toBeNull();
    expect(powerSensorReason({ ...base, power_sensor: "ok" })).toBeNull();
    expect(powerSensorReason(base)).toBeNull();
  });
});
