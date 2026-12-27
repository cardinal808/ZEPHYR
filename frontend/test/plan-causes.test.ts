import { describe, expect, it } from "vitest";
import { CHECK_CAUSES, mainCause } from "../src/diag";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("why it differed from the plan (#853, #854)", () => {
  it("names the cause with the largest share of a more expensive result", () => {
    expect(
      mainCause({
        load: 0.9,
        solar: 0.2,
        execution: -0.1,
        plan_changed: 0,
        rest: 1,
      }),
    ).toEqual({ cause: "load", eur: 0.9 });
    // The rest is never the main cause, and cheaper causes do not count.
    expect(mainCause({ rest: 0.5, solar: -0.3 })).toBeNull();
    expect(mainCause(undefined)).toBeNull();
  });

  it("has a label for every cause in both languages", () => {
    for (const c of CHECK_CAUSES)
      for (const k of [`cause_${c}`, `cause_${c}_lc`]) {
        expect((nl.diag as unknown as Record<string, string>)[k]).toBeTruthy();
        expect((en.diag as unknown as Record<string, string>)[k]).toBeTruthy();
      }
  });
});
