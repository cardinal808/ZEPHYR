import { describe, expect, it } from "vitest";
import {
  correctionHelps,
  factorPct,
  notableFactor,
  type SolarForecastView,
} from "../src/solar-forecast";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const q = (raw: number, corr: number): SolarForecastView["quality"] => ({
  raw: { days: 29, mean_error_kwh: raw, bias_kwh: 1.1 },
  corrected: { days: 29, mean_error_kwh: corr, bias_kwh: -0.1 },
});

describe("solar forecast card (#831)", () => {
  it("shows factors as signed percentages", () => {
    expect(factorPct(0.8)).toBe(-20);
    expect(factorPct(1.05)).toBe(5);
    expect(factorPct(1)).toBe(0);
  });

  it("says whether the correction helps, and nothing without a model", () => {
    expect(correctionHelps(q(1.9, 0.9))).toBe(true);
    expect(correctionHelps(q(0.9, 1.2))).toBe(false);
    expect(correctionHelps(null)).toBeNull();
  });

  it("only highlights factors with enough days", () => {
    expect(notableFactor({ factor: 0.65, days: 28 })).toBe(true);
    expect(notableFactor({ factor: 0.65, days: 1 })).toBe(false);
    expect(notableFactor({ factor: 1.002, days: 30 })).toBe(false);
  });

  it("has the texts for on, off and still learning in both languages", () => {
    for (const k of [
      "sf_on",
      "sf_off",
      "sf_learning",
      "sf_on_pill",
      "sf_off_pill",
    ]) {
      expect((nl.diag as unknown as Record<string, string>)[k]).toBeTruthy();
      expect((en.diag as unknown as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
