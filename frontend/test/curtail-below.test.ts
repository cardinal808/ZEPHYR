import { describe, expect, it } from "vitest";
import {
  CENT_KEYS,
  CURTAIL_KEYS,
  curtailNowState,
  fieldVisible,
  fromCents,
  toCents,
  type SettingField,
} from "../src/settings";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

// As the backend gives it (#941): number, €/kWh, only with mode ZEPHYR.
const field = {
  key: "curtail_below",
  kind: "number",
  unit: "€/kWh",
  min: 0,
  max: 0.5,
  step: "any",
  show_if: { key: "curtail_negative", values: ["curtail_zephyr"] },
} as unknown as SettingField;

describe("curtail from export price (#941)", () => {
  it("is shown only with mode ZEPHYR", () => {
    for (const [mode, shown] of [
      ["curtail_zephyr", true],
      ["curtail_external", false],
      ["curtail_off", false],
    ] as const)
      expect(fieldVisible(field, () => mode)).toBe(shown);
  });

  it("sits in the curtail box before Inverters may be switched off", () => {
    expect([...CURTAIL_KEYS]).toEqual(["curtail_below", "curtail_switch_off"]);
  });

  it("is typed in cents and saved in €/kWh", () => {
    expect(CENT_KEYS).toContain("curtail_below");
    expect(fromCents(1)).toBe(0.01);
    expect(fromCents(0)).toBe(0);
    expect(fromCents(0.3)).toBe(0.003);
    expect(toCents(0.01)).toBe(1);
    expect(toCents(0.0025)).toBe(0.25);
  });

  it("says what the export price now means", () => {
    expect(curtailNowState(0.003, 0.01, true)).toBe("curtailed");
    expect(curtailNowState(0.003, 0.01, false)).toBe("below");
    expect(curtailNowState(0.062, 0.01, false)).toBe("above");
    expect(curtailNowState(0.01, 0.01, false)).toBe("above");
    // Threshold 0: only a negative price.
    expect(curtailNowState(0.002, 0, false)).toBe("above");
    expect(curtailNowState(-0.01, 0, true)).toBe("curtailed");
    expect(curtailNowState(null, 0.01, false)).toBeNull();
  });

  it("has the texts in both languages", () => {
    for (const l of [nl, en]) {
      expect(l.settings.curtail_now.curtailed).toContain("{price}");
      expect(l.settings.curtail_now.below).toContain("{price}");
      expect(l.settings.curtail_now.above).toContain("{price}");
      expect(l.settings.curtail_now.no_inverter).toBeTruthy();
      expect(l.settings.cents_unit).toBeTruthy();
    }
    expect(nl.settings.fields.curtail_negative.label).toContain("lage");
  });
});
