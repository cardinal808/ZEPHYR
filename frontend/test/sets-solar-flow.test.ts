import { describe, expect, it } from "vitest";
import { flows } from "../src/flow";

describe("flows with solar on the sets' own inputs", () => {
  it("sends the sets' solar into the battery first", () => {
    const f = flows(344, 443, 48, 0, 48);
    expect(f.house).toBe(739);
    expect(f.paths.solar_house).toBe(296);
    expect(f.paths.grid_house).toBe(443);
    expect(f.paths.solar_battery).toBe(48);
    expect(f.paths.grid_battery).toBe(0);
  });

  it("keeps external solar going to the house first", () => {
    const f = flows(344, 443, 48, 0, 0);
    expect(f.paths.solar_house).toBe(344);
    expect(f.paths.grid_house).toBe(395);
    expect(f.paths.grid_battery).toBe(48);
  });

  it("exports what the sets' solar leaves over", () => {
    const f = flows(600, -150, 400, 0, 600);
    expect(f.paths.solar_battery).toBe(400);
    expect(f.paths.solar_house).toBe(50);
    expect(f.paths.solar_grid).toBe(150);
    expect(f.paths.grid_battery).toBe(0);
  });

  it("counts the sets' solar as solar to the house while delivering", () => {
    const f = flows(48, 200, -300, 0, 48);
    expect(f.paths.solar_house).toBe(48);
    expect(f.paths.battery_house).toBe(300);
    expect(f.paths.solar_battery).toBe(0);
  });
});

describe("panels on the shed in the picture", () => {
  it("hides them only when nothing is on the shed", async () => {
    const { shedPanelsHidden } = await import("../src/stroom");
    expect(shedPanelsHidden("shed", false, 0)).toBe(false);
    expect(shedPanelsHidden("roof", false, 0)).toBe(true);
    expect(shedPanelsHidden("none", false, 0)).toBe(true);
    expect(shedPanelsHidden("none", true, 0)).toBe(false);
    // older backend without shed_solar: only the power tells
    expect(shedPanelsHidden("roof", undefined, 0)).toBe(true);
    expect(shedPanelsHidden("roof", undefined, 120)).toBe(false);
  });
});
