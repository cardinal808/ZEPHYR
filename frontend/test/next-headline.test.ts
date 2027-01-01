import { describe, expect, it } from "vitest";
import { nextHeadlineKey } from "../src/zephyr-panel";

describe("next step headline", () => {
  it("names today, tomorrow, and the weekday after that", () => {
    expect(nextHeadlineKey(0)).toBe("next.at");
    expect(nextHeadlineKey(1)).toBe("next.tomorrow");
    // 43 hours ahead, the day after tomorrow: not "morgen" (1-1-2027).
    expect(nextHeadlineKey(2)).toBe("next.on_day");
  });
});
