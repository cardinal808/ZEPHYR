import { describe, expect, it } from "vitest";

import { planOffParts } from "../src/plan-off";

describe("plan test switch", () => {
  it("reads the parts from the address bar", () => {
    expect([...planOffParts("?zephyr_off=chart,%20Why")]).toEqual([
      "chart",
      "why",
    ]);
    expect(planOffParts("").size).toBe(0);
    expect(planOffParts("?other=1").size).toBe(0);
  });
});
