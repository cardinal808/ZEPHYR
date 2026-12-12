import { describe, expect, it } from "vitest";
import {
  chips,
  kindsFor,
  mergeOffer,
  pairUp,
  type Consumer,
} from "../src/consumers";

const C = (o: Partial<Consumer>): Consumer => ({
  id: "x",
  name: "X",
  kind: "other",
  entities: {},
  plan_mode: "none",
  not_from_battery: false,
  excluded_modes: [],
  forecast: "learn",
  sets_breaker: null,
  ...o,
});

const app = C({
  id: "a",
  name: "Dishwasher",
  kind: "dishwasher",
  plan_mode: "run",
  duplicate: { id: "c", name: "Dishwasher kitchen" },
});
const big = C({
  id: "c",
  name: "Dishwasher kitchen",
  duplicate: { id: "a", name: "Dishwasher" },
});

describe("merge", () => {
  it("offers one merge, on the appliance, with both ids", () => {
    expect(mergeOffer(app, [app, big])).toEqual({
      appliance_id: "a",
      consumer_id: "c",
      other: "Dishwasher kitchen",
    });
    expect(mergeOffer(big, [app, big])).toBeNull();
  });
  it("offers nothing when either belongs to ZEPHYR Control", () => {
    expect(mergeOffer(app, [app, { ...big, by: "zephyr_control" }])).toBeNull();
    expect(mergeOffer({ ...app, by: "zephyr_control" }, [app, big])).toBeNull();
  });
  it("offers nothing on an older backend without the fields", () => {
    const old = C({ id: "a", kind: "dishwasher", plan_mode: "run" });
    expect(mergeOffer(old, [old])).toBeNull();
    expect(chips(old).some((c) => c.key === "consumers.merged")).toBe(false);
  });
  it("puts the large consumer right after its appliance", () => {
    const other = C({ id: "o" });
    expect(pairUp([big, other, app]).map((c) => c.id)).toEqual(["o", "a", "c"]);
  });
  it("keeps a merged row to kinds with runs, without a chip in the list", () => {
    const m = {
      ...app,
      duplicate: null,
      merged_with: "c",
      entities: { energy: "sensor.e" },
    };
    expect(chips(m).some((c) => c.key === "consumers.merged")).toBe(false);
    expect(kindsFor(m)).not.toContain("heat_pump");
    expect(kindsFor(m)).toContain("other");
    expect(kindsFor(app)).toContain("heat_pump");
  });
});
