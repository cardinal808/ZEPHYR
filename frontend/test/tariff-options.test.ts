import { describe, expect, it } from "vitest";
import en from "../src/locales/en.json";
import nl from "../src/locales/nl.json";

describe("supplier options", () => {
  it("have their texts in both languages", () => {
    for (const k of [
      "tariff_option_source",
      "tariff_option_checked",
      "tariff_option_failed",
    ] as const) {
      expect(nl.settings[k]).toBeTruthy();
      expect(en.settings[k]).toBeTruthy();
    }
  });
});
