// OPDRACHT-ac-meter-per-set: the own AC meter of a set (types, sensor lists, the lines under the fields).

export type MeterPowerMode = "none" | "signed" | "split";

export interface SetMeterConfig {
  power_mode: MeterPowerMode;
  power_entity: string | null;
  power_in_entity: string | null;
  power_out_entity: string | null;
  invert: boolean;
  energy_in_entity: string | null;
  energy_out_entity: string | null;
  soc_entity: string | null;
}

export type MeterIssue =
  "unit" | "state_class" | "sign" | "mismatch" | "unavailable" | "idle";

export interface MeterPowerCheck {
  ok: boolean;
  /** W with the set's sign: + charging. */
  meter_w: number | null;
  set_w: number | null;
  diff_pct: number | null;
  issue: MeterIssue | null;
}

export interface MeterEnergyCheck {
  ok: boolean;
  /** First day in HA's long-term statistics; null while it is being looked up. */
  history_since: string | null;
  issue: MeterIssue | null;
}

export interface SetMeterView extends SetMeterConfig {
  check: {
    power?: MeterPowerCheck;
    energy_in?: MeterEnergyCheck;
    energy_out?: MeterEnergyCheck;
  };
}

export interface MeterHistory {
  state: "running" | "done" | "error";
  error?: "no_statistics" | "too_short" | "no_soc" | null;
  calculated?: string;
  days?: number | null;
  efficiency?: number | null;
  spread?: [number, number] | null;
  periods?: number;
  method?: "same_soc" | "total" | null;
  standby_w?: number | null;
  months?: { month: string; efficiency: number }[];
  in_use?: boolean;
}

export interface PlannerEfficiency {
  eta_in: number;
  eta_out: number;
  source: "set" | "meter" | "manual" | "default";
  /** OPDRACHT rendement 21-12: what the planner's one number rests on, for all sets together. */
  planner_basis?: {
    source: "manual" | "meter" | "set" | "default";
    rte?: number | null;
    days?: number | null;
    in_kwh?: number | null;
    window_from?: string | null;
    window_to?: string | null;
    mixed?: boolean;
  } | null;
  /** The days of the SOC correction (OPDRACHT-planner-rendement-celverlies §2.4), not of η. */
  days?: number;
  /** The days the set's own bands were measured on (at most 14). */
  days_learned?: number | null;
  /** #775: the rolling window from the meter's long-term statistics. */
  meter_basis?: {
    live_days?: number | null;
    live_in_kwh?: number | null;
    window_from?: string | null;
    window_to?: string | null;
    window_since?: string | null;
  } | null;
  drain_w?: number | null;
}

/** OPDRACHT-ui-planner-rekent-met-over-0-dagen: what the efficiency rests on, and the SOC
 * correction only when it counts: the text keys after "Planner rekent met: …". */
export function plannerEtaBasis(
  pe: PlannerEfficiency,
): { key: string; n?: number; kwh?: number }[] {
  const b = pe.planner_basis;
  if (b) {
    // One rule (21-12): filled in, the meter, the set over its SOC, or the default.
    if (b.source === "manual") return [{ key: "planner_eta_manual" }];
    if (b.source === "default") return [{ key: "planner_eta_default" }];
    const n = b.days ?? 0;
    const kwh = b.in_kwh ?? null;
    const key =
      b.source === "meter"
        ? "planner_eta_meter_window"
        : "planner_eta_set_window";
    const out: { key: string; n?: number; kwh?: number }[] = [
      n > 0 && kwh != null
        ? { key, n, kwh }
        : {
            key:
              b.source === "meter"
                ? "planner_eta_meter"
                : "planner_eta_set_measured",
          },
    ];
    if (b.mixed) out.push({ key: "planner_eta_mixed" });
    return out;
  }
  const out: { key: string; n?: number; kwh?: number }[] = [];
  if (pe.source === "set") {
    const n = pe.days_learned ?? 0;
    if (n === 1) out.push({ key: "planner_eta_set_day" });
    else if (n > 1) out.push({ key: "planner_eta_set_days", n });
  } else {
    const n = pe.meter_basis?.live_days ?? 0;
    const kwh = pe.meter_basis?.live_in_kwh ?? null;
    out.push(
      n > 0
        ? kwh != null
          ? { key: "planner_eta_meter_window", n, kwh }
          : { key: "planner_eta_meter_days", n }
        : { key: "planner_eta_meter" },
    );
  }
  const soc = pe.days ?? 0;
  if (soc === 1) out.push({ key: "planner_eta_soc_one" });
  else if (soc > 1) out.push({ key: "planner_eta_soc", n: soc });
  return out;
}

/** S4: "laden 95 %, leveren 94 % (heen en terug 89 %)" from what the planner uses. */
export function plannerEtaParts(
  pe: Pick<PlannerEfficiency, "eta_in" | "eta_out">,
): {
  in: number;
  out: number;
  rte: number;
} {
  const pct = (x: number) => Math.round(x * 100);
  return {
    in: pct(pe.eta_in),
    out: pct(pe.eta_out),
    rte: pct(pe.eta_in * pe.eta_out),
  };
}

export const NO_METER: SetMeterConfig = {
  power_mode: "none",
  power_entity: null,
  power_in_entity: null,
  power_out_entity: null,
  invert: false,
  energy_in_entity: null,
  energy_out_entity: null,
  soc_entity: null,
};

/** The draft from what is saved (a copy, without ``check``). */
export function meterDraft(
  view: SetMeterView | null | undefined,
): SetMeterConfig {
  if (!view) return { ...NO_METER };
  return {
    power_mode: view.power_mode ?? "none",
    power_entity: view.power_entity ?? null,
    power_in_entity: view.power_in_entity ?? null,
    power_out_entity: view.power_out_entity ?? null,
    invert: !!view.invert,
    energy_in_entity: view.energy_in_entity ?? null,
    energy_out_entity: view.energy_out_entity ?? null,
    soc_entity: view.soc_entity ?? null,
  };
}

/** What ``zephyr/sets/update`` gets: null when nothing is filled in. Fields of the other power mode are cleared. */
export function meterPayload(d: SetMeterConfig): SetMeterConfig | null {
  const out: SetMeterConfig = {
    ...d,
    power_entity: d.power_mode === "signed" ? d.power_entity : null,
    power_in_entity: d.power_mode === "split" ? d.power_in_entity : null,
    power_out_entity: d.power_mode === "split" ? d.power_out_entity : null,
    invert: d.power_mode === "signed" ? d.invert : false,
  };
  const any =
    out.power_entity ||
    out.power_in_entity ||
    out.power_out_entity ||
    out.energy_in_entity ||
    out.energy_out_entity;
  return any ? { ...out, power_mode: out.power_mode } : null;
}

/** Same settings (the draft against what is saved)? */
export function sameMeter(
  a: SetMeterConfig | null,
  b: SetMeterConfig | null,
): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

type States = Record<
  string,
  { state?: string; attributes?: Record<string, unknown> }
>;

export interface SensorChoice {
  id: string;
  name: string;
}

const POWER_UNITS = ["W", "kW"];
const ENERGY_UNITS = ["Wh", "kWh", "MWh"];

/** Sensors for a meter field: W/kW for power, an energy total for in/out, % for the SOC. */
export function meterChoices(
  states: States | undefined,
  kind: "power" | "energy" | "soc",
): SensorChoice[] {
  if (!states) return [];
  return Object.entries(states)
    .filter(([id, st]) => {
      if (!id.startsWith("sensor.")) return false;
      const a = st.attributes ?? {};
      const unit = String(a.unit_of_measurement ?? "");
      if (kind === "power")
        return a.device_class === "power" || POWER_UNITS.includes(unit);
      if (kind === "energy")
        return a.device_class === "energy" || ENERGY_UNITS.includes(unit);
      return a.device_class === "battery" || unit === "%";
    })
    .map(([id, st]) => ({
      id,
      name: String(st.attributes?.friendly_name ?? id),
    }))
    .sort((x, y) => x.name.localeCompare(y.name) || x.id.localeCompare(y.id));
}

/** Locale key and params of the line under the power field. */
export function powerLine(
  c: MeterPowerCheck | undefined,
): { key: string; ok: boolean } | null {
  if (!c) return null;
  if (c.ok && !c.issue) return { key: "meter.check.power_ok", ok: true };
  return { key: `meter.check.power_${c.issue ?? "unavailable"}`, ok: c.ok };
}

/** Locale key of the line under an energy field. */
export function energyLine(
  c: MeterEnergyCheck | undefined,
): { key: string; ok: boolean } | null {
  if (!c) return null;
  if (c.ok && !c.issue)
    return {
      key: c.history_since
        ? "meter.check.energy_ok"
        : "meter.check.energy_ok_looking",
      ok: true,
    };
  return { key: `meter.check.energy_${c.issue ?? "unavailable"}`, ok: false };
}
