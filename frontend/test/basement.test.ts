import { describe, expect, it } from "vitest";
import { houseLayout, ITEM_KEYS } from "../src/house";
import en from "../src/locales/en.json";
import nl from "../src/locales/nl.json";

describe("basement", () => {
  it("is a place in both houses, below the ground floor", () => {
    for (const s of [2, 3] as const) {
      const f = houseLayout(s).floors;
      expect(f.basement).toBeGreaterThan(f.ground as number);
    }
    expect(ITEM_KEYS).toContain("basement");
  });
  it("has its name", () => {
    expect(nl.settings.floors.basement).toBe("Kelder");
    expect(en.settings.floors.basement).toBe("Basement");
  });
});
