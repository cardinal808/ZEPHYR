import { describe, expect, it } from "vitest";
import { raisableSets } from "../src/raise-limit";
import { chargeMaxText, eventKind, type DiagEvent } from "../src/diag";
import type { SetInfo } from "../src/sets";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const set = (
  number: number,
  reported: number | null,
  model: number | null,
  online = true,
): SetInfo =>
  ({
    id: `s${number}`,
    number,
    name: null,
    online,
    power_limits: {
      charge: { reported, model },
      deliver: { reported: 800, model: 800 },
    },
  }) as unknown as SetInfo;

describe("raise the set's charge limit", () => {
  it("offers only online sets with an own limit below the model", () => {
    const r = raisableSets(
      [
        set(1, 1200, 2400),
        set(2, 2400, 2400),
        set(3, 0, 2400), // blocked on purpose: left alone
        set(4, 800, 2400, false),
        set(5, 600, null),
      ],
      "nl",
    );
    expect(r.map((x) => [x.id, x.from, x.to])).toEqual([["s1", 1200, 2400]]);
  });

  it("logs the request, and why it was not written", () => {
    const ok: DiagEvent = {
      time: "2026-12-30T13:21:00Z",
      kind: "charge_max",
      set: 1,
      w: 2400,
      was: 1200,
      written: true,
    } as DiagEvent;
    expect(chargeMaxText(ok, "nl", "nl")).toBe(
      "Set 1: laadgrens 1.200 → 2.400 W op jouw verzoek",
    );
    const no = { ...ok, written: false, why: "flash_limit" } as DiagEvent;
    expect(chargeMaxText(no, "nl", "nl")).toContain("flashlimiet");
    expect(eventKind(ok)).toBe("write");
  });

  it("has the texts in both languages", () => {
    for (const l of [nl, en]) {
      for (const k of ["line", "confirm", "done", "failed", "shadow"])
        expect((l.sets.raise as Record<string, string>)[k]).toBeTruthy();
      for (const k of [
        "shadow",
        "not_supported",
        "too_high",
        "flash_limit",
        "not_sent",
      ]) {
        expect(
          (l.ws_errors as Record<string, string>)[`charge_max_${k}`],
        ).toBeTruthy();
        expect(
          (l.diag.charge_max_why as Record<string, string>)[k],
        ).toBeTruthy();
      }
    }
  });
});
