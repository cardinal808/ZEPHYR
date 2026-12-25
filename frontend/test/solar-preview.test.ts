import { describe, expect, it } from "vitest";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("preview under the solar correction setting", () => {
  it("has its texts in both languages", () => {
    for (const k of [
      "sf_prev_title",
      "sf_prev_learning",
      "sf_prev_today",
      "sf_prev_error",
      "sf_prev_on",
      "sf_prev_off",
      "sf_prev_more",
    ]) {
      expect(
        (nl.settings as unknown as Record<string, string>)[k],
      ).toBeTruthy();
      expect(
        (en.settings as unknown as Record<string, string>)[k],
      ).toBeTruthy();
    }
    expect(nl.settings.sf_prev_error).toContain("{n}");
  });
});
