import { describe, expect, it } from "vitest";

import {
  energyLine,
  meterChoices,
  meterDraft,
  meterPayload,
  plannerEtaBasis,
  powerLine,
  sameMeter,
} from "../src/set-meter";
import en from "../src/locales/en.json";
import nl from "../src/locales/nl.json";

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

describe("planner efficiency: what it rests on (OPDRACHT-ui-planner-rekent-met-over-0-dagen)", () => {
  const base = { eta_in: 0.88, eta_out: 0.93 };
  it("measured on the set: the days with band data, no SOC correction at 0 days", () => {
    expect(
      plannerEtaBasis({ ...base, source: "set", days_learned: 9, days: 0 }),
    ).toEqual([{ key: "planner_eta_set_days", n: 9 }]);
    expect(
      plannerEtaBasis({ ...base, source: "set", days_learned: 1 }),
    ).toEqual([{ key: "planner_eta_set_day" }]);
    expect(
      plannerEtaBasis({ ...base, source: "set", days_learned: 0 }),
    ).toEqual([]);
  });
  it("from the set's meter, with its days when known", () => {
    expect(
      plannerEtaBasis({
        ...base,
        source: "meter",
        meter_basis: { live_days: 12 },
      }),
    ).toEqual([{ key: "planner_eta_meter_days", n: 12 }]);
    expect(
      plannerEtaBasis({ ...base, source: "meter", meter_basis: null }),
    ).toEqual([{ key: "planner_eta_meter" }]);
    expect(
      plannerEtaBasis({
        ...base,
        source: "meter",
        meter_basis: { live_days: 60, live_in_kwh: 412 },
      }),
    ).toEqual([{ key: "planner_eta_meter_window", n: 60, kwh: 412 }]);
  });
  it("adds the SOC correction only when it counts", () => {
    expect(
      plannerEtaBasis({ ...base, source: "set", days_learned: 9, days: 3 }),
    ).toEqual([
      { key: "planner_eta_set_days", n: 9 },
      { key: "planner_eta_soc", n: 3 },
    ]);
    expect(plannerEtaBasis({ ...base, source: "meter", days: 1 })).toEqual([
      { key: "planner_eta_meter" },
      { key: "planner_eta_soc_one" },
    ]);
  });
  it("has every text in both languages", () => {
    for (const key of [
      "planner_eta_value",
      "planner_eta_label",
      "planner_eta_set_days",
      "planner_eta_set_day",
      "planner_eta_meter",
      "planner_eta_meter_days",
      "planner_eta_meter_window",
      "planner_eta_window",
      "planner_eta_since",
      "planner_eta_soc",
      "planner_eta_soc_one",
    ]) {
      expect(nl.sets).toHaveProperty(key);
      expect(en.sets).toHaveProperty(key);
    }
  });
});
