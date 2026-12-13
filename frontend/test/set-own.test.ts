import { describe, expect, it } from "vitest";
import { ownErrors, ownPayload, ownValues } from "../src/set-edit";
import { setStatus, type SetInfo } from "../src/sets";

const G = { min: 10, max: 100 };
const set = (o: Partial<SetInfo>): SetInfo =>
  ({
    id: "s",
    number: 1,
    model: "m",
    online: true,
    status: "standby",
    packs: [],
    ...o,
  }) as SetInfo;

describe("own limits per set", () => {
  it("reads empty as the general value and a comma as decimal point", () => {
    expect(
      ownValues({
        min_soc: "",
        max_soc: "80",
        max_charge: "",
        max_deliver: "",
        capacity_kwh: "1,92",
      }),
    ).toMatchObject({ min_soc: null, max_soc: 80, capacity_kwh: 1.92 });
  });
  it("checks as the backend does", () => {
    expect(ownErrors({ min_soc: 10 }, G)).toEqual({ min_soc: "above_general" });
    expect(ownErrors({ min_soc: 25, max_soc: 100 }, G)).toEqual({
      max_soc: "below_general",
    });
    expect(ownErrors({ min_soc: 75, max_soc: 80 }, G)).toEqual({
      max_soc: "gap",
    });
    expect(ownErrors({ max_soc: 40 }, G)).toEqual({ max_soc: "range_max" });
    expect(ownErrors({ max_charge: Number.NaN }, G)).toEqual({
      max_charge: "range_w",
    });
    expect(ownErrors({ min_soc: 25, max_soc: 60 }, G)).toEqual({});
  });
  it("sends only the keys the backend gave, only when changed", () => {
    const s = set({
      use: true,
      min_soc: null,
      max_deliver: 800,
      capacity_override_kwh: null,
    });
    expect(
      ownPayload(s, { min_soc: 25, max_soc: 80, max_deliver: 800 }, true),
    ).toEqual({ min_soc: 25 });
    expect(ownPayload(s, { max_deliver: null }, false)).toEqual({
      use: false,
      max_deliver: null,
    });
    expect(ownPayload(set({}), { min_soc: 25 }, false)).toEqual({});
  });
  it("shows Off for a set that is switched off, before offline", () => {
    expect(setStatus(set({ use: false, online: false }))).toBe("unused");
    expect(setStatus(set({ online: false }))).toBe("offline");
  });
});
