import { describe, expect, it } from "vitest";
import { offgridInfo, type OffGrid } from "../src/sets";
import { t } from "../src/i18n";

const tr = (k: string, p?: Record<string, string | number>) => t("nl", k, p);
const clock = (d: Date) => d.toISOString().slice(11, 16);

describe("the off-grid socket as a switch (OPDRACHT-offgrid-stopcontact-als-schakelaar)", () => {
  it("says who switched last and how often today", () => {
    const og: OffGrid = {
      mode: "on",
      power_w: 32,
      entity_id: "switch.zephyr_set_1_off_grid_stopcontact",
      switches_today: 3,
      last_by: "automation",
      last_at: "2026-12-17T13:10:00Z",
    };
    expect(offgridInfo(og, tr, clock)).toEqual([
      "13:10 aan gezet door een automatisering",
      "vandaag 3× geschakeld",
    ]);
  });

  it("says nothing on an older backend", () => {
    expect(offgridInfo({ mode: "off", power_w: 0 }, tr, clock)).toEqual([]);
  });
});
