import { describe, expect, it } from "vitest";
import { shiftEnd } from "../src/reservation";
import { upcomingVacations } from "../src/settings";

const TZ = "Europe/Amsterdam";

describe("Tot moves along with Van", () => {
  it("moves the same number of days when the date of Van changes", () => {
    expect(
      shiftEnd("2026-12-31T22:00", "2027-01-01T22:00", "2027-01-01T02:00", TZ),
    ).toEqual({ end: "2027-01-02T02:00", days: 1 });
    expect(
      shiftEnd("2027-01-05T22:00", "2027-01-02T22:00", "2027-01-06T02:00", TZ),
    ).toEqual({ end: "2027-01-03T02:00", days: -3 });
  });

  it("stays when only the time of Van changes", () => {
    expect(
      shiftEnd("2026-12-31T22:00", "2026-12-31T23:00", "2027-01-01T02:00", TZ),
    ).toEqual({ end: "2027-01-01T02:00", days: 0 });
  });

  it("keeps the duration when Tot would come before Van", () => {
    expect(
      shiftEnd("2026-12-31T22:00", "2026-12-31T23:30", "2026-12-31T23:00", TZ),
    ).toEqual({ end: "2027-01-01T00:30", days: 0 });
  });
});

describe("vacations from the calendar", () => {
  const now = Date.parse("2027-01-10T12:00:00+01:00");
  it("drops past ones, marks the one going on, first first", () => {
    const list = upcomingVacations(
      [
        ["2027-02-14T18:00:00+01:00", "2027-02-22T12:00:00+01:00"],
        ["2027-01-01T00:00:00+01:00", "2027-01-05T00:00:00+01:00"],
        ["2027-01-09T00:00:00+01:00", "2027-01-12T16:00:00+01:00"],
        [null, null],
      ],
      now,
    );
    expect(list.map((v) => [v.start.slice(0, 10), v.now])).toEqual([
      ["2027-01-09", true],
      ["2027-02-14", false],
    ]);
    expect(upcomingVacations(undefined, now)).toEqual([]);
  });
});
