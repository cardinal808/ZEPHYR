/** OPDRACHT-ui-zonneverwachting-correctie (#831): the solar forecast next to the real yield, and
 * ZEPHYR's correction of it (``zephyr/solar_forecast``). */

export interface SolarFactor {
  factor: number;
  days: number;
}

export interface SolarQuality {
  days: number;
  mean_error_kwh: number;
  bias_kwh: number;
}

export interface SolarForecastDay {
  day: string;
  forecast_kwh: number | null;
  forecast10_kwh?: number | null;
  forecast90_kwh?: number | null;
  actual_kwh: number | null;
  hours_measured?: number;
  corrected_kwh: number | null;
}

export interface SolarForecastView {
  on: boolean;
  source: string | null;
  model: {
    built: string;
    ceiling_hours: number;
    months: Record<string, SolarFactor>;
    hours: Record<string, SolarFactor>;
    recent_level?: number | null;
  } | null;
  quality: { raw: SolarQuality; corrected: SolarQuality } | null;
  days: SolarForecastDay[];
}

/** A factor as a signed whole percentage: 0.8 → −20, 1.05 → +5. */
export function factorPct(f: number): number {
  return Math.round((f - 1) * 100);
}

/** Whether the correction helps: a smaller mean error than the forecast itself. */
export function correctionHelps(
  q: SolarForecastView["quality"],
): boolean | null {
  if (!q || !q.raw.days || !q.corrected.days) return null;
  return q.corrected.mean_error_kwh < q.raw.mean_error_kwh;
}

/** A factor worth showing: at least a few days behind it and not ±0 %. */
export function notableFactor(f: SolarFactor, minDays = 3): boolean {
  return f.days >= minDays && factorPct(f.factor) !== 0;
}
