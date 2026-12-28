import { describe, expect, it } from "vitest";
import { priceHours, priceUntil, sellLines } from "../src/price-hours";
import type { Quarter } from "../src/plan";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const T0 = Date.UTC(2026, 11, 28, 10, 0);
const q = (
  i: number,
  buy: number | null,
  sell: number | null = null,
): Quarter => ({
  start: new Date(T0 + i * 15 * 60_000).toISOString(),
  past: false,
  market: null,
  buy,
  sell,
  action: null,
  soc: null,
  solar: null,
  load: null,
  indicative: i >= 8,
});

describe("expanded prices card", () => {
  // Hours: 10:00 avg 0.30, 11:00 avg 0.20, 12:00 avg 0.40 (indicative from 12:00).
  const qs = [
    ...[0.3, 0.3, 0.3, 0.3].map((p, i) => q(i, p)),
    ...[0.2, 0.2, 0.2, 0.2].map((p, i) => q(4 + i, p)),
    ...[0.4, 0.4, 0.4, 0.4].map((p, i) => q(8 + i, p)),
  ];

  it("picks the cheapest and dearest whole hours from now, in time order", () => {
    const low = priceHours(qs, T0 + 5 * 60_000, "low", 2);
    expect(low.map((h) => h.price)).toEqual([0.3, 0.2]);
    const high = priceHours(qs, T0, "high", 1);
    expect(high[0].price).toBeCloseTo(0.4);
    expect(high[0].indicative).toBe(true);
    // Hours that are over do not count.
    expect(priceHours(qs, T0 + 60 * 60_000, "high", 3)).toHaveLength(2);
  });

  it("says until when the price now lasts", () => {
    expect(priceUntil(qs, 1)).toBe(new Date(T0 + 60 * 60_000).toISOString());
    expect(priceUntil(qs, -1)).toBeNull();
  });

  it("draws the export price as steps and breaks where it is missing", () => {
    const lines = sellLines(
      [q(0, 0.3, 0.1), q(1, 0.3, 0.1), q(2, 0.3, null), q(3, 0.3, 0.2)],
      { lo: 0, hi: 0.4 },
    );
    expect(lines).toEqual([
      "0,75.00 1,75.00 1,75.00 2,75.00",
      "3,50.00 4,50.00",
    ]);
  });

  it("has every new text in both languages", () => {
    const keys = (o: Record<string, unknown>) =>
      Object.keys(o)
        .filter((k) => k.startsWith("x_"))
        .sort();
    expect(keys(nl.card)).toEqual(keys(en.card));
    for (const v of ["tap", "tap_expand", "tap_panel", "tap_none"]) {
      expect((nl.card.opt as Record<string, string>)[v]).toBeTruthy();
      expect((en.card.opt as Record<string, string>)[v]).toBeTruthy();
    }
  });
});
