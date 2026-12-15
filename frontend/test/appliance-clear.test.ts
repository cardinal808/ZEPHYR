import { describe, expect, it } from "vitest";
import { clearIndices, type AppliancesView } from "../src/appliances";

const run = (
  index: number,
  appliance: string,
  after: string | null = null,
) => ({
  index,
  appliance,
  window_start: "",
  window_end: "",
  fixed_start: null,
  after,
  best_start: null,
});
const washer = {
  id: "wm",
  name: "Wasmachine",
  kind: "washer",
  plug: true,
  running: false,
  profile: "learned",
};

describe("the ✕ on an appliance button", () => {
  it("removes the run planned last, one at a time", () => {
    const view = {
      planned: [run(0, "wm"), run(1, "wm")],
    } as unknown as AppliancesView;
    expect(clearIndices(view, washer as never)).toEqual([1]);
  });

  it("takes the dryer after the washer along with the last wash", () => {
    const view = {
      planned: [run(0, "wm"), run(1, "dr", "Wasmachine")],
    } as unknown as AppliancesView;
    expect(clearIndices(view, washer as never)).toEqual([1, 0]);
  });

  it("keeps the dryer while a wash stays planned", () => {
    const view = {
      planned: [run(0, "wm"), run(1, "wm"), run(2, "dr", "Wasmachine")],
    } as unknown as AppliancesView;
    expect(clearIndices(view, washer as never)).toEqual([1]);
  });

  it("does nothing without runs", () => {
    const view = { planned: [] } as unknown as AppliancesView;
    expect(clearIndices(view, washer as never)).toEqual([]);
  });
});
