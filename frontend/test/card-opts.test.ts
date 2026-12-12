import { describe, expect, it } from "vitest";

import { cardShows, spacedMarks } from "../src/prices-plan";

describe("prices card options", () => {
  it("looks as before without new options", () => {
    expect(cardShows({})).toEqual({
      labels: true,
      now: true,
      axis: false,
      soc: true,
      summary: true,
      legend: false,
      lane: true,
    });
  });

  it("drops the labels but keeps now", () => {
    const s = cardShows({ labels: false });
    expect(s.labels).toBe(false);
    expect(s.now).toBe(true);
  });

  it("compact leaves the bars, now and the lane", () => {
    expect(cardShows({ compact: true })).toEqual({
      labels: false,
      now: true,
      axis: false,
      soc: false,
      summary: false,
      legend: false,
      lane: true,
    });
  });

  it("has no labels on a very low card unless asked", () => {
    expect(cardShows({ height: 70 }).labels).toBe(false);
    expect(cardShows({ height: 70, labels: true }).labels).toBe(true);
    expect(cardShows({ height: 100 }).labels).toBe(true);
  });

  it("keeps labels apart and off now", () => {
    const marks = [{ i: 10 }, { i: 12 }, { i: 60 }, { i: 80 }];
    expect(spacedMarks(marks, 96, 79)).toEqual([{ i: 10 }, { i: 60 }]);
  });
});

describe("prices card editor", () => {
  it("shows the defaults and saves only what differs", async () => {
    const { ZephyrPricesCardEditorBody } = await import("../src/cards");
    const ed = new ZephyrPricesCardEditorBody() as unknown as {
      data(c: object): Record<string, unknown>;
      clean(c: object): Record<string, unknown>;
    };
    const shown = ed.data({ type: "custom:zephyr-prices-card" });
    expect(shown.lane).toBe(true);
    expect(shown.labels).toBe(true);
    expect(shown.colors).toBe("price");
    expect(ed.clean({ ...shown, legend: true })).toEqual({
      type: "custom:zephyr-prices-card",
      legend: true,
    });
    expect(
      ed.clean({ ...shown, compact: true, labels: true, axis: true }),
    ).toEqual({ type: "custom:zephyr-prices-card", compact: true });
  });
});
