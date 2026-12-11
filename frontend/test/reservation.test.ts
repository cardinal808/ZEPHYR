import { describe, expect, it } from "vitest";

import {
  defaultWindow,
  fromLocalInput,
  localInput,
  reserveDraft,
  reservePayload,
} from "../src/reservation";

const tz = "Europe/Amsterdam";

describe("reservation", () => {
  it("converts local input both ways, also in summer time", () => {
    expect(new Date(fromLocalInput("2026-12-12T01:00", tz)).toISOString()).toBe(
      "2026-12-12T00:00:00.000Z",
    );
    expect(new Date(fromLocalInput("2026-07-12T01:00", tz)).toISOString()).toBe(
      "2026-07-11T23:00:00.000Z",
    );
    expect(localInput(Date.parse("2026-12-12T00:00:00Z"), tz)).toBe(
      "2026-12-12T01:00",
    );
  });
  it("defaults to tonight 01:00–05:00", () => {
    expect(defaultWindow(Date.parse("2026-12-11T11:00:00Z"), tz)).toEqual({
      start: "2026-12-12T01:00",
      end: "2026-12-12T05:00",
    });
    // Just after midnight: still tonight (today 01:00).
    expect(defaultWindow(Date.parse("2026-12-11T23:30:00Z"), tz).start).toBe(
      "2026-12-12T01:00",
    );
  });
  it("holds without a meter, is free with one", () => {
    const now = Date.parse("2026-12-11T11:00:00Z");
    expect(reserveDraft(null, false, null, now, tz)).toMatchObject({
      battery: "hold",
      power_w: 11000,
    });
    expect(reserveDraft(null, true, 7360, now, tz)).toMatchObject({
      battery: "free",
      power_w: 7360,
    });
  });
  it("builds the plan_flexible data", () => {
    const d = {
      start: "2026-12-12T01:00",
      end: "2026-12-12T05:00",
      power_w: 7400,
      battery: "limit" as const,
      battery_max_charge_w: 800,
    };
    expect(reservePayload("airco_3", d, tz)).toEqual({
      load: "reservering_airco_3",
      consumer: "airco_3",
      origin: "manual",
      fixed_blocks: [
        {
          start: "2026-12-12T00:00:00.000Z",
          end: "2026-12-12T04:00:00.000Z",
          power_w: 7400,
        },
      ],
      battery: "limit",
      battery_max_charge_w: 800,
    });
    expect(
      reservePayload("x", { ...d, battery: "hold" }, tz),
    ).not.toHaveProperty("battery_max_charge_w");
  });
});
