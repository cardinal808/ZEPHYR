import { describe, expect, it } from "vitest";
import { largeLabel } from "../src/airco";

describe("the name of the large consumers outside the battery", () => {
  it("is the kind when there is one kind", () => {
    expect(largeLabel([{ kind: "heat_pump" }], "nl")).toBe("warmtepomp");
    expect(largeLabel([{ kind: "airco" }, { kind: "airco" }], "nl")).toBe(
      "airco",
    );
    expect(largeLabel([{ kind: "heat_pump" }], "nl", true)).toBe("Warmtepomp");
    expect(largeLabel([{ kind: "quooker" }], "nl")).toBe("Quooker");
    expect(largeLabel([{}], "en")).toBe("air conditioner");
  });

  it("is large consumers for more kinds, other, or none known", () => {
    expect(largeLabel([{ kind: "heat_pump" }, { kind: "quooker" }], "nl")).toBe(
      "grote verbruikers",
    );
    expect(largeLabel([{ kind: "other" }], "nl", true)).toBe(
      "Grote verbruikers",
    );
    expect(largeLabel(undefined, "en")).toBe("large consumers");
  });
});
