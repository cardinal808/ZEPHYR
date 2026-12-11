/** IDEE-huis-op-buitentemperatuur-zonder-meter: the house's own line against the outdoor temperature. */

export type HouseDayKind = "workday" | "weekend";

export interface HouseFit {
  kwh_per_degree_day?: number | null;
  kwh_per_cooling_degree_day?: number | null;
  base_kwh?: Partial<Record<HouseDayKind, number | null>> | null;
  r2?: number | null;
  days?: number | null;
  needed_days?: number | null;
  removed?: string[] | null;
  dd_range?: [number, number] | null;
  cdd_range?: [number, number] | null;
  active?: boolean;
  reason?: "too_few_days" | "too_little_spread" | "no_slope" | "weak" | null;
}

/** `zephyr/settings/get` → `house_temperature` (null when the setting is off). */
export interface HouseTemperature {
  mode: "heat" | "cool" | "heat_cool";
  heating_limit_c: number;
  cooling_limit_c: number;
  fit: HouseFit | null;
  /** [date, day kind, degree days, cooling degree days, kWh]. */
  points: [string, string, number, number, number][];
  today_kwh: number | null;
  tomorrow_kwh: number | null;
  learned_at: string | null;
}

export interface HousePoint {
  date: string;
  kind: HouseDayKind;
  x: number;
  kwh: number;
  removed: boolean;
}

/** Cooling only plots against the cooling degree days; heating (also with cooling) against the degree days. */
export function coolingAxis(h: HouseTemperature): boolean {
  return h.mode === "cool";
}

export function housePoints(h: HouseTemperature): HousePoint[] {
  const removed = new Set(h.fit?.removed ?? []);
  const cool = coolingAxis(h);
  return h.points.map(([date, kind, dd, cdd, kwh]) => ({
    date,
    kind: kind === "weekend" ? "weekend" : "workday",
    x: cool ? cdd : dd,
    kwh,
    removed: removed.has(date),
  }));
}

/** kWh per (cooling) degree day of the line shown. */
export function houseSlope(h: HouseTemperature): number | null {
  const f = h.fit;
  if (!f) return null;
  return (
    (coolingAxis(h) ? f.kwh_per_cooling_degree_day : f.kwh_per_degree_day) ??
    null
  );
}

/** The line for one day kind at x: base + slope × x; null without a fitted line. */
export function houseLine(
  h: HouseTemperature,
  kind: HouseDayKind,
  x: number,
): number | null {
  const slope = houseSlope(h);
  const base = h.fit?.base_kwh?.[kind];
  if (slope == null || base == null) return null;
  return base + slope * x;
}

/** The day the text speaks of: tomorrow when known, else today. */
export function houseOutlook(
  h: HouseTemperature,
): { day: "today" | "tomorrow"; kwh: number } | null {
  if (h.tomorrow_kwh != null) return { day: "tomorrow", kwh: h.tomorrow_kwh };
  if (h.today_kwh != null) return { day: "today", kwh: h.today_kwh };
  return null;
}
