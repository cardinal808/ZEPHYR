import { describe, expect, it } from "vitest";
import { nextTaps, TAPS_TO_UNLOCK } from "../src/settings";

describe("secret taps", () => {
  it("counts taps within three seconds", () => {
    let taps: number[] = [];
    for (let i = 0; i < TAPS_TO_UNLOCK; i++)
      taps = nextTaps(taps, 1000 + i * 300);
    expect(taps).toHaveLength(6);
  });
  it("starts again after a pause", () => {
    let taps = nextTaps([], 0);
    taps = nextTaps(taps, 500);
    taps = nextTaps(taps, 5000);
    expect(taps).toEqual([5000]);
  });
});

import { withForecastTail, type ForecastSlot, type Quarter } from "../src/plan";

describe("forecast after the plan", () => {
  const q = { start: "2026-12-15T22:45:00Z", buy: 0.3 } as Quarter;
  const f = (start: string): ForecastSlot => ({
    start,
    market: 0.1,
    low: 0.08,
    high: 0.12,
    buy: 0.33,
    buy_low: 0.3,
    buy_high: 0.36,
  });
  it("adds only the quarters after the last one, marked", () => {
    const out = withForecastTail(
      [q],
      [f("2026-12-15T22:45:00Z"), f("2026-12-15T23:00:00Z")],
    );
    expect(out).toHaveLength(2);
    expect(out[1]).toMatchObject({
      start: "2026-12-15T23:00:00Z",
      forecast_only: true,
      indicative: true,
      action: null,
    });
  });
  it("leaves the plan alone without a forecast", () => {
    expect(withForecastTail([q], undefined)).toEqual([q]);
  });
});
