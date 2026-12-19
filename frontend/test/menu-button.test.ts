import { describe, expect, it } from "vitest";
import { menuButton } from "../src/zephyr-panel";

describe("Home Assistant menu button (#758)", () => {
  it("shows on a narrow screen, HA's own when it is there", () => {
    expect(menuButton(true, true)).toBe("ha");
    expect(menuButton(true, false)).toBe("own");
  });
  it("is not there on a wide screen", () => {
    expect(menuButton(false, true)).toBeNull();
    expect(menuButton(false, false)).toBeNull();
  });
});
