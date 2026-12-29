import { describe, expect, it } from "vitest";
import {
  goneMeters,
  payload,
  takesExtraPower,
  type Consumer,
} from "../src/consumers";
import { powerParts, type HouseDevice } from "../src/stroom";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const consumer = (extra: string[]): Consumer =>
  ({
    id: "c1",
    name: "Heat pump",
    kind: "heat_pump",
    entities: { power: "sensor.hp_power", extra_power: extra },
    plan_mode: "none",
    not_from_battery: false,
  }) as unknown as Consumer;

const device = (
  power_w: number | null,
  extra?: Record<string, number | null>,
): HouseDevice => ({
  id: "c1",
  name: "Heat pump",
  kind: "heatpump",
  floor: "ground",
  shown: true,
  power_w,
  today_kwh: 1,
  extra_power_w: extra,
});

describe("extra power meters", () => {
  it("only for a large consumer", () => {
    expect(takesExtraPower({ store: "appliance" })).toBe(false);
    expect(takesExtraPower({})).toBe(true);
  });

  it("does not send a new row without a choice", () => {
    const out = payload(consumer(["sensor.heater", ""])) as {
      entities: { extra_power: string[] };
    };
    expect(out.entities.extra_power).toEqual(["sensor.heater"]);
  });

  it("counts a missing extra power meter as a power meter", () => {
    expect(
      goneMeters({ missing_entities: ["extra_power.0", "power"] }),
    ).toEqual(["power"]);
  });

  it("splits the power: own meter is the total minus the extras that report", () => {
    const names: Record<string, string> = { "sensor.heater": "Backup heater" };
    const parts = powerParts(
      device(3100, { "sensor.heater": 2400, "sensor.gone": null }),
      (e) => names[e],
    );
    expect(parts).toEqual([
      { name: null, w: 700 },
      { name: "Backup heater", w: 2400 },
      { name: "sensor.gone", w: null },
    ]);
    expect(powerParts(device(500))).toEqual([]);
    expect(powerParts(device(null, { "sensor.heater": 100 }))[0].w).toBeNull();
  });

  it("has the texts in both languages", () => {
    for (const l of [nl, en]) {
      for (const k of ["in_use", "not_power", "not_found"])
        expect(
          (l.consumers.extra_power_err as Record<string, string>)[k],
        ).toBeTruthy();
      expect(l.consumers.extra_power_help).toBeTruthy();
      expect(l.stroom.meter_gone).toBeTruthy();
    }
  });
});
