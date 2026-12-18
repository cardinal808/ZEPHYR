import { describe, expect, it } from "vitest";
import { toggleLast } from "../src/settings";

const f = (key: string, kind: "number" | "bool") => ({ key, kind }) as never;

describe("Planner → Plan: switches under the numbers", () => {
  it("keeps the order within numbers and within switches", () => {
    const out = toggleLast([
      f("plan_wear_cost", "number"),
      f("plan_allow_export", "bool"),
      f("plan_load_margin", "number"),
    ]);
    expect(out.map((x: { key: string }) => x.key)).toEqual([
      "plan_wear_cost",
      "plan_load_margin",
      "plan_allow_export",
    ]);
  });
});
