import { describe, expect, it } from "vitest";

import {
  energyLine,
  meterChoices,
  meterDraft,
  meterPayload,
  powerLine,
  sameMeter,
} from "../src/set-meter";

describe("set meter", () => {
  it("gives null without any sensor and clears the other power mode", () => {
    expect(meterPayload(meterDraft(null))).toBeNull();
    const d = {
      ...meterDraft(null),
      power_mode: "signed" as const,
      power_entity: "sensor.p",
      power_in_entity: "sensor.left_over",
      invert: true,
    };
    expect(meterPayload(d)).toMatchObject({
      power_entity: "sensor.p",
      power_in_entity: null,
      invert: true,
    });
    expect(meterPayload({ ...d, power_mode: "split" })).toMatchObject({
      power_entity: null,
      power_in_entity: "sensor.left_over",
      invert: false,
    });
  });
  it("compares drafts", () => {
    const a = meterPayload({
      ...meterDraft(null),
      energy_in_entity: "sensor.a",
    });
    expect(sameMeter(a, a)).toBe(true);
    expect(sameMeter(a, null)).toBe(false);
  });
  it("lists sensors by kind", () => {
    const states = {
      "sensor.w": { attributes: { device_class: "power", friendly_name: "W" } },
      "sensor.kwh": { attributes: { unit_of_measurement: "kWh" } },
      "sensor.soc": { attributes: { device_class: "battery" } },
      "switch.x": { attributes: { device_class: "power" } },
    };
    expect(meterChoices(states, "power").map((c) => c.id)).toEqual([
      "sensor.w",
    ]);
    expect(meterChoices(states, "energy").map((c) => c.id)).toEqual([
      "sensor.kwh",
    ]);
    expect(meterChoices(states, "soc").map((c) => c.id)).toEqual([
      "sensor.soc",
    ]);
  });
  it("picks the line under a field", () => {
    expect(powerLine(undefined)).toBeNull();
    expect(
      powerLine({
        ok: true,
        meter_w: 760,
        set_w: 800,
        diff_pct: 5,
        issue: null,
      })?.key,
    ).toBe("meter.check.power_ok");
    expect(
      powerLine({
        ok: false,
        meter_w: -760,
        set_w: 800,
        diff_pct: 200,
        issue: "sign",
      }),
    ).toEqual({ key: "meter.check.power_sign", ok: false });
    expect(
      energyLine({ ok: true, history_since: null, issue: null })?.key,
    ).toBe("meter.check.energy_ok_looking");
    expect(
      energyLine({ ok: false, history_since: null, issue: "unit" })?.key,
    ).toBe("meter.check.energy_unit");
  });
});
