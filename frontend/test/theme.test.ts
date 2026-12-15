import { describe, expect, it } from "vitest";
import { luminance, pickDark } from "../src/theme";

describe("dark theme", () => {
  it("reads luminance from hex and rgb colours", () => {
    expect(luminance("#000")).toBe(0);
    expect(luminance("#ffffff")).toBeCloseTo(1);
    expect(luminance("rgb(17, 17, 17)")).toBeLessThan(0.35);
    expect(luminance("var(--x)")).toBeNull();
  });

  it("follows HA's dark mode with the default theme", () => {
    expect(pickDark("auto", true, "#111111")).toBe(true);
  });

  it("sees a dark theme without modes by its background", () => {
    expect(pickDark("auto", false, "#1c1c1c")).toBe(true);
  });

  it("stays light with a light theme", () => {
    expect(pickDark("auto", false, "#fafafa")).toBe(false);
    expect(pickDark("auto", false, "")).toBe(false);
  });

  it("lets the own choice win", () => {
    expect(pickDark("light", true, "#111111")).toBe(false);
    expect(pickDark("dark", false, "#fafafa")).toBe(true);
  });
});
