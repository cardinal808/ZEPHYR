import { describe, expect, it } from "vitest";
import { euro, euroKwh } from "../src/format";

const plain = (s: string) => s.replace(/\u00a0/g, " ");

describe("prices per kWh with three decimals", () => {
  it("shows a price per kWh with three decimals", () => {
    expect(plain(euroKwh(0.2454, "nl"))).toBe("€ 0,245");
    expect(plain(euroKwh(-0.0083, "nl"))).toBe("−€ 0,008");
    expect(plain(euroKwh(0.3, "nl"))).toBe("€ 0,300");
  });

  it("keeps amounts on two", () => {
    expect(plain(euro(12.3, "nl"))).toBe("€ 12,30");
  });
});
