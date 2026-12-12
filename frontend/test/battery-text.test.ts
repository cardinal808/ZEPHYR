import { describe, expect, it } from "vitest";
import { batteryText } from "../src/stroom";

const FOUR =
  "SolarFlow 800 Plus + 1 × AB2000 · SolarFlow 800 Plus · SolarFlow 2400 AC+ + 1 × AB3000L · SolarFlow 2400 AC+";

describe("batteryText", () => {
  it("shows the type of a single set on auto", () => {
    expect(batteryText("SolarFlow 2400 AC+ + 1 × AB3000L")).toEqual({
      text: "SolarFlow 2400 AC+ + 1 × AB3000L",
      title: "SolarFlow 2400 AC+ + 1 × AB3000L",
      sets: 1,
    });
  });
  it("leaves the types out with more sets on auto, keeps them for the tooltip", () => {
    expect(batteryText(FOUR)).toEqual({ text: null, title: FOUR, sets: 4 });
  });
  it("follows on and off", () => {
    expect(batteryText(FOUR, "on").text).toBe(FOUR);
    expect(batteryText("SolarFlow 2400 AC+", "off").text).toBeNull();
  });
  it("has nothing without a label", () => {
    expect(batteryText(null)).toEqual({ text: null, title: "", sets: 0 });
  });
});
