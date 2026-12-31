import { describe, expect, it } from "vitest";
import { sellPart, storedSellView } from "../src/prices-plan";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("export price in the price chart", () => {
  it("is the lower part of the bar, capped at the import price", () => {
    expect(sellPart(0.3, 0.08)).toEqual({ value: 0.08, over: false });
    expect(sellPart(0.1, 0.15)).toEqual({ value: 0.1, over: true });
    expect(sellPart(0.2, 0.2)).toEqual({ value: 0.2, over: true });
  });

  it("has no part for zero, negative or missing prices", () => {
    expect(sellPart(0.25, 0)).toBeNull();
    expect(sellPart(0.25, -0.05)).toBeNull(); // red under zero, as before
    expect(sellPart(-0.05, -0.12)).toBeNull();
    expect(sellPart(0.25, null)).toBeNull();
    expect(sellPart(null, 0.1)).toBeNull();
  });

  it("defaults to the split bar", () => {
    expect(storedSellView()).toBe("split");
  });

  it("has the texts in both languages", () => {
    for (const l of [nl, en]) {
      for (const k of [
        "sell_split",
        "sell_line",
        "sell_off",
        "tip_spread",
        "legend_sell_part",
      ])
        expect((l.plan as Record<string, string>)[k]).toBeTruthy();
      expect(
        (l.settings.sell_view as Record<string, string>).label,
      ).toBeTruthy();
      for (const k of ["sell", "sell_split", "sell_line", "sell_off"])
        expect((l.card.opt as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
