import { describe, expect, it } from "vitest";
import {
  chips,
  groupList,
  moved,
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

describe("groups", () => {
  it("groups by kind in a fixed order, by name, without empty groups", () => {
    const g = groupList([
      C({ id: "1", name: "TV" }),
      C({ id: "2", name: "Washer", kind: "washer", plan_mode: "run" }),
      C({ id: "3", name: "Airco b", kind: "airco" }),
      C({ id: "4", name: "Airco a", kind: "airco" }),
      C({ id: "5", name: "Pump", kind: "other", plan_mode: "run" }),
    ]);
    expect(g.map((x) => [x.key, x.items.map((c) => c.id)])).toEqual([
      ["white", ["2"]],
      ["climate", ["4", "3"]],
      ["other", ["5", "1"]],
    ]);
  });
  it("keeps the large consumer of a pair with its appliance", () => {
    const g = groupList([big, app]);
    expect(g.map((x) => [x.key, x.items.map((c) => c.id)])).toEqual([
      ["white", ["a", "c"]],
    ]);
  });
});

describe("own order", () => {
  const list = [
    C({ id: "w", name: "Washer", kind: "washer", plan_mode: "run" }),
    C({ id: "a", name: "Airco a", kind: "airco" }),
    C({ id: "b", name: "Airco b", kind: "airco" }),
    C({ id: "n", name: "Airco new", kind: "airco" }),
  ];
  it("follows the stored order; the rest after it in the default order or by name", () => {
    const g = groupList(list, {
      groups: ["climate"],
      items: { climate: ["b"] },
    });
    expect(g.map((x) => [x.key, x.items.map((c) => c.id)])).toEqual([
      ["climate", ["b", "a", "n"]],
      ["white", ["w"]],
    ]);
  });
  it("ignores unknown groups and ids", () => {
    const g = groupList(list, {
      groups: ["nope", "white"],
      items: { climate: ["gone"] },
    });
    expect(g.map((x) => x.key)).toEqual(["white", "climate"]);
  });
  it("moves within bounds only", () => {
    expect(moved([1, 2, 3], 2, 0)).toEqual([3, 1, 2]);
    expect(moved([1, 2, 3], 0, -1)).toEqual([1, 2, 3]);
  });
});
