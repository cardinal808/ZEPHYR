import { describe, expect, it } from "vitest";
import {
  fitsMeter,
  meterOptions,
  payload,
  type Consumer,
  type EntityState,
} from "../src/consumers";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const dishwasher = (o: Partial<Consumer> = {}): Consumer => ({
  id: "a1",
  name: "Vaatwasser",
  kind: "dishwasher",
  entities: {},
  plan_mode: "run",
  not_from_battery: false,
  excluded_modes: [],
  forecast: "learn",
  sets_breaker: null,
  time_mode: "start",
  time: "00:00",
  ...o,
});

const sensor = (dc: string, unit?: string): EntityState => ({
  state: "1",
  attributes: { device_class: dc, unit_of_measurement: unit },
});

describe("duration from entity (#939)", () => {
  it("sends the chosen entity", () => {
    const out = payload(dishwasher({ duration_entity: "sensor.dw_duration" }));
    expect(out.duration_entity).toBe("sensor.dw_duration");
  });

  it("sends null when cleared, and nothing when never set", () => {
    expect(
      payload(dishwasher({ duration_entity: null })).duration_entity,
    ).toBeNull();
    expect("duration_entity" in payload(dishwasher())).toBe(false);
  });

  it("is not sent for an appliance that does not plan per programme", () => {
    const out = payload(
      dishwasher({
        plan_mode: "energy",
        duration_entity: "sensor.dw_duration",
      }),
    );
    expect("duration_entity" in out).toBe(false);
  });

  it("offers only duration and timestamp sensors", () => {
    expect(fitsMeter("sensor.a", sensor("duration", "min"), "duration")).toBe(
      true,
    );
    expect(fitsMeter("sensor.b", sensor("timestamp"), "duration")).toBe(true);
    expect(fitsMeter("sensor.c", sensor("power", "W"), "duration")).toBe(false);
    expect(fitsMeter("binary_sensor.d", sensor("duration"), "duration")).toBe(
      false,
    );
    const states = {
      "sensor.a": sensor("duration", "min"),
      "sensor.b": sensor("timestamp"),
      "sensor.c": sensor("power", "W"),
    };
    expect(meterOptions(states, "duration", null).map((o) => o.value)).toEqual([
      "sensor.a",
      "sensor.b",
    ]);
  });

  it("has texts in both languages, with programma in Dutch", () => {
    expect(nl.consumers.duration_entity).toBe("Duur uit entiteit");
    expect(en.consumers.duration_entity).toBe("Duration from entity");
    expect(nl.consumers.duration_entity_hint).toContain("programma");
    expect(nl.consumers.duration_entity_hint).not.toMatch(/\brun\b/);
    expect(nl.consumers.meter_kind.duration).toBeTruthy();
    expect(en.consumers.meter_kind.duration).toBeTruthy();
  });
});
