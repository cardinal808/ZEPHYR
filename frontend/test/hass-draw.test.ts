import { describe, expect, it } from "vitest";

import { hassNeedsDraw, STATES_REDRAW_MS } from "../src/hass-draw";
import { dayKey } from "../src/plan";
import type { HomeAssistant } from "../src/types";

// OPDRACHT-SPOED-paneel-chrome-cpu-geheugen-loopt-op: a new `hass` for every state change
// redrew the whole panel; with many sensors Chrome did not respond any more.
describe("hassNeedsDraw", () => {
  const base = {
    language: "nl",
    locale: {},
    themes: {},
    user: {},
    config: {},
    connection: {},
    states: {},
  } as unknown as HomeAssistant;

  it("skips a change of the states alone", () => {
    const next = {
      ...base,
      states: { "sensor.x": {} },
    } as unknown as HomeAssistant;
    expect(hassNeedsDraw(base, next, 100)).toBe(false);
    expect(hassNeedsDraw(base, next, STATES_REDRAW_MS)).toBe("states");
  });

  it("draws for language, theme or a new connection", () => {
    expect(
      hassNeedsDraw(base, { ...base, language: "en" } as HomeAssistant, 0),
    ).toBe(true);
    expect(
      hassNeedsDraw(base, { ...base, themes: {} } as HomeAssistant, 0),
    ).toBe(true);
    expect(
      hassNeedsDraw(base, { ...base, connection: {} } as HomeAssistant, 0),
    ).toBe(true);
    expect(hassNeedsDraw(undefined, base, 0)).toBe(true);
  });
});

describe("dayKey", () => {
  it("gives the local day, also when asked again", () => {
    const tz = "Europe/Amsterdam";
    expect(dayKey("2026-12-16T23:30:00+00:00", tz)).toBe("2026-12-17");
    expect(dayKey("2026-12-16T23:30:00+00:00", tz)).toBe("2026-12-17");
    expect(dayKey("2026-12-16T23:30:00+00:00", "UTC")).toBe("2026-12-16");
  });
});
