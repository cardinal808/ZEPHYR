import { describe, expect, it } from "vitest";
import { paybackFieldShown, PAYBACK_FIELDS } from "../src/settings";
import {
  paybackBasisKey,
  paybackDefaultYear,
  paybackYears,
} from "../src/savings";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("payback time (experimental)", () => {
  it("shows the purchase price and start date only with the switch on", () => {
    for (const k of PAYBACK_FIELDS) {
      expect(paybackFieldShown(k, false)).toBe(false);
      expect(paybackFieldShown(k, undefined)).toBe(false);
      expect(paybackFieldShown(k, true)).toBe(true);
    }
    expect(paybackFieldShown("exp_payback", false)).toBe(true);
  });

  it("has the card texts in both languages", () => {
    for (const k of [
      "pb_title",
      "pb_sub",
      "pb_sub_nodate",
      "pb_pending",
      "pb_note_export",
      "pb_note_measured",
    ]) {
      expect((nl.savings as Record<string, string>)[k]).toBeTruthy();
      expect((en.savings as Record<string, string>)[k]).toBeTruthy();
    }
  });
});

describe("payback months per year", () => {
  const months = [
    { month: "2026-11" },
    { month: "2026-12" },
    ...Array.from({ length: 12 }, (_, i) => ({
      month: `2027-${String(i + 1).padStart(2, "0")}`,
    })),
  ];

  it("lists the years from the first month with data to next year", () => {
    expect(paybackYears(months)).toEqual([2026, 2027]);
    // The older shape (month numbers of the calendar year) has no years.
    expect(paybackYears([{ month: 1 }, { month: 2 }])).toEqual([]);
  });

  it("shows this year first, next year from November on", () => {
    const years = paybackYears(months);
    expect(paybackDefaultYear(years, 2026, 12)).toBe(2027);
    expect(paybackDefaultYear(years, 2026, 6)).toBe(2026);
    expect(paybackDefaultYear([2026], 2026, 12)).toBe(2026);
  });
});

describe("payback basis line (#837)", () => {
  it("says without net metering only when computed so and net metering exists", () => {
    const m = { basis: "measured" as const, no_net_metering: true };
    expect(paybackBasisKey(m, "2027-01-01")).toBe(
      "savings.pb_basis_measured_nnm",
    );
    // Belgium: no net metering date, so the plain line.
    expect(paybackBasisKey(m, null)).toBe("savings.pb_basis_measured");
    expect(paybackBasisKey({ basis: "measured" }, "2027-01-01")).toBe(
      "savings.pb_basis_measured",
    );
    expect(
      paybackBasisKey({ basis: "export", no_net_metering: true }, "2027-01-01"),
    ).toBe("savings.pb_basis_export");
  });
});
