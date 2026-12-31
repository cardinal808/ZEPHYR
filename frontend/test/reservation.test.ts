import { describe, expect, it } from "vitest";

import {
  defaultWindow,
  type FlexLoad,
  fromLocalInput,
  loadKey,
  localInput,
  type ReserveDraft,
  reserveDraft,
  reservePayload,
  span,
  takeBest,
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

describe("plan feedback", () => {
  it("spans a list of blocks", () => {
    expect(span([])).toBeNull();
    expect(
      span([
        { start: "2026-01-02T01:00:00Z", end: "2026-01-02T02:00:00Z" },
        { start: "2026-01-02T02:00:00Z", end: "2026-01-02T04:00:00Z" },
      ]),
    ).toEqual({ start: "2026-01-02T01:00:00Z", end: "2026-01-02T04:00:00Z" });
  });

  it("takes the cheaper blocks and keeps the battery choice", () => {
    const best = {
      blocks: [
        {
          start: "2026-01-02T02:00:00Z",
          end: "2026-01-02T06:00:00Z",
          power_w: 7400,
        },
      ],
      cost: 6.8,
      solar_kwh: 0,
    };
    const d = {
      start: "",
      end: "",
      power_w: 7400,
      battery: "limit",
      battery_max_charge_w: 1200.4,
    } as unknown as ReserveDraft;
    expect(takeBest("airco_2", { best } as FlexLoad, d)).toEqual({
      load: loadKey("airco_2"),
      consumer: "airco_2",
      origin: "manual",
      fixed_blocks: best.blocks,
      battery: "limit",
      battery_max_charge_w: 1200,
    });
    expect(takeBest("airco_2", { best: null } as FlexLoad, d)).toBeNull();
  });
});

describe("reservation dialog draft", () => {
  it("keeps the draft being edited; makes one only when the dialog opens", async () => {
    const { openDraft, shiftEnd } = await import("../src/reservation");
    const now = fromLocalInput("2026-12-31T07:00", tz);
    const fresh = openDraft(undefined, null, false, null, now, tz);
    expect(fresh.start).toBe("2027-01-01T01:00");
    // The user picks 2 January and another battery choice: an update must not undo that.
    const moved = shiftEnd(fresh.start, "2027-01-02T01:00", fresh.end, tz);
    const edited: ReserveDraft = {
      ...fresh,
      start: "2027-01-02T01:00",
      end: moved.end,
      battery: "limit",
    };
    const kept = openDraft(edited, null, false, null, now, tz);
    expect(kept).toBe(edited);
    expect(kept.end).toBe("2027-01-02T05:00");
    expect(kept.battery).toBe("limit");
  });
});

describe("battery choice of the last reservation", () => {
  it("starts a new reservation with it; without one, the default", async () => {
    const { reserveDraft } = await import("../src/reservation");
    const now = fromLocalInput("2026-12-31T07:00", tz);
    expect(reserveDraft(null, false, null, now, tz).battery).toBe("hold");
    const limit = reserveDraft(null, false, null, now, tz, {
      battery: "limit",
      battery_max_charge_w: 1200,
    });
    expect(limit).toMatchObject({
      battery: "limit",
      battery_max_charge_w: 1200,
    });
    expect(limit.limit_per_set).toBeUndefined();
    expect(
      reserveDraft(null, true, null, now, tz, {
        battery: "limit",
        battery_max_charge_w: 2400,
        battery_max_charge_w_per_set: 800,
      }),
    ).toMatchObject({
      battery: "limit",
      battery_max_charge_w: 800,
      limit_per_set: true,
    });
    // A saved reservation shows its own rule, not the last choice.
    const saved: FlexLoad = {
      request: {
        fixed_blocks: [
          {
            start: "2027-01-01T00:00:00Z",
            end: "2027-01-01T04:00:00Z",
            power_w: 3700,
          },
        ],
        battery: "no_charge",
      },
    };
    expect(
      reserveDraft(saved, false, null, now, tz, { battery: "limit" }).battery,
    ).toBe("no_charge");
  });
});
