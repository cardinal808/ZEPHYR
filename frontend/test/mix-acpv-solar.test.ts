import { describe, expect, it } from "vitest";
import { solarSplit } from "../src/stroom";

describe("panels of the sets: shed or roof", () => {
  const now = {
    solar_external_w: 1000,
    solar_external_shed_w: 200,
    solar_sets_w: 600,
  };
  it("puts the sets' solar on the shed by default", () => {
    expect(solarSplit(now, undefined)).toEqual({ roof: 800, shed: 800 });
    expect(solarSplit(now, "shed")).toEqual({ roof: 800, shed: 800 });
  });
  it("moves it to the roof when chosen; shed inverters stay on the shed", () => {
    expect(solarSplit(now, "roof")).toEqual({ roof: 1400, shed: 200 });
  });
});
