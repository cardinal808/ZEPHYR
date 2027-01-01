// Screen "Accu" (one set) / "Sets" (several): sets, batteries in the set, cell balance (SPEC-ui §4.3, UI-4).
import type { PlannerEfficiency, SetMeterView } from "./set-meter";
import { plannerEtaBasis, plannerEtaParts } from "./set-meter";
import { element } from "./define";
import "./set-edit";
import "./raise-limit";
import { raisableSets } from "./raise-limit";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";

import {
  clock,
  day,
  euroKwh,
  kwh,
  percent,
  sameDay,
  signedWatts,
  watts,
  numberFormat,
  dateFormat,
} from "./format";
import { t, type Lang } from "./i18n";
import { wsErrorText } from "./ws-error";
import { actionFill } from "./theme";

export interface PackDay {
  day: string;
  max_mv: number | null;
  status: CellStatus | null;
  full: boolean;
  /** Lowest and highest cell difference of all readings that day (judged or not). */
  low_mv?: number | null;
  high_mv?: number | null;
}

export type CellStatus = "good" | "balancing" | "imbalance";

export interface Pack {
  index: number;
  model: string | null;
  built_in: boolean;
  number: number;
  capacity_kwh: number | null;
  soc: number;
  energy_kwh: number | null;
  power_w: number;
  /** packData.state: 0 = rest, 1 = charging, 2 = delivering; absent with an older backend. */
  state?: number | null;
  temp: number | null;
  cell_min_v: number | null;
  cell_max_v: number | null;
  cell_delta_mv: number | null;
  cell_judged: boolean;
  cell_status: CellStatus | null;
  history: PackDay[];
}

export type Phase = "L1" | "L2" | "L3";

/** What the distributor does with a set (M7c §11); null with one set. */
export interface SetDistributor {
  /** Asked of this set, W (− = deliver); null when nothing is asked. */
  setpoint: number | null;
  active: boolean;
  starts_1h?: number;
  failed_starts?: number;
  /** Skipped after a failed start, seconds left. */
  blocked_s?: number;
  learned_start_s?: { cold_s: number | null; awake_s: number | null };
}

export type FuseGroupName = "A" | "B" | "C" | "D";

/** A circuit that limits the sets now (`now.fuse_groups`). */
export interface FuseGroup {
  /** ``phase:L3``, ``phase:?``, ``group:A`` or ``all``. */
  name: string;
  sets: number[];
  fuse_a: number;
  cap_w: number;
  /** The 16 A assumed without a group fuse filled in. */
  default: boolean;
  /** OPDRACHT-ui-gedeelde-automaat: what the consumers on this breaker use; charging room left. */
  shared_w?: number;
  charge_cap_w?: number;
}

/** ``now.shared_breaker``: consumers on the sets' breaker (OPDRACHT-ui-gedeelde-automaat §2). */
export interface SharedBreaker {
  fuse_a: number;
  margin: number;
  cap_w: number;
  consumers: {
    id: string;
    name: string;
    w: number;
    phases: string;
    stale: boolean;
  }[];
  shared_w: Record<string, number>;
  charge_room_w: Record<string, number>;
  limiting: boolean;
  /** #552: what the group's current sensors see besides the sets, per phase. */
  sensors_w?: Record<string, number> | null;
}

export interface SetInfo {
  id: string;
  distributor?: SetDistributor | null;
  number: number;
  /** The preferred set of the distributor: delivers and charges first (OPDRACHT-ui-voorkeursset). */
  preferred?: boolean;
  /** Own name (0.8.142); null = "Set n". */
  name?: string | null;
  phase?: Phase | null;
  /** OPDRACHT-groepszekering-per-fase: the circuit the user put the set in; null = by its phase. */
  group?: FuseGroupName | null;
  /** OPDRACHT-ac-meter-per-set: the own AC meter (null: none), the history result and what the planner uses. */
  meter?: SetMeterView | null;
  /** OPDRACHT-melding-alleen-lezen-elke-herstart: also in Zendure-HA, which only reads (Operation Off). */
  read_only_elsewhere?: boolean;
  /** OPDRACHT-laadmaximum-per-set-leren: the learned charging ceiling of the set. */
  charge_ceiling?: {
    learned_charge_max_w: number | null;
    hits: { day: string; mean_w: number }[];
    over_count?: number;
    forgotten?: string | null;
  } | null;
  planner_efficiency?: PlannerEfficiency | null;
  /** OPDRACHT-verdeler-opties §1 / OPDRACHT-soc-grenzen-per-set: own settings (keys only with a backend
   * that knows them). `use` false: ZEPHYR does not drive or count the set. */
  /** OPDRACHT-mix-4000 §2: an inverter on the PV-IN AC port (Mix): the user's choice, and what
   * ZEPHYR assumes now (null: the set has no such port). */
  ac_pv_inverter?: "auto" | "yes" | "no";
  ac_pv_inverter_found?: boolean | null;
  use?: boolean;
  min_soc?: number | null;
  max_soc?: number | null;
  max_charge?: number | null;
  max_deliver?: number | null;
  capacity_override_kwh?: number | null;
  capacity_auto_kwh?: number | null;
  /** Cycles before ZEPHYR (OPDRACHT-sensoren-pack-cycli §2); the key is only there with a backend that knows it. */
  cycles_before?: number | null;
  /** Running cycle count, as the sensor (sets card). */
  cycles?: number | null;
  /** IP address and full serial: only in the edit dialog, never on the card (screenshots). */
  host?: string | null;
  serial?: string | null;
  model: string;
  online: boolean;
  status: string | null;
  soc: number | null;
  capacity_kwh: number | null;
  energy_kwh: number | null;
  power_w: number | null;
  solar_w: number | null;
  enclosure_temp: number | null;
  limits: { min: number | null; max: number | null } | null;
  /** Max charge/deliver power: what the set reports and what its model can (OPDRACHT-ui-setgrenzen). */
  power_limits?: { charge: PowerLimit; deliver: PowerLimit } | null;
  /** Last change of a reported limit by someone else, with the value before. */
  limit_changed_at?: string | null;
  limit_previous?: { charge?: number | null; deliver?: number | null } | null;
  last_full: string | null;
  /** What the set did (acStatus, else packState). */
  relays_24h: number | null;
  /** OPDRACHT-schakelingen-op-vermogen: started charging or delivering today (power). */
  switches_today?: number | null;
  switches_today_by_dir?: { to_charge?: number; to_deliver?: number } | null;
  switches_today_commanded?: number | null;
  /** Of which ZEPHYR asked. */
  relays_commanded_24h?: number | null;
  packs: Pack[];
  /** Set delivers or charges less than asked (OPDRACHT-set-vermogen-temperatuur §2.2). */
  shortfall?: ShortfallView | null;
  /** The set calibrates by itself (socStatus 1): delivering waits until it is done, at most until ``until``. */
  calibration?: { since: string; until: string } | null;
  /** Off-grid socket (``gridOffMode``); absent when the set does not report it (OPDRACHT-offgrid-stopcontact). */
  offgrid?: OffGrid | null;
}

export interface OffGrid {
  /** What the set reports: 0 = on, 1 = economic, 2 = off. */
  mode: "on" | "eco" | "off";
  /** ``gridOffPower`` now (W). */
  power_w: number | null;
  /** Written by the user, not yet reported back (within 15 s, one retry). */
  pending?: "on" | "off" | null;
  /** The set did not take the last write (after the retry). */
  failed_at?: string | null;
  /** Shadow mode: ZEPHYR writes nothing. */
  shadow?: boolean;
}

export interface ShortfallPeriod {
  direction: "charge" | "deliver";
  start: string;
  end: string | null;
  limit_w: number;
  low_w: number;
  mean_w: number | null;
  soc_start: number;
  soc_end: number | null;
  inv_temp_start_c: number | null;
  pack_temp_start_c: number | null;
  inv_temp_max_c: number | null;
  pack_temp_max_c: number | null;
  cause:
    | "heat"
    | "low_soc"
    | "near_full"
    | "pack_low"
    | "pack_imbalance"
    | "set_limit"
    | "stuck"
    | "unknown";
  /** The emptiest and fullest pack at the start (pack_low, pack_imbalance). */
  pack_soc_min?: number | null;
  pack_soc_max?: number | null;
  /** Stuck: the highest W ZEPHYR asked while the set stayed flat (OPDRACHT-set-hangt-tekort-en-herstart). */
  asked_w?: number | null;
  /** The period began shortly after the set came from standby. */
  from_standby?: boolean;
  /** The packs when the period began: power, state, highest cell voltage. */
  packs_start?: {
    power_w: number;
    state: number | null;
    cell_max_v: number | null;
    soc: number;
  }[];
}

export interface ShortfallView {
  shortfall_24h: number;
  active: ShortfallPeriod | null;
  periods: ShortfallPeriod[];
}

export interface PowerLimit {
  reported: number | null;
  model: number | null;
}

/** Sum of the reported limits of the online sets (as ZEPHYR uses them), or null when none known. */
export function limitTotal(
  sets: SetInfo[],
  key: "charge" | "deliver",
): number | null {
  const v = sets
    .filter((s) => s.online)
    .map((s) => s.power_limits?.[key]?.reported)
    .filter((x): x is number => typeof x === "number");
  return v.length ? v.reduce((a, b) => a + b, 0) : null;
}

/** Changed by someone else in the last 24 h. */
export function limitRecent(
  at: string | null | undefined,
  nowMs: number,
): boolean {
  if (!at) return false;
  const t = Date.parse(at);
  return Number.isFinite(t) && nowMs - t < 24 * 3600_000 && nowMs >= t;
}

export interface Activity {
  action: string;
  start: string;
  end: string;
}

export interface SetsView {
  now: string;
  sets: SetInfo[];
  activity_24h: Activity[];
  /** The distributor's current order per direction, set numbers (OPDRACHT-verdeler-voorkeursset). */
  distributor_rank?: { deliver: number[]; charge: number[] } | null;
  /** What the sets can do together as the planner uses it: own maxima, the general maximum, circuits. */
  together?: { charge_w: number; deliver_w: number } | null;
}

/** The status key of a set: *Off* when the user switched it off (`use` false), before offline. */
export function setStatus(s: SetInfo): string {
  if (s.use === false) return "unused";
  if (!s.online) return "offline";
  return s.calibration ? "calibrating" : (s.status ?? "standby");
}

/** The name of a set: its own name, else "Set n" (OPDRACHT-ui-sets-naam-fase §4). */
export function setLabel(
  s: { number: number; name?: string | null },
  lang: Lang,
): string {
  const own = (s.name ?? "").trim();
  return own || t(lang, "sets.set", { n: s.number });
}

/** Own names by set number, for texts that only know the number (events, blockers, diagnostics). */
export function setNames(view: SetsView | undefined): Record<number, string> {
  const out: Record<number, string> = {};
  for (const s of view?.sets ?? []) {
    const own = (s.name ?? "").trim();
    if (own) out[s.number] = own;
  }
  return out;
}

/** Last 4 characters of the serial, for the card ("…1234"). */
export function shortSerial(serial: string | null | undefined): string | null {
  const v = (serial ?? "").trim();
  return v.length >= 4 ? `…${v.slice(-4)}` : null;
}

/** Sets per phase for the overview line; "?" for the ones without a phase. */
export function byPhase(
  sets: SetInfo[],
): { phase: Phase | "?"; sets: SetInfo[] }[] {
  const order: (Phase | "?")[] = ["L1", "L2", "L3", "?"];
  return order
    .map((phase) => ({
      phase,
      sets: sets.filter((s) => (s.phase ?? "?") === phase),
    }))
    .filter((g) => g.sets.length);
}

/** Short name of a set's own model for its built-in battery: "SolarFlow 2400 Pro" → "2400 Pro". */
export function builtInName(
  setModel: string | null | undefined,
): string | null {
  const name = (setModel ?? "").replace(/^SolarFlow\s+/i, "").trim();
  return name || null;
}

/**
 * Display name of a pack: "2400 Pro" (the built-in battery, after its set; "Ingebouwd" without a
 * model), "AB3000L 2" (number only when the model occurs more than once).
 */
/**
 * A pack that rests while its set charges or delivers (6-12: one of four packs stood still at 0 W
 * while the set hung at 445 W). Not near the end of the direction: there a resting pack is normal.
 * +1: the set charges, −1: it delivers, 0: the pack takes part (or nothing to judge).
 */
export function packIdle(
  pack: Pack,
  set: Pick<SetInfo, "online" | "power_w" | "limits">,
): -1 | 0 | 1 {
  if (!set.online || set.power_w === null || Math.abs(set.power_w) < 100)
    return 0;
  if (pack.state !== 0 || Math.abs(pack.power_w) >= 10) return 0;
  const min = set.limits?.min ?? 10;
  const max = set.limits?.max ?? 100;
  if (set.power_w < 0) return pack.soc > min + 3 ? -1 : 0;
  return pack.soc < max - 3 ? 1 : 0;
}

export function packName(
  pack: Pack,
  packs: Pack[],
  lang: Lang,
  setModel?: string | null,
): string {
  if (pack.built_in) return builtInName(setModel) ?? t(lang, "sets.built_in");
  if (!pack.model) return t(lang, "sets.pack", { n: pack.index + 1 });
  const same = packs.filter((p) => p.model === pack.model).length;
  return same > 1 ? `${pack.model} ${pack.number}` : pack.model;
}

/** One local day from \`zephyr/battery_days\` (kWh at the inverter's AC side). */
export interface BatteryDay {
  date: string;
  solar_battery: number;
  grid_battery: number;
  battery_house: number;
  battery_grid: number;
  soc_min: number | null;
  soc_max: number | null;
  cycles: number | null;
  quarters: number;
}

export interface BatteryDaysView {
  days: BatteryDay[];
  week: {
    solar_battery: number;
    grid_battery: number;
    charged: number;
    delivered: number;
    cycles: number | null;
    efficiency: number | null;
    /** Days the efficiency covers (from the first to the last quarter with a SoC); null without efficiency. */
    efficiency_days?: number | null;
    /** OPDRACHT-ac-meter-per-set §C: the efficiency at the sockets of the sets with a meter; null without. */
    efficiency_meter?: number | null;
    efficiency_meter_days?: number | null;
    meter_sets?: number;
    /** #802: the sets' own figures together, weighted by what went in, over sets with at least
     * 5 days; null when none counts. */
    efficiency_sets?: number | null;
    efficiency_sets_n?: number;
    grid_price: number | null;
  };
  usable_kwh: number | null;
  /** §C: per set, with more than one set or with a meter. */
  sets?: BatteryDaysSet[];
}

export interface BatteryDaysSet {
  id: string;
  number: number;
  name: string | null;
  efficiency: number | null;
  /** #802: days the set's own figure rests on; null without a figure. */
  efficiency_days?: number | null;
  efficiency_meter: number | null;
  efficiency_meter_days?: number | null;
  standby_w: number | null;
  /** #727: the set's power sensor, which *RTE (set)* and stand-by come from: missing | off |
   * no_statistics | ok; absent on an older backend. */
  power_sensor?: "missing" | "off" | "no_statistics" | "ok";
  power_entity?: string | null;
  power_hours?: number;
  /** The set has its own AC meter; stand-by comes from that meter, so without one it stays empty. */
  meter?: boolean;
}

/** Fewer days than this and the set's own figure is no weekly figure (#802). */
export const SET_EFF_MIN_DAYS = 5;

/** The set's own figure counts as a weekly figure: enough days, or an older backend without days. */
export function setEffCounts(s: BatteryDaysSet): boolean {
  return s.efficiency_days == null || s.efficiency_days >= SET_EFF_MIN_DAYS;
}

/** OPDRACHT-ui-rendement-per-set-dagen-en-samen: the set part of *Samen*, from the sets' own figures
 * (``efficiency_sets``) so it measures the same as the rows above; with "n sets" when not all count.
 * An older backend without that field falls back to the cost log. */
export function togetherSet(
  w: BatteryDaysView["week"],
  sets: number,
): { key: "eff_set" | "eff_set_n"; set: number | null; n: number } {
  if (w.efficiency_sets === undefined)
    return { key: "eff_set", set: w.efficiency, n: sets };
  const n = w.efficiency_sets_n ?? 0;
  return {
    key: n > 0 && n < sets ? "eff_set_n" : "eff_set",
    set: w.efficiency_sets,
    n,
  };
}

/** OPDRACHT-set1-vermogenssensor-uit §2: why a set shows no *RTE (set)* or stand-by (the text key),
 * or null when there is nothing to explain. */
export function powerSensorReason(s: BatteryDaysSet): string | null {
  if (s.efficiency != null && s.standby_w != null) return null;
  switch (s.power_sensor) {
    case "off":
      return "eff_power_off";
    case "no_statistics":
      return "eff_power_wait";
    case "ok":
      // CHECK rendement-set-leeg: the sensor is fine but has too few hours yet (it was off or gone).
      // Without its own meter a set never has a stand-by, so only a missing efficiency counts then.
      return s.efficiency == null || (s.meter !== false && s.standby_w == null)
        ? "eff_power_wait"
        : null;
    case "missing":
      return "eff_power_missing";
    default:
      return null;
  }
}

/** Heights (px) of the four parts of each day's bar: charged up, delivered down, on one scale. */
export function dayBars(
  days: BatteryDay[],
  half: number,
): { solar: number; grid: number; house: number; export: number }[] {
  const top = Math.max(
    0.5,
    ...days.map((d) =>
      Math.max(
        d.solar_battery + d.grid_battery,
        d.battery_house + d.battery_grid,
      ),
    ),
  );
  const h = (v: number): number =>
    Math.round((Math.max(v, 0) / top) * half * 10) / 10;
  return days.map((d) => ({
    solar: h(d.solar_battery),
    grid: h(d.grid_battery),
    house: h(d.battery_house),
    export: h(d.battery_grid),
  }));
}

export interface Summary {
  packs: number;
  online: boolean;
  /** Sets with *Use this set* off. */
  off: number;
  socMin: number | null;
  socMax: number | null;
  /** Warmest inverter (enclosure) over the sets. */
  inverter: number | null;
  /** Largest cell difference judged right now (near full, small current); null when none is judged now. */
  now: { pack: Pack; mv: number; status: CellStatus } | null;
  /** Largest judged difference of the most recent judged day, when nothing is judged now. */
  lastDay: { day: string; mv: number; status: CellStatus } | null;
  /** Pack with the most imbalance days in the last 7 days, and how many. */
  imbalance: { pack: Pack; days: number; lastDay: string; mv: number } | null;
  /** Spread of the cell difference today over all packs (all readings, also the live ones), with the judged label. */
  today: { low: number; high: number; status: CellStatus | null } | null;
  /** No judged day in the last 7 days and nothing judged now. */
  notFull: boolean;
  offline: SetInfo[];
}

/** SoC colour bands (kleurspecificatie, 02-12): below 20 % red, below 50 % yellow, else green. */
export function socBand(soc: number | null): "low" | "mid" | "good" | null {
  if (soc === null || soc === undefined || Number.isNaN(soc)) return null;
  return soc < 20 ? "low" : soc < 50 ? "mid" : "good";
}

/** Inverter temperature bands: below 5 °C cold (blue), up to 45 °C normal (green), up to 50 °C raised (orange), else hot (red). */
export function tempBand(
  t: number | null,
): "cold" | "normal" | "warm" | "hot" | null {
  if (t === null || t === undefined || Number.isNaN(t)) return null;
  return t < 5 ? "cold" : t < 45 ? "normal" : t < 50 ? "warm" : "hot";
}

/**
 * The fill of a SoC bar: one smooth gradient over the whole track (red 0 %, red→yellow around 20 %,
 * yellow 35 %, yellow→green around 50 %, green to 100 %), cut off at the SoC, so the tip has the colour of its level.
 */
export function socFill(soc: number): string {
  const w = Math.max(soc, 1);
  return `width:${soc}%;background:linear-gradient(90deg,var(--z-soc-low,#e06c6c) 0%,var(--z-soc-low,#e06c6c) 10%,var(--z-soc-mid,#e3c45a) 35%,var(--z-soc-good,#5fb37f) 65%,var(--z-soc-good,#5fb37f) 100%);background-size:${(100 / w) * 100}% 100%`;
}

const STATUS_FOR = (mv: number): CellStatus =>
  mv <= 30 ? "good" : mv <= 100 ? "balancing" : "imbalance";

/** The line under *Batteries*: "6 · all online", "6 · 1 set off", or "6 · not all online"
 * (a set that is switched off is not offline, OPDRACHT-live-geblokkeerd-door-uitgezette-set §2). */
export function summaryLine(
  sum: Pick<Summary, "online" | "off" | "packs">,
  tr: (key: string, params: Record<string, string | number>) => string,
): string {
  if (!sum.online) return tr("sets.some_offline", { n: sum.packs });
  if (sum.off)
    return tr(sum.off === 1 ? "sets.one_off" : "sets.some_off", {
      n: sum.packs,
      off: sum.off,
    });
  return tr("sets.all_online", { n: sum.packs });
}

export function summarize(sets: SetInfo[]): Summary {
  const packs = sets.flatMap((s) => s.packs);
  const socs = packs.map((p) => p.soc);
  const temps = sets
    .map((s) => s.enclosure_temp)
    .filter((v): v is number => v !== null);
  let now: Summary["now"] = null;
  for (const p of packs) {
    if (!p.cell_judged || p.cell_delta_mv === null || p.cell_status === null)
      continue;
    if (!now || p.cell_delta_mv > now.mv)
      now = { pack: p, mv: p.cell_delta_mv, status: p.cell_status };
  }
  let lastDay: Summary["lastDay"] = null;
  const days = packs[0]?.history.map((d) => d.day) ?? [];
  for (let i = days.length - 1; i >= 0 && !lastDay; i--) {
    const values = packs
      .map((p) => p.history[i]?.max_mv)
      .filter((v): v is number => v !== null && v !== undefined);
    if (values.length) {
      const mv = Math.max(...values);
      lastDay = { day: days[i], mv, status: STATUS_FOR(mv) };
    }
  }
  let imbalance: Summary["imbalance"] = null;
  for (const p of packs) {
    const bad = p.history.filter((d) => d.status === "imbalance");
    if (!bad.length) continue;
    const last = bad[bad.length - 1];
    if (!imbalance || bad.length > imbalance.days)
      imbalance = {
        pack: p,
        days: bad.length,
        lastDay: last.day,
        mv: last.max_mv as number,
      };
  }
  const seen: number[] = [];
  let judgedToday: number | null = null;
  for (const p of packs) {
    const d = p.history[p.history.length - 1];
    // The judged maximum counts too: the label comes from it, so the range must show it
    // (before low/high were kept, a judged 120 mV next to "0–30 mV"; 02-12).
    for (const v of [d?.low_mv, d?.high_mv, d?.max_mv, p.cell_delta_mv])
      if (v !== null && v !== undefined) seen.push(v);
    if (d?.max_mv !== null && d?.max_mv !== undefined)
      judgedToday = Math.max(judgedToday ?? 0, d.max_mv);
  }
  const judgedNow = now?.mv ?? null;
  const judged =
    judgedToday === null && judgedNow === null
      ? null
      : Math.max(judgedToday ?? 0, judgedNow ?? 0);
  const today: Summary["today"] = seen.length
    ? {
        low: Math.min(...seen),
        high: Math.max(...seen),
        status: judged === null ? null : STATUS_FOR(judged),
      }
    : null;
  const judgedDays = packs.some((p) =>
    p.history.some((d) => d.max_mv !== null),
  );
  return {
    packs: packs.length,
    // A set the user switched off (*Use this set* off) does not count as offline.
    online: sets.every((s) => s.online || s.use === false),
    off: sets.filter((s) => s.use === false).length,
    socMin: socs.length ? Math.min(...socs) : null,
    socMax: socs.length ? Math.max(...socs) : null,
    inverter: temps.length ? Math.max(...temps) : null,
    now,
    lastDay,
    imbalance,
    today,
    notFull: !now && !judgedDays,
    offline: sets.filter((s) => !s.online),
  };
}

@element("zephyr-sets")
export class ZephyrSets extends LitElement {
  @property({ attribute: false }) days?: BatteryDaysView;
  @property({ attribute: false }) view?: SetsView;
  /** The circuits that limit the sets now (OPDRACHT-groepszekering-per-fase §3). */
  @property({ attribute: false }) fuseGroups?: FuseGroup[] | null;
  @property({ attribute: false }) sharedBreaker?: SharedBreaker | null;
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property() timeZone = "UTC";
  @property({ type: Boolean }) admin = false;
  /** The general SOC limits (from *now*), for the own limits per set. */
  @property({ attribute: false }) general: { min: number; max: number } | null =
    null;
  /** ``zephyr/sets/update`` (name and phase, no restart). */
  @property({ attribute: false }) save?: (
    sets: { id: string; name: string | null; phase: Phase | null }[],
  ) => Promise<void>;
  /** ``zephyr/sets/offgrid``: switch the off-grid socket of a set. */
  @property({ attribute: false }) setOffgrid?: (
    id: string,
    mode: "on" | "off",
  ) => Promise<void>;
  /** ``zephyr/sets/charge_max`` (OPDRACHT-ui-grens-set-verhogen): the set's own charge limit to the
   * model's maximum. */
  @property({ attribute: false }) raiseCharge?: (id: string) => Promise<void>;
  /** Shadow mode: ZEPHYR writes nothing to the sets. */
  @property({ type: Boolean }) shadow = false;
  /** HA states, for the sensor lists of the meter in the edit dialog. */
  @property({ attribute: false }) states?: Record<
    string,
    { state?: string; attributes?: Record<string, unknown> }
  >;
  /** Reload the view (faster while the edit dialog is open, for the live power). */
  @property({ attribute: false }) reload?: () => Promise<void>;
  /** With 2 or more sets: the set whose batteries are shown under the cards. */
  @state() private openSet: string | null = null;
  /** Per set: why the last switch of the off-grid socket was refused (audit A3, #733). */
  @state() private ogError: Record<string, string> = {};
  @state() private limitTip: string | null = null;
  @state() private editing: string | null = null;
  /** Open the shared edit dialog for a set. */
  private openEdit(s: SetInfo): void {
    this.editing = s.id;
  }

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  private num(value: number, digits = 0): string {
    return numberFormat(this.locale, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(value);
  }

  protected override render(): TemplateResult {
    const view = this.view;
    if (!view)
      return html`<div class="card skeleton" aria-hidden="true"></div>`;
    if (!view.sets.length)
      return html`<section class="card">
        <p class="text">${this.tr("sets.none")}</p>
      </section>`;
    const sum = summarize(view.sets);
    const many = view.sets.length > 1;
    const open = many
      ? view.sets.find((s) => s.id === this.openSet)
      : undefined;
    const editing = view.sets.find((s) => s.id === this.editing);
    return html`
      ${this.renderSummary(sum)} ${this.renderBreaker()}
      ${
        many
          ? html`${this.renderPhases(view.sets)}
              ${this.renderTotal(view.sets, view.together)}
              <div class="grid">
                ${view.sets.map((s) => this.renderCompact(s))}
              </div>
              ${
                open
                  ? html`<div class="row">
                      ${this.renderSet(open, view.sets.length)}
                      ${this.renderPacks(open)}
                    </div>`
                  : nothing
              }`
          : view.sets.map(
              (s) =>
                html`<div class="row">
                  ${this.renderSet(s, view.sets.length)} ${this.renderPacks(s)}
                </div>`,
            )
      }
      ${this.days ? this.renderDays(this.days) : nothing}
      ${this.days ? this.renderSetEfficiency(this.days) : nothing}
      ${view.sets.length === 1 ? this.renderActivity(view) : nothing}
      ${
        editing
          ? html`<zephyr-set-edit
              .set=${editing}
              .others=${view.sets.filter((x) => x.id !== editing.id)}
              .uiLang=${this.uiLang}
              .locale=${this.locale}
              .save=${this.save}
              .reload=${this.reload}
              .states=${this.states}
              .general=${this.general}
              @close=${() => (this.editing = null)}
            ></zephyr-set-edit>`
          : nothing
      }
    `;
  }

  private stat(
    label: string,
    value: string,
    tone: string | null = null,
  ): TemplateResult {
    return html`<div class="stat">
      <span class="cap">${label}</span
      ><span class="value ${tone ? `t-${tone}` : ""}">${value}</span>
    </div>`;
  }

  private renderSummary(sum: Summary): TemplateResult {
    // The spread of the cell difference today (02-12); the label only from a judged moment.
    const t = sum.today;
    const cells = t
      ? `${t.low === t.high ? this.num(t.high) : `${this.num(t.low)}–${this.num(t.high)}`} mV${
          t.status ? ` · ${this.tr(`sets.cell.${t.status}`)}` : ""
        }`
      : "–";
    return html`<section
      class="card summary"
      aria-label=${this.tr("sets.summary")}
    >
      ${this.stat(
        this.tr("sets.batteries"),
        summaryLine(sum, (k, p) => this.tr(k, p)),
      )}
      ${this.stat(
        this.tr("sets.soc_spread"),
        sum.socMin === null
          ? "–"
          : sum.socMin === sum.socMax
            ? percent(sum.socMin, this.locale)
            : `${this.num(sum.socMin)}–${percent(sum.socMax as number, this.locale)}`,
        // The lowest pack decides the colour (kleurspecificatie: the overview follows the same rules).
        socBand(sum.socMin),
      )}
      ${this.stat(this.tr("sets.inverter"), sum.inverter === null ? "–" : `${this.num(sum.inverter)} °C`, tempBand(sum.inverter))}
      ${this.stat(this.tr("sets.cell_spread_today"), cells)}
      ${
        this.view?.distributor_rank && (this.view.sets.length ?? 0) > 1
          ? this.stat(
              this.tr("sets.rank"),
              this.tr("sets.rank_v", {
                deliver: this.view.distributor_rank.deliver.join(", "),
                charge: this.view.distributor_rank.charge.join(", "),
              }),
            )
          : nothing
      }
      ${
        this.view?.sets.some((x) => x.calibration)
          ? this.stat(
              this.tr("sets.cal_stat"),
              this.tr("sets.cal_stat_v", {
                until: clock(
                  this.view.sets.find((x) => x.calibration)!.calibration!.until,
                  this.locale,
                  this.timeZone,
                ),
              }),
              "warm",
            )
          : nothing
      }
    </section>`;
  }

  /** Name with the pencil (admin). */
  private renderName(s: SetInfo, tag: "h2" | "h3"): TemplateResult {
    const label = setLabel(s, this.uiLang);
    const pen =
      this.admin && this.save
        ? html`<button
            type="button"
            class="pen"
            aria-label=${this.tr("sets.edit_aria", { name: label })}
            @click=${(e: Event) => {
              e.stopPropagation();
              this.openEdit(s);
            }}
          >
            ✎
          </button>`
        : nothing;
    return tag === "h2"
      ? html`<h2 class="nm">${label} ${pen}</h2>`
      : html`<h3 class="nm">${label} ${pen}</h3>`;
  }

  /** Model · …1234 · phase badge (never the full serial or the IP on a card). */
  private renderId(s: SetInfo): TemplateResult {
    const short = shortSerial(s.serial);
    return html`${s.model}${short ? ` · ${short}` : ""} ·
    ${this.badge(s.phase ?? null)}`;
  }

  private badge(phase: Phase | "?" | null): TemplateResult {
    const p = phase ?? "?";
    return html`<span class="ph ${p === "?" ? "unk" : p}"
      >${p === "?" ? this.tr("sets.phase_unknown") : p}</span
    >`;
  }

  /** OPDRACHT-ui-grens-set-verhogen: the set's own charge limit below the model, with a button. */
  private renderRaise(s: SetInfo): TemplateResult | typeof nothing {
    const r = raisableSets([s], this.uiLang);
    if (!r.length || !this.admin) return nothing;
    return html`<div class="raiseline">
      <span class="warnl"
        >${this.tr("sets.raise.line", {
          w: watts(r[0].from, this.locale),
          model: watts(r[0].to, this.locale),
        })}</span
      >
      <zephyr-raise-limit
        short
        .sets=${r}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        ?shadow=${this.shadow}
        .raise=${this.raiseCharge}
      ></zephyr-raise-limit>
    </div>`;
  }

  /** OPDRACHT-laadmaximum-per-set-leren: "Laadt tot ±550 W (geleerd; grens 1.000 W)". */
  private renderCeiling(s: SetInfo): TemplateResult | typeof nothing {
    const c = s.charge_ceiling;
    const w = c?.learned_charge_max_w;
    if (w == null) return nothing;
    const limit = s.power_limits?.charge.reported ?? null;
    const days = new Set(c?.hits.map((h) => h.day)).size;
    return html`<div
      class="ceiling"
      title=${this.tr("sets.ceiling_title", { n: c?.hits.length ?? 0, days, w: watts(w, this.locale) })}
    >
      ${this.tr("sets.ceiling", { w: watts(w, this.locale) })}
      <span class="muted"
        >${
          limit === null
            ? this.tr("sets.ceiling_learned")
            : this.tr("sets.ceiling_limit", {
                limit: watts(limit, this.locale),
              })
        }</span
      >
    </div>`;
  }

  /** "Laden max 800 W · Leveren max 800 W", the model when lower, a block at 0 W, a recent change. */
  private renderLimits(s: SetInfo): TemplateResult | typeof nothing {
    const pl = s.power_limits;
    // For now only with more than one set (1-12); a blocked set (0 W) is always shown.
    if (!pl || (this.view?.sets.length ?? 0) < 2) return this.renderBlocked(s);
    const open = this.limitTip === s.id;
    const prev = s.limit_previous;
    const recent = limitRecent(s.limit_changed_at, Date.now()) && prev;
    const part = (key: "charge" | "deliver") => {
      const l = pl[key];
      if (l.reported === null) return nothing;
      const lower = l.model !== null && l.reported > 0 && l.reported < l.model;
      return html`<span class=${l.reported === 0 ? "lim zero" : "lim"}
        >${this.tr(`sets.max_${key}`, { w: watts(l.reported, this.locale) })}${
          lower
            ? html` <span class="muted"
                  >${this.tr("sets.model_max", { w: watts(l.model as number, this.locale) })}</span
                >
                <button
                  type="button"
                  class=${open ? "info on" : "info"}
                  aria-expanded=${open ? "true" : "false"}
                  aria-label=${this.tr("sets.limits_more")}
                  @click=${(e: Event) => {
                    e.stopPropagation();
                    this.limitTip = open ? null : s.id;
                  }}
                >
                  i
                </button>`
            : nothing
        }</span
      >`;
    };
    return html`<div class="limits">
      ${part("charge")} ${part("deliver")}
      ${
        open
          ? html`<p class="more" role="note">
              ${this.tr("sets.limits_lower", {
                w: watts(
                  (pl.charge.reported ?? pl.deliver.reported) as number,
                  this.locale,
                ),
              })}
            </p>`
          : nothing
      }
      ${this.renderBlocked(s)}
      ${
        recent
          ? html`<span class="muted small"
              >${(["charge", "deliver"] as const)
                .filter((k) => prev?.[k] != null)
                .map((k) =>
                  this.tr(`sets.limit_changed_${k}`, {
                    time: clock(
                      s.limit_changed_at as string,
                      this.locale,
                      this.timeZone,
                    ),
                    w: watts(prev?.[k] as number, this.locale),
                  }),
                )
                .join(" · ")}</span
            >`
          : nothing
      }
    </div>`;
  }

  /** Orange line when a set reports 0 W: charging (or delivering) is blocked by someone else. */
  private renderBlocked(s: SetInfo): TemplateResult | typeof nothing {
    const pl = s.power_limits;
    if (!pl) return nothing;
    const keys = (["charge", "deliver"] as const).filter(
      (k) => pl[k].reported === 0,
    );
    return keys.length
      ? html`${keys.map(
          (k) =>
            html`<span class="warnl">${this.tr(`sets.blocked_${k}`)}</span>`,
        )}`
      : nothing;
  }

  /** OPDRACHT-ui-gedeelde-automaat §2: the breaker shared with a consumer, and what it leaves the sets. */
  private renderBreaker(): TemplateResult | typeof nothing {
    const b = this.sharedBreaker;
    const sensors = b?.sensors_w ? Object.values(b.sensors_w) : [];
    if (!b || (!b.consumers.length && !sensors.length)) return nothing;
    // #552: the group's own current sensors can share the breaker too, without a named consumer.
    const names = b.consumers.length
      ? b.consumers.map((c) => c.name).join(", ")
      : this.tr("sets.breaker_sensors");
    const total = b.consumers.length
      ? b.consumers.reduce((t, c) => t + c.w, 0)
      : sensors.reduce((t, w) => t + Math.max(0, w), 0);
    const room = Object.values(b.charge_room_w);
    const minRoom = room.length ? Math.min(...room) : b.cap_w;
    const stale = b.consumers.filter((c) => c.stale);
    return html`<section
      class="card phases breaker ${b.limiting ? "limiting" : ""}"
    >
      <span
        >${
          b.limiting
            ? this.tr("sets.breaker_limiting", {
                names,
                w: watts(total, this.locale),
                room: watts(Math.max(0, minRoom), this.locale),
              })
            : this.tr("sets.breaker_calm", {
                names,
                w: watts(total, this.locale),
              })
        }</span
      >
      ${stale.map(
        (c) =>
          html`<span class="fuse warn"
            >${this.tr("sets.breaker_stale", { name: c.name })}</span
          >`,
      )}
    </section>`;
  }

  /** With 2 or more sets: what they can together (as the planner uses it). */
  private renderTotal(
    sets: SetInfo[],
    together?: SetsView["together"],
  ): TemplateResult | typeof nothing {
    // The backend's total (own maximum per set, general maximum, circuits); before that the reports.
    const c = together ? together.charge_w : limitTotal(sets, "charge");
    const d = together ? together.deliver_w : limitTotal(sets, "deliver");
    if (c === null && d === null) return nothing;
    const groups = this.fuseGroups ?? [];
    return html`<section class="card phases total">
      <b>${this.tr("sets.together")}</b>
      <span
        >${this.tr("sets.max_charge", { w: c === null ? "–" : watts(c, this.locale) })}
        ·
        ${this.tr("sets.max_deliver", { w: d === null ? "–" : watts(d, this.locale) })}</span
      >
      ${groups.map((g) => html`<span class="fuse">${this.fuseText(g)}</span>`)}
    </section>`;
  }

  /** Why the sets together ask less: the circuit and its fuse (OPDRACHT-groepszekering-per-fase §3). */
  private fuseText(g: FuseGroup): string {
    const [kind, which] = g.name.split(":");
    const where =
      kind === "group"
        ? this.tr("sets.fuse_group", { group: which })
        : kind === "phase" && which && which !== "?"
          ? this.tr("sets.fuse_phase", { phase: which })
          : kind === "phase"
            ? this.tr("sets.fuse_unknown")
            : this.tr("sets.fuse_all");
    return this.tr(
      g.default ? "sets.fuse_capped_default" : "sets.fuse_capped",
      {
        w: watts(g.cap_w, this.locale),
        a: g.fuse_a,
        where,
        sets: g.sets
          .map((n) => {
            const set = this.view?.sets.find((x) => x.number === n);
            return set ? setLabel(set, this.uiLang) : String(n);
          })
          .join(" + "),
      },
    );
  }

  /** With 2 or more sets: the sets per phase (OPDRACHT-ui-sets-naam-fase §5). */
  private renderPhases(sets: SetInfo[]): TemplateResult {
    const groups = byPhase(sets);
    const unknown = groups.some((g) => g.phase === "?");
    return html`<section
      class="card phases"
      aria-label=${this.tr("sets.phases")}
    >
      <b>${this.tr("sets.phases")}</b>
      ${groups.map(
        (g) =>
          html`<span class="pg"
            >${this.badge(g.phase === "?" ? "?" : g.phase)}
            ${g.sets.map((s) => setLabel(s, this.uiLang)).join(", ")}</span
          >`,
      )}
      ${unknown ? html`<span class="warn">${this.tr("sets.phase_unknown_note")}</span>` : nothing}
    </section>`;
  }

  /** Compact card for 2 or more sets; a tap shows its batteries below the cards. */
  private renderCompact(s: SetInfo): TemplateResult {
    const status = setStatus(s);
    const open = this.openSet === s.id;
    const toggle = () => (this.openSet = open ? null : s.id);
    return html`<article
      class=${`card compact${open ? " open" : ""}${s.online && s.use !== false ? "" : " off"}`}
      role="button"
      tabindex="0"
      aria-expanded=${open ? "true" : "false"}
      @click=${toggle}
      @keydown=${(e: KeyboardEvent) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggle();
        }
      }}
    >
      <div class="head">
        <div>
          ${this.renderName(s, "h3")}
          <span class="muted idl">${this.renderId(s)}</span>
        </div>
        <span class="heads"
          >${this.renderPref(s)}<span class="chip ${status}"
            >${this.tr(`sets.status.${status}`)}</span
          ></span
        >
      </div>
      <div class="crow">
        <span class="csoc t-${socBand(s.soc) ?? "none"}"
          >${s.soc === null ? "–" : percent(s.soc, this.locale)}</span
        >
        <span class="muted"
          >${s.power_w === null ? "–" : signedWatts(s.power_w, this.locale)}</span
        >
        ${this.renderAsked(s)}
        <span class="muted cmeta"
          >${this.tr(s.packs.length === 1 ? "sets.packs_1" : "sets.packs_n", { n: s.packs.length })}${s.capacity_kwh ? ` · ${kwh(s.capacity_kwh, this.locale)}` : ""}${
            s.enclosure_temp === null
              ? ""
              : ` · ${this.num(s.enclosure_temp)} °C`
          }</span
        >
      </div>
      <div class="bar thin" aria-hidden="true">
        <div class="fill" style=${socFill(s.soc ?? 0)}></div>
      </div>
      ${this.renderCalibration(s, true)} ${this.renderBlocked(s)}
      ${this.renderDistBlocked(s)} ${this.renderCeiling(s)}
      ${this.renderRaise(s)}
      ${
        s.distributor?.learned_start_s
          ? html`<p class="cstart muted">
              ${this.tr("sets.start_time")}:
              ${this.tr("sets.start_time_v", {
                cold: this.num(
                  Math.round(s.distributor.learned_start_s.cold_s ?? 0),
                ),
                awake: this.num(
                  Math.round(s.distributor.learned_start_s.awake_s ?? 0),
                ),
              })}
            </p>`
          : nothing
      }
    </article>`;
  }

  /** "gevraagd −420 W" with a dot: active (the distributor uses it now) or resting. */
  private renderAsked(
    s: SetInfo,
    bare = false,
  ): TemplateResult | typeof nothing {
    const d = s.distributor;
    if (!d) return nothing;
    const w =
      d.setpoint === null || d.setpoint === undefined
        ? "–"
        : signedWatts(d.setpoint, this.locale);
    return html`<span class="asked"
      ><i
        class=${d.active ? "dot on" : "dot"}
        title=${this.tr(d.active ? "sets.dist_active" : "sets.dist_rest")}
      ></i
      >${d.setpoint === null || d.setpoint === undefined ? "" : `${bare ? w : this.tr("sets.asked", { w })} · `}${this.tr(d.active ? "sets.dist_active" : "sets.dist_rest")}</span
    >`;
  }

  /** After a failed start the distributor skips the set for a while. */
  private renderDistBlocked(s: SetInfo): TemplateResult | typeof nothing {
    const b = s.distributor?.blocked_s ?? 0;
    if (b <= 0) return nothing;
    return html`<p class="distnote" role="status">
      ${this.tr("sets.dist_blocked", { min: Math.max(1, Math.round(b / 60)) })}
    </p>`;
  }

  private renderSet(s: SetInfo, count: number): TemplateResult {
    const soc = s.soc ?? 0;
    const status = setStatus(s);
    const dl = (
      label: string,
      value: string,
      tone: string | null = null,
    ): TemplateResult =>
      html`<div>
        <dt>${label}</dt>
        <dd class=${tone ? `t-${tone}` : ""}>${value}</dd>
      </div>`;
    const lastFull = s.last_full
      ? sameDay(s.last_full, Date.now(), this.timeZone)
        ? `${this.tr("sets.today")} ${clock(s.last_full, this.locale, this.timeZone)}`
        : day(s.last_full, this.locale, this.timeZone)
      : this.tr("sets.unknown");
    return html`<article class="card set">
      <div class="head">
        <div>
          ${this.renderName(s, "h2")}
          <span class="muted idl"
            >${this.badge(s.phase ?? null)}${s.packs.length ? ` · ${this.tr(s.packs.length === 1 ? "sets.packs_1" : "sets.packs_n", { n: s.packs.length })}` : ""}${
              s.capacity_kwh ? ` · ${kwh(s.capacity_kwh, this.locale)}` : ""
            }</span
          >
        </div>
        <span class="heads"
          >${this.renderPref(s)}<span class="chip ${status}"
            >${this.tr(`sets.status.${status}`)}</span
          ></span
        >
      </div>
      ${this.renderLimits(s)} ${this.renderCeiling(s)} ${this.renderRaise(s)}
      ${
        s.soc === null
          ? html`<p class="text">${this.tr("battery.unknown")}</p>`
          : html`<div class="big-row">
                <span class="big t-${socBand(soc)}"
                  >${percent(soc, this.locale)}</span
                >
                ${
                  s.energy_kwh !== null && s.capacity_kwh
                    ? html`<span class="muted"
                        >${this.tr("battery.of", { energy: kwh(s.energy_kwh, this.locale), capacity: kwh(s.capacity_kwh, this.locale) })}</span
                      >`
                    : nothing
                }
              </div>
              <div
                class="bar"
                role="meter"
                aria-valuemin="0"
                aria-valuemax="100"
                aria-valuenow=${Math.round(soc)}
                aria-label=${this.tr("battery.title")}
              >
                <div class="fill" style=${socFill(soc)}></div>
                ${s.limits?.min != null ? html`<div class="mark" style="left:${s.limits.min}%"></div>` : nothing}
                ${s.limits?.max != null ? html`<div class="mark" style="left:${s.limits.max}%"></div>` : nothing}
              </div>`
      }
      ${this.renderCalibration(s)}
      <dl>
        ${dl(this.tr("sets.power"), s.power_w === null ? "–" : signedWatts(s.power_w, this.locale))}
        ${
          s.distributor
            ? html`<div>
                <dt>${this.tr("sets.asked_label")}</dt>
                <dd>${this.renderAsked(s, true)}</dd>
              </div>`
            : nothing
        }
        ${s.solar_w ? dl(this.tr("sets.solar"), signedWatts(s.solar_w, this.locale).replace("+", "")) : nothing}
        ${dl(this.tr("sets.inverter"), s.enclosure_temp === null ? "–" : `${this.num(s.enclosure_temp)} °C`, tempBand(s.enclosure_temp))}
        ${dl(this.tr("sets.last_full"), lastFull)}
        ${
          s.switches_today !== undefined
            ? html`<div
                title=${this.tr("sets.switches_today_tip", {
                  charge: s.switches_today_by_dir?.to_charge ?? 0,
                  deliver: s.switches_today_by_dir?.to_deliver ?? 0,
                  own: s.switches_today_commanded ?? 0,
                })}
              >
                <dt>${this.tr("sets.switches")}</dt>
                <dd>
                  ${s.switches_today == null ? "–" : this.tr("sets.switches_today_n", { n: s.switches_today })}
                </dd>
              </div>`
            : html`<div
                title=${s.relays_commanded_24h == null ? nothing : this.tr("sets.switches_tip", { n: s.relays_commanded_24h })}
              >
                <dt>${this.tr("sets.switches")}</dt>
                <dd>
                  ${s.relays_24h == null ? "–" : this.tr("sets.switches_n", { n: s.relays_24h })}
                </dd>
              </div>`
        }
        ${dl(
          this.tr("sets.limits"),
          s.limits?.min != null && s.limits?.max != null
            ? `${this.num(s.limits.min)}–${this.num(s.limits.max)} %`
            : "–",
        )}
        ${
          s.distributor?.learned_start_s
            ? dl(
                this.tr("sets.start_time"),
                this.tr("sets.start_time_v", {
                  cold: this.num(
                    Math.round(s.distributor.learned_start_s.cold_s ?? 0),
                  ),
                  awake: this.num(
                    Math.round(s.distributor.learned_start_s.awake_s ?? 0),
                  ),
                }),
              )
            : nothing
        }
      </dl>
      ${this.renderShortfall(s)} ${this.renderOffgrid(s)}
      ${this.renderDistBlocked(s)}
      <div class="foot">
        <span>${count >= 6 ? this.tr("sets.max_sets") : ""}</span>
        ${count < 6 ? html`<a class="button" href="/config/integrations/integration/zephyr">${this.tr("sets.add")}</a>` : nothing}
      </div>
    </article>`;
  }

  private renderOffgrid(s: SetInfo): TemplateResult | typeof nothing {
    const og = s.offgrid;
    if (!og) return nothing;
    const busy = !!og.pending || !!og.shadow || !s.online;
    const shown = og.pending ?? og.mode;
    const awake = !og.pending && og.mode !== "off" && (og.power_w ?? 0) > 5;
    const sub = og.pending
      ? this.tr("sets.og.waiting")
      : og.mode === "off"
        ? this.tr("sets.og.off_now")
        : og.power_w === null
          ? "–"
          : this.tr("sets.og.power_now", {
              w: signedWatts(og.power_w, this.locale).replace("+", ""),
            });
    const btn = (m: "on" | "off"): TemplateResult =>
      html`<button
        type="button"
        class=${shown === m ? "on" : ""}
        aria-pressed=${shown === m ? "true" : "false"}
        ?disabled=${busy}
        @click=${() => {
          if (shown === m || !this.setOffgrid) return;
          this.ogError = { ...this.ogError, [s.id]: "" };
          this.setOffgrid(s.id, m).catch((err: unknown) => {
            this.ogError = {
              ...this.ogError,
              [s.id]: wsErrorText(err, this.uiLang),
            };
          });
        }}
      >
        ${this.tr(`sets.og.${m}`)}
      </button>`;
    return html`<div class="og">
      <div class="og-row">
        <div>
          <div class="og-title">${this.tr("sets.og.title")}</div>
          <div class="muted og-sub">
            ${
              og.mode === "eco" && !og.pending
                ? `${this.tr("sets.og.eco")} · `
                : ""
            }${sub}
          </div>
        </div>
        ${
          this.admin
            ? html`<div
                class="seg"
                role="group"
                aria-label=${this.tr("sets.og.title")}
              >
                ${btn("on")}${btn("off")}
              </div>`
            : html`<span class="chip">${this.tr(`sets.og.${og.mode}`)}</span>`
        }
      </div>
      ${
        this.ogError[s.id]
          ? html`<p class="og-note og-warn" role="alert">
              ${this.ogError[s.id]}
            </p>`
          : nothing
      }
      ${
        og.failed_at && !og.pending
          ? html`<p class="og-note og-warn">
              ${this.tr("sets.og.failed", {
                state: this.tr(`sets.og.${og.mode}`).toLowerCase(),
              })}
            </p>`
          : nothing
      }
      ${
        og.shadow
          ? html`<p class="og-note muted">${this.tr("sets.og.shadow")}</p>`
          : awake
            ? html`<p class="og-note muted">${this.tr("sets.og.awake")}</p>`
            : nothing
      }
    </div>`;
  }

  private renderShortfall(s: SetInfo): TemplateResult | typeof nothing {
    const sf = s.shortfall;
    if (!sf) return nothing;
    const kw = (w: number | null): string =>
      w === null
        ? "–"
        : numberFormat(this.locale, {
            minimumFractionDigits: 1,
            maximumFractionDigits: 1,
          }).format(w / 1000);
    const temps = (p: ShortfallPeriod): string =>
      [
        p.inv_temp_max_c !== null
          ? this.tr("sets.sf.inv", {
              c: this.num(Math.round(p.inv_temp_max_c)),
            })
          : "",
        p.pack_temp_max_c !== null
          ? this.tr("sets.sf.pack", {
              c: this.num(Math.round(p.pack_temp_max_c)),
            })
          : "",
      ]
        .filter(Boolean)
        .join(", ");
    const cause = (p: ShortfallPeriod): string =>
      p.cause === "heat"
        ? this.tr("sets.sf.cause_heat", { temps: temps(p) })
        : p.cause === "pack_low" || p.cause === "pack_imbalance"
          ? this.tr(`sets.sf.cause_${p.cause}`, {
              min: this.num(Math.round(p.pack_soc_min ?? 0)),
              max: this.num(Math.round(p.pack_soc_max ?? 0)),
            })
          : this.tr(`sets.sf.cause_${p.cause}`);
    const a = sf.active;
    if (a) {
      const now = s.power_w === null ? a.mean_w : Math.abs(s.power_w);
      return html`<div class="sf">
        <div class="sf-title">
          ${this.tr(`sets.sf.now_${a.direction}`, {
            w: kw(now),
            limit: kw(a.cause === "stuck" && a.asked_w ? a.asked_w : a.limit_w),
            since: clock(a.start, this.locale, this.timeZone),
          })}
        </div>
        <div>${cause(a)}</div>
        <div class="muted">
          ${this.tr(a.cause === "heat" ? "sets.sf.holds_heat" : "sets.sf.holds")}
        </div>
      </div>`;
    }
    const last = sf.periods.at(-1);
    if (!sf.shortfall_24h || !last) return nothing;
    return html`<p class="sf-past muted">
      ${this.tr(sf.shortfall_24h === 1 ? "sets.sf.past_1" : "sets.sf.past_n", {
        n: sf.shortfall_24h,
      })}
      ${this.tr("sets.sf.last", {
        from: clock(last.start, this.locale, this.timeZone),
        until: last.end ? clock(last.end, this.locale, this.timeZone) : "…",
        mean: kw(last.mean_w),
        limit: kw(last.limit_w),
        cause: this.tr(`sets.sf.short_${last.cause}`),
      })}
    </p>`;
  }

  /** Only with a preferred set: "★ first" on it, "after" on the others (OPDRACHT-ui-voorkeursset §4). */
  private renderPref(s: SetInfo): TemplateResult | typeof nothing {
    if (!this.view?.sets.some((x) => x.preferred) || this.view.sets.length < 2)
      return nothing;
    return s.preferred
      ? html`<span class="pref on" title=${this.tr("sets.pref_title")}
          >★ ${this.tr("sets.pref_first")}</span
        >`
      : html`<span class="pref">${this.tr("sets.pref_after")}</span>`;
  }

  /**
   * The set calibrates by itself (socStatus 1): since when, how long delivering waits at most,
   * and a bar from start to that latest end. ``compact``: one line on the small set card.
   */
  private renderCalibration(
    s: SetInfo,
    compact = false,
  ): TemplateResult | typeof nothing {
    const c = s.calibration;
    if (!c) return nothing;
    const since = Date.parse(c.since);
    const until = Date.parse(c.until);
    const share =
      until > since
        ? Math.min(1, Math.max(0, (Date.now() - since) / (until - since)))
        : 0;
    const at = (iso: string) => clock(iso, this.locale, this.timeZone);
    if (compact)
      return html`<p class="cal small">
        ${this.tr("sets.cal_short", { until: at(c.until) })}
      </p>`;
    return html`<div class="cal" role="status">
      <div class="cal-title">
        ${this.tr("sets.calibrating_since", { since: at(c.since) })}
      </div>
      <div class="cal-bar" aria-hidden="true">
        <div style=${`width:${(share * 100).toFixed(1)}%`}></div>
      </div>
      <div class="cal-ends muted">
        <span>${at(c.since)}</span
        ><span>${this.tr("sets.cal_latest", { until: at(c.until) })}</span>
      </div>
      <p class="muted">${this.tr("sets.cal_what")}</p>
    </div>`;
  }

  private renderPacks(s: SetInfo): TemplateResult {
    if (!s.packs.length) return html``;
    return html`<section
      class="card packs"
      aria-label=${this.tr("sets.in_set")}
    >
      <div class="head">
        <h2>${this.tr("sets.in_set")}</h2>
        <span class="muted">${this.tr("sets.pack_power_note")}</span>
      </div>
      ${
        s.calibration
          ? html`<p class="muted calpacks">
              ${this.tr("sets.calibrating_packs")}
            </p>`
          : nothing
      }
      <div class="grid">
        ${s.packs.map((p) => {
          const status = p.cell_status;
          const idle = packIdle(p, s);
          return html`<div class="pack ${s.online ? "" : "off"}">
            <div class="ph">
              <strong>${packName(p, s.packs, this.uiLang, s.model)}</strong
              ><span class="muted"
                >${p.capacity_kwh ? kwh(p.capacity_kwh, this.locale, 2) : this.tr("sets.unknown_type")}</span
              >
            </div>
            <div class="big-row">
              <span class="mid t-${socBand(p.soc)}"
                >${percent(p.soc, this.locale)}</span
              >
              ${p.energy_kwh !== null ? html`<span class="muted">${kwh(p.energy_kwh, this.locale, 2)}</span>` : nothing}
            </div>
            <div class="bar thin">
              <div class="fill" style=${socFill(p.soc)}></div>
            </div>
            <dl>
              <div>
                <dt>${this.tr("sets.power")}</dt>
                <dd>
                  ${signedWatts(p.power_w, this.locale)}
                  ${
                    idle
                      ? html`<span
                          class="tag imbalance"
                          title=${this.tr(idle < 0 ? "sets.pack_idle_deliver" : "sets.pack_idle_charge")}
                          >${this.tr("sets.pack_idle")}</span
                        >`
                      : nothing
                  }
                </dd>
              </div>
              <div>
                <dt>${this.tr("sets.temp")}</dt>
                <dd class="t-${tempBand(p.temp) ?? "none"}">
                  ${p.temp === null ? "–" : `${this.num(p.temp)} °C`}
                </dd>
              </div>
              <div>
                <dt>${this.tr("sets.cells")}</dt>
                <dd>
                  ${p.cell_min_v === null || p.cell_max_v === null ? "–" : `${this.num(p.cell_min_v, 2)}–${this.num(p.cell_max_v, 2)} V`}
                </dd>
              </div>
              <div>
                <dt>${this.tr("sets.cell_delta")}</dt>
                <dd class="delta">
                  ${p.cell_delta_mv === null ? "–" : `${this.num(p.cell_delta_mv)} mV`}
                  ${
                    status
                      ? html`<span class="tag ${status}"
                          >${this.tr(`sets.cell.${status}`)}</span
                        >`
                      : p.cell_delta_mv !== null
                        ? html`<span
                            class="tag none"
                            title=${this.tr("sets.not_judged_title")}
                            >${this.tr("sets.not_judged")}</span
                          >`
                        : nothing
                  }
                </dd>
              </div>
            </dl>
          </div>`;
        })}
      </div>
      <p class="text small">${this.tr("sets.cell_note")}</p>
    </section>`;
  }

  /** OPDRACHT-ac-meter-per-set §C: the efficiency per set, at the socket and as the set reports it. */
  private renderSetEfficiency(
    v: BatteryDaysView,
  ): TemplateResult | typeof nothing {
    const meters = v.week.meter_sets ? (v.sets ?? []) : [];
    const planner = this.plannerEtaRow();
    if (!meters.length && planner === nothing) return nothing;
    const list = meters;
    const pct = (x: number | null | undefined) =>
      x == null ? "–" : percent(x * 100, this.locale);
    const nameOf = (s: BatteryDaysSet) =>
      s.name || this.tr("sets.set", { n: s.number });
    const w = v.week;
    const setPart = (s: BatteryDaysSet) =>
      s.efficiency == null || setEffCounts(s)
        ? this.tr("sets.eff_set", { set: pct(s.efficiency) })
        : html`<span
            class="few"
            title=${this.tr("sets.eff_set_few_title", { n: s.efficiency_days ?? 0 })}
            >${this.tr("sets.eff_set_few", { set: pct(s.efficiency), n: s.efficiency_days ?? 0 })}</span
          >`;
    const t = togetherSet(w, list.length);
    const together = this.tr(`sets.${t.key}`, { set: pct(t.set), n: t.n });
    return html`<section
      class="card seteff"
      aria-label=${this.tr("sets.eff_title")}
    >
      <h2>
        ${this.tr(list.length ? "sets.eff_title" : "sets.eff_title_planner")}
      </h2>
      ${list.length ? html`<span class="muted">${this.tr("sets.eff_note")}</span>` : nothing}
      <div class="effrows">
        ${list.map(
          (s) =>
            html`<div class="effrow">
              <span>${nameOf(s)}</span>
              <span>
                ${
                  s.efficiency_meter == null
                    ? html`<span class="muted"
                        >${this.tr("sets.eff_no_meter_pre")} ·
                        ${setPart(s)}</span
                      >`
                    : html`${this.tr("sets.eff_meter", { meter: pct(s.efficiency_meter) })}
                      · ${setPart(s)}
                      ${
                        s.standby_w == null
                          ? nothing
                          : html`<span class="pill"
                              >${this.tr("sets.eff_standby", { w: Math.round(s.standby_w) })}</span
                            >`
                      }`
                }
              </span>
              ${this.renderPowerReason(s)}
            </div>`,
        )}
        ${
          list.length > 1
            ? html`<div class="effrow total">
                <b>${this.tr("sets.eff_together")}</b>
                <b
                  >${this.tr("sets.eff_together_meter", {
                    meter: pct(w.efficiency_meter),
                    n: w.meter_sets ?? 0,
                  })}
                  · ${together}</b
                >
              </div>`
            : nothing
        }
        ${planner}
      </div>
    </section>`;
  }

  /** OPDRACHT-set1-vermogenssensor-uit §2: why *RTE (set)* or stand-by is missing; with a sensor that
   * is off, a link that opens it in Home Assistant (there it can be switched on). */
  private renderPowerReason(
    s: BatteryDaysSet,
  ): TemplateResult | typeof nothing {
    const key = powerSensorReason(s);
    if (!key) return nothing;
    const entity = s.power_entity;
    return html`<span class="muted small effwhy">
      ${this.tr(`sets.${key}`)}
      ${
        key === "eff_power_off" && entity
          ? html`<button
              type="button"
              class="linkbtn"
              @click=${() =>
                this.dispatchEvent(
                  new CustomEvent("hass-more-info", {
                    detail: { entityId: entity },
                    bubbles: true,
                    composed: true,
                  }),
                )}
            >
              ${this.tr("sets.eff_power_open")}
            </button>`
          : nothing
      }
    </span>`;
  }

  /** S4 / VOORSTEL-meter-rte-rollend-venster: what the planner counts with, for all sets together,
   * as its own row under the efficiency per set (from the first set that has it). */
  private plannerEtaRow(): TemplateResult | typeof nothing {
    const pe = this.view?.sets.find(
      (s) => s.planner_efficiency,
    )?.planner_efficiency;
    if (!pe) return nothing;
    const p = plannerEtaParts(pe);
    const drain =
      pe.drain_w != null && Math.round(pe.drain_w) > 0
        ? this.tr("sets.planner_eta_drain", { w: Math.round(pe.drain_w) })
        : "";
    const pb = pe.planner_basis;
    const mb = pe.source === "meter" ? pe.meter_basis : null;
    const day = (iso: string) =>
      dateFormat(this.locale, { day: "numeric", month: "short" }).format(
        new Date(iso),
      );
    const window =
      pb?.window_from && pb.window_to
        ? ` ${this.tr("sets.planner_eta_window_all", { from: day(pb.window_from), to: day(pb.window_to) })}`
        : mb?.window_from && mb.window_to
          ? ` ${this.tr("sets.planner_eta_window", { from: day(mb.window_from), to: day(mb.window_to) })}${mb.window_since ? ` ${this.tr("sets.planner_eta_since", { since: day(mb.window_since) })}` : ""}`
          : "";
    const basis = (
      plannerEtaBasis(pe)
        .map((b) =>
          this.tr(`sets.${b.key}`, {
            n: b.n ?? 0,
            kwh: b.kwh != null ? this.num(b.kwh, 0) : "",
          }),
        )
        .join("") + drain
    ).replace(/^[,;]\s*/, "");
    return html`<div
      class="effrow planner"
      title=${this.tr(pb ? `sets.planner_eta_title_${pb.source}` : mb ? "sets.planner_eta_title_meter" : "sets.planner_eta_title") + window}
    >
      <span>${this.tr("sets.planner_eta_label")}</span>
      <span class="pval">
        ${this.tr("sets.planner_eta_value", { in: p.in, out: p.out, rte: p.rte })}
        ${basis ? html`<span class="muted small">${basis}</span>` : nothing}
      </span>
    </div>`;
  }

  private renderDays(v: BatteryDaysView): TemplateResult {
    const HALF = 80;
    const bars = dayBars(v.days, HALF);
    const k = (x: number): string => this.num(x, 1);
    const todayIso = v.days[v.days.length - 1]?.date;
    const w = v.week;
    const first = v.days[0]?.date;
    const dayName = (iso: string): string =>
      day(`${iso}T12:00:00Z`, this.locale, this.timeZone);
    const socCell = (d: BatteryDay): TemplateResult => {
      if (!d.quarters || d.soc_min === null || d.soc_max === null)
        return html`<span class="socr empty">–</span>`;
      const lo = Math.max(0, Math.min(100, d.soc_min));
      const hi = Math.max(lo, Math.min(100, d.soc_max));
      return html`<span
        class="socr"
        title="${this.tr("sets.days_soc")} ${this.num(lo)}–${percent(hi, this.locale)}"
      >
        <span class="track"
          ><span
            class="fill"
            style="left:${lo}%;width:${Math.max(hi - lo, 1.5)}%"
          ></span
        ></span>
        <small
          >${lo === hi ? percent(hi, this.locale) : `${this.num(lo)}–${percent(hi, this.locale)}`}</small
        >
      </span>`;
    };
    const tiles: [string, string, string | null][] = [
      [
        this.tr("sets.days_charged"),
        `${k(w.charged)} kWh`,
        this.tr("sets.days_tile_charged", {
          solar: k(w.solar_battery),
          grid: k(w.grid_battery),
        }),
      ],
      [this.tr("sets.days_delivered"), `${k(w.delivered)} kWh`, null],
      ...(w.cycles === null
        ? []
        : ([[this.tr("sets.days_cycles"), this.num(w.cycles, 1), null]] as [
            string,
            string,
            string | null,
          ][])),
      ...(w.efficiency === null && w.efficiency_meter == null
        ? []
        : ([
            [
              this.tr("sets.days_tile_eff"),
              percent(
                ((w.efficiency_meter ?? w.efficiency) as number) * 100,
                this.locale,
              ),
              w.efficiency_meter != null
                ? this.tr("sets.days_tile_eff_meter")
                : w.efficiency_days && w.efficiency_days < 7
                  ? this.tr("sets.days_n", { n: w.efficiency_days })
                  : null,
            ],
          ] as [string, string, string | null][])),
      ...(w.grid_price === null
        ? []
        : ([
            [
              this.tr("sets.days_tile_price"),
              euroKwh(w.grid_price, this.locale),
              this.tr("sets.days_tile_price_sub"),
            ],
          ] as [string, string, string | null][])),
    ];
    return html`<section class="card" aria-label=${this.tr("sets.days_title")}>
      <div class="head">
        <h2>${this.tr("sets.days_title")}</h2>
        <div class="legend">
          <span
            ><i style="background:var(--z-solar)"></i
            >${this.tr("sets.days_solar")}</span
          >
          <span
            ><i style="background:var(--z-charge)"></i
            >${this.tr("sets.days_grid")}</span
          >
          <span
            ><i style="background:var(--z-deliver)"></i
            >${this.tr("sets.days_house")}</span
          >
          <span
            ><i style="background:var(--z-export)"></i
            >${this.tr("sets.days_export")}</span
          >
        </div>
      </div>
      <span class="muted">${this.tr("sets.days_note")}</span>
      <div class="table bd" role="table">
        <div class="tr" role="row">
          <span role="columnheader"></span>
          ${v.days.map(
            (d) =>
              html`<span
                role="columnheader"
                class="dh ${d.date === todayIso ? "today" : ""}"
                >${dayName(d.date)}${
                  d.cycles
                    ? html`<small
                        >${this.tr("sets.days_cycles_n", { n: this.num(d.cycles, 2) })}</small
                      >`
                    : nothing
                }</span
              >`,
          )}
        </div>
        <div class="tr bars" role="row">
          <span class="rh axis" aria-hidden="true"
            ><small>${this.tr("sets.days_up")}</small
            ><small>${this.tr("sets.days_down")}</small></span
          >
          ${bars.map((b, i) => {
            const d = v.days[i];
            const up = d.solar_battery + d.grid_battery;
            const dn = d.battery_house + d.battery_grid;
            const idle = !d.quarters || (up < 0.05 && dn < 0.05);
            return html`<div
              role="cell"
              class="daybar"
              style="--half:${HALF}px"
              aria-label="${dayName(d.date)}: ${this.tr("sets.days_charged")} ${k(up)} kWh, ${this.tr("sets.days_delivered")} ${k(dn)} kWh"
            >
              ${
                idle
                  ? html`<span class="idle"
                      >${d.quarters ? this.tr("sets.days_idle") : "–"}</span
                    >`
                  : html`<div class="up">
                        <i
                          style="height:${b.solar}px;background:var(--z-solar)"
                        ></i
                        ><i
                          style="height:${b.grid}px;background:var(--z-charge)"
                        ></i>
                        ${up >= 0.05 ? html`<b class="lbl">+${k(up)}</b>` : nothing}
                      </div>
                      <div class="dn">
                        <i
                          style="height:${b.house}px;background:var(--z-deliver)"
                        ></i
                        ><i
                          style="height:${b.export}px;background:var(--z-export)"
                        ></i>
                        ${dn >= 0.05 ? html`<b class="lbl">−${k(dn)}</b>` : nothing}
                      </div>`
              }
            </div>`;
          })}
        </div>
        <div class="tr" role="row">
          <span role="rowheader" class="rh"
            >${this.tr("sets.days_soc")}<small
              >${this.tr("sets.days_soc_sub")}</small
            ></span
          >
          ${v.days.map((d) => html`<span role="cell">${socCell(d)}</span>`)}
        </div>
      </div>
      <div class="tiles">
        <span class="rh"
          >${this.tr("sets.days_week")}<small
            >${first && todayIso ? `${dayName(first)} – ${dayName(todayIso)}` : ""}</small
          ></span
        >
        ${tiles.map(
          ([label, value, sub]) =>
            html`<div class="tile">
              <small>${label}</small
              ><b>${value}</b>${sub ? html`<small>${sub}</small>` : nothing}
            </div>`,
        )}
      </div>
      <p class="text small">
        ${this.tr(v.week.efficiency_meter != null ? "sets.days_explain_meter" : "sets.days_explain", { usable: v.usable_kwh === null ? "–" : k(v.usable_kwh) })}
      </p>
    </section>`;
  }

  private renderActivity(view: SetsView): TemplateResult {
    const end = new Date(view.now).getTime();
    const start = end - 24 * 3600_000;
    const pct = (iso: string): number =>
      Math.max(
        0,
        Math.min(
          100,
          ((new Date(iso).getTime() - start) / (end - start)) * 100,
        ),
      );
    const totals = { charge: 0, deliver: 0 };
    return html`<section
      class="card"
      aria-label=${this.tr("sets.activity_title")}
    >
      <div class="head">
        <h2>${this.tr("sets.activity_title")}</h2>
        <div class="legend">
          <span
            ><i style="background:${actionFill("charge")}"></i
            >${this.tr("action.charge")}</span
          >
          <span
            ><i style="background:${actionFill("deliver")}"></i
            >${this.tr("action.deliver")}</span
          >
          <span
            ><i style="background:${actionFill("hold")}"></i
            >${this.tr("action.hold")}</span
          >
        </div>
      </div>
      <div class="activity" aria-hidden="true">
        ${view.activity_24h.map((a) => {
          if (a.action in totals) totals[a.action as keyof typeof totals] += 1;
          const left = pct(a.start);
          return html`<div
            title="${clock(a.start, this.locale, this.timeZone)}–${clock(a.end, this.locale, this.timeZone)} · ${this.tr(`action.${a.action}`)}"
            style="left:${left}%;width:${pct(a.end) - left}%;background:${actionFill(a.action)}"
          ></div>`;
        })}
      </div>
      <div class="hours">
        ${[0, 4, 8, 12, 16, 20].map((h) => html`<span>${clock(new Date(start + h * 3600_000).toISOString(), this.locale, this.timeZone)}</span>`)}
        <span>${this.tr("plan.now_short")}</span>
      </div>
      ${view.activity_24h.length ? nothing : html`<p class="text small">${this.tr("sets.no_activity")}</p>`}
    </section>`;
  }

  static override styles = css`
    .raiseline {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 4px 10px;
      margin: 4px 0;
    }
    .raiseline zephyr-raise-limit {
      flex: none;
    }
    .ceiling {
      font-size: 0.85rem;
      margin-top: 4px;
    }
    .breaker.limiting {
      border-color: rgba(224, 166, 74, 0.5);
      color: #ecc27e;
    }
    .seteff .effrows {
      margin-top: 8px;
    }
    .seteff .effrow {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 4px 12px;
      padding: 7px 0;
      border-top: 1px solid var(--divider-color, #2b312e);
    }
    .seteff .few {
      color: var(--z-muted);
    }
    .seteff .effrow.planner {
      border-top-width: 2px;
      margin-top: 6px;
    }
    .seteff .pval {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      text-align: right;
    }
    .seteff .effwhy {
      flex-basis: 100%;
      font-size: 0.8rem;
    }
    .seteff .effwhy .linkbtn {
      background: none;
      border: 0;
      padding: 0;
      margin-left: 4px;
      font: inherit;
      color: var(--z-accent, #4a8cff);
      text-decoration: underline;
      cursor: pointer;
    }
    .seteff .pill {
      margin-left: 6px;
      font-size: 0.75rem;
      padding: 1px 8px;
      border-radius: 999px;
      background: rgba(95, 192, 139, 0.15);
      color: #5fc08b;
    }
    :host {
      display: flex;
      flex-direction: column;
      gap: 20px;
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .card {
      background: var(--z-card);
      border: 1px solid var(--z-border);
      border-radius: 16px;
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      min-width: 0;
    }
    .skeleton {
      min-height: 300px;
    }
    h2 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .head {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px 12px;
    }
    .muted {
      font-size: 13px;
      color: var(--z-muted);
    }
    .text {
      margin: 0;
      font-size: 14px;
      line-height: 1.5;
      color: var(--z-muted);
    }
    .text.small {
      font-size: 13px;
    }
    .summary {
      flex-direction: row;
      flex-wrap: wrap;
      align-items: center;
      gap: 16px 32px;
    }
    .stat {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .cap {
      font-size: 12px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--z-muted);
    }
    .value {
      font-family: var(--z-font-head);
      font-size: 24px;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }
    .nm {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .pen {
      display: inline-grid;
      place-items: center;
      width: 28px;
      height: 28px;
      padding: 0;
      border: 1px solid var(--z-border);
      border-radius: 8px;
      background: none;
      color: var(--z-muted);
      font: inherit;
      font-size: 14px;
      cursor: pointer;
    }
    .idl {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px;
    }
    .ph {
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
    }
    .ph.L1 {
      background: color-mix(in srgb, #f2a900 22%, transparent);
      color: var(--z-text);
    }
    .ph.L2 {
      background: color-mix(in srgb, #3d7be6 26%, transparent);
      color: var(--z-text);
    }
    .ph.L3 {
      background: color-mix(in srgb, #16917a 28%, transparent);
      color: var(--z-text);
    }
    .ph.unk {
      background: var(--z-track);
      color: var(--z-muted);
    }
    .pg {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .card.phases {
      flex-direction: row;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px 16px;
      padding: 12px 16px;
      font-size: 13px;
    }
    .total .fuse {
      flex-basis: 100%;
      color: var(--z-warn-text);
      font-size: 12.5px;
    }
    .limits {
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13.5px;
    }
    .lim {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .lim .muted {
      font-size: 12px;
    }
    .lim.zero {
      color: var(--z-warn-text);
    }
    .warnl {
      display: block;
      margin-top: 4px;
      padding: 4px 10px;
      border-radius: 8px;
      background: var(--z-warn-bg, #fdf0dc);
      color: var(--z-warn-text, #7a4a06);
      font-size: 12.5px;
    }
    .limits .more {
      margin: 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: var(--z-info-bg);
      font-size: 12.5px;
    }
    .small {
      font-size: 12px;
    }
    .info {
      width: 20px;
      height: 20px;
      border-radius: 50%;
      border: 1px solid var(--z-accent, #4a8cff);
      background: none;
      color: var(--z-accent, #4a8cff);
      font: italic 600 11px/1 serif;
      cursor: pointer;
      padding: 0;
    }
    .info.on {
      background: var(--z-accent, #4a8cff);
      color: #fff;
    }
    .phases .warn {
      flex-basis: 100%;
      color: var(--z-warn-text);
      font-size: 12.5px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 380px), 1fr));
      gap: 12px;
    }
    .card.compact {
      gap: 0;
      padding: 12px 16px;
      cursor: pointer;
    }
    .compact h3 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 17px;
    }
    .compact.open {
      border-color: var(--z-charge);
    }
    .compact.off {
      opacity: 0.55;
    }
    .crow {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 4px 14px;
      margin-top: 8px;
    }
    .asked {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 13px;
      color: var(--z-muted);
    }
    dd .asked {
      font-size: inherit;
      color: var(--z-text);
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--z-track);
      border: 1px solid var(--z-muted);
      box-sizing: border-box;
    }
    .dot.on {
      background: var(--z-soc-good, #5fb37f);
      border-color: transparent;
    }
    .cstart {
      margin: 6px 0 0;
      font-size: 12px;
    }
    .distnote {
      margin: 8px 0 0;
      font-size: 13px;
      color: var(--z-temp-warm, #e8954a);
    }
    .csoc {
      font-family: var(--z-font-head);
      font-size: 24px;
      font-weight: 700;
    }
    .cmeta {
      margin-left: auto;
    }
    .bar.thin {
      height: 6px;
      margin-top: 8px;
    }
    .row {
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      align-items: stretch;
    }
    .set {
      flex: 1 1 340px;
      max-width: 460px;
    }
    .packs {
      flex: 999 1 520px;
    }
    .chip {
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      white-space: nowrap;
      background: var(--z-track);
    }
    .chip.charging {
      background: var(--z-charge);
      color: #fff;
    }
    .chip.discharging {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .chip.offline,
    .heads {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }
    .pref {
      font-size: 11.5px;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--z-border);
      color: var(--z-muted);
      white-space: nowrap;
    }
    .pref.on {
      border-color: var(--z-accent, var(--z-charge));
      color: var(--z-accent, var(--z-charge));
      font-weight: 600;
    }
    .chip.calibrating {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .cal {
      margin: 12px 0 4px;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .cal .muted {
      color: inherit;
      opacity: 0.85;
    }
    .cal-title {
      font-weight: 600;
    }
    .cal-bar {
      height: 6px;
      border-radius: 3px;
      background: color-mix(in srgb, var(--z-warn-text) 22%, transparent);
      margin: 8px 0 4px;
      overflow: hidden;
    }
    .cal-bar > div {
      height: 100%;
      background: var(--z-warn-text);
    }
    .cal-ends {
      display: flex;
      justify-content: space-between;
      font-size: 11.5px;
    }
    .cal p {
      margin: 6px 0 0;
      font-size: 12.5px;
    }
    p.cal.small {
      margin: 6px 0 0;
      padding: 4px 8px;
      font-size: 12px;
    }
    .calpacks {
      margin: 0 0 10px;
      font-size: 12.5px;
    }
    .chip.fault {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .big-row {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 4px 10px;
    }
    .big {
      font-family: var(--z-font-head);
      font-size: 34px;
      font-weight: 700;
    }
    .mid {
      font-family: var(--z-font-head);
      font-size: 26px;
      font-weight: 700;
    }
    .bar {
      position: relative;
      height: 12px;
      background: var(--z-track);
      border-radius: 6px;
      overflow: hidden;
    }
    .bar.thin {
      height: 8px;
    }
    :host {
      --z-soc-low: #e06c6c;
      --z-soc-mid: #e3c45a;
      --z-soc-good: #5fb37f;
      --z-temp-cold: #5aa9e6;
      --z-temp-warm: #e8954a;
    }
    .fill {
      height: 100%;
      background: var(--z-text);
      border-radius: 6px;
    }
    .t-low,
    .t-hot {
      color: var(--z-soc-low);
    }
    .t-mid {
      color: var(--z-soc-mid);
    }
    .t-good,
    .t-normal {
      color: var(--z-soc-good);
    }
    .t-cold {
      color: var(--z-temp-cold);
    }
    .t-warm {
      color: var(--z-temp-warm);
    }
    .mark {
      position: absolute;
      top: 0;
      bottom: 0;
      border-left: 2px solid var(--z-card);
    }
    dl {
      margin: 0;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px 16px;
    }
    dt {
      font-size: 12px;
      color: var(--z-muted);
    }
    dd {
      margin: 0;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
    .og {
      margin-top: 14px;
      padding-top: 12px;
      border-top: 1px solid var(--z-border);
    }
    .og-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .og-title {
      font-weight: 600;
    }
    .og-sub {
      font-size: 13px;
    }
    .og-note {
      margin: 8px 0 0;
      font-size: 13px;
    }
    .og-warn {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .seg {
      display: inline-flex;
      padding: 3px;
      border-radius: 999px;
      background: var(--z-track);
    }
    .seg button {
      min-height: 30px;
      padding: 0 14px;
      border: 0;
      border-radius: 999px;
      background: none;
      color: var(--z-text);
      font: inherit;
      cursor: pointer;
    }
    .seg button.on {
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .seg button:disabled {
      cursor: default;
      opacity: 0.6;
    }
    .sf {
      margin-top: 14px;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
      font-size: 13px;
      display: grid;
      gap: 3px;
    }
    .sf .muted {
      color: inherit;
      opacity: 0.8;
    }
    .sf-title {
      font-weight: 600;
      font-size: 14px;
    }
    .sf-past {
      margin: 12px 0 0;
      font-size: 13px;
    }
    .foot {
      margin-top: auto;
      padding-top: 12px;
      border-top: 1px solid var(--z-border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 13px;
      color: var(--z-muted);
    }
    .button {
      min-height: 44px;
      display: inline-flex;
      align-items: center;
      padding: 0 16px;
      border-radius: 999px;
      border: 1px solid var(--z-border);
      text-decoration: none;
      font-size: 14px;
      color: var(--z-text);
    }
    .button:focus-visible {
      outline: 2px solid var(--z-charge);
      outline-offset: 2px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 12px;
    }
    .pack {
      border: 1px solid var(--z-border);
      border-radius: 12px;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .pack.off {
      opacity: 0.6;
    }
    .ph {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
    }
    .pack dl {
      font-size: 14px;
      gap: 8px 12px;
    }
    .delta {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .tag {
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
    }
    .tag.good,
    .cell.good {
      background: var(--z-good-bg);
      color: var(--z-good-text);
    }
    .tag.balancing,
    .cell.balancing {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .tag.imbalance,
    .cell.imbalance {
      background: var(--z-bad-bg);
      color: var(--z-bad-text);
    }
    .tag.none {
      background: var(--z-track);
      color: var(--z-muted);
    }
    .table {
      display: flex;
      flex-direction: column;
      gap: 6px;
      overflow-x: auto;
    }
    .tr {
      display: grid;
      grid-template-columns: 130px repeat(7, minmax(52px, 1fr));
      gap: 6px;
      align-items: center;
    }
    .dh {
      text-align: center;
      font-size: 12px;
      color: var(--z-muted);
    }
    .rh {
      font-size: 14px;
      font-weight: 600;
    }
    .cell {
      min-height: 36px;
      display: flex;
      align-items: center;
      justify-content: center;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
    .cell.val {
      background: var(--z-track);
      font-weight: 400;
      font-size: 14px;
    }
    .cell.val.empty {
      color: var(--z-muted);
    }
    .cell.val {
      white-space: nowrap;
    }
    .dh.today {
      color: var(--z-text);
      font-weight: 600;
    }
    .rh small {
      display: block;
      font-size: 12px;
      font-weight: 400;
      color: var(--z-muted);
    }
    .rh.axis {
      align-self: stretch;
      display: flex;
      flex-direction: column;
      justify-content: space-around;
    }
    .daybar {
      position: relative;
      height: calc(var(--half) * 2 + 8px);
      border-top: 0;
      background: linear-gradient(var(--z-border), var(--z-border)) 0
        calc(var(--half) + 4px) / 100% 1px no-repeat;
    }
    .daybar .up,
    .daybar .dn {
      position: absolute;
      left: 25%;
      right: 25%;
      display: flex;
    }
    .daybar .up {
      bottom: calc(var(--half) + 4px);
      flex-direction: column-reverse;
    }
    .daybar .dn {
      top: calc(var(--half) + 5px);
      flex-direction: column;
    }
    .daybar i {
      display: block;
    }
    .daybar .up i:last-child {
      border-radius: 4px 4px 0 0;
    }
    .daybar .dn i:last-child {
      border-radius: 0 0 4px 4px;
    }
    .sr {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip: rect(0 0 0 0);
    }
    .dh small {
      display: block;
      font-size: 11px;
      font-weight: 400;
      color: var(--z-muted);
    }
    .bd .daybar {
      margin: 20px 0;
    }
    .daybar .lbl {
      font-size: 12px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      text-align: center;
      white-space: nowrap;
      margin: 2px -20px;
    }
    .daybar .idle {
      position: absolute;
      left: 0;
      right: 0;
      top: calc(var(--half) - 6px);
      text-align: center;
      font-size: 12px;
      color: var(--z-muted);
      background: var(--z-card);
    }
    .socr {
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 3px;
      padding: 0 6px;
      text-align: center;
    }
    .socr.empty {
      color: var(--z-muted);
    }
    .socr .track {
      position: relative;
      height: 8px;
      border-radius: 4px;
      background: var(--z-track);
    }
    .socr .fill {
      position: absolute;
      top: 0;
      bottom: 0;
      border-radius: 4px;
      background: color-mix(in srgb, var(--z-text) 55%, transparent);
    }
    .socr small {
      font-size: 12px;
      color: var(--z-muted);
      font-variant-numeric: tabular-nums;
    }
    .tiles {
      display: grid;
      grid-template-columns: 130px repeat(auto-fit, minmax(110px, 1fr));
      gap: 8px;
      align-items: stretch;
      border-top: 1px solid var(--z-border);
      padding-top: 12px;
      margin-top: 4px;
    }
    .tiles .rh {
      align-self: center;
    }
    .tile {
      display: flex;
      flex-direction: column;
      gap: 2px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--z-track);
    }
    .tile b {
      font-size: 17px;
      font-variant-numeric: tabular-nums;
    }
    .tile small {
      font-size: 12px;
      color: var(--z-muted);
    }
    .week {
      display: grid;
      grid-template-columns: 130px 1fr;
      gap: 6px;
      align-items: center;
      border-top: 1px solid var(--z-border);
      padding-top: 12px;
      font-size: 14px;
    }
    @media (max-width: 600px) {
      .tr {
        grid-template-columns: 84px repeat(7, minmax(64px, 1fr));
      }
      .week,
      .tiles {
        grid-template-columns: 1fr 1fr;
      }
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      font-size: 13px;
      color: var(--z-muted);
    }
    .legend span {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .legend i {
      width: 14px;
      height: 14px;
      border-radius: 3px;
      display: inline-block;
    }
    .activity {
      position: relative;
      height: 22px;
      border-radius: 6px;
      overflow: hidden;
      background: var(--z-track);
    }
    .activity div {
      position: absolute;
      top: 0;
      bottom: 0;
    }
    .hours {
      display: flex;
      justify-content: space-between;
      font-size: 11px;
      color: var(--z-muted);
      font-variant-numeric: tabular-nums;
    }
    @media (max-width: 700px) {
      .card {
        padding: 16px;
      }
      .set {
        max-width: none;
      }
    }
  `;
}

declare global {
  interface HTMLElementTagNameMap {
    "zephyr-sets": ZephyrSets;
  }
}
