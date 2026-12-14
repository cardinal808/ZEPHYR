import { describe, expect, it } from "vitest";
import { useRows } from "../src/savings";

describe("useRows", () => {
  it("sorts by cost and adds the rest to the total", () => {
    const r = useRows({
      rows: [
        { id: "a", name: "Fridge", kind: "other", kwh: 1, cost: 0.3 },
        { id: "b", name: "Heat pump", kind: "airco", kwh: 6, cost: 2.1 },
        { id: "c", name: "Washer", kind: "washer", kwh: 0.9, cost: 0.3 },
      ],
      rest: { kwh: 2, cost: 0.6 },
    });
    expect(r.rows.map((x) => x.id)).toEqual(["b", "a", "c"]);
    expect(r.rows[0].share).toBe(1);
    expect(r.total.kwh).toBeCloseTo(9.9);
    expect(r.total.cost).toBeCloseTo(3.3);
  });

  it("copes with no rows and no rest", () => {
    const r = useRows({ rows: [], rest: null });
    expect(r.rows).toEqual([]);
    expect(r.total).toEqual({ kwh: 0, cost: 0 });
  });
});
