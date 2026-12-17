import { describe, expect, it } from "vitest";

import {
  allowedModes,
  chips,
  goneMeters,
  type Consumer,
  learnedLost,
  missing,
  payload,
  showsWeather,
  withDefaults,
} from "../src/consumers";

const base: Consumer = {
  id: "a1",
  name: "Boiler",
  kind: "boiler_electric",
  entities: { power: "sensor.boiler_power", switch: "switch.boiler" },
  plan_mode: "run",
  not_from_battery: false,
  excluded_modes: [],
  forecast: "learn",
  sets_breaker: null,
  time_mode: "ready",
  time: "07:00",
  learned: { runs: 12, days: 34 },
};

describe("consumers", () => {
  it("applies the kind's defaults to the four choices only", () => {
    const d = withDefaults(base, {
      plan_mode: "energy",
      not_from_battery: false,
      excluded_modes: [],
      forecast: "learn",
      interruptible: true,
    });
    expect(d.plan_mode).toBe("energy");
    expect(d.interruptible).toBe(true);
    expect(d.name).toBe("Boiler");
    expect(d.entities.power).toBe("sensor.boiler_power");
  });

  it("warns when switching between per run and the others", () => {
    expect(learnedLost(base, { ...base, plan_mode: "energy" })).toEqual({
      what: "runs",
      n: 12,
    });
    expect(learnedLost({ ...base, plan_mode: "none" }, base)).toEqual({
      what: "days",
      n: 34,
    });
    expect(learnedLost(base, { ...base, time: "08:00" })).toBeNull();
    expect(learnedLost(undefined, base)).toBeNull();
    expect(
      learnedLost(
        { ...base, learned: { runs: 0, days: 0 } },
        { ...base, plan_mode: "energy" },
      ),
    ).toBeNull();
  });

  it("names what a choice needs", () => {
    const c = { ...base, needs: { "plan_mode.energy": ["power_meter"] } };
    expect(missing(c, "plan_mode.energy")).toEqual(["power_meter"]);
    expect(missing(c, "plan_mode.run")).toEqual([]);
  });

  it("shows the chips in a fixed order", () => {
    expect(chips(base).map((c) => c.key)).toEqual(["consumers.chip_run_ready"]);
    const ev: Consumer = {
      ...base,
      kind: "ev",
      plan_mode: "external",
      not_from_battery: true,
      forecast: "irregular",
      sets_breaker: "all",
    };
    expect(chips(ev).map((c) => c.key)).toEqual([
      "consumers.chip_external",
      "consumers.chip_not_battery",
      "consumers.chip_irregular",
      "consumers.chip_breaker",
    ]);
    const airco: Consumer = {
      ...base,
      kind: "airco",
      plan_mode: "none",
      entities: { climate: "climate.living" },
      excluded_modes: [],
      not_from_battery: false,
    };
    expect(chips(airco)).toEqual([]);
  });
});

describe("consumers payload", () => {
  it("sends only the known fields of the plan mode", () => {
    const p = payload({
      ...base,
      plan_mode: "energy",
      kwh_per_day: 5,
      ready_at: [],
      store: "consumer",
      needs: {},
      by: null,
    } as Consumer);
    expect(p.kwh_per_day).toBe(5);
    expect(p).not.toHaveProperty("learned");
    expect(p).not.toHaveProperty("needs");
    expect(p).not.toHaveProperty("store");
    expect(p).not.toHaveProperty("time_mode");
    expect(p.sets_breaker).toBeNull();
    expect(payload({ ...base, id: "" })).not.toHaveProperty("id");
  });

  it("sends a cleared choice as null, so the backend clears it", () => {
    const p = payload({
      ...base,
      kind: "dishwasher",
      plan_mode: "run",
      time_mode: "ready",
      time: "07:00",
      time_from: null,
      after_washer: null,
      floor: null,
    } as Consumer);
    expect(p.time_from).toBeNull();
    expect(p.after_washer).toBeNull();
    expect(p.floor).toBeNull();
    // Not part of the plan mode: still left out.
    expect(
      payload({ ...base, plan_mode: "none", time_from: null } as Consumer),
    ).not.toHaveProperty("time_from");
  });

  it("knows which plan modes a kind can have", () => {
    expect(allowedModes("dishwasher")).toEqual(["run"]);
    expect(allowedModes("ev")).toEqual(["external"]);
    expect(allowedModes("boiler_electric")).toEqual(["none", "energy"]);
    expect(allowedModes("other")).toEqual(["none", "run", "energy"]);
  });

  it("shows the weather choice when a consumer follows the outdoor temperature or one is chosen", () => {
    const learn = { ...base, forecast: "learn" as const };
    const outdoor = { ...base, forecast: "outdoor" as const };
    expect(showsWeather({ chosen: null }, [learn])).toBe(false);
    expect(showsWeather({ chosen: null }, [learn, outdoor])).toBe(true);
    expect(showsWeather({ chosen: "weather.home" }, [learn])).toBe(true);
  });

  it("names each kind of sensor that is gone once (an extra counter is an energy counter)", () => {
    expect(goneMeters({})).toEqual([]);
    expect(goneMeters({ missing_entities: ["energy", "power"] })).toEqual([
      "energy",
      "power",
    ]);
    expect(
      goneMeters({ missing_entities: ["extra_energy.1", "energy"] }),
    ).toEqual(["energy"]);
  });
});
