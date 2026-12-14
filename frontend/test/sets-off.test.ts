import { describe, expect, it } from "vitest";
import { summaryLine } from "../src/sets";

const tr = (k: string, p: Record<string, string | number>) =>
  `${k}|${JSON.stringify(p)}`;

describe("summary line with a set switched off", () => {
  it("does not count a switched-off set as offline", () => {
    expect(summaryLine({ online: true, off: 1, packs: 6 }, tr)).toBe(
      'sets.one_off|{"n":6,"off":1}',
    );
    expect(summaryLine({ online: true, off: 2, packs: 6 }, tr)).toBe(
      'sets.some_off|{"n":6,"off":2}',
    );
  });
  it("keeps the existing lines", () => {
    expect(summaryLine({ online: true, off: 0, packs: 6 }, tr)).toBe(
      'sets.all_online|{"n":6}',
    );
    expect(summaryLine({ online: false, off: 1, packs: 6 }, tr)).toBe(
      'sets.some_offline|{"n":6}',
    );
  });
});
