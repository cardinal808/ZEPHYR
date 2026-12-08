import { describe, expect, it } from "vitest";

import { linkDir, schemeValues } from "../src/scheme";
import type { StroomView } from "../src/stroom";
import type { Now } from "../src/types";

const now = (p: Partial<Now>): Now =>
  ({
    grid_w: 0,
    battery_w: 0,
    solar_w: 0,
    soc: 50,
    excluded: null,
    ...p,
  }) as unknown as Now;

describe("scheme (OPDRACHT-ui-nu-zonder-huis)", () => {
  it("points a line towards the house above 10 W, away below −10 W", () => {
    expect(linkDir(440)).toBe("in");
    expect(linkDir(-25)).toBe("out");
    expect(linkDir(6)).toBe("still");
  });

  it("shows the same house total and rest as the picture", () => {
    const view = {
      devices: [
        { id: "a", kind: "airco", name: "Airco", shown: true, power_w: 120 },
        { id: "h", kind: "other", name: "Hidden", shown: false, power_w: 50 },
        { id: "ev", kind: "ev", name: "Laadpaal", shown: true, power_w: 0 },
      ],
    } as unknown as StroomView;
    const v = schemeValues(
      now({ grid_w: 10, battery_w: -440, solar_w: 0 }),
      view,
      (k) => k,
    );
    expect(v.house).toBe(450);
    expect(v.rest).toBe(330); // only shown consumers and the charger count
    expect(v.devices.map((d) => d.id)).toEqual(["a", "ev"]);
    expect(v.ev?.id).toBe("ev");
    expect(v.grid).toBe(10);
    expect(v.battery).toBe(-440);
  });

  it("lists the charge point in the house, and the rest without it", () => {
    const view = {
      devices: [
        {
          id: "hp",
          kind: "heat_pump",
          name: "Warmtepomp",
          shown: true,
          power_w: 661,
        },
        // Hidden in the picture: still part of the house's use.
        { id: "ev", kind: "ev", name: "Laadpaal", shown: false, power_w: 5279 },
      ],
    } as unknown as StroomView;
    const v = schemeValues(now({ grid_w: 6065 }), view, (k) => k);
    expect(v.house).toBe(6065);
    expect(v.devices.map((d) => [d.id, d.power_w])).toEqual([
      ["hp", 661],
      ["ev", 5279],
    ]);
    expect(v.rest).toBe(125);
    expect(v.ev?.id).toBe("ev");
  });
});
