import { describe, expect, it } from "vitest";
import { paybackFieldShown, PAYBACK_FIELDS } from "../src/settings";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("payback time (experimental)", () => {
  it("shows the purchase price and start date only with the switch on", () => {
    for (const k of PAYBACK_FIELDS) {
      expect(paybackFieldShown(k, false)).toBe(false);
      expect(paybackFieldShown(k, undefined)).toBe(false);
      expect(paybackFieldShown(k, true)).toBe(true);
    }
    expect(paybackFieldShown("exp_payback", false)).toBe(true);
  });

  it("has the card texts in both languages", () => {
    for (const k of [
      "pb_title",
      "pb_sub",
      "pb_sub_nodate",
      "pb_pending",
      "pb_note_export",
      "pb_note_measured",
    ]) {
      expect((nl.savings as Record<string, string>)[k]).toBeTruthy();
      expect((en.savings as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
