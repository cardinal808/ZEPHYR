import { describe, expect, it } from "vitest";
import {
  chips,
  payload,
  showsRunProfile,
  type Consumer,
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
  profile: { kwh: 1.1, minutes: 150, source: "default" },
  ...o,
});

describe("per programme without a power sensor (#817)", () => {
  it("saves per programme without a power sensor, with kWh and duration", () => {
    const out = payload(dishwasher({ run_kwh: 0.9, run_minutes: 120 }));
    expect(out.plan_mode).toBe("run");
    expect(out.entities).toEqual({});
    expect(out.run_kwh).toBe(0.9);
    expect(out.run_minutes).toBe(120);
  });

  it("shows the fields without a meter, with the default as placeholder value", () => {
    const c = dishwasher();
    expect(showsRunProfile(c)).toBe(true);
    expect(c.profile?.kwh).toBe(1.1);
    expect(nl.consumers.run_default).toContain("{v}");
    expect(en.consumers.run_default).toContain("{v}");
    // With a meter that has learned the programme: no fields.
    expect(
      showsRunProfile(
        dishwasher({
          entities: { power: "sensor.x" },
          profile: { kwh: 1.6, minutes: 170, source: "learned" },
        }),
      ),
    ).toBe(false);
  });

  it("sends a cleared field as null, back to the default", () => {
    const out = payload(dishwasher({ run_kwh: null, run_minutes: null }));
    expect(out.run_kwh).toBeNull();
    expect(out.run_minutes).toBeNull();
  });

  it("labels the source in the list and leaves the fields out for other plan modes", () => {
    expect(chips(dishwasher()).map((c) => c.key)).toContain(
      "consumers.chip_profile_default",
    );
    const out = payload(dishwasher({ plan_mode: "none", run_kwh: 1 }));
    expect(out.run_kwh).toBeUndefined();
  });
});
