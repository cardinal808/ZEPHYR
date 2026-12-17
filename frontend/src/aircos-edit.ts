// The large consumers as ``settings/get`` gives them (``aircos``), and the climate modes.
// Audit 5.3: the old list editor of Instellingen → Grote verbruikers is gone; *Consumers* is the one list.

export type MeterKind = "power" | "current";

/** One air conditioner as ``settings/get`` gives it (``aircos``). */
export interface AircoSetting {
  id: string;
  name: string;
  energy_entity: string;
  power_entity: string | null;
  voltage_entity: string | null;
  climate_entity: string | null;
  floor: string | null;
  meter_kind?: MeterKind | null;
  power_factor?: number | null;
  meter_measures_more?: boolean;
  suggestions?: { meter: string[]; voltage: string[] };
  /** Forecast on the outdoor temperature (OPDRACHT-verbruikers-temperatuur, 0.8.242). */
  temperature?: boolean;
  heating_limit_c?: number;
  /** OPDRACHT-airco-koelgrens: above this the airco cools; only when ``can_cool``. */
  cooling_limit_c?: number;
  can_cool?: boolean;
  outdoor_entity?: string | null;
  learned?: AircoLearned | null;
  /** Heat pump and other large consumers (0.8.246); missing = airco. */
  kind?: ConsumerKind;
  /** Never from the battery (airco: in the blocked modes). Default: on for an airco, off otherwise. */
  not_from_battery?: boolean;
  /** All counters; the first is ``energy_entity``. */
  energy_entities?: string[];
  /** Airco: the climate modes in which it is kept off the battery; empty = never (OPDRACHT-airco-standen). */
  excluded_modes?: string[];
  /** OPDRACHT-airco-buitenunit-stroom: ids whose power meter reports the same outdoor unit. */
  power_shared_with?: string[];
  /** OPDRACHT-apparaat-en-grote-verbruiker-dubbel: the appliance (name) on the same meter. */
  also_appliance?: string | null;
  /** OPDRACHT-ui-gedeelde-automaat: on the sets' breaker (L1–L3, "all" for 3-phase); null = not. */
  sets_breaker?: SetsBreaker | null;
  /** OPDRACHT-ui-reservering: the highest hourly maximum (W) of the last 30 days; null without. */
  max_power_w?: number | null;
  /** OPDRACHT-onregelmatige-verbruiker: own choice (null = the kind's default), whether it applies, the result. */
  irregular?: boolean | null;
  irregular_applies?: boolean;
  irregular_effective?: boolean;
}

export type SetsBreaker = "L1" | "L2" | "L3" | "all";

/** The climate modes an airco can be kept off the battery in, in display order. */
export const HVAC_MODES = [
  "heat",
  "cool",
  "dry",
  "fan_only",
  "heat_cool",
  "auto",
] as const;

export type ConsumerKind = "airco" | "heat_pump" | "ev" | "quooker" | "other";

/** What ZEPHYR learned against the outdoor temperature (``learned`` in ``settings/get``). */
export interface AircoLearned {
  kwh_per_degree_day: number | null;
  standby_w: number | null;
  /** Cold days seen (degree days > 1) and how many are needed. */
  days: number | null;
  needed_days: number | null;
  active: boolean | null;
  /** Why not active: too_few_cold_days | too_little_spread | no_slope. */
  reason: string | null;
  yesterday_expected: number | null;
  yesterday_measured: number | null;
  today_kwh: number | null;
  /** Per mode (OPDRACHT-airco-koelgrens); ``cool`` only when the climate entity can cool. */
  modes?: Partial<Record<"heat" | "cool", LearnedMode>>;
  can_cool?: boolean;
}

/** What ZEPHYR learned for one mode (heating or cooling). */
export interface LearnedMode {
  kwh_per_degree_day: number | null;
  standby_w: number | null;
  days: number | null;
  needed_days: number | null;
  active: boolean | null;
  reason: string | null;
  /** First and last learned day (ISO date): for *zomer 2026*. */
  first: string | null;
  last: string | null;
}
