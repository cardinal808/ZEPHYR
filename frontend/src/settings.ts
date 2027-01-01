// Screen "Instellingen" (SPEC-ui §4.4; UI-6 reading, UI-7 changing).
// Live fields save at once; sources and corrections are collected and saved together, because ZEPHYR restarts for them.
import { correctionHelps, type SolarForecastView } from "./solar-forecast";
import { numberFormat, dateFormat, kwh } from "./format";
import "./consumers";
import type { ConsumersView } from "./consumers";
import type { HouseTemperature } from "./house-temp";
import { DONATE_URL, REPO_URL, donateQr } from "./about";
import {
  INVERTER_KINDS,
  type InverterDraft,
  type InverterKind,
  type InverterRole,
  type InverterSetting,
  inverterErrors,
  inverterPayload,
  inverterRoles,
  invertersChanged,
  newInverter,
  toInverterDrafts,
  switchSupported,
} from "./curtail-inverters";
import "./elsewhere";
import type { ElsewhereView } from "./elsewhere";
import { element } from "./define";
import "./raise-limit";
import { raisableSets } from "./raise-limit";
import {
  PLAN72_KEY,
  plan72On,
  sellView,
  setSellView,
  type SellView,
} from "./prices-plan";
import { DAYPARTS, type AppliancesView } from "./appliances";
import { looksLikeEntity } from "./stroom";
import { setThemeChoice, themeChoice, type ThemeChoice } from "./theme";
import "./house-editor";
import type { HouseDevice, HousePicture } from "./stroom";

interface HouseDraft {
  floor: string;
  shown: boolean;
  from: string;
  until: string;
  /** Parts of the day, comma separated (a string compares simply for "changed"). */
  parts: string;
  after: boolean;
  /** The appliance's own name (OPDRACHT-naam-apparaten-wijzigen). */
  name: string;
}
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";
import { live } from "lit/directives/live.js";

import { t, type Lang } from "./i18n";
import "./set-edit";
import "./pick";
import type { PickOption } from "./pick";
import {
  byPhase,
  setLabel,
  shortSerial,
  type Phase,
  type SetInfo,
  type SetsView,
} from "./sets";
import type { AircoSetting } from "./aircos-edit";
import {
  choiceLabel,
  searchChoices,
  wrongDomain,
  entityChoices,
  parseNumber,
  resolveEntity,
  sameValue,
  stepInterval,
  toggleChoice,
  type EntityChoice,
  type SetResult,
} from "./settings-edit";

export interface SourceStatus {
  state: "unset" | "missing" | "ok" | "unavailable" | "error";
  /** With ``error``: ``no_prices`` or ``supplier_all_in`` (OPDRACHT-prijsbron-all-in-dubbel). */
  reason?: string;
  /** Price sensor: the supplier's all-in sensor was replaced by a market source (``to`` null: none found). */
  replaced?: { from: string | null; to: string | null } | null;
  entities?: string[];
  interval_s?: number | null;
  price_slots?: number | null;
  mode?: string;
  action?: string | null;
  no_step?: boolean;
  step_kwh?: number | null;
  step_interval_s?: number | null;
}

type States = Record<string, { attributes?: Record<string, unknown> }>;
export type SaveSettings = (
  changes: Record<string, unknown>,
  reset: string[],
) => Promise<SetResult>;
const RESET = Symbol("reset");

/** Core 0.14: the solar bonus with a yearly cap (on `tariff_contract_start`). */
export interface BonusStatus {
  kwh_year: number | null;
  used_kwh?: number | null;
  /** Core 0.15: a cap in euros, and no bonus at all for a household with a home battery. */
  eur_year?: number | null;
  used_eur?: number | null;
  household_battery_excluded?: boolean;
  /** "calendar_year" or "delivery_year" (from the contract start). */
  year?: string | null;
  /** false: the bonus is not for battery export (Budget Thuis). */
  battery?: boolean;
  /** 12 × [from, to] minutes, local time; null without a window per month. */
  hours?: [number, number][] | null;
}

/** "08:00–17:00" for minutes after midnight. */
export function minutesRange(from: number, to: number): string {
  const hm = (m: number) =>
    `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  return `${hm(from)}–${hm(to)}`;
}

/** The supplier's name from the choices of `tariff_supplier`, else the key. */
export function supplierLabel(
  view: SettingsView | undefined | null,
  key: string | null | undefined,
): string {
  if (!key) return "";
  for (const g of view?.groups ?? [])
    for (const f of g.fields)
      if (f.key === "tariff_supplier")
        return f.choices?.find((c) => c.value === key)?.label ?? key;
  return key;
}

/** The bonus status from `tariff_contract_start`; null without a capped bonus. */
export function bonusStatus(
  view: SettingsView | undefined | null,
): BonusStatus | null {
  for (const g of view?.groups ?? [])
    for (const f of g.fields)
      if (f.key === "tariff_contract_start") return f.bonus ?? null;
  return null;
}

/** What the yearly cap stands at; null without a cap. `full` once the bonus is used up. */
export function bonusUse(
  b: BonusStatus | null,
): { unit: "kwh" | "eur"; used: number; cap: number; full: boolean } | null {
  if (!b || b.household_battery_excluded) return null;
  if (b.eur_year != null) {
    const used = b.used_eur ?? 0;
    return { unit: "eur", used, cap: b.eur_year, full: used >= b.eur_year };
  }
  if (b.kwh_year != null) {
    const used = b.used_kwh ?? 0;
    return { unit: "kwh", used, cap: b.kwh_year, full: used >= b.kwh_year };
  }
  return null;
}

/** The window this month when the bonus is not for the battery and still runs; null otherwise. */
export function bonusNoExportWindow(
  view: SettingsView | undefined | null,
  month: number,
): string | null {
  const bonus = bonusStatus(view);
  if (!bonus || bonus.household_battery_excluded || bonusUse(bonus)?.full)
    return null;
  const h = bonus.battery === false ? bonus.hours?.[month] : null;
  return h ? minutesRange(h[0], h[1]) : null;
}

export interface SettingField {
  /** Core 0.14, on `tariff_contract_start`: the bonus status (null without a capped bonus). */
  bonus?: BonusStatus | null;
  key: string;
  kind: "number" | "bool" | "select" | "entity" | "entities" | "date";
  default: unknown;
  unit: string | null;
  min: number | null;
  max: number | null;
  step: number | string | null;
  options: string[];
  device_class: string | null;
  optional: boolean;
  reload: boolean;
  tariff: boolean;
  domain: string;
  multiple: boolean;
  value: unknown;
  modified: boolean;
  choices?: {
    value: string;
    label: string | null;
    /** Supplier: its country, whether it is well known, and the kind of contract (#359). */
    country?: string;
    popular?: boolean;
    kind?: string;
  }[];
  /** Grid area: the Belgian grid areas per region (#359). */
  grid_areas?: Record<
    string,
    { value: string; label: string; operator?: string }[]
  >;
  active?: boolean;
  in_use?: number | null;
  /** The supplier's table for this tariff field (0.8.146); null with own tariffs. */
  table?: {
    value: number | null;
    incl_vat?: boolean;
    source?: string | null;
    checked?: string | null;
    verified?: boolean;
    /** Core 0.19: an indication from comparison sites (an own amount replaces it). */
    indicative?: boolean;
    /** Core 0.25: the amount differs per customer, the table has the one for new customers (an own amount counts). */
    per_customer?: boolean;
  } | null;
  status?: SourceStatus | null;
  show_if?: { key: string; values: string[] } | null;
  /** Subtab within a long group (0.8.85). */
  section?: string | null;
  /** Empty = automatic: the value ZEPHYR then uses, and how it is built (max power, OPDRACHT-ui-setgrenzen). */
  /** What ZEPHYR uses when the field is empty (a number; for country and region a choice). */
  auto_value?: number | string | null;
  /** min_power_*: below this the model does not run stably (the backend refuses it). */
  model_floor?: number | null;
  /** The automatic value per number of phases (main fuse), so the panel follows an unsaved choice. */
  auto_value_by_phases?: Record<string, number>;
  auto_parts?: number[] | null;
  /** Smallest power: "model" when every set is a measured model (MEET-W9), else "default". */
  auto_source?: "model" | "default" | null;
}

export interface SettingsGroup {
  key: string;
  fields: SettingField[];
  modified: number;
}

const ABOUT_GROUP: SettingsGroup = { key: "about", fields: [], modified: 0 };
/** Hidden until unlocked: six taps on an invisible spot under the QR code in *About* (per browser). */
const EXPERIMENTAL_GROUP: SettingsGroup = {
  key: "experimental",
  fields: [],
  modified: 0,
};
const EXPERIMENTAL_KEY = "zephyr.experimental";
/** Taps within this time count as one series. */
const TAP_WINDOW_MS = 3000;
export const TAPS_TO_UNLOCK = 6;

/** A series of taps: the times of the taps still in the window, the new one included. */
export function nextTaps(taps: number[], now: number): number[] {
  return [...taps.filter((t) => now - t < TAP_WINDOW_MS), now];
}

/** *Planner → Plan*: the switches under the numbers, next to the panel's own *72 uur*. */
export function toggleLast(fields: SettingField[]): SettingField[] {
  if (!fields.some((f) => f.kind === "bool")) return fields;
  return [
    ...fields.filter((f) => f.kind !== "bool"),
    ...fields.filter((f) => f.kind === "bool"),
  ];
}

function experimentalOn(): boolean {
  try {
    return window.localStorage.getItem(EXPERIMENTAL_KEY) === "1";
  } catch {
    return false;
  }
}

export interface VacationView {
  active: boolean;
  /** Switched on by hand (else: on by itself because nobody is home). */
  manual: boolean;
  auto: boolean;
  until: string | null;
  started: string | null;
  /** 27-12: the vacations ahead from the vacation calendar (local ISO pairs), 30 days ahead. */
  calendar?: [string | null, string | null][];
  /** One of them is going on now. */
  calendar_on?: boolean;
  entities?: { switch: string | null; until: string | null };
}

/** OPDRACHT-ui-reservering-en-vakantiedata §3: the calendar's vacations still to come or going on,
 * first first; past ones and pairs without a start dropped. */
export function upcomingVacations(
  pairs: [string | null, string | null][] | undefined,
  nowMs: number,
): { start: string; end: string | null; now: boolean }[] {
  return (pairs ?? [])
    .filter((p): p is [string, string | null] => !!p[0])
    .map(([start, end]) => ({
      start,
      end,
      now: Date.parse(start) <= nowMs,
    }))
    .filter((v) => !v.end || Date.parse(v.end) > nowMs)
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
}

/**
 * A field with a condition is only shown when the other field (as entered, before saving) has one
 * of the values; "*" means filled in. Hidden values are kept, not cleared.
 */
export function fieldVisible(
  f: SettingField,
  valueOf: (key: string) => unknown,
): boolean {
  if (!f.show_if) return true;
  const v = valueOf(f.show_if.key);
  if (f.show_if.values.includes("*"))
    return Array.isArray(v)
      ? v.length > 0
      : v !== null && v !== undefined && v !== "";
  return typeof v === "string" && f.show_if.values.includes(v);
}

/** Per-phase sensors: shown together in one box, only with a three-phase connection. */
export const PHASE_KEYS = [
  "p1_l1_entity",
  "p1_l2_entity",
  "p1_l3_entity",
  "p1_l1_export_entity",
  "p1_l2_export_entity",
  "p1_l3_export_entity",
] as const;

/** In the curtail box below the inverter list (OPDRACHT-afknijpen-meerdere-omvormers). */
export const CURTAIL_KEYS = ["curtail_below", "curtail_switch_off"] as const;

/** Settings stored in €/kWh and typed in cents (OPDRACHT-ui-afknijpen-vanaf-terugleverprijs). */
export const CENT_KEYS: readonly string[] = ["curtail_below"];

/** €/kWh → cents, for the input (0.01 → 1). */
export function toCents(euro: number): number {
  return Math.round(euro * 100 * 1000) / 1000;
}

/** Cents → €/kWh, for saving (1 → 0.01). */
export function fromCents(cents: number): number {
  return Math.round(cents * 1000) / 100000;
}

/** What the export price now means for curtailing (#941): below the threshold (or below 0 with a
 * threshold of 0) surplus solar is curtailed once the battery cannot take it. */
export function curtailNowState(
  sell: number | null | undefined,
  threshold: number,
  active: boolean,
): "curtailed" | "below" | "above" | null {
  if (sell === null || sell === undefined || !Number.isFinite(sell))
    return null;
  if (sell >= Math.max(threshold, 0)) return "above";
  return active ? "curtailed" : "below";
}

/** The curtail part of ``Now`` the settings need: the export price and whether ZEPHYR curtails. */
export interface CurtailNow {
  sell: number | null;
  active: boolean;
}

/** Grid targets: one box in Nul op de meter (OPDRACHT-ui-doel-net). */
export const TARGET_KEYS = [
  "target_grid_deliver",
  "target_grid_charge",
] as const;

/** The direction of a grid power, as on the Now card: + = import, − = export. */
export function gridDirection(w: number): {
  key: "import" | "export" | "zero";
  w: number;
} {
  const r = Math.round(w);
  return r > 0
    ? { key: "import", w: r }
    : r < 0
      ? { key: "export", w: -r }
      : { key: "zero", w: 0 };
}

/** A meter slower than this is DSMR 4 or older (core/settings.py slow_p1_interval). */
export const SLOW_P1_S = 2.5;

/**
 * Grid targets only for a slow meter (1-12: DSMR below 5.0), or once one is changed so it can
 * be set back. Unknown interval (ZEPHYR not running yet) → hidden.
 */
export function targetsShown(
  intervalS: number | null | undefined,
  modified: boolean,
): boolean {
  return modified || (intervalS != null && intervalS > SLOW_P1_S);
}

/** The sets' minimum power when settings/get does not send `min_power`: below it a start still waits for it. */
export const MIN_POWER_W = 100;

/** Start threshold set but below the minimum power (0 = off, no hint). */
export function solarStartBelowMin(w: number, min = MIN_POWER_W): boolean {
  return Number.isFinite(w) && w > 0 && w < min;
}

/** Charge target above the deliver target: works, but the battery may swap more often. */
export function targetsCrossed(charge: unknown, deliver: unknown): boolean {
  const c = Number(charge);
  const d = Number(deliver);
  return (
    filled(charge) &&
    filled(deliver) &&
    Number.isFinite(c) &&
    Number.isFinite(d) &&
    c > d
  );
}

const filled = (v: unknown) => v !== null && v !== undefined && v !== "";

/** The subtabs of a group, in the order of their first field; empty when the group has none. */
/** Max charge/deliver power for all sets together (OPDRACHT-ui-setgrenzen). */
export const MAX_POWER_KEYS = [
  "max_charge_power",
  "max_deliver_power",
] as const;

/** Settings that only do something with more than one set (OPDRACHT-verdeler-opties). */
export const MULTI_SET_KEYS = [
  "preferred_set",
  "swap_kwh",
  "all_sets_active",
  "equal_power",
] as const;

/**
 * The grid guard in Bronnen → Meter (0.8.177): main fuse, margin, circuit and current/voltage per
 * phase. Not *Maximale netafname*: that one stays for everyone (1-12).
 */
export function isGridGuardKey(key: string): boolean {
  return (
    ["main_fuse", "fuse_margin", "group_fuse"].includes(key) ||
    /^p1_l[123]_(current|voltage)_entity$/.test(key)
  );
}

/**
 * Hidden with one set: the multi-set options and the grid guard, unless changed or holding a
 * sensor (`kept`), so it can still be changed or cleared (OPDRACHT-ui-netbewaking-velden-en-sensorveld §1).
 */
export function onlyWithMoreSets(
  key: string,
  sets: number,
  kept: boolean,
): boolean {
  return (
    ((MULTI_SET_KEYS as readonly string[]).includes(key) ||
      isGridGuardKey(key)) &&
    sets < 2 &&
    !kept
  );
}

/** "Equal power" or "all sets active" switched on while a preferred set is chosen: that option wins. */
export function overrulesPreferred(
  key: string,
  preferred: unknown,
  on: unknown,
): boolean {
  return (
    (key === "equal_power" || key === "all_sets_active") &&
    typeof preferred === "string" &&
    preferred !== "" &&
    on === true
  );
}

/**
 * A sensor field that holds a sensor, stored or in the draft (a field just cleared stays until
 * saved). Not the same as isModified: a chosen sensor is no deviation from a standard.
 */
export function filledEntity(f: SettingField, shown: unknown): boolean {
  if (f.kind !== "entity" && f.kind !== "entities") return false;
  const filled = (v: unknown) =>
    Array.isArray(v) ? v.length > 0 : typeof v === "string" && v !== "";
  return filled(f.value) || filled(shown);
}

/** Saldering has ended: the backend says so with `saldering_until: null` (an older backend sends nothing). */
export function salderingEnded(view: SettingsView | null | undefined): boolean {
  return !!view && "saldering_until" in view && view.saldering_until === null;
}

export function groupSections(fields: SettingField[]): string[] {
  const out: string[] = [];
  for (const f of fields)
    if (f.section && !out.includes(f.section)) out.push(f.section);
  return out;
}

/** A Belgian contract (OPDRACHT-ui-belgisch-eigen-contract, mock 28-12): these fields together in
 * a box, in the order of the price formula. */
export const BE_CONTRACT_KEYS = [
  "tariff_fixed_import",
  "tariff_factor",
  "tariff_markup_import",
  "tariff_factor_export",
  "tariff_markup_export",
  "tariff_certificates_kwh",
  "tariff_fixed_per_day",
] as const;

/** Dutch-only tariff fields, hidden in Belgium: no net metering there, and the fixed fee per day
 * and the capacity tariff take the place of the fixed costs per month. */
export const NL_ONLY_TARIFF_KEYS = [
  "tariff_markup_export_in_saldo",
  "tariff_fixed_month",
  // Core 0.22: the double energy tax on battery export (Dutch rules only).
  "tariff_battery_tax_relief",
  // #886: the fixed contract to compare with (Dutch rules only).
  "compare_fixed_supply",
  "compare_fixed_supply_offpeak",
  "compare_fixed_feed_in",
  "compare_fixed_feed_in_cost",
  "compare_fixed_month",
] as const;

/** The locale key of a field's label, help or more: in Belgium some read differently (the import
 * margin is the energy price with a fixed price for use; the export margin is the injection). */
export function tariffTextKey(
  key: string,
  part: "label" | "help" | "more",
  belgium: boolean,
  fixedImport: boolean,
): string {
  if (belgium) {
    if (key === "tariff_markup_import" && fixedImport)
      return `settings.be.energy_price.${part}`;
    if (key === "tariff_markup_export")
      return `settings.be.injection_margin.${part}`;
    if (key === "tariff_factor_export" && fixedImport && part === "help")
      return "settings.be.factor_export_fixed_help";
  }
  return `settings.fields.${key}.${part}`;
}

/** Whether a tariff field shows for this country and contract (on top of its own `show_if`). */
export function tariffFieldShown(
  key: string,
  belgium: boolean,
  fixedImport: boolean,
): boolean {
  if (!belgium) return true;
  // With a fixed price for use the factor is 0 whatever is filled in.
  if (key === "tariff_factor" && fixedImport) return false;
  return !(NL_ONLY_TARIFF_KEYS as readonly string[]).includes(key);
}

/** Charging from solar (Bronnen → Zon, 1-12): these fields together in a box. */
export const SOLAR_CHARGE_KEYS = [
  "solar_start_power",
  "solar_start_window",
  "solar_stop_delay",
  "solar_min_on",
] as const;

/** The changes to save: hidden fields are left out (they are not used, so they never block saving). */
/** Fields without a control of their own: chosen in a list (forecast sources, solar sensors). */
export const CHOSEN_IN_A_LIST: readonly string[] = [
  "price_forecast_entity",
  "solar_shed_entities",
];

export function draftToSave(
  draft: Record<string, unknown>,
  visible: (key: string) => boolean,
): Record<string, unknown> {
  return Object.fromEntries(Object.entries(draft).filter(([k]) => visible(k)));
}

/** One price source found in HA (``zephyr/price_sources``, 0.8.135). */
export interface PriceSource {
  entity: string;
  name: string;
  integration?: string;
  kind?: string;
  readable: boolean;
  /** Only when readable: bare | vat | cents | markup | different | unknown. */
  status?: string;
  /** Only when not readable: not_supported_yet | supplier_all_in | supplier_no_price | currency. */
  reason?: string;
  resolution_minutes?: number | null;
  /** #721: ZEPHYR makes a `vat` or `cents` source bare itself; it can be chosen. */
  converts?: "vat" | "cents" | null;
}

/** One source the price forecast can come from (``zephyr/price_forecast_sources``). */
export interface ForecastCandidate {
  source: "sensor" | "dyntarnl" | "epex";
  entity?: string;
  name: string;
  url?: string;
  /** Only for DynTarNL (installed or not) and EpexPredictor; a found sensor is always there. */
  available?: boolean;
  region?: string;
  hours_ahead: number | null;
  made: string | null;
  error?: string | null;
  /** The first fetch since the start is still to come. */
  pending?: boolean;
  /** EpexPredictor is not asked: *Measure* is off and it is not the chosen source. */
  off?: boolean;
  runs?: number;
  mean_error?: number | null;
  best?: boolean;
}

/** The line under a forecast source: installed, being fetched, failed, without forecast, or how far ahead. */
export function forecastStatus(
  c: ForecastCandidate,
): [string, Record<string, number>?] {
  if (c.available === false) return ["settings.fc_not_installed"];
  if (c.hours_ahead !== null && c.hours_ahead >= 1)
    return ["settings.fc_hours", { h: Math.round(c.hours_ahead) }];
  if (c.pending) return ["settings.fc_pending"];
  if (c.off) return ["settings.fc_epex_off"];
  if (c.error === "no_forecast" || c.hours_ahead !== null)
    return ["settings.fc_no_forecast"];
  if (c.error) return ["settings.fc_error"];
  return ["settings.fc_pending"];
}

/** What a click on a forecast source writes: the source, and with a sensor also the sensor. */
export function forecastPick(
  c: ForecastCandidate | null,
): Record<string, string> {
  if (!c) return { price_forecast_source: "off" };
  return c.source === "sensor" && c.entity
    ? { price_forecast_source: "sensor", price_forecast_entity: c.entity }
    : { price_forecast_source: c.source };
}

/** The candidate is the chosen one (a sensor only with the same entity). */
export function forecastChosen(
  c: ForecastCandidate,
  source: string,
  entity: string,
): boolean {
  return c.source === source && (c.source !== "sensor" || c.entity === entity);
}

export interface ForecastSourcesView {
  source: "off" | "sensor" | "dyntarnl" | "epex";
  entity: string | null;
  uses: "jeroen" | "dyntarnl" | "epex" | null;
  candidates: ForecastCandidate[];
}

/** The main fuse ZEPHYR takes when the field is empty, for the phases shown: the backend's own
 * numbers when it gives them (``auto_value_by_phases``), else as ``control.main_fuse``: 3 × 25 A, 1 × 35 A. */
export function autoMainFuse(three: boolean, f: SettingField): number {
  const by = f.auto_value_by_phases;
  const own = by?.[three ? "3" : "1"];
  return typeof own === "number" ? own : three ? 25 : 35;
}

export interface PriceSourcesView {
  current: string | null;
  recommended: string | null;
  candidates: PriceSource[];
}

/** The notice about a replaced supplier sensor, from the price sensor's status (for Prices and Plan). */
export function priceReplaced(
  view: { groups: { fields: SettingField[] }[] } | null | undefined,
): { from: string | null; to: string | null } | null {
  for (const g of view?.groups ?? [])
    for (const f of g.fields)
      if (f.key === "price_entity") return f.status?.replaced ?? null;
  return null;
}

/** REVIEW-audit-consistentie A6: *Deze bron is al all-in* only fits a market source with a margin
 * (it takes markup, energy tax and VAT off); a source with only VAT or in cents ZEPHYR converts. */
export function allInApplies(c: PriceSource | undefined): boolean {
  return !!c?.readable && c.status === "markup" && !c.converts;
}

/** The label of a source: text key and tone; can it be chosen? */
export function sourceLabel(c: PriceSource): {
  key: string;
  tone: "good" | "bad" | "warn" | "muted";
  pick: boolean;
} {
  if (!c.readable)
    return { key: c.reason ?? "not_supported_yet", tone: "muted", pick: false };
  // #721 / REVIEW-audit-consistentie A6: ZEPHYR takes the VAT off or turns cents into euros.
  if (c.converts)
    return { key: `converts_${c.converts}`, tone: "good", pick: true };
  switch (c.status) {
    case "bare":
      return { key: "bare", tone: "good", pick: true };
    case "vat":
    case "markup":
    case "cents":
      return { key: c.status, tone: "bad", pick: false };
    case "different":
      return { key: "different", tone: "warn", pick: true };
    default:
      return { key: "unknown", tone: "muted", pick: true };
  }
}

/** Core 0.16: an option of the chosen supplier (Frank *Slim Terugleveren*), texts from the table. */
export interface TariffOption {
  id: string;
  label: string;
  description?: string | null;
  source?: string | null;
  checked?: string | null;
}

/** OPDRACHT-terugverdientijd (#827): the fields of the hidden group *Experimental*. */
export const PAYBACK_SWITCH = "exp_payback";
export const PAYBACK_FIELDS = ["battery_purchase_eur", "battery_start_date"];

/** The purchase price and start date only show with the payback switch on. */
export function paybackFieldShown(key: string, switchOn: unknown): boolean {
  return !PAYBACK_FIELDS.includes(key) || switchOn === true;
}

export interface SettingsView {
  /** #827: fields of the hidden group *Experimental*, in the same shape as a group's. */
  experimental?: SettingField[];
  /** Core 0.16: what the saved supplier offers and which options are on. */
  tariff_options?: { available: TariffOption[]; on: string[] };
  /** OPDRACHT-zon-van-sets: no solar counter chosen and the sets report solar: they count it. */
  solar_from_sets?: boolean;
  /** IDEE-huis-op-buitentemperatuur-zonder-meter: the house's own line (null: off). */
  house_temperature?: HouseTemperature | null;
  /** OPDRACHT-tarieven-land-netgebied: the country the supplier list shows (#359). */
  tariff_country?: string;
  /** The capacity tariff of the chosen Flemish grid area, or null. */
  /** A contract without Belgian rules yet (a fixed contract in Belgium). */
  supplier_unsupported?: boolean;
  /** Core 0.12: what the tariffs miss now (``grid_area`` for Belgian prices, …). */
  tariffs_missing?: string[];
  capacity_tariff?: {
    eur_per_kw_year: number;
    /** false: the amount is excl. VAT (the Flemish tariff lists). */
    incl_vat?: boolean;
    min_kw?: number;
    from?: string;
    area?: string;
  } | null;
  /** The sets' minimum power (W), for the hint under Laden uit zon (0.8.170). */
  min_power?: number | null;
  /** End of saldering while still ahead; null once ended (then the markup within it is hidden). */
  saldering_until?: string | null;
  groups: SettingsGroup[];
  house?: HouseDevice[];
  house_picture?: HousePicture | null;
  vacation?: VacationView | null;
  /** The air conditioners not from the battery (0.8.116); absent with an older backend. */
  aircos?: AircoSetting[];
  /** The inverters ZEPHYR curtails (OPDRACHT-afknijpen-meerdere-omvormers); absent with an older backend. */
  curtail_inverters?: InverterSetting[];
  /** Weather forecast for the outdoor temperature: chosen (null = automatic) and the one in use. */
  weather?: { chosen: string | null; used: string | null } | null;
  supplier: string;
  tariffs_source: string | null;
  /** The P1 sensor reports a change only (OPDRACHT-p1-stil-in-balans §2.3, 0.8.228). */
  p1_reports_on_change_only?: boolean;
  /** With a supplier only the table counts; own amounts are kept for Eigen tarieven (OPDRACHT-eigen-tarieven-apart). */
  tariffs_own_kept?: boolean;
  can_edit: boolean;
}

/**
 * Does the table's amount count over an own amount (so entering one means Eigen tarieven)? Only
 * when the table has an amount that is neither an indication (core 0.19) nor an amount per
 * customer (core 0.25); for those an own amount counts with the supplier from the table.
 */
export function tableAmountWins(
  table:
    | { value: number | null; indicative?: boolean; per_customer?: boolean }
    | null
    | undefined,
): boolean {
  return (
    table !== null &&
    table !== undefined &&
    table.value !== null &&
    table.value !== undefined &&
    !table.indicative &&
    !table.per_customer
  );
}

/** Number with as many decimals as the step allows (at most 5), in the user's notation. */
export function formatNumber(
  value: number,
  step: number | string | null,
  locale: string,
): string {
  const digits =
    typeof step === "number" && step < 1
      ? Math.min(5, Math.max(0, Math.ceil(-Math.log10(step) - 1e-9)))
      : step === "any"
        ? 5
        : 0;
  return numberFormat(locale, {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  }).format(value);
}

/**
 * The value in the input. A tariff field that the supplier's table fills shows the amount in use
 * (greyed out), not the own value behind it (0.8.74).
 */
export function controlValue(f: SettingField, shown: unknown): unknown {
  // An empty tariff field follows the table: show the amount ZEPHYR uses (1-12).
  if (
    f.tariff &&
    (shown === null || shown === undefined || shown === "") &&
    f.in_use !== undefined &&
    f.in_use !== null
  )
    return f.in_use;
  return shown;
}

/** The tariff field shows the table's amount, not an own one. */
export function fromTable(f: SettingField, shown: unknown): boolean {
  return (
    Boolean(f.tariff && f.table) &&
    (shown === null || shown === undefined || shown === "") &&
    f.in_use !== undefined &&
    f.in_use !== null
  );
}

/** The smallest powers are a floor, not a ceiling: a higher own value is allowed and used. */
const FLOOR_FIELDS = new Set(["min_power_deliver", "min_power_charge"]);

/** The warning under an own value in W: a set limit above what the sets report, or a smallest
 * power below what the model runs stably (OPDRACHT-ui-kleinste-vermogen-onterechte-waarschuwing). */
export function wattWarning(
  f: Pick<SettingField, "key" | "auto_value" | "model_floor">,
  value: number,
): { key: string; w: number } | null {
  if (!Number.isFinite(value)) return null;
  if (FLOOR_FIELDS.has(f.key)) {
    const floor = f.model_floor;
    return typeof floor === "number" && value < floor
      ? { key: "settings.min_below_floor", w: floor }
      : null;
  }
  const auto = f.auto_value;
  return typeof auto === "number" && value > auto
    ? { key: "settings.auto_above", w: auto }
    : null;
}

@element("zephyr-settings")
export class ZephyrSettings extends LitElement {
  /** #831: the solar forecast and the correction, for the preview under the setting. */
  @property({ attribute: false }) solarForecast?: SolarForecastView;
  @property({ attribute: false }) view?: SettingsView;
  /** The running version, for Settings → About. */
  @property() version = "";
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property({ attribute: false }) friendlyName: (
    entityId: string,
  ) => string | undefined = () => undefined;
  @property({ attribute: false }) states?: States;
  /** #941: the export price now and whether ZEPHYR curtails, for the line under the threshold. */
  @property({ attribute: false }) curtailNow?: CurtailNow | null;
  /** Entity → integration (HA's entity registry), for the forecast suggestions. */
  @property({ attribute: false }) platforms?: Record<string, string>;
  @property({ attribute: false }) save?: SaveSettings;

  @state() private group = 0;
  /** Open this group once (set from a link elsewhere in the panel). */
  @property({ attribute: false }) openGroup: string | null = null;
  /** The sets, for the block *Sets* in Accu en grenzen (OPDRACHT-ui-sets-naam-fase §2). */
  @property({ attribute: false }) sets?: SetsView;
  /** ``zephyr/sets/charge_max`` (OPDRACHT-ui-grens-set-verhogen), and shadow mode (no writes). */
  @property({ attribute: false }) raiseCharge?: (id: string) => Promise<void>;
  @property({ type: Boolean }) shadow = false;
  /** OPDRACHT-ui-integratie-leest-alleen: block *Ook in andere integraties* under the sets. */
  @property({ attribute: false }) elsewhere?: ElsewhereView;
  @property({ attribute: false }) ackElsewhere?: (
    integration: string,
    readOnly: boolean,
  ) => Promise<void>;
  @property({ type: Boolean }) live = false;
  @property({ attribute: false }) saveSets?: (
    sets: { id: string; name: string | null; phase: Phase | null }[],
  ) => Promise<void>;
  @property({ attribute: false }) reloadSets?: () => Promise<void>;
  /** OPDRACHT-ac-meter-per-set §B: start the history (no ``use``) or use it in the planner. */
  /** Finds the price sources in HA (can take a few seconds). */
  @property({ attribute: false })
  loadPriceSources?: () => Promise<PriceSourcesView>;
  @state() private sources: PriceSourcesView | null | "loading" | "error" =
    null;
  /** Finds the price forecast sources (OPDRACHT-ui-prijsverwachting-bronkeuze). */
  @property({ attribute: false })
  loadForecastSources?: () => Promise<ForecastSourcesView>;
  @state() private fcSources: ForecastSourcesView | null | "loading" | "error" =
    null;
  /** The forecast list is open (like the price sensor: collapsed after a choice). */
  @state() private fcOpen = false;
  @state() private otherSource = false;
  /** The list is open: no choice yet, the choice is not bare, or the user wants to change it. */
  @state() private sourcesOpen = false;
  @state() private sourcePicked = false;
  @state() private editingSet: string | null = null;
  private openedFor: string | null = null;

  private applyOpenGroup(changed: Map<string, unknown>): void {
    if (
      (changed.has("openGroup") || changed.has("view")) &&
      this.openGroup &&
      this.view &&
      this.openedFor !== this.openGroup
    ) {
      // "group" or "group:section" (a link to a subtab, e.g. planner:curtail).
      const [key, section] = this.openGroup.split(":");
      const i = this.view.groups.findIndex((g) => g.key === key);
      if (i >= 0) {
        this.group = i;
        if (section) this.sectionOf = { ...this.sectionOf, [key]: section };
        this.openedFor = this.openGroup;
      }
    }
  }
  @state() private tip: string | null = null;
  /** Chosen subtab per group (kept while switching groups). */
  @state() private sectionOf: Record<string, string> = {};
  /** Unsaved changes of fields that need a restart (value, or RESET for the standard value). */
  @state() private draft: Record<string, unknown> = {};
  /** The supplier the tariffs were taken over from when switching to Eigen tarieven by typing. */
  @state() private switchedFrom: string | null = null;
  @state() private errors: Record<string, string> = {};
  @state() private busy = false;
  @state() private saved: string | null = null;
  @state() private restarting = false;
  private savedTimer?: number;

  protected override willUpdate(changed: Map<string, unknown>): void {
    // A fresh view after a restart: the drafts are saved, the note can go.
    if (changed.has("view") && changed.get("view") !== undefined) {
      this.restarting = false;
    }
    this.applyOpenGroup(changed);
  }

  /** ZEPHYR restarts: nothing to edit until the fresh settings are there (no draft on old values). */
  @property({ type: Boolean }) reloading = false;

  private get editable(): boolean {
    return Boolean(this.view?.can_edit && this.save && !this.reloading);
  }

  private shown(f: SettingField): unknown {
    // Country and region: without a stored choice, the one ZEPHYR takes (auto_value), so the
    // Belgian fields and the chosen button follow it (OPDRACHT-instellingen-eigen-waarde §2).
    if (!(f.key in this.draft))
      return (
        f.value ??
        (f.key === "tariff_country" || f.key === "tariff_region"
          ? (f.auto_value ?? null)
          : f.value)
      );
    const v = this.draft[f.key];
    return v === RESET ? f.default : v;
  }

  private isModified(f: SettingField): boolean {
    // A chosen entity is a choice, not a change from a standard: no dot, no "standard: empty".
    if (f.kind === "entity" || f.kind === "entities") return false;
    if (!(f.key in this.draft)) return f.modified;
    const v = this.draft[f.key];
    return (
      v !== RESET &&
      !sameValue(v, f.default) &&
      !(f.optional && (v === null || v === ""))
    );
  }

  /** A supplier from the table is chosen (not own, not a fixed contract). */
  private tableSupplier(): boolean {
    const s = this.supplier();
    return s !== "own" && s !== "fixed";
  }

  /**
   * The table knows this amount for the chosen supplier: then it counts, not an own amount. Not for
   * an indication (core 0.19) or an amount per customer (core 0.25): there an own amount counts with
   * the supplier, so entering one keeps the supplier (1-1-2027: it switched to Eigen tarieven).
   */
  private tableKnows(f: SettingField): boolean {
    return (
      Boolean(this.view?.tariffs_own_kept) &&
      f.tariff &&
      this.tableSupplier() &&
      this.supplier() === this.view?.supplier &&
      tableAmountWins(f.table)
    );
  }

  /** The value behind a tariff field: with a supplier the kept own amount does not show (it does not count). */
  private shownTariff(f: SettingField): unknown {
    return this.tableKnows(f) && !(f.key in this.draft) ? null : this.shown(f);
  }

  /**
   * An own amount where the table has one: switch to Eigen tarieven, with the supplier's amounts
   * in the fields without an own amount, plus this one (02-12).
   */
  private toOwnTariffs(f: SettingField, value: unknown): boolean {
    if (!this.tableKnows(f) || sameValue(value, f.in_use)) return false;
    const name =
      this.fieldByKey("tariff_supplier")?.choices?.find(
        (c) => c.value === this.view?.supplier,
      )?.label ??
      this.view?.supplier ??
      "";
    const draft: Record<string, unknown> = {
      ...this.draft,
      tariff_supplier: "own",
    };
    for (const g of this.view?.groups.flatMap((x) => x.fields) ?? []) {
      if (!g.tariff || g.key === f.key || !this.tableKnows(g)) continue;
      const own = g.value;
      if ((own === null || own === undefined || own === "") && g.in_use != null)
        draft[g.key] = g.in_use;
    }
    draft[f.key] = value;
    this.draft = draft;
    this.switchedFrom = name;
    return true;
  }

  private change(f: SettingField, value: unknown): void {
    if (f.tariff && this.toOwnTariffs(f, value)) return;
    if (f.key === "tariff_supplier") this.switchedFrom = null;
    const { [f.key]: _old, ...errors } = this.errors;
    this.errors = errors;
    if (f.reload) {
      const { [f.key]: _prev, ...rest } = this.draft;
      this.draft = sameValue(value, f.value)
        ? rest
        : { ...rest, [f.key]: value };
      return;
    }
    if (sameValue(value, f.value)) return;
    void this.send({ [f.key]: value }, [], f.key);
  }

  private reset(f: SettingField): void {
    if (f.reload) {
      this.draft = { ...this.draft, [f.key]: RESET };
      return;
    }
    void this.send({}, [f.key], f.key);
  }

  /** An error on another subtab: open that subtab, so the message is seen. */
  private showErrorSection(keys: string[]): void {
    for (const key of keys) {
      const f = this.fieldByKey(key);
      const g = this.view?.groups.find((x) =>
        x.fields.some((y) => y.key === key),
      );
      if (f?.section && g) {
        this.sectionOf = { ...this.sectionOf, [g.key]: f.section };
        return;
      }
    }
  }

  private localError(f: SettingField, code: string): void {
    this.errors = { ...this.errors, [f.key]: code };
    this.requestUpdate();
  }

  private async send(
    changes: Record<string, unknown>,
    reset: string[],
    key: string | null,
  ): Promise<boolean> {
    if (!this.save || this.busy) return false;
    this.busy = true;
    try {
      const result = await this.save(changes, reset);
      if (!result.ok) {
        this.errors = {
          ...this.errors,
          ...(result.errors ?? { base: "failed" }),
        };
        this.showErrorSection(Object.keys(result.errors ?? {}));
        return false;
      }
      if (key) {
        this.saved = key;
        window.clearTimeout(this.savedTimer);
        this.savedTimer = window.setTimeout(() => (this.saved = null), 2500);
      }
      return true;
    } catch {
      this.errors = { ...this.errors, [key ?? "base"]: "failed" };
      return false;
    } finally {
      this.busy = false;
    }
  }

  private async saveDraft(): Promise<void> {
    const changes: Record<string, unknown> = {};
    const reset: string[] = [];
    for (const [key, value] of Object.entries(
      draftToSave(this.draft, (key) => this.savable(key)),
    )) {
      if (value === RESET) reset.push(key);
      else changes[key] = value;
    }
    const { base: _base, ...errors } = this.errors;
    this.errors = errors;
    if (await this.send(changes, reset, null)) {
      this.draft = {};
      this.switchedFrom = null;
      this.restarting = true;
    } else if (!this.errors.base) {
      // A field was refused: say so in the bar too, the message at the field is easy to miss.
      this.errors = { ...this.errors, base: "draft_refused" };
    }
  }

  private cancelDraft(): void {
    this.draft = {};
    this.switchedFrom = null;
    this.errors = {};
  }

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  private label(key: string): string {
    return this.tr(this.textKey(key, "label"));
  }

  private textKey(key: string, part: "label" | "help" | "more"): string {
    return tariffTextKey(key, part, this.belgium(), this.fixedImport());
  }

  private belgium(): boolean {
    const f = this.fieldByKey("tariff_country");
    return (f ? this.shown(f) : null) === "BE";
  }

  private fixedImport(): boolean {
    const f = this.fieldByKey("tariff_fixed_import");
    return f ? this.shown(f) === true : false;
  }

  protected override render(): TemplateResult {
    const view = this.view;
    if (!view)
      return html`<div class="card skeleton" aria-hidden="true"></div>`;
    // About is not a backend group: it has no fields, only links (10-12).
    // With the consumers list, *Appliances* (house) goes: its devices are in *Consumers*.
    const groups = [
      ...view.groups.filter((g) => !(this.consumers && g.key === "house")),
      ABOUT_GROUP,
      ...(this.experimental
        ? [{ ...EXPERIMENTAL_GROUP, fields: view.experimental ?? [] }]
        : []),
    ];
    const index = Math.min(this.group, groups.length - 1);
    const current = groups[index];
    return html`<div class="layout">
      <nav class="card groups" aria-label=${this.tr("settings.title")}>
        ${groups.map(
          (g, i) =>
            html`<button
              type="button"
              class=${i === index ? "on" : ""}
              aria-current=${i === index ? "true" : "false"}
              @click=${() => {
                this.group = i;
                this.tip = null;
              }}
            >
              <span>${this.tr(`settings.groups.${this.groupKey(g)}`)}</span>
              ${this.groupSub(g)}
            </button>`,
        )}
      </nav>
      <section class="card fields" aria-labelledby="group-title">
        <div class="head">
          <h2 id="group-title">
            ${this.tr(`settings.groups.${this.groupKey(current)}`)}
          </h2>
        </div>
        ${current === ABOUT_GROUP ? this.renderAbout() : nothing}
        ${current.key === "experimental" ? this.renderExperimental(current) : nothing}
        ${view.can_edit || current === ABOUT_GROUP || (current.key === "experimental" && !current.fields.length) ? nothing : html`<p class="note">${this.tr("settings.readonly")}</p>`}
        ${this.restarting || this.reloading ? html`<p class="note" role="status">${this.tr("settings.restarting")}</p>` : nothing}
        ${current.fields.some((f) => f.reload) ? html`<p class="muted">${this.tr("settings.reload_note")}</p>` : nothing}
        ${
          current.key === "tariffs" && this.supplier() !== "own"
            ? html`<p class="muted">
                  ${
                    this.supplier() === "fixed"
                      ? this.tr("settings.fixed_note")
                      : this.tr(
                          view.tariffs_own_kept
                            ? "settings.supplier_note_kept"
                            : "settings.supplier_note",
                          {
                            source: view.tariffs_source ?? "–",
                          },
                        )
                  }
                  ${
                    this.supplier() !== "fixed" && this.unpublished().length
                      ? this.tr("settings.supplier_note_missing", {
                          supplier: this.supplierName(),
                        })
                      : ""
                  }
                </p>
                ${
                  this.supplier() !== "fixed" &&
                  this.unpublished().some(
                    (f) => f.key === "tariff_markup_import",
                  )
                    ? html`<p class="warnline" role="note">
                        ${this.tr("settings.table_missing_import_top", { supplier: this.supplierName() })}
                      </p>`
                    : nothing
                }`
            : nothing
        }
        ${
          current.key === "tariffs" &&
          this.switchedFrom !== null &&
          this.supplier() === "own"
            ? html`<p class="note" role="status">
                ${this.tr("settings.switched_own", { supplier: this.switchedFrom })}
              </p>`
            : nothing
        }
        ${current.key === "vacation" && view.vacation ? this.renderVacation(view.vacation, view.can_edit) : nothing}
        ${current.key === "house" ? this.renderHouse(view.house ?? [], view.can_edit) : nothing}
        ${
          current.key === "corrections" && this.consumers
            ? html`<zephyr-consumers
                .view=${this.consumers}
                .uiLang=${this.uiLang}
                .call=${this.houseCall}
                .states=${this.states ?? {}}
                .reloading=${this.consumersReloading}
                .changed=${this.consumersChanged}
              ></zephyr-consumers>`
            : nothing
        }
        ${current.key === "battery" && this.sets?.sets.length ? this.renderSets(this.sets.sets, view.can_edit) : nothing}
        ${this.renderSections(current)}
        <ul>
          ${this.renderFields(this.sectionFields(current))}
          ${current.key === "general" && this.firstSection(current) ? this.renderTheme() : nothing}
          ${current.key === "planner" && [null, "plan"].includes(this.activeSection(current)) ? html`${this.renderPlan72()}${this.renderSellView()}` : nothing}
        </ul>
        ${
          // OPDRACHT-ui-verbruikers-een-lijst §Menu: the house picture lives under *General*.
          current.key === "general"
            ? html`<zephyr-house-editor
                .picture=${view.house_picture ?? null}
                .canEdit=${view.can_edit}
                .uiLang=${this.uiLang}
                .call=${this.houseCall}
                .sign=${this.sign}
                .base=${this.base}
                .changed=${this.reload}
              ></zephyr-house-editor>`
            : nothing
        }
        ${this.renderBar()}
      </section>
    </div>`;
  }

  private renderAbout(): TemplateResult {
    return html`<div class="about">
      <p>
        ${this.version ? html`<b>ZEPHYR ${this.version}</b> · ` : nothing}
        <a href=${REPO_URL} target="_blank" rel="noopener">GitHub</a> ·
        <a
          href=${`${REPO_URL}/blob/main/CHANGELOG.md`}
          target="_blank"
          rel="noopener"
          >${this.tr("settings.about.changelog")}</a
        >
        ·
        <a href=${`${REPO_URL}/issues`} target="_blank" rel="noopener"
          >${this.tr("settings.about.issue")}</a
        >
      </p>
      <div class="donate">
        <div>
          <h3>${this.tr("settings.about.support")}</h3>
          <p>${this.tr("settings.about.support_text")}</p>
          <a class="kofi" href=${DONATE_URL} target="_blank" rel="noopener"
            >☕ ${this.tr("settings.about.donate")}</a
          >
        </div>
        <figure>
          ${donateQr()}
          <figcaption>${this.tr("settings.about.scan")}</figcaption>
          <button
            type="button"
            class="secret"
            tabindex="-1"
            aria-hidden="true"
            @click=${() => this.secretTap()}
          ></button>
        </figure>
      </div>
    </div>`;
  }

  @state() private experimental = experimentalOn();
  @state() private theme: ThemeChoice = themeChoice();
  @state() private plan72 = plan72On();
  @state() private sellChoice: SellView = sellView();

  private setPlan72(on: boolean): void {
    this.plan72 = on;
    try {
      if (on) window.localStorage.setItem(PLAN72_KEY, "1");
      else window.localStorage.removeItem(PLAN72_KEY);
    } catch {
      // Without storage the choice is not kept.
    }
  }
  private taps: number[] = [];

  /** Six taps in a row under the QR code show (or hide) *Experimental*. */
  private secretTap(): void {
    this.taps = nextTaps(this.taps, Date.now());
    if (this.taps.length < TAPS_TO_UNLOCK) return;
    this.taps = [];
    this.setExperimental(!this.experimental);
  }

  private setExperimental(on: boolean): void {
    this.experimental = on;
    try {
      if (on) window.localStorage.setItem(EXPERIMENTAL_KEY, "1");
      else window.localStorage.removeItem(EXPERIMENTAL_KEY);
    } catch {
      // Without storage it lasts until the page reloads.
    }
    if (!on && this.group > 0) this.group = Math.max(0, this.group - 1);
  }

  /** Whether the first (or only) section of a group is shown: panel-only rows go there. */
  private firstSection(g: SettingsGroup): boolean {
    const all = groupSections(g.fields);
    return !all.length || this.activeSection(g) === all[0];
  }

  /** *Theme* under *General*: per browser, not in the integration (auto follows Home Assistant). */
  private renderTheme(): TemplateResult {
    return html`<li>
      <div class="text">
        <div class="labelrow">
          <label id="theme-label">${this.tr("settings.theme.label")}</label>
        </div>
        <span class="help">${this.tr("settings.theme.help")}</span>
      </div>
      <div class="control">
        <span class="seg theme" role="group" aria-labelledby="theme-label">
          ${(["auto", "light", "dark"] as const).map(
            (c) =>
              html`<button
                type="button"
                class=${this.theme === c ? "on" : ""}
                aria-pressed=${this.theme === c ? "true" : "false"}
                @click=${() => {
                  setThemeChoice(c);
                  this.theme = c;
                }}
              >
                ${this.tr(`settings.theme.${c}`)}
              </button>`,
          )}
        </span>
      </div>
    </li>`;
  }

  /** *72 uur* under *Planner → Plan*: per browser, applies at once (no save, no restart). */
  private renderPlan72(): TemplateResult {
    return html`<li>
      <div class="text">
        <div class="labelrow">
          <label id="plan72-label">${this.tr("settings.plan72.label")}</label>
        </div>
        <span class="help">${this.tr("settings.plan72.help")}</span>
      </div>
      <div class="control">
        <button
          type="button"
          role="switch"
          class="switch"
          aria-labelledby="plan72-label"
          aria-checked=${this.plan72 ? "true" : "false"}
          @click=${() => this.setPlan72(!this.plan72)}
        >
          <span></span>
        </button>
      </div>
    </li>`;
  }

  /** The export price in the price chart (mock 31-12): in the bar, as a line or off. Per browser,
   * at once, like the 72 hours view; the prices card has its own option. */
  private renderSellView(): TemplateResult {
    return html`<li>
      <div class="text">
        <div class="labelrow">
          <label id="sellview-label"
            >${this.tr("settings.sell_view.label")}</label
          >
        </div>
        <span class="help">${this.tr("settings.sell_view.help")}</span>
      </div>
      <div class="control">
        <span class="seg" role="group" aria-labelledby="sellview-label">
          ${(["split", "line", "off"] as const).map(
            (v) =>
              html`<button
                type="button"
                class=${this.sellChoice === v ? "on" : ""}
                aria-pressed=${this.sellChoice === v ? "true" : "false"}
                @click=${() => {
                  setSellView(v);
                  this.sellChoice = v;
                }}
              >
                ${this.tr(`plan.sell_${v}`)}
              </button>`,
          )}
        </span>
      </div>
    </li>`;
  }

  /** *Experimental*: functions to try before they are finished. */
  private renderExperimental(g: SettingsGroup): TemplateResult {
    return html`<div class="about">
      <p>${this.tr("settings.experimental.intro")}</p>
      ${g.fields.length ? nothing : html`<p class="muted">${this.tr("settings.experimental.none")}</p>`}
      <button
        type="button"
        class="linkish"
        @click=${() => this.setExperimental(false)}
      >
        ${this.tr("settings.experimental.hide")}
      </button>
    </div>`;
  }

  private activeSection(g: SettingsGroup): string | null {
    const all = groupSections(g.fields);
    if (!all.length) return null;
    const chosen = this.sectionOf[g.key];
    return chosen && all.includes(chosen) ? chosen : all[0];
  }

  private sectionFields(g: SettingsGroup): SettingField[] {
    const active = this.activeSection(g);
    const shown = active
      ? g.fields.filter((f) => f.section === active)
      : g.fields;
    return g.key === "planner" && active === "plan" ? toggleLast(shown) : shown;
  }

  /** The group's name: *Large consumers* is *Consumers* once the one list is there. */
  private groupKey(g: SettingsGroup): string {
    return this.consumers && g.key === "corrections" ? "consumers" : g.key;
  }

  /** Under the group name in the menu: its subtabs, or a short line from the translations. */
  private groupSub(g: SettingsGroup): TemplateResult | typeof nothing {
    const sections = groupSections(g.fields);
    const text = sections.length
      ? sections
          .map((s) => this.tr(`settings.sections.${s}`).toLowerCase())
          .join(" · ")
      : this.tr(`settings.group_sub.${this.groupKey(g)}`);
    return text && text !== `settings.group_sub.${this.groupKey(g)}`
      ? html`<small>${text}</small>`
      : nothing;
  }

  private renderSections(g: SettingsGroup): TemplateResult | typeof nothing {
    const sections = groupSections(g.fields);
    if (sections.length < 2) return nothing;
    const active = this.activeSection(g);
    return html`<div
      class="subtabs"
      role="tablist"
      aria-label=${this.tr(`settings.groups.${g.key}`)}
    >
      ${sections.map((s) => {
        return html`<button
          type="button"
          role="tab"
          aria-selected=${s === active ? "true" : "false"}
          class=${s === active ? "on" : ""}
          @click=${() => {
            this.sectionOf = { ...this.sectionOf, [g.key]: s };
            this.tip = null;
          }}
        >
          ${this.tr(`settings.sections.${s}`)}
        </button>`;
      })}
    </div>`;
  }

  /** For the own house picture: a websocket call, a signed URL, and loading the settings again. */
  @property({ attribute: false }) houseCall?: (
    msg: Record<string, unknown>,
  ) => Promise<unknown>;
  @property({ attribute: false }) sign?: (path: string) => Promise<string>;
  @property({ attribute: false }) reload?: () => Promise<void>;
  /** URL of the panel's files (the house pictures for the choice). */
  @property() base = "";
  @property({ attribute: false }) saveHouse?: (
    floors: Record<string, string>,
    hidden: string[],
  ) => Promise<void>;
  @state() private houseDraft: Record<string, HouseDraft> | null = null;
  @property({ attribute: false }) appliances?: AppliancesView;
  /** OPDRACHT-ui-verbruikers-een-lijst: with it, one list *Consumers* replaces the two old ones. */
  @property({ attribute: false }) consumers: ConsumersView | null = null;
  @property({ attribute: false }) consumersChanged?: () => void;
  /** ZEPHYR reloads after a save in *Consumers*. */
  @property({ type: Boolean }) consumersReloading = false;
  @property({ attribute: false }) removeAppliance?: (
    id: string,
  ) => Promise<void>;
  /** Appliances whose name is being edited (✎ clicked). */
  @state() private nameEditing = new Set<string>();
  /** The appliance whose removal waits for a confirmation. */
  @state() private confirmRemove: string | null = null;
  @property({ attribute: false }) saveAppliances?: (
    updates: Record<string, unknown>[],
  ) => Promise<void>;

  private renderHouse(
    devices: HouseDevice[],
    canEdit: boolean,
  ): TemplateResult {
    if (!devices.length)
      return html`<p class="muted">${this.tr("stroom.devices_hint")}</p>`;
    const appl = new Map(
      (this.appliances?.appliances ?? []).map((x) => [x.id, x]),
    );
    const hm = (v: string | null | undefined): string => (v ?? "").slice(0, 5);
    const initial = (d: HouseDevice): HouseDraft => {
      const x = appl.get(d.id);
      return {
        floor: d.floor,
        shown: d.shown,
        from: hm(x?.window.from),
        until: hm(x?.window.until),
        parts: DAYPARTS.filter((p) => x?.parts?.includes(p)).join(","),
        after: !!x?.after_washer,
        // A name that is an entity id starts as its friendly name: one tap on Save names it.
        name: x
          ? looksLikeEntity(x.name)
            ? (this.friendlyName(x.name) ?? x.name)
            : x.name
          : "",
      };
    };
    const draft: Record<string, HouseDraft> =
      this.houseDraft ??
      Object.fromEntries(devices.map((d) => [d.id, initial(d)]));
    const set = (id: string, patch: Partial<HouseDraft>) => {
      this.houseDraft = { ...draft, [id]: { ...draft[id], ...patch } };
    };
    const diff = (d: HouseDevice, k: keyof HouseDraft) =>
      draft[d.id][k] !== initial(d)[k];
    // A name that was an entity id counts as changed: saving gives it the shown name.
    const nameChanged = (d: HouseDevice) => {
      const x = appl.get(d.id);
      return !!x && draft[d.id].name.trim() !== x.name;
    };
    const nameError = (d: HouseDevice): string | null => {
      if (!appl.has(d.id) || !nameChanged(d)) return null;
      const n = draft[d.id].name.trim();
      if (!n) return "settings.appl_name_empty";
      if (n.length > 40) return "settings.appl_name_long";
      if (
        devices.some(
          (o) =>
            o.id !== d.id &&
            appl.has(o.id) &&
            draft[o.id].name.trim().toLowerCase() === n.toLowerCase(),
        )
      )
        return "settings.appl_name_taken";
      return null;
    };
    const invalid = devices.some((d) => nameError(d));
    const changed = devices.some((d) =>
      (Object.keys(draft[d.id]) as (keyof HouseDraft)[]).some((k) =>
        diff(d, k),
      ),
    );
    // The alternative house has no attic: what is there shows on the 1st floor (the choice stays).
    const pic = this.view?.house_picture;
    const twoStoreys = !pic?.custom && pic?.style === "alt";
    // The scheme has no floors: the choice is kept for when a house is picked again.
    const scheme = !pic?.custom && pic?.style === "schema";
    const floors = twoStoreys
      ? ["first", "ground", "shed", "outside"]
      : ["attic", "first", "ground", "shed", "outside"];
    const shownAs = (f: string) => (twoStoreys && f === "attic" ? "first" : f);
    const save = async () => {
      const updates = devices
        .filter(
          (d) =>
            appl.has(d.id) &&
            (diff(d, "parts") || diff(d, "after") || nameChanged(d)),
        )
        .map((d) => ({
          id: d.id,
          ...(nameChanged(d) ? { name: draft[d.id].name.trim() } : {}),
          parts: draft[d.id].parts.split(",").filter(Boolean),
          ...(appl.get(d.id)?.kind.startsWith("dryer")
            ? { after_washer: draft[d.id].after }
            : {}),
        }));
      if (devices.some((d) => diff(d, "floor") || diff(d, "shown")))
        await this.saveHouse?.(
          Object.fromEntries(devices.map((d) => [d.id, draft[d.id].floor])),
          devices.filter((d) => !draft[d.id].shown).map((d) => d.id),
        );
      if (updates.length) await this.saveAppliances?.(updates);
      this.houseDraft = null;
      this.nameEditing = new Set();
    };
    return html`<div class="applintro">
        <p class="muted">${this.tr("settings.appl_which")}</p>
        ${
          canEdit
            ? html`<button
                type="button"
                class="ghost"
                @click=${() => {
                  history.pushState(
                    null,
                    "",
                    "/config/integrations/integration/zephyr",
                  );
                  window.dispatchEvent(new CustomEvent("location-changed"));
                }}
              >
                + ${this.tr("settings.appl_add")}
              </button>`
            : nothing
        }
      </div>
      <p class="muted">${this.tr("settings.house_note")}</p>
      <ul class="house">
        ${devices.map((d) => {
          const x = appl.get(d.id);
          const dr = draft[d.id];
          return html`<li>
            <div class="hname">
              ${
                x &&
                !this.nameEditing.has(d.id) &&
                !looksLikeEntity(x.name) &&
                !nameError(d)
                  ? html`<span class="nameline"
                      ><b>${dr.name}</b>${
                        canEdit
                          ? html`<button
                              type="button"
                              class="pen"
                              title=${this.tr("stroom.rename")}
                              aria-label=${this.tr("stroom.rename")}
                              @click=${async () => {
                                this.nameEditing = new Set([
                                  ...this.nameEditing,
                                  d.id,
                                ]);
                                await this.updateComplete;
                                this.renderRoot
                                  .querySelector<HTMLInputElement>(
                                    `#name-${d.id}`,
                                  )
                                  ?.focus();
                              }}
                            >
                              ✎
                            </button>`
                          : nothing
                      }</span
                    >`
                  : x
                    ? html`<input
                          class="nameinput"
                          id=${`name-${d.id}`}
                          type="text"
                          maxlength="40"
                          aria-label=${this.tr("settings.appl_name")}
                          .value=${dr.name}
                          ?disabled=${!canEdit}
                          @input=${(e: Event) => set(d.id, { name: (e.target as HTMLInputElement).value })}
                        />${
                          looksLikeEntity(x.name)
                            ? html`<small class="warn"
                                >${this.tr("settings.appl_name_hint", { id: x.name })}</small
                              >`
                            : nothing
                        }${
                          nameError(d)
                            ? html`<small class="error" role="alert"
                                >${this.tr(nameError(d)!)}</small
                              >`
                            : nothing
                        }`
                    : html`<b>${d.name ?? this.tr(`stroom.kind_${d.kind}`)}</b>`
              }
              <small
                >${
                  x
                    ? x.profile === "learned"
                      ? this.tr("settings.appl_learned", { n: x.runs_seen })
                      : this.tr("settings.appl_default")
                    : this.tr("settings.appl_airco")
                }</small
              >
              ${
                x && canEdit
                  ? this.confirmRemove === d.id
                    ? html`<span class="confirm" role="alert"
                        >${this.tr("settings.appl_remove_ask")}
                        <button
                          type="button"
                          class="link danger"
                          @click=${async () => {
                            this.confirmRemove = null;
                            await this.removeAppliance?.(d.id);
                          }}
                        >
                          ${this.tr("settings.appl_remove")}
                        </button>
                        <button
                          type="button"
                          class="link"
                          @click=${() => (this.confirmRemove = null)}
                        >
                          ${this.tr("settings.cancel")}
                        </button></span
                      >`
                    : html`<button
                        type="button"
                        class="link small"
                        @click=${() => (this.confirmRemove = d.id)}
                      >
                        ${this.tr("settings.appl_remove")}
                      </button>`
                  : nothing
              }
              ${x?.base_load ? html`<small class="note">${this.tr("settings.appl_base_load")}</small>` : nothing}
            </div>
            <div class="hfields">
              ${
                x
                  ? html`<div
                      class="parts"
                      role="group"
                      aria-label=${this.tr("settings.appl_parts")}
                    >
                      ${DAYPARTS.map((p) => {
                        const on = dr.parts.split(",").includes(p);
                        const toggle = () => {
                          const next = DAYPARTS.filter((q) =>
                            q === p ? !on : dr.parts.split(",").includes(q),
                          );
                          if (next.length) set(d.id, { parts: next.join(",") }); // at least one stays
                        };
                        return html`<button
                          type="button"
                          class="part ${on ? "on" : ""}"
                          aria-pressed=${on ? "true" : "false"}
                          title=${this.tr(`settings.part_hours.${p}`)}
                          ?disabled=${!canEdit}
                          @click=${toggle}
                        >
                          ${this.tr(`settings.parts.${p}`)}
                        </button>`;
                      })}
                    </div>`
                  : nothing
              }
              ${
                scheme
                  ? html`<span class="muted small floorkept"
                      >${this.tr("settings.house_floor")}:
                      ${dr.floor ? this.tr(`settings.floors.${shownAs(dr.floor)}`) : "–"}<br />${this.tr("settings.house_floor_scheme")}</span
                    >`
                  : html`<label
                      title=${d.kind === "airco" && this.view?.aircos ? this.tr("aircos.floor_there") : ""}
                      >${this.tr("settings.house_floor")}<select
                        .value=${shownAs(dr.floor)}
                        ?disabled=${!canEdit || (d.kind === "airco" && Boolean(this.view?.aircos))}
                        @change=${(e: Event) => set(d.id, { floor: (e.target as HTMLSelectElement).value })}
                      >
                        ${floors.map((f) => html`<option value=${f} ?selected=${f === shownAs(dr.floor)}>${this.tr(`settings.floors.${f}`)}</option>`)}
                      </select></label
                    >`
              }
              <label class="check"
                ><input
                  type="checkbox"
                  .checked=${dr.shown}
                  ?disabled=${!canEdit}
                  @change=${(e: Event) => set(d.id, { shown: (e.target as HTMLInputElement).checked })}
                />${this.tr("settings.appl_shown")}</label
              >
              ${
                x?.kind.startsWith("dryer")
                  ? html`<label class="check wide"
                      ><input
                        type="checkbox"
                        .checked=${dr.after}
                        ?disabled=${!canEdit}
                        @change=${(e: Event) => set(d.id, { after: (e.target as HTMLInputElement).checked })}
                      /><span
                        ><b>${this.tr("settings.appl_after")}</b> —
                        ${this.tr("settings.appl_after_help")}</span
                      ></label
                    >`
                  : nothing
              }
            </div>
          </li>`;
        })}
      </ul>
      ${
        changed && canEdit
          ? html`<div class="vacrow">
              <button
                type="button"
                class="primary"
                ?disabled=${invalid}
                @click=${() => void save()}
              >
                ${this.tr("settings.save")}
              </button>
              <button
                type="button"
                class="ghost"
                @click=${() => {
                  this.houseDraft = null;
                  this.nameEditing = new Set();
                }}
              >
                ${this.tr("settings.discard")}
              </button>
            </div>`
          : nothing
      }`;
  }

  @property({ attribute: false }) setVacation?: (
    on: boolean,
    until: string | null,
  ) => Promise<void>;
  @state() private vacUntil: string | null = null;

  /** Block *Sets* at the top of Accu en grenzen: one line per set, the pencil opens the shared dialog. */
  private renderSets(sets: SetInfo[], canEdit: boolean): TemplateResult {
    const many = sets.length > 1;
    const unknown = many
      ? (byPhase(sets).find((g) => g.phase === "?")?.sets ?? [])
      : [];
    const editing = sets.find((s) => s.id === this.editingSet);
    const packs = (n: number) =>
      this.tr(n === 1 ? "sets.packs_1" : "sets.packs_n", { n });
    return html`<section class="setsblk" aria-labelledby="sb-title">
        <div class="sbh">
          <b id="sb-title"
            >${this.tr(many ? "settings.sets_many" : "settings.sets_one")}</b
          >
          <span>${this.tr("settings.sets_sub")}</span>
        </div>
        <ul>
          ${sets.map((s) => {
            const short = shortSerial(s.serial);
            const p = s.phase ?? "?";
            return html`<li class=${s.online ? "" : "off"}>
              <span class="sn">${setLabel(s, this.uiLang)}</span>
              <span class="sm"
                >${s.model}${short ? ` · ${short}` : ""}${!many && s.packs.length ? ` · ${packs(s.packs.length)}` : ""}${
                  !many && s.capacity_kwh
                    ? ` · ${numberFormat(this.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(s.capacity_kwh)} kWh`
                    : ""
                }${s.online ? "" : ` · ${this.tr("sets.status.offline").toLowerCase()}`}</span
              >
              <span class="ph ${p === "?" ? "unk" : p}"
                >${p === "?" ? this.tr("sets.phase_unknown") : p}</span
              >
              ${
                canEdit && this.saveSets
                  ? html`<button
                      type="button"
                      class="pen"
                      aria-label=${this.tr("sets.edit_aria", { name: setLabel(s, this.uiLang) })}
                      @click=${() => (this.editingSet = s.id)}
                    >
                      ✎
                    </button>`
                  : nothing
              }
            </li>`;
          })}
        </ul>
        ${
          unknown.length
            ? html`<p class="warnl">
                ${this.tr("settings.sets_unknown", {
                  sets: unknown.map((s) => setLabel(s, this.uiLang)).join(", "),
                })}
              </p>`
            : nothing
        }
        ${
          editing
            ? html`<zephyr-set-edit
                .set=${editing}
                .others=${sets.filter((x) => x.id !== editing.id)}
                .uiLang=${this.uiLang}
                .locale=${this.locale}
                .save=${this.saveSets}
                .reload=${this.reloadSets}
                .states=${this.states}
                .general=${this.generalSoc()}
                @close=${() => (this.editingSet = null)}
              ></zephyr-set-edit>`
            : nothing
        }
      </section>
      <zephyr-elsewhere
        .view=${this.elsewhere}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .ack=${canEdit ? this.ackElsewhere : undefined}
        ?live=${this.live}
      ></zephyr-elsewhere> `;
  }

  private renderVacation(v: VacationView, canEdit: boolean): TemplateResult {
    const fmt = (iso: string) =>
      dateFormat(this.locale, {
        weekday: "short",
        day: "numeric",
        month: "long",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(iso));
    const status = v.active
      ? v.auto
        ? this.tr("settings.vac_auto", {
            since: v.started ? fmt(v.started) : "–",
          })
        : v.until
          ? this.tr("settings.vac_until", { until: fmt(v.until) })
          : this.tr("settings.vac_open")
      : this.tr("settings.vac_off");
    const until = this.vacUntil ?? (v.until ? v.until.slice(0, 16) : "");
    const calField = this.fieldByKey("vacation_calendar");
    const hasCal = !!(calField && this.shown(calField)) || !!v.calendar?.length;
    return html`<div class=${v.active ? "vac on" : "vac"}>
      <div class="vachead">
        <span class="vacdot" aria-hidden="true"></span>
        <div>
          <strong
            >${this.tr(v.active ? "settings.vac_active" : "settings.vac_home")}</strong
          >
          <p>${status}</p>
        </div>
      </div>
      ${hasCal ? this.renderVacCalendar(v, fmt) : nothing}
      ${
        canEdit
          ? html`<div class="vacrow">
                <label for="vac-until"
                  >${this.tr("settings.vac_until_label")}</label
                >
                <input
                  id="vac-until"
                  type="datetime-local"
                  .value=${until}
                  @change=${(e: Event) => (this.vacUntil = (e.target as HTMLInputElement).value || null)}
                />
                ${
                  v.active
                    ? html`<button
                        type="button"
                        class="ghost"
                        @click=${() => void this.setVacation?.(false, null)}
                      >
                        ${this.tr("settings.vac_stop")}
                      </button>`
                    : html`<button
                        type="button"
                        class="primary"
                        @click=${() => void this.setVacation?.(true, until || null)}
                      >
                        ${this.tr("settings.vac_start")}
                      </button>`
                }
              </div>
              <p class="muted">${this.tr("settings.vac_help")}</p>`
          : nothing
      }
    </div>`;
  }

  /** The next vacation(s) from the calendar, "+ n later", or that there is none in 30 days. */
  private renderVacCalendar(
    v: VacationView,
    fmt: (iso: string) => string,
  ): TemplateResult {
    const list = upcomingVacations(v.calendar, Date.now());
    if (!list.length)
      return html`<p class="vaccal muted">
        ${this.tr("settings.vac_cal_none")}
      </p>`;
    const [first, ...rest] = list;
    const span = (x: { start: string; end: string | null }) =>
      x.end ? `${fmt(x.start)} – ${fmt(x.end)}` : fmt(x.start);
    return html`<div class="vaccal">
      <span class="muted"
        >${this.tr(first.now ? "settings.vac_cal_now" : "settings.vac_cal_next")}</span
      >
      <strong
        >${
          first.now && first.end
            ? this.tr("settings.vac_cal_until", { until: fmt(first.end) })
            : span(first)
        }</strong
      >${
        rest.length
          ? html` <span class="muted"
                >· ${this.tr("settings.vac_cal_more", { n: rest.length })}</span
              >
              <ul>
                ${rest.map((x) => html`<li class="muted">${span(x)}</li>`)}
              </ul>`
          : nothing
      }
    </div>`;
  }

  private renderBar(): TemplateResult | typeof nothing {
    const fields = Object.keys(
      draftToSave(this.draft, (key) => this.savable(key)),
    ).length;
    // OPDRACHT-ui-omvormers-balk-zegt-airco: the inverter list counts as one change in this bar.
    const inverters = this.invChanged();
    const n = fields + (inverters ? 1 : 0);
    const base = this.errors.base;
    if (!n && !base) return nothing;
    const busy = this.busy || this.invBusy;
    return html`<div
      class="bar"
      role="region"
      aria-label=${this.tr("settings.pending", { n })}
    >
      ${
        base
          ? html`<p class="error" role="alert">
              ${this.tr(`settings.errors.${base}`, { fields: this.refusedFields() })}
            </p>`
          : nothing
      }
      ${
        n
          ? html`<div class="barrow">
              <span
                >${this.tr(
                  inverters && !fields
                    ? "settings.inverters.pending"
                    : n === 1
                      ? "settings.pending_one"
                      : "settings.pending",
                  { n },
                )}</span
              >
              <span class="buttons">
                <button
                  type="button"
                  class="ghost"
                  ?disabled=${busy}
                  @click=${() => {
                    this.cancelDraft();
                    this.invDraft = null;
                    this.invErrors = {};
                  }}
                >
                  ${this.tr("settings.cancel")}
                </button>
                <button
                  type="button"
                  class="primary"
                  ?disabled=${busy || this.reloading}
                  @click=${() => void this.saveAll(fields > 0, inverters)}
                >
                  ${this.tr(busy ? "settings.saving" : "settings.save_restart")}
                </button>
              </span>
            </div>`
          : nothing
      }
    </div>`;
  }

  /** The fields of the draft that the server refused, with their message, for the bar. */
  private refusedFields(): string {
    return Object.entries(this.errors)
      .filter(([key]) => key !== "base" && key in this.draft)
      .map(([key, code]) => {
        const f = this.fieldByKey(key);
        return f ? `${this.label(key)}: ${this.errorText(f, code)}` : key;
      })
      .join(" · ");
  }

  private fieldByKey(key: string): SettingField | undefined {
    return [
      ...(this.view?.groups.flatMap((g) => g.fields) ?? []),
      ...(this.view?.experimental ?? []),
    ].find((x) => x.key === key);
  }

  /** A change in the draft that is saved: a visible field, or one chosen in a list instead of its
   * own control (OPDRACHT-prijsverwachting-bron-blijft-niet-staan: the forecast sensor was dropped). */
  private savable(key: string): boolean {
    const f = this.fieldByKey(key);
    return (
      !f ||
      this.visible(f) ||
      this.visibleBefore(f) ||
      CHOSEN_IN_A_LIST.includes(key)
    );
  }

  /** Visible without its own change: a field that only shows because it was set (*Deze bron is al
   * all-in*, the multi-set options, the smallest powers) hides once it is set back, and that
   * change must still be saved (OPDRACHT-ui-al-all-in-uitzetten-wordt-niet-opgeslagen). Hidden by
   * another field's change, it is not saved, as before. */
  private visibleBefore(f: SettingField): boolean {
    if (!(f.key in this.draft)) return false;
    const own = this.draft[f.key];
    delete this.draft[f.key];
    try {
      return this.visible(f);
    } finally {
      this.draft[f.key] = own;
    }
  }

  private visible(f: SettingField): boolean {
    if (PAYBACK_FIELDS.includes(f.key)) {
      const sw = this.fieldByKey(PAYBACK_SWITCH);
      if (!paybackFieldShown(f.key, sw ? this.shown(sw) : false)) return false;
    }
    // Chosen in the list of forecast sources (OPDRACHT-ui-prijsverwachting-bronkeuze).
    if (f.key === "price_forecast_entity" && this.loadForecastSources)
      return false;
    // Chosen per inverter in the list of solar power sensors, not as a field of its own.
    if (f.key === "solar_shed_entities") return false;
    // OPDRACHT-prijsbron-all-in-dubbel §3: "Deze bron is al all-in" only for a market sensor with a
    // margin, or when it is on (so it can be switched off). Audit A6: not for one with only VAT:
    // all-in also takes markup and energy tax off, so the price would be far too low (#721
    // takes the VAT off by itself).
    if (f.key === "price_all_in") {
      // On while stored on, also once switched off and not yet saved: the switch stays in view.
      if (this.shown(f) || f.value === true) return true;
      const v = this.sourceList();
      const cur = v?.candidates.find((c) => c.entity === v.current);
      return allInApplies(cur);
    }
    // A fixed or variable contract (0.8.179): no margins on the market price.
    if (f.tariff && this.supplier() === "fixed") return false;
    if (
      f.key.startsWith("tariff_") &&
      !tariffFieldShown(f.key, this.belgium(), this.fixedImport())
    )
      return false;
    // After saldering (1-1-2027) the markup within it no longer applies (OPDRACHT-ui-tarieven-tabel).
    if (f.key === "tariff_markup_export_in_saldo" && salderingEnded(this.view))
      return false;
    // The grid guard and the multi-set options: only with more than one set (1-12, 5-12), or
    // once changed so it can be reset. Max power (total) shows always: also useful with one set.
    if (
      onlyWithMoreSets(
        f.key,
        this.sets?.sets.length ?? 0,
        this.isModified(f) || f.modified || filledEntity(f, this.shown(f)),
      )
    )
      return false;
    // Smallest deliver and charge power (6-12): measured for every set's model, so nothing to
    // choose. Shown again for an unmeasured model, or once changed so it can be reset.
    if (
      (f.key === "min_power_deliver" || f.key === "min_power_charge") &&
      f.auto_source === "model" &&
      !this.isModified(f) &&
      !f.modified
    )
      return false;
    return fieldVisible(f, (key) => {
      const other = this.fieldByKey(key);
      return other ? this.shown(other) : undefined;
    });
  }

  /** The fields of a (sub)tab; the inverter outside the sets in its own box (30-11). */
  private renderFields(fields: SettingField[]): TemplateResult[] {
    const isCurtail = (f: SettingField) =>
      (CURTAIL_KEYS as readonly string[]).includes(f.key);
    const isPhase = (f: SettingField) =>
      (PHASE_KEYS as readonly string[]).includes(f.key);
    const isTarget = (f: SettingField) =>
      (TARGET_KEYS as readonly string[]).includes(f.key);
    const targetsOn = targetsShown(
      this.p1Interval(),
      fields.some(
        (f) => isTarget(f) && (this.isModified(f) || f.key in this.draft),
      ),
    );
    const targets = targetsOn
      ? fields.filter((f) => isTarget(f) && this.visible(f))
      : [];
    let targetBoxed = false;
    const curtail = fields.filter((f) => isCurtail(f) && this.visible(f));
    const grid = this.fieldByKey("grid_phases");
    const threePhases = grid ? this.shown(grid) === "3" : true;
    const phases = fields.filter((f) => isPhase(f) && this.visible(f));
    // A group with one section next to loose fields (Batterij → Laden uit zon): that section in a box.
    const inBox = (f: SettingField) =>
      (SOLAR_CHARGE_KEYS as readonly string[]).includes(f.key);
    const boxSection = "solar_charge";
    let sectionBoxed = false;
    const isBe = (f: SettingField) =>
      this.belgium() && (BE_CONTRACT_KEYS as readonly string[]).includes(f.key);
    let beBoxed = false;
    const out: TemplateResult[] = [];
    let boxed = false;
    let phaseBoxed = false;
    for (const f of fields) {
      if (isBe(f)) {
        if (!beBoxed) {
          beBoxed = true;
          const be = BE_CONTRACT_KEYS.map((k) =>
            fields.find((x) => x.key === k),
          ).filter((x): x is SettingField => !!x && this.visible(x));
          if (be.length) out.push(this.renderBeContract(be));
        }
      } else if (inBox(f)) {
        if (!sectionBoxed) {
          sectionBoxed = true;
          out.push(
            this.renderSectionBox(
              boxSection,
              fields.filter((x) => inBox(x)),
            ),
          );
        }
      } else if (isTarget(f)) {
        if (!targetBoxed && targets.length) {
          targetBoxed = true;
          out.push(this.renderTargetBox(targets));
        }
      } else if (isPhase(f)) {
        if (!phaseBoxed && threePhases && phases.length) {
          phaseBoxed = true;
          out.push(this.renderPhaseBox(phases));
        }
      } else if (!isCurtail(f)) out.push(this.renderField(f));
      else if (!boxed && curtail.length) {
        boxed = true;
        out.push(this.renderCurtailBox(curtail));
      }
    }
    return out;
  }

  /** Power per phase in one box, L1–L3 with import and export side by side (1-12). */
  private renderPhaseBox(fields: SettingField[]): TemplateResult {
    const by = (key: string) => fields.find((f) => f.key === key);
    const pair = fields.some((f) => f.key.endsWith("_export_entity"));
    const cell = (f: SettingField | undefined) => {
      if (!f) return html`<span></span>`;
      const id = `f-${f.key}`;
      return html`<div class="pcell">
        <label class="sr" for=${id}
          >${this.tr(`settings.fields.${f.key}.label`)}</label
        >
        ${this.control(f, id)}
        ${
          this.errors[f.key]
            ? html`<span class="error" role="alert"
                >${this.errorText(f, this.errors[f.key])}</span
              >`
            : nothing
        }
      </div>`;
    };
    return html`<li class="pbox">
      <div class="cbh">
        <b>${this.tr("settings.phase_box")}</b>
        <span>${this.tr("settings.phase_box_sub")}</span>
      </div>
      <div class=${pair ? "pgrid pair" : "pgrid"}>
        <span></span>
        <span class="ph"
          >${this.tr(pair ? "settings.phase_import" : "settings.phase_power")}</span
        >
        ${pair ? html`<span class="ph">${this.tr("settings.phase_export")}</span>` : nothing}
        ${[1, 2, 3].map(
          (n) =>
            html`<b class="pl">L${n}</b>${cell(by(`p1_l${n}_entity`))}${
                pair ? cell(by(`p1_l${n}_export_entity`)) : nothing
              }`,
        )}
      </div>
    </li>`;
  }

  /** The Belgian contract in one box, in the order of the price formula (mock 28-12). */
  private renderBeContract(fields: SettingField[]): TemplateResult {
    return html`<li class="cbox sbox">
      <div class="cbh">
        <b>${this.tr("settings.be.contract")}</b>
      </div>
      <p class="cbd">${this.tr("settings.be.contract_sub")}</p>
      <ul>
        ${fields.map((f) => this.renderField(f))}
      </ul>
    </li>`;
  }

  /** A section of its own in a group without subtabs: title, explanation, its fields, a hint. */
  private renderSectionBox(
    section: string,
    fields: SettingField[],
  ): TemplateResult {
    const hint = this.sectionHint(section);
    return html`<li class="cbox sbox">
      <div class="cbh">
        <b>${this.tr(`settings.sections.${section}`)}</b>
      </div>
      <p class="cbd">${this.tr(`settings.section_sub.${section}`)}</p>
      <ul>
        ${fields.map((f) => this.renderField(f))}
      </ul>
      ${hint ? html`<p class="warnline" role="note">${hint}</p>` : nothing}
    </li>`;
  }

  private sectionHint(section: string): string | null {
    if (section !== "solar_charge") return null;
    const f = this.fieldByKey("solar_start_power");
    const v = f ? Number(this.shown(f)) : NaN;
    const min = this.view?.min_power ?? MIN_POWER_W;
    return solarStartBelowMin(v, min)
      ? this.tr("settings.solar_below_min", { w: min })
      : null;
  }

  /** Grid targets in one box, with the direction next to each number and a warning when crossed. */
  private renderTargetBox(fields: SettingField[]): TemplateResult {
    const value = (key: string) => {
      const f = this.fieldByKey(key);
      return f ? this.shown(f) : null;
    };
    const crossed = targetsCrossed(
      value("target_grid_charge"),
      value("target_grid_deliver"),
    );
    const open = this.tip === "target_grid";
    return html`<li class="cbox tbox">
      <div class="cbh">
        <b>${this.tr("settings.target_box")}</b>
        <button
          type="button"
          class=${open ? "info on" : "info"}
          aria-expanded=${open ? "true" : "false"}
          aria-label=${this.tr("settings.more", {
            label: this.tr("settings.target_box"),
          })}
          @click=${() => (this.tip = open ? null : "target_grid")}
        >
          i
        </button>
      </div>
      <p class="cbd">
        ${this.tr("settings.target_box_sub")}
        ${(() => {
          const s = this.p1Interval();
          return s != null && s > SLOW_P1_S
            ? this.tr("settings.target_slow", {
                s: formatNumber(s, 1, this.locale),
              })
            : this.tr("settings.target_fast");
        })()}
      </p>
      ${
        open
          ? html`<div class="more" role="note">
              <ul class="tmore">
                ${(["t1", "t2", "t3", "t4", "t5"] as const).map(
                  (k) => html`<li>${this.tr(`settings.target_more.${k}`)}</li>`,
                )}
              </ul>
            </div>`
          : nothing
      }
      <ul>
        ${fields.map((f) => this.renderField(f))}
      </ul>
      ${
        crossed
          ? html`<p class="warnline" role="note">
              ${this.tr("settings.target_crossed")}
            </p>`
          : nothing
      }
    </li>`;
  }

  /** How often the P1 meter reports, from the status of its sensor(s). */
  private p1Interval(): number | null {
    for (const key of ["p1_entity", "p1_import_entity", "p1_export_entity"]) {
      const f = this.fieldByKey(key);
      if (f && this.visible(f) && f.status?.interval_s != null)
        return f.status.interval_s;
    }
    return null;
  }

  /** The supplier as typed (so the tariff fields follow the choice before saving). */
  private supplier(): string {
    const f = this.fieldByKey("tariff_supplier");
    return String((f ? this.shown(f) : null) ?? this.view?.supplier ?? "own");
  }

  /** "5 W afname" next to a grid target. */
  private targetDirection(f: SettingField): TemplateResult | typeof nothing {
    if (!(TARGET_KEYS as readonly string[]).includes(f.key)) return nothing;
    const v = Number(this.shown(f));
    if (!Number.isFinite(v)) return nothing;
    const d = gridDirection(v);
    return html`<span class="dir ${d.key}"
      >${this.tr(`settings.target_dir.${d.key}`, { w: d.w })}</span
    >`;
  }

  // OPDRACHT-afknijpen-meerdere-omvormers: the inverters ZEPHYR curtails, edited as a list.
  @state() private invDraft: InverterDraft[] | null = null;
  @state() private invBusy = false;
  @state() private invErrors: Record<string, string> = {};
  @state() private invNote: string | null = null;

  private invList(): InverterDraft[] {
    return (
      this.invDraft ?? toInverterDrafts(this.view?.curtail_inverters ?? [])
    );
  }

  private setInv(i: number, patch: Partial<InverterDraft>): void {
    this.invDraft = this.invList().map((d, j) =>
      j === i ? { ...d, ...patch } : d,
    );
    const keys = Object.keys(patch).map(
      (k) =>
        `${i}.${k === "rated" ? "rated_w" : k === "sw" ? "switch_entity" : k === "min" ? "min_w" : k}`,
    );
    this.invErrors = Object.fromEntries(
      Object.entries(this.invErrors).filter(([k]) => !keys.includes(k)),
    );
    this.invNote = null;
  }

  /** Whether the inverter list differs from what is stored. */
  private invChanged(): boolean {
    return (
      this.invDraft !== null &&
      invertersChanged(
        this.invDraft,
        toInverterDrafts(this.view?.curtail_inverters ?? []),
      )
    );
  }

  /** The one bar's *Save*: the fields first, then the inverter list (which waits while ZEPHYR
   * reloads after the fields). A refused field stops before the list. */
  private async saveAll(fields: boolean, inverters: boolean): Promise<void> {
    if (fields) {
      await this.saveDraft();
      if (Object.keys(this.draft).length) return; // refused: the draft stays
    }
    if (inverters) await this.saveInverters(fields);
  }

  private async saveInverters(afterReload = false): Promise<void> {
    const list = this.invList();
    const errors = inverterErrors(list);
    this.invErrors = errors;
    if (Object.keys(errors).length || !this.houseCall) return;
    this.invBusy = true;
    const call = this.houseCall;
    const message = {
      type: "zephyr/curtail/inverters/update",
      inverters: inverterPayload(
        list,
        switchSupported(this.view?.curtail_inverters ?? []),
      ),
    };
    try {
      // After the fields ZEPHYR reloads: try again while it is not loaded (up to ± 30 s).
      const send = async (
        attempt: number,
      ): Promise<{
        ok: boolean;
        errors?: Record<string, string>;
        reload?: boolean;
      }> => {
        try {
          return (await call(message)) as {
            ok: boolean;
            errors?: Record<string, string>;
            reload?: boolean;
          };
        } catch (err) {
          const code = (err as { code?: string })?.code;
          if (!afterReload || code !== "not_loaded" || attempt >= 15) throw err;
          await new Promise((done) => window.setTimeout(done, 2000));
          return send(attempt + 1);
        }
      };
      const r = await send(0);
      if (!r.ok) {
        this.invErrors = r.errors ?? {};
        return;
      }
      this.invDraft = null;
      this.invNote = this.tr(
        r.reload ? "settings.restarting" : "settings.saved",
      );
      if (r.reload) {
        window.setTimeout(() => void this.reload?.(), 3000);
        window.setTimeout(() => void this.reload?.(), 8000);
      } else void this.reload?.();
    } catch (err) {
      this.invErrors = {
        base: (err as { message?: string })?.message ?? String(err),
      };
    } finally {
      this.invBusy = false;
    }
  }

  private invField(i: number, kind: InverterKind, sw = false): SettingField {
    return {
      key: sw ? `inv.${i}.switch` : `inv.${i}.entity`,
      kind: "entity",
      default: null,
      unit: null,
      min: null,
      max: null,
      step: null,
      options: [],
      device_class: null,
      optional: false,
      reload: true,
      tariff: false,
      domain: kind === "limit" && !sw ? "number" : "switch",
      multiple: false,
      value: null,
      modified: false,
    };
  }

  /** One card per inverter: name, role, kind, entity and rated power. */
  private renderInverter(
    d: InverterDraft,
    i: number,
    role: InverterRole,
    canEdit: boolean,
  ): TemplateResult {
    const off = !canEdit || this.invBusy;
    const f = this.invField(i, d.kind);
    const id = `inv-${i}-entity`;
    const current = d.entity
      ? (this.choices(f).find((c) => c.id === d.entity) ?? {
          id: d.entity,
          name: this.friendlyName(d.entity) ?? d.entity,
        })
      : null;
    const err = (k: string) => this.invErrors[`${i}.${k}`];
    const errLine = (k: string) =>
      err(k)
        ? html`<span class="error" role="alert"
            >${this.tr(`settings.inverters.errors.${err(k)}`)}</span
          >`
        : nothing;
    return html`<div class="ac inv">
      <div class="achead">
        <input
          class="aname"
          type="text"
          aria-label=${this.tr("settings.inverters.name")}
          placeholder=${this.tr("settings.inverters.name_n", { n: i + 1 })}
          .value=${d.name}
          ?disabled=${off}
          @input=${(e: Event) => this.setInv(i, { name: (e.target as HTMLInputElement).value })}
        />
        <span class="role ${role}"
          >${this.tr(`settings.inverters.roles.${role}`)}</span
        >
        ${
          canEdit
            ? html`<button
                type="button"
                class="link"
                ?disabled=${this.invBusy}
                @click=${() => {
                  this.invDraft = this.invList().filter((_, j) => j !== i);
                  this.invErrors = {};
                  this.invNote = null;
                }}
              >
                ${this.tr("aircos.remove")}
              </button>`
            : nothing
        }
      </div>
      <div class="agrid">
        <span class="alabel">${this.tr("settings.inverters.kind")}</span>
        <div
          class="chips"
          role="group"
          aria-label=${this.tr("settings.inverters.kind")}
        >
          ${INVERTER_KINDS.map(
            (k) =>
              html`<button
                type="button"
                class=${d.kind === k ? "chip on" : "chip"}
                aria-pressed=${d.kind === k ? "true" : "false"}
                ?disabled=${off}
                @click=${() =>
                  d.kind !== k &&
                  this.setInv(i, {
                    kind: k,
                    // A number cannot be a switch: the entity starts over.
                    entity:
                      (k === "limit") === (d.kind === "limit") ? d.entity : "",
                  })}
              >
                ${this.tr(`settings.inverters.kinds.${k}`)}
              </button>`,
          )}
        </div>
        <label for=${id}>${this.tr("settings.inverters.entity")}</label>
        <div class="afield">
          <span class="entityrow">
            ${this.picker(
              f,
              id,
              current ? choiceLabel(current) : "",
              off,
              (entityId, raw) => {
                if (entityId) this.setInv(i, { entity: entityId });
                else if (!raw.trim()) this.setInv(i, { entity: "" });
                else
                  this.invErrors = {
                    ...this.invErrors,
                    [`${i}.entity`]: "not_found",
                  };
              },
            )}
          </span>
          ${errLine("entity")}
          <span class="hint"
            >${this.tr(`settings.inverters.kind_hint.${d.kind}`)}</span
          >
        </div>
        ${
          d.kind === "export_limit"
            ? nothing
            : html`<label for=${`inv-${i}-rated`}
                  >${this.tr("settings.inverters.rated")}</label
                >
                <div class="afield">
                  <span class="entityrow">
                    <input
                      id=${`inv-${i}-rated`}
                      class="num"
                      type="text"
                      inputmode="numeric"
                      .value=${d.rated}
                      placeholder=${d.kind === "limit" ? "5000" : this.tr("settings.inverters.rated_optional")}
                      ?disabled=${off}
                      @input=${(e: Event) => this.setInv(i, { rated: (e.target as HTMLInputElement).value })}
                    />
                    <span class="unit">W</span>
                  </span>
                  ${errLine("rated_w")}
                </div>`
        }
        ${d.kind === "limit" && switchSupported(this.view?.curtail_inverters ?? []) ? this.renderInverterSwitch(d, i, off, errLine) : nothing}
      </div>
    </div>`;
  }

  /** OPDRACHT-ui-omvormer-schakelaar-en-minimum: a switch next to the limit, and the power at 0 %. */
  private renderInverterSwitch(
    d: InverterDraft,
    i: number,
    off: boolean,
    errLine: (k: string) => TemplateResult | typeof nothing,
  ): TemplateResult {
    const f = this.invField(i, d.kind, true);
    const id = `inv-${i}-switch`;
    const current = d.sw
      ? (this.choices(f).find((c) => c.id === d.sw) ?? {
          id: d.sw,
          name: this.friendlyName(d.sw) ?? d.sw,
        })
      : null;
    return html`<label for=${id}>${this.tr("settings.inverters.switch")}</label>
      <div class="afield">
        <span class="entityrow">
          ${this.picker(
            f,
            id,
            current ? choiceLabel(current) : "",
            off,
            (entityId, raw) => {
              if (entityId) this.setInv(i, { sw: entityId });
              else if (!raw.trim()) this.setInv(i, { sw: "", min: "" });
              else
                this.invErrors = {
                  ...this.invErrors,
                  [`${i}.switch_entity`]: "not_found",
                };
            },
          )}
        </span>
        ${errLine("switch_entity")}
        <span class="hint">${this.tr("settings.inverters.switch_hint")}</span>
      </div>
      ${
        d.sw
          ? html`<label for=${`inv-${i}-min`}
                >${this.tr("settings.inverters.min")}</label
              >
              <div class="afield">
                <span class="entityrow">
                  <input
                    id=${`inv-${i}-min`}
                    class="num"
                    type="text"
                    inputmode="numeric"
                    .value=${d.min}
                    placeholder="0"
                    ?disabled=${off}
                    @input=${(e: Event) => this.setInv(i, { min: (e.target as HTMLInputElement).value })}
                  />
                  <span class="unit">W</span>
                </span>
                ${errLine("min_w")}
                <span class="hint"
                  >${this.tr("settings.inverters.min_hint")}</span
                >
              </div>`
          : nothing
      }`;
  }

  /** Instellingen → Planner → Afknijpen: the sets' own panels, the inverter list and *Omvormers mogen uit*. */
  private renderCurtailBox(fields: SettingField[]): TemplateResult {
    const canEdit = !!this.view?.can_edit;
    const list = this.invList();
    const roles = inverterRoles(list);
    const sets = this.sets?.sets ?? [];
    const count = [
      sets.length
        ? this.tr(
            sets.length === 1
              ? "settings.inverters.count_set"
              : "settings.inverters.count_sets",
            { n: sets.length },
          )
        : "",
      this.tr(
        list.length === 1
          ? "settings.inverters.count_one"
          : "settings.inverters.count",
        { n: list.length },
      ),
    ]
      .filter(Boolean)
      .join(" · ");
    return html`<li class="cbox">
      <div class="cbh">
        <b>${this.tr("settings.inverters.title")}</b>
        <span>${count}</span>
      </div>
      <p class="cbd">${this.tr("settings.inverters.how")}</p>
      <div class="aircos invs">
        ${(sets.length
          ? sets.map((s) => setLabel(s, this.uiLang))
          : [null]
        ).map(
          (name) =>
            html`<div class="ac inv fixed">
              <div class="achead">
                <b class="fixname"
                  >${this.tr("settings.inverters.set_panels", {
                    set: name ?? this.tr("settings.inverters.set"),
                  })}</b
                >
                <span class="role set"
                  >${this.tr("settings.inverters.roles.set")}</span
                >
              </div>
              <span class="hint"
                >${this.tr("settings.inverters.set_hint")}</span
              >
            </div>`,
        )}
        ${list.map((d, i) => this.renderInverter(d, i, roles[i], canEdit))}
        ${
          canEdit
            ? html`<button
                type="button"
                class="addac"
                ?disabled=${this.invBusy}
                @click=${() => (this.invDraft = [...list, newInverter()])}
              >
                + ${this.tr("settings.inverters.add")}
              </button>`
            : nothing
        }
        ${this.invErrors.base ? html`<p class="error" role="alert">${this.invErrors.base}</p>` : nothing}
        ${this.invNote ? html`<p class="note" role="status">${this.invNote}</p>` : nothing}
      </div>
      <ul>
        ${fields.map((f) => this.renderField(f))}
      </ul>
    </li>`;
  }

  private renderField(f: SettingField): TemplateResult {
    const open = this.tip === f.key;
    const id = `f-${f.key}`;
    if (!this.visible(f)) return html``;
    return html`<li class=${f.active === false ? "inactive" : ""}>
        <div class="text">
          <div class="labelrow">
            <label for=${id}>${this.label(f.key)}</label>
            <button
              type="button"
              class=${open ? "info on" : "info"}
              aria-expanded=${open ? "true" : "false"}
              aria-label=${this.tr("settings.more", { label: this.label(f.key) })}
              @click=${() => (this.tip = open ? null : f.key)}
            >
              i
            </button>
            ${f.key in this.draft ? html`<span class="pending">${this.tr("settings.not_saved")}</span>` : nothing}
            ${this.saved === f.key ? html`<span class="saved" role="status">${this.tr("settings.saved")}</span>` : nothing}
          </div>
          <span class="help">${this.tr(this.textKey(f.key, "help"))}</span>
          ${
            open
              ? html`<div class="more" role="note">
                  ${this.tr(this.textKey(f.key, "more"), {
                    in_use:
                      f.in_use === undefined || f.in_use === null
                        ? "–"
                        : this.display(f, f.in_use),
                  })}
                </div>`
              : nothing
          }
          ${this.meta(f)} ${this.tariffSource(f)} ${this.autoLine(f)}
          ${this.curtailLine(f)} ${this.preferredOverruled(f)}
          ${this.gridImportTip(f)} ${this.breakerList(f)} ${this.p1Notice(f)}
          ${this.houseTempHint(f)}
          ${
            f.key === "solar_energy_entities" &&
            this.view?.solar_from_sets &&
            !(this.shown(f) as string[] | null)?.length
              ? html`<span class="src"
                  >${this.tr("settings.solar_from_sets")}</span
                >`
              : nothing
          }
          ${this.bonusNoExport(f)} ${this.tariffOptions(f)}
          ${this.errors[f.key] ? html`<span class="error" role="alert">${this.errorText(f, this.errors[f.key])}</span>` : nothing}
        </div>
        <div class="control">
          ${(f.key === "price_entity" && this.sourceList() && !this.otherSource) || (f.key === "price_forecast_source" && this.loadForecastSources) ? nothing : this.control(f, id)}${this.targetDirection(f)}
        </div>
      </li>
      ${f.key === "price_entity" ? this.renderSources(f) : nothing}
      ${f.key === "price_forecast_source" ? this.renderForecastSources(f) : nothing}
      ${f.key === "solar_correction" ? this.renderSolarPreview(f) : nothing}`;
  }

  /** Under *Zonneverwachting corrigeren*: what the correction changes, from ``zephyr/solar_forecast``. */
  private renderSolarPreview(f: SettingField): TemplateResult | typeof nothing {
    const v = this.solarForecast;
    if (!v) return nothing;
    const k = (x: number) => kwh(x, this.locale, 1);
    const on = this.shown(f) === true;
    const today = [...v.days].reverse().find((d) => d.forecast_kwh != null);
    const q = v.quality;
    const helps = correctionHelps(q);
    return html`<li class="sfprev">
      <b>${this.tr("settings.sf_prev_title")}</b>
      ${
        !v.model
          ? html`<span class="muted"
              >${this.tr("settings.sf_prev_learning")}</span
            >`
          : html`
              ${
                today &&
                today.corrected_kwh != null &&
                today.forecast_kwh != null
                  ? html`<div class="sfrow">
                      <span>${this.tr("settings.sf_prev_today")}</span>
                      <span class="num"
                        >${k(today.forecast_kwh)} →
                        <b class=${on ? "useit" : ""}
                          >${k(today.corrected_kwh)}</b
                        ></span
                      >
                    </div>`
                  : nothing
              }
              ${
                q
                  ? html`<div class="sfrow">
                      <span
                        >${this.tr("settings.sf_prev_error", { n: q.raw.days })}</span
                      >
                      <span class="num"
                        >${k(q.raw.mean_error_kwh)} →
                        <b
                          class=${helps ? "good" : helps === false ? "bad" : ""}
                          >${k(q.corrected.mean_error_kwh)}</b
                        ></span
                      >
                    </div>`
                  : nothing
              }
              <span class="muted small"
                >${this.tr(on ? "settings.sf_prev_on" : "settings.sf_prev_off")}
                <a
                  href="#"
                  @click=${(e: Event) => {
                    e.preventDefault();
                    this.dispatchEvent(
                      new CustomEvent("zephyr-open-diagnostics", {
                        bubbles: true,
                        composed: true,
                      }),
                    );
                  }}
                  >${this.tr("settings.sf_prev_more")}</a
                ></span
              >
            `
      }
    </li>`;
  }

  private sourceList(): PriceSourcesView | null {
    return typeof this.sources === "object" && this.sources?.candidates.length
      ? this.sources
      : null;
  }

  private async fetchSources(): Promise<void> {
    if (!this.loadPriceSources || this.sources !== null) return;
    this.sources = "loading";
    try {
      const v = await this.loadPriceSources();
      this.sources = v;
      const f = this.fieldByKey("price_entity");
      // Nothing chosen yet: the recommended source is pre-selected; it is saved only by the user.
      if (f && !v.current && v.recommended && !(f.key in this.draft))
        this.draft = { ...this.draft, [f.key]: v.recommended };
    } catch {
      this.sources = "error";
    }
  }

  /** Instellingen → Bronnen → Prijzen: the price sources found in HA as a choice (OPDRACHT-ui-prijsbron). */
  private renderSources(f: SettingField): TemplateResult | typeof nothing {
    if (!this.loadPriceSources) return nothing;
    if (this.sources === null) void this.fetchSources();
    if (this.sources === "loading")
      return html`<li class="srcwide">
        <span class="muted">${this.tr("settings.src_loading")}</span>
      </li>`;
    const v = this.sourceList();
    if (!v) return nothing;
    const chosen = String(this.shown(f) ?? "");
    const current = v.candidates.find((c) => c.entity === v.current);
    const notBare =
      current &&
      current.readable &&
      !current.converts &&
      current.status !== "bare" &&
      current.status !== "unknown";
    // OPDRACHT-ui-prijsbron-met-btw-doodlopend §3: nothing can be chosen.
    const noneToPick = !v.candidates.some((c) => sourceLabel(c).pick);
    const rec = v.candidates.find((c) => c.entity === v.recommended);
    // Collapsed after a choice: only the chosen source with "Wijzigen" (03-12).
    const picked = v.candidates.find((c) => c.entity === chosen);
    const open =
      this.sourcesOpen ||
      this.otherSource ||
      !picked ||
      notBare ||
      (!v.current && !this.sourcePicked);
    const shownList = open ? v.candidates : [picked];
    const replaced = f.status?.replaced;
    const allIn = this.fieldByKey("price_all_in");
    return html`<li class="srcwide">
      ${
        replaced
          ? html`<p class="warnline" role="alert">
              ${
                replaced.to
                  ? this.tr("settings.src_replaced", {
                      from: replaced.from ?? "",
                      to: replaced.to,
                    })
                  : this.tr("settings.src_replaced_none", {
                      from: replaced.from ?? "",
                    })
              }
              <button class="linkbtn" @click=${() => (this.sourcesOpen = true)}>
                ${this.tr("settings.src_choose_other")}
              </button>
            </p>`
          : nothing
      }
      ${
        notBare
          ? html`<div class="warnline">
              ${this.tr("settings.src_not_bare", { label: this.tr(`settings.src.${sourceLabel(current).key}`) })}
              ${
                rec && rec.entity !== v.current
                  ? html`<button
                      class="linkbtn"
                      @click=${() => this.change(f, rec.entity)}
                    >
                      ${this.tr("settings.src_use", { name: rec.integration ?? rec.name })}
                    </button>`
                  : nothing
              }
              <details class="srchow">
                <summary>${this.tr("settings.src_bare_how")}</summary>
                <p>${this.tr("settings.src_bare_steps")}</p>
              </details>
              ${
                allIn && !this.shown(allIn) && current.status === "markup"
                  ? html`<span class="muted small"
                      >${this.tr("settings.src_or_all_in")}</span
                    >`
                  : nothing
              }
            </div>`
          : nothing
      }
      <div class="srclist" role="radiogroup" aria-label=${this.label(f.key)}>
        ${shownList.map((c) => {
          const l = sourceLabel(c);
          const on = c.entity === chosen && !this.otherSource;
          return html`<button
              type="button"
              role="radio"
              aria-checked=${on ? "true" : "false"}
              class=${`psrc ${on ? "on" : ""} ${l.pick ? "" : "off"}`}
              ?disabled=${!l.pick || this.reloading}
              @click=${() => {
                this.otherSource = false;
                this.sourcesOpen = false;
                this.sourcePicked = true;
                this.change(f, c.entity);
              }}
            >
              <i class="radio"></i>
              <span class="sname"
                >${c.integration ?? c.name}<small>${c.entity}</small></span
              >
              <span class="chips">
                ${c.entity === v.recommended ? html`<span class="chip rec">${this.tr("settings.src_recommended")}</span>` : nothing}
                <span class=${`chip ${l.tone}`}
                  >${this.tr(`settings.src.${l.key}`)}</span
                >
                ${
                  l.key === "bare" && c.resolution_minutes
                    ? html`<span class="chip muted"
                        >${this.tr(c.resolution_minutes === 15 ? "settings.src_quarter" : "settings.src_hour")}</span
                      >`
                    : nothing
                }
              </span>
            </button>
            ${
              (c.reason === "supplier_all_in" ||
                c.reason === "supplier_no_price") &&
              open
                ? html`<p class="muted small srcwhy">
                    ${this.tr(`settings.errors.${c.reason}`)}
                  </p>`
                : nothing
            }
            ${
              // OPDRACHT-ui-prijsbron-met-btw-doodlopend §1: why a market source is grey, also
              // before anything is chosen (the block above only shows for the current source).
              open && !l.pick && c.readable && c.entity !== v.current
                ? html`<div class="muted small srcwhy">
                    ${this.tr("settings.src_why_grey", { label: this.tr(`settings.src.${l.key}`) })}
                    <details class="srchow">
                      <summary>${this.tr("settings.src_bare_how")}</summary>
                      <p>${this.tr("settings.src_bare_steps")}</p>
                    </details>
                  </div>`
                : nothing
            }`;
        })}
        ${
          open && noneToPick
            ? html`<p class="warnline srcwhy">
                ${this.tr("settings.src_none_bare")}
              </p>`
            : nothing
        }
        ${
          open
            ? html`<button
                type="button"
                role="radio"
                aria-checked=${this.otherSource ? "true" : "false"}
                class=${`psrc ${this.otherSource ? "on" : ""}`}
                @click=${() => (this.otherSource = true)}
              >
                <i class="radio"></i>
                <span class="sname">${this.tr("settings.src_other")}</span>
              </button>`
            : html`<button
                type="button"
                class="linkbtn srcchange"
                @click=${() => (this.sourcesOpen = true)}
              >
                ${this.tr("settings.src_change", { n: v.candidates.length })}
              </button>`
        }
      </div>
      ${
        v.candidates.some(
          (c) =>
            c.readable && c.resolution_minutes === 60 && c.entity === chosen,
        )
          ? html`<span class="muted small"
              >${this.tr("settings.src_hour_tip")}</span
            >`
          : nothing
      }
    </li>`;
  }

  /** Instellingen → Bronnen → Prijzen: where the price forecast comes from, as a list (like the price sensor). */
  private renderForecastSources(
    f: SettingField,
  ): TemplateResult | typeof nothing {
    if (!this.loadForecastSources) return nothing;
    if (this.fcSources === null) {
      this.fcSources = "loading";
      void this.loadForecastSources()
        .then((v) => (this.fcSources = v))
        .catch(() => (this.fcSources = "error"));
    }
    if (this.fcSources === "loading")
      return html`<li class="srcwide">
        <span class="muted">${this.tr("settings.src_loading")}</span>
      </li>`;
    const v = typeof this.fcSources === "object" ? this.fcSources : null;
    if (!v) return nothing;
    const ent = this.fieldByKey("price_forecast_entity");
    const source = String(this.shown(f) ?? v.source ?? "off");
    const entity = String((ent && this.shown(ent)) ?? v.entity ?? "");
    const on = (c: ForecastCandidate) => forecastChosen(c, source, entity);
    const pick = (c: ForecastCandidate | null) => {
      const w = forecastPick(c);
      this.change(f, w.price_forecast_source);
      if (ent && w.price_forecast_entity)
        this.change(ent, w.price_forecast_entity);
    };
    const nf = (x: number) =>
      numberFormat(this.locale, {
        minimumFractionDigits: 3,
        maximumFractionDigits: 3,
      }).format(x);
    const sensors = v.candidates.some((c) => c.source === "sensor");
    const chosen = v.candidates.find(on);
    // Collapsed to the chosen source with "Andere bron kiezen", as for the price sensor.
    const open = this.fcOpen || (!chosen && source !== "off");
    const shownList = open ? v.candidates : chosen ? [chosen] : [];
    // The saved sensor is no candidate (no forecast in it): say so above the list.
    const unusable =
      !chosen && source === "sensor" && entity
        ? html`<p class="note">
            ${this.tr("settings.fc_current_unusable", { entity })}
          </p>`
        : nothing;
    return html`<li class="srcwide">
      ${unusable}
      <div class="srclist" role="radiogroup" aria-label=${this.label(f.key)}>
        ${shownList.map((c) => {
          const sel = on(c);
          return html`<button
              type="button"
              role="radio"
              aria-checked=${sel ? "true" : "false"}
              class=${`psrc ${sel ? "on" : ""} ${c.available === false ? "off" : ""}`}
              ?disabled=${c.available === false || this.reloading}
              @click=${() => {
                this.fcOpen = false;
                pick(c);
              }}
            >
              <i class="radio"></i>
              <span class="sname"
                >${c.name}${
                  c.url
                    ? html` <a
                        href=${c.url}
                        target="_blank"
                        rel="noreferrer"
                        @click=${(e: Event) => e.stopPropagation()}
                        >↗</a
                      >`
                    : nothing
                }<small
                  >${this.tr(
                    ...forecastStatus(c),
                  )}${c.entity ? html` · ${c.entity}` : nothing}</small
                ></span
              >
              <span class="chips">
                ${c.best ? html`<span class="chip rec">${this.tr("settings.fc_best")}</span>` : nothing}
                ${
                  c.mean_error != null
                    ? html`<span class="chip muted"
                        >${this.tr("settings.fc_error_mean", { e: nf(c.mean_error) })}</span
                      >`
                    : nothing
                }
              </span>
            </button>
            ${
              c.source === "epex" && sel
                ? html`<p class="muted small srcwhy">
                    ${this.tr("settings.fc_epex_note")}
                  </p>`
                : nothing
            }`;
        })}
        ${
          open || source === "off"
            ? html`<button
                type="button"
                role="radio"
                aria-checked=${source === "off" ? "true" : "false"}
                class=${`psrc ${source === "off" ? "on" : ""}`}
                ?disabled=${this.reloading}
                @click=${() => {
                  this.fcOpen = false;
                  pick(null);
                }}
              >
                <i class="radio"></i>
                <span class="sname">${this.tr("settings.fc_off")}</span>
              </button>`
            : nothing
        }
        ${
          open
            ? nothing
            : html`<button
                type="button"
                class="linkbtn srcchange"
                @click=${() => (this.fcOpen = true)}
              >
                ${this.tr("settings.src_change", { n: v.candidates.length })}
              </button>`
        }
      </div>
      ${
        sensors
          ? nothing
          : html`<span class="muted small"
              >${this.tr("settings.fc_none_found")}</span
            >`
      }
    </li>`;
  }

  /**
   * Under *P1-meting*: the sensor only reports a change (nothing is switched automatically). Only
   * with one sensor: the advice is the two DSMR sensors; with those chosen it is followed already.
   */
  private p1Notice(f: SettingField): TemplateResult | typeof nothing {
    if (
      f.key !== "p1_source" ||
      !this.view?.p1_reports_on_change_only ||
      this.shown(f) !== "single"
    )
      return nothing;
    return html`<span class="warnline" role="note"
      >${this.tr("settings.p1_on_change")}</span
    >`;
  }

  /** OPDRACHT-ui-gedeelde-automaat: under *Groep van de sets*, the consumers on the same breaker. */
  private breakerList(f: SettingField): TemplateResult | typeof nothing {
    if (f.key !== "group_fuse") return nothing;
    const on = (this.view?.aircos ?? []).filter((a) => a.sets_breaker);
    if (!on.length) return nothing;
    const groupIndex = (this.view?.groups ?? []).findIndex(
      (g) => g.key === "corrections",
    );
    const empty = f.value === null || f.value === "" || f.value === undefined;
    return html`<span class="tip on"
        >${this.tr("settings.breaker_also")}
        ${on.map(
          (a, k) =>
            html`${k ? ", " : ""}<button
                type="button"
                class="linkish"
                @click=${() => {
                  if (groupIndex >= 0) this.group = groupIndex;
                }}
              >
                ${a.name}
              </button>
              (${this.tr(`aircos.sets_breaker_${a.sets_breaker}`)})`,
        )}</span
      >
      ${
        empty
          ? html`<span class="warnline" role="note"
              >${this.tr("settings.breaker_needs_fuse")}</span
            >`
          : nothing
      }`;
  }

  /** Under *Maximale netafname*: recommended with a charge point (blue when ZEPHYR knows one). */
  private gridImportTip(f: SettingField): TemplateResult | typeof nothing {
    if (f.key !== "max_grid_import") return nothing;
    const ev = (this.view?.house ?? []).some((d) => d.kind === "ev");
    return html`<span class=${ev ? "tip on" : "tip"}
      >${this.tr("settings.grid_import_tip")}</span
    >`;
  }

  /** IDEE-huis-op-buitentemperatuur: a consumer with its own line does not count twice. */
  private houseTempHint(f: SettingField): TemplateResult | typeof nothing {
    if (f.key !== "house_temperature") return nothing;
    // Only a consumer that may run from the battery is in the house use; one that may not is outside it already.
    const own = (this.view?.aircos ?? []).filter(
      (a) => a.temperature && !a.not_from_battery,
    );
    if (!own.length) return nothing;
    return html`<span class="src"
      >${this.tr(
        own.some((a) => a.kind === "heat_pump")
          ? "settings.house_temp_own_line"
          : "settings.house_temp_own_line_other",
      )}</span
    >`;
  }

  /** "Automatisch: 2 400 W (3 × 800 W, zoals de sets melden)", or a hint when the own value is higher. */
  private autoLine(f: SettingField): TemplateResult | typeof nothing {
    if (typeof f.auto_value !== "number") return nothing;
    const auto = f.auto_value;
    if (f.key === "main_fuse") {
      // Empty = by the connection (1 × 35 A, 3 × 25 A).
      const v = this.shown(f);
      if (v !== null && v !== undefined && v !== "") return nothing;
      const phases = this.fieldByKey("grid_phases");
      const three = phases ? String(this.shown(phases)) === "3" : false;
      // The number goes with the phases as shown, also before saving (OPDRACHT-ui-hoofdzekering-automatisch).
      return html`<span class="src"
        >${this.tr(three ? "settings.auto_fuse_3" : "settings.auto_fuse_1", {
          a: formatNumber(autoMainFuse(three, f), 1, this.locale),
        })}</span
      >`;
    }
    if (f.key === "group_fuse") {
      // More than one set: 16 A when empty (M7c §6, 0.8.224).
      const v = this.shown(f);
      if (v !== null && v !== undefined && v !== "") return nothing;
      return html`<span class="src"
        >${this.tr("settings.auto_group_fuse", {
          a: formatNumber(auto, 1, this.locale),
        })}</span
      >`;
    }
    // The lines below are about watts (set limits, smallest power); other units only get "terug naar".
    if (f.unit !== "W") return nothing;
    const w = (v: number) => `${formatNumber(v, 1, this.locale)} W`;
    const v = this.shown(f);
    const own = v !== null && v !== undefined && v !== "";
    const warn = own ? wattWarning(f, Number(v)) : null;
    if (warn) {
      // A set that keeps its own lower limit (from HEMS or another controller): raise it here.
      const raise =
        f.key === "max_charge_power" && warn.key === "settings.auto_above"
          ? raisableSets(this.sets?.sets ?? [], this.uiLang)
          : [];
      return html`<span class="warnline" role="note"
          >${this.tr(warn.key, { w: w(warn.w) })}${
            raise.length
              ? ` ${this.tr(raise.length === 1 ? "settings.raise_own_one" : "settings.raise_own_many", { set: raise[0].label, w: w(raise[0].from) })}`
              : ""
          }</span
        >${
          raise.length
            ? html`<zephyr-raise-limit
                .sets=${raise}
                .uiLang=${this.uiLang}
                .locale=${this.locale}
                ?shadow=${this.shadow}
                .raise=${this.raiseCharge}
              ></zephyr-raise-limit>`
            : nothing
        }`;
    }
    const parts = f.auto_parts ?? [];
    const same = parts.length > 1 && parts.every((p) => p === parts[0]);
    const build =
      parts.length > 1
        ? same
          ? `${parts.length} × ${w(parts[0])}`
          : parts.map(w).join(" + ")
        : null;
    return html`<span class="src"
      >${this.tr(
        own
          ? "settings.auto_own"
          : build
            ? "settings.auto_sets"
            : "settings.auto_set",
        { w: w(auto), build: build ?? "" },
      )}</span
    >`;
  }

  /** OPDRACHT-ui-opslag-niet-gepubliceerd: tariff fields the saved supplier does not publish and the user left empty. */
  private unpublished(): SettingField[] {
    if (this.supplier() !== this.view?.supplier) return [];
    return (this.view?.groups ?? [])
      .flatMap((g) => g.fields)
      .filter(
        (f) =>
          f.tariff &&
          f.table &&
          f.table.value === null &&
          (f.in_use === null || f.in_use === undefined),
      );
  }

  /** OPDRACHT-zonnebonus-geen-accu-export: no battery export inside the bonus window. */
  private bonusNoExport(f: SettingField): TemplateResult | typeof nothing {
    if (f.key !== "tariff_supplier") return nothing;
    const window = bonusNoExportWindow(this.view, new Date().getMonth());
    return html`${this.bonusUseLine()}${
      window
        ? html`<span class="src"
            >${this.tr("settings.bonus_no_export", { window })}</span
          >`
        : nothing
    }`;
  }

  /** Core 0.16: a box per option of the saved supplier (off by default), applied live. Only
   * for the saved supplier: a newly picked one shows its options after saving. */
  private tariffOptions(f: SettingField): TemplateResult | typeof nothing {
    if (f.key !== "tariff_supplier") return nothing;
    const o = this.view?.tariff_options;
    if (!o?.available.length || this.supplier() !== this.view?.supplier)
      return nothing;
    return html`<div class="topts">
      ${o.available.map((opt) => {
        const on = o.on.includes(opt.id);
        return html`<label class="topt">
          <input
            type="checkbox"
            .checked=${on}
            ?disabled=${this.optionBusy}
            @change=${(e: Event) =>
              void this.setTariffOption(
                opt.id,
                (e.target as HTMLInputElement).checked,
              )}
          />
          <span>
            <b>${opt.label}</b>
            ${opt.description ? html`<small>${opt.description}</small>` : nothing}
            ${
              opt.source
                ? html`<small class="muted"
                    ><a href=${opt.source} target="_blank" rel="noreferrer"
                      >${this.tr("settings.tariff_option_source")}</a
                    >${
                      opt.checked
                        ? ` · ${this.tr("settings.tariff_option_checked", {
                            date: dateFormat(this.locale).format(
                              new Date(opt.checked),
                            ),
                          })}`
                        : ""
                    }</small
                  >`
                : nothing
            }
          </span>
        </label>`;
      })}
      ${this.optionError ? html`<span class="warnline" role="alert">${this.tr("settings.tariff_option_failed")}</span>` : nothing}
    </div>`;
  }

  @state() private optionBusy = false;
  @state() private optionError = false;

  private async setTariffOption(id: string, on: boolean): Promise<void> {
    const cur = this.view?.tariff_options;
    if (!cur || !this.houseCall || !this.view) return;
    const next = on
      ? [...new Set([...cur.on, id])]
      : cur.on.filter((x) => x !== id);
    this.optionBusy = true;
    this.optionError = false;
    try {
      const r = (await this.houseCall({
        type: "zephyr/tariffs/options",
        options: next,
      })) as {
        ok?: boolean;
        tariff_options?: { available: TariffOption[]; on: string[] };
      };
      if (r?.ok && r.tariff_options)
        this.view = { ...this.view, tariff_options: r.tariff_options };
      else this.optionError = true;
    } catch {
      this.optionError = true;
    } finally {
      this.optionBusy = false;
    }
  }

  /** Core 0.15: how far the yearly bonus cap is, or that a home battery rules the bonus out. */
  private bonusUseLine(): TemplateResult | typeof nothing {
    const b = bonusStatus(this.view);
    if (!b) return nothing;
    if (b.household_battery_excluded)
      return html`<span class="src warn"
        >${this.tr("settings.bonus_household", { supplier: this.supplierName() })}</span
      >`;
    const use = bonusUse(b);
    if (!use) return nothing;
    const nf = (v: number, d: number) =>
      numberFormat(this.locale, {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      }).format(v);
    const amount = (v: number) =>
      use.unit === "eur" ? `€ ${nf(v, 2)}` : `${nf(v, 0)} kWh`;
    const period = this.tr(
      b.year === "delivery_year"
        ? "settings.bonus_contract_year"
        : "settings.bonus_calendar_year",
    );
    return html`<span class=${use.full ? "src warn" : "src"}
      >${this.tr(use.full ? "settings.bonus_full" : "settings.bonus_use", {
        period,
        used: amount(Math.min(use.used, use.cap)),
        cap: amount(use.cap),
      })}</span
    >`;
  }

  private supplierName(): string {
    return (
      this.fieldByKey("tariff_supplier")?.choices?.find(
        (c) => c.value === this.view?.supplier,
      )?.label ??
      this.view?.supplier ??
      ""
    );
  }

  /** Under a tariff field: where the amount comes from (OPDRACHT-ui-tarieven-tabel). */
  private tariffSource(f: SettingField): TemplateResult | typeof nothing {
    if (!f.tariff || !f.table) return nothing;
    // The table lines belong to the saved supplier: not after switching away in the form.
    if (this.supplier() !== this.view?.supplier) return nothing;
    const t = f.table;
    const own = !fromTable(f, this.shownTariff(f)) && f.in_use !== null;
    const supplier =
      this.fieldByKey("tariff_supplier")?.choices?.find(
        (c) => c.value === this.view?.supplier,
      )?.label ??
      this.view?.supplier ??
      "";
    if (t.value === null && (f.in_use === null || f.in_use === undefined))
      return html`<span class="src"
          >${this.tr("settings.table_unpublished", { supplier })}</span
        >
        <span class="warnline" role="note"
          >${this.tr(missingKey(f.key), { supplier })}</span
        >`;
    const parts: string[] = [];
    parts.push(this.tr(own ? "settings.table_own" : "settings.table_from"));
    if (t.source)
      parts.push(this.tr("settings.table_source", { source: t.source }));
    if (t.checked)
      parts.push(
        this.tr("settings.table_checked", {
          date: dateFormat(this.locale, {
            dateStyle: "short",
          }).format(new Date(`${t.checked.slice(0, 10)}T12:00:00`)),
        }),
      );
    if (t.value !== null && (own || t.incl_vat))
      parts.push(
        this.tr(
          t.incl_vat ? "settings.table_published" : "settings.table_value",
          {
            value: this.display(f, t.value),
          },
        ),
      );
    return html`<span class=${own ? "src" : "src tab"}
      >${parts.join(" · ")}</span
    >`;
  }

  @state() private domainErrors: Record<string, string> = {};

  private errorText(f: SettingField, code: string): string {
    if (code === "entity_domain")
      return this.tr("settings.errors.entity_domain", {
        domain: this.domainErrors[f.key] ?? f.domain,
      });
    if (code === "out_of_range" && f.min !== null && f.max !== null)
      return this.tr("settings.errors.range", {
        min: formatNumber(f.min, f.step, this.locale),
        max: formatNumber(f.max, f.step, this.locale),
        unit: f.unit ? ` ${f.unit}` : "",
      });
    return this.tr(`settings.errors.${code}`);
  }

  /**
   * Where "back" goes for an own value (6-12, no more dot and "standard: empty"): the table, the
   * automatic value, the standard, or empty. Null for a field you always fill in yourself (an amount
   * without standard, table or automatic value): there is nothing to go back to.
   */
  private returnTo(f: SettingField): string | null {
    // Choosing a supplier, country, region or grid area is a choice, not an own value.
    if (f.key.startsWith("tariff_") && f.kind === "select") return null;
    if (f.table?.value != null)
      return this.tr("settings.back_table", {
        value: formatNumber(f.table.value, f.step, this.locale),
      });
    if (f.auto_value != null)
      return this.tr("settings.back_auto", {
        value: this.display(f, f.auto_value),
      });
    if (f.default != null && !(Array.isArray(f.default) && !f.default.length))
      return this.tr("settings.back_default", {
        value: this.display(f, f.default),
      });
    return null;
  }

  /** An own value: changed, not equal to what ZEPHYR would use itself, and something to go back to. */
  private isOwn(f: SettingField): boolean {
    if (!this.isModified(f) || this.returnTo(f) === null) return false;
    const v = this.shown(f);
    if (f.table?.value != null && sameValue(Number(v), f.table.value))
      return false;
    if (f.auto_value != null && sameValue(Number(v), f.auto_value))
      return false;
    return true;
  }

  private display(f: SettingField, value: unknown): string {
    if (
      value === null ||
      value === undefined ||
      value === "" ||
      (Array.isArray(value) && !value.length)
    )
      return this.tr("settings.none");
    if (f.kind === "bool")
      return this.tr(value ? "settings.yes" : "settings.no");
    if (f.kind === "number" && CENT_KEYS.includes(f.key))
      return `${this.cents(Number(value))} ct`;
    if (f.kind === "number")
      return `${formatNumber(Number(value), f.step, this.locale)}${f.unit ? ` ${f.unit}` : ""}`;
    if (f.kind === "date")
      return dateFormat(this.locale, {
        day: "numeric",
        month: "long",
        year: "numeric",
      }).format(new Date(`${String(value)}T12:00:00`));
    if (f.kind === "select") {
      if (f.key === "tariff_supplier")
        return (
          f.choices?.find((c) => c.value === value)?.label ??
          this.tr("settings.own")
        );
      if (Array.isArray(value))
        return (value as string[])
          .map((v) => this.tr(`settings.options.${v}`))
          .join(", ");
      return this.optionText(f, String(value));
    }
    const ids = Array.isArray(value) ? (value as string[]) : [String(value)];
    return ids.map((e) => this.friendlyName(e) ?? e).join(", ");
  }

  /** Text of one option of a list; the preferred set by its number and product (OPDRACHT-ui-voorkeursset). */
  private optionText(f: SettingField, value: string): string {
    if (f.key === "preferred_set") {
      if (!value) return this.tr("settings.preferred_none");
      const set = this.sets?.sets.find((x) => String(x.number) === value);
      const label = this.tr("sets.set", { n: value });
      const own = (set?.name ?? "").trim();
      return set ? `${own || label} · ${set.model}` : label;
    }
    return this.tr(`settings.options.${value}`);
  }

  /**
   * Under "equal power" and "all sets active": when on with a preferred set, that option wins
   * (OPDRACHT-ui-voorkeursset §2).
   */
  private preferredOverruled(f: SettingField): TemplateResult | typeof nothing {
    const pref = this.fieldByKey("preferred_set");
    if (
      !overrulesPreferred(f.key, pref ? this.shown(pref) : null, this.shown(f))
    )
      return nothing;
    return html`<span class="meta warnline"
      >${this.tr("settings.preferred_overruled")}</span
    >`;
  }

  private meta(f: SettingField): TemplateResult | typeof nothing {
    const parts: string[] = [];
    const own = this.isOwn(f);
    const st = f.status;
    if (st) {
      if (st.state === "error")
        parts.push(this.tr(`settings.status.${st.reason ?? "unavailable"}`));
      else if (st.state === "unset")
        parts.push(this.tr("settings.status.unset"));
      else if (st.state === "missing")
        parts.push(
          this.tr("settings.status.missing", {
            entities: (st.entities ?? []).join(", "),
          }),
        );
      else if (st.state === "unavailable")
        parts.push(this.tr("settings.status.unavailable"));
      else if (st.mode !== undefined)
        parts.push(
          st.action
            ? this.tr("settings.status.climate", {
                mode: this.tr(`settings.options.${st.mode}`),
                action: this.tr(`settings.actions.${st.action}`),
              })
            : this.tr(`settings.options.${st.mode}`),
        );
      else if (st.no_step) parts.push(this.tr("settings.status.no_step"));
      else if (st.step_interval_s != null && st.step_kwh != null)
        parts.push(
          this.tr("settings.status.steps", {
            every: stepInterval(st.step_interval_s, this.locale),
            kwh: formatNumber(st.step_kwh, 0.01, this.locale),
          }),
        );
      else if (st.interval_s != null)
        parts.push(
          this.tr("settings.status.interval", {
            s: formatNumber(st.interval_s, 0.1, this.locale),
          }),
        );
      else if (st.price_slots != null)
        parts.push(this.tr("settings.status.slots", { n: st.price_slots }));
      else parts.push(this.tr("settings.status.ok"));
    }
    const canReset =
      own &&
      this.editable &&
      !(f.key in this.draft && this.draft[f.key] === RESET);
    if (!parts.length && !own) return nothing;
    const cls =
      st?.state === "error"
        ? "meta bad"
        : st && st.state !== "ok" && st.state !== "unset"
          ? "meta warn"
          : "meta";
    // 6-12: no dot and no "standard: empty"; an own value says where "back" goes.
    return html`${
      own
        ? html`<span class="meta own"
            >${this.tr("settings.own_value")}${
              canReset
                ? html` ·
                    <button
                      type="button"
                      class="link"
                      ?disabled=${this.busy}
                      @click=${() => this.reset(f)}
                    >
                      ${this.returnTo(f)}
                    </button>`
                : nothing
            }</span
          >`
        : nothing
    }${parts.length ? html`<span class=${cls}>${parts.join(" · ")}</span>` : nothing}`;
  }

  private control(f: SettingField, id: string): TemplateResult {
    const disabled =
      !this.editable || this.busy || (f.active === false && f.tariff);
    const value = controlValue(f, this.shownTariff(f));
    switch (f.kind) {
      case "bool":
        return html`<button
          id=${id}
          type="button"
          role="switch"
          class="switch"
          aria-checked=${value ? "true" : "false"}
          ?disabled=${disabled}
          @click=${() => this.change(f, !value)}
        >
          <span></span>
        </button>`;
      case "number":
        if (CENT_KEYS.includes(f.key))
          return html`<span class="num">
            <input
              id=${id}
              type="text"
              inputmode="decimal"
              .value=${value === null || value === undefined ? "" : this.cents(Number(value))}
              ?disabled=${disabled}
              aria-invalid=${this.errors[f.key] ? "true" : "false"}
              @change=${(e: Event) => this.centsChanged(f, e.target as HTMLInputElement)}
              @keydown=${(e: KeyboardEvent) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
            /><span class="unit">${this.tr("settings.cents_unit")}</span>
          </span>`;
        return html`<span class="num">
          <input
            id=${id}
            type="text"
            inputmode="decimal"
            placeholder=${f.auto_value != null ? this.tr("settings.auto") : ""}
            .value=${value === null || value === undefined ? "" : formatNumber(Number(value), f.step, this.locale)}
            ?disabled=${disabled}
            aria-invalid=${this.errors[f.key] ? "true" : "false"}
            @change=${(e: Event) => this.numberChanged(f, e.target as HTMLInputElement)}
            @keydown=${(e: KeyboardEvent) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
          />${f.unit ? html`<span class="unit">${f.unit}</span>` : nothing}
        </span>`;
      case "date":
        // Core 0.14: the contract start (a solar bonus capped per delivery year).
        return html`<input
          id=${id}
          type="date"
          .value=${live(String(value ?? ""))}
          ?disabled=${disabled}
          aria-invalid=${this.errors[f.key] ? "true" : "false"}
          @change=${(e: Event) => this.change(f, (e.target as HTMLInputElement).value || null)}
        />`;
      case "select":
        // OPDRACHT-tarieven-land-netgebied: country and region as buttons, the grid area of the
        // region only, the supplier as a search list of the country.
        if (f.key === "tariff_country" || f.key === "tariff_region")
          return this.single(f, id, (value as string | null) ?? null, disabled);
        if (f.key === "tariff_grid_area")
          return this.gridArea(
            f,
            id,
            (value as string | null) ?? null,
            disabled,
          );
        if (f.key === "tariff_supplier")
          return this.supplierPick(
            f,
            id,
            (value as string | null) ?? null,
            disabled,
          );
        if (f.multiple)
          return this.multi(f, id, (value as string[] | null) ?? [], disabled);
        // .value as well as ?selected: once the user picked an option, the browser no longer follows
        // the selected attribute, so a choice the panel makes itself (switching to Eigen tarieven by
        // typing an amount) stayed on the old supplier on screen (03-12).
        return html`<select
          id=${id}
          .value=${live(String(value ?? ""))}
          ?disabled=${disabled}
          @change=${(e: Event) => this.change(f, (e.target as HTMLSelectElement).value)}
        >
          ${(
            f.choices ?? f.options.map((o) => ({ value: o, label: null }))
          ).map(
            (c) =>
              html`<option value=${c.value} ?selected=${c.value === value}>
                ${c.label ?? (f.key === "tariff_supplier" ? this.tr("settings.own") : this.optionText(f, c.value))}
              </option>`,
          )}
        </select>`;
      case "entities":
        return this.entities(f, id, (value as string[] | null) ?? [], disabled);
      default:
        return this.entity(f, id, (value as string | null) ?? null, disabled);
    }
  }

  /** "1,0": cents with one decimal (a tenth of a cent matters for a fixed compensation). */
  private cents(euro: number): string {
    return numberFormat(this.locale, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 2,
    }).format(toCents(euro));
  }

  private centsChanged(f: SettingField, input: HTMLInputElement): void {
    const n = parseNumber(input.value, this.locale);
    if (n === null) {
      this.localError(f, input.value.trim() ? "not_a_number" : "required");
      return;
    }
    this.change(f, fromCents(n));
  }

  /** #941: "Nu: 0,3 ct → afgeknepen" under the threshold, and a note without an inverter. */
  private curtailLine(f: SettingField): TemplateResult | typeof nothing {
    if (f.key !== "curtail_below") return nothing;
    const threshold = Number(this.shown(f) ?? 0) || 0;
    const c = this.curtailNow;
    const state = curtailNowState(c?.sell, threshold, !!c?.active);
    const noInverter = !this.invList().length;
    return html`${
      state && c?.sell != null
        ? html`<span class=${`src cnow ${state}`} role="status"
            >${this.tr(`settings.curtail_now.${state}`, {
              price: `${this.cents(c.sell)} ct`,
            })}</span
          >`
        : nothing
    }${
      noInverter
        ? html`<span class="src cnow"
            >${this.tr("settings.curtail_now.no_inverter")}</span
          >`
        : nothing
    }`;
  }

  private numberChanged(f: SettingField, input: HTMLInputElement): void {
    const n = parseNumber(input.value, this.locale);
    if (n === null) {
      if (!input.value.trim() && f.optional) this.change(f, null);
      else this.localError(f, input.value.trim() ? "not_a_number" : "required");
      return;
    }
    this.change(f, n);
  }

  /** One choice as buttons (country, region). */
  private single(
    f: SettingField,
    id: string,
    value: string | null,
    disabled: boolean,
  ): TemplateResult {
    return html`<div
      id=${id}
      class="chips"
      role="radiogroup"
      aria-label=${this.label(f.key)}
    >
      ${f.options.map(
        (o) =>
          html`<button
            type="button"
            class="chip"
            role="radio"
            aria-checked=${o === value ? "true" : "false"}
            aria-pressed=${o === value ? "true" : "false"}
            ?disabled=${disabled || this.busy}
            @click=${() => (o === value ? undefined : this.changeTariffPlace(f, o))}
          >
            ${this.tr(`settings.options.${o}`)}
          </button>`,
      )}
    </div>`;
  }

  /**
   * Country or region changed: save it together with what no longer fits, so the backend does not
   * refuse it (a Dutch supplier in Belgium → own tariffs; a grid area of another region → empty).
   */
  private changeTariffPlace(f: SettingField, value: string): void {
    const supplier = this.fieldByKey("tariff_supplier");
    const area = this.fieldByKey("tariff_grid_area");
    const changes: Record<string, unknown> = { [f.key]: value };
    const reset: string[] = [];
    if (f.key === "tariff_country") {
      const country = supplier?.choices?.find(
        (c) => c.value === supplier.value,
      )?.country;
      if (country && country !== value) changes.tariff_supplier = "own";
      if (value !== "BE")
        for (const k of ["tariff_region", "tariff_grid_area"])
          if (this.fieldByKey(k)?.value != null) reset.push(k);
    } else if (area?.value) {
      const inRegion = (area.grid_areas?.[value] ?? []).some(
        (a) => a.value === area.value,
      );
      if (!inRegion) reset.push("tariff_grid_area");
    }
    const { [f.key]: _old, tariff_supplier: _s, ...errors } = this.errors;
    this.errors = errors;
    void this.send(changes, reset, f.key);
  }

  /** Core 0.12: Belgian prices need the grid area. */
  private gridAreaNeeded(): TemplateResult | typeof nothing {
    return this.view?.tariffs_missing?.includes("grid_area")
      ? html`<span class="warnline" role="note"
          >${this.tr("settings.grid_area_needed")}</span
        >`
      : nothing;
  }

  /** The grid areas of the chosen region only. */
  private gridArea(
    f: SettingField,
    id: string,
    value: string | null,
    disabled: boolean,
  ): TemplateResult {
    const rf = this.fieldByKey("tariff_region");
    // shown(): the region in the draft, else the stored one, else that of the chosen grid area.
    const region = rf ? ((this.shown(rf) as string | null) ?? null) : null;
    const areas = region ? (f.grid_areas?.[region] ?? []) : [];
    if (!region)
      return html`<span class="muted small"
          >${this.tr("settings.grid_area_region_first")}</span
        >${this.gridAreaNeeded()}`;
    return html`<div class="areapick">
      <select
        id=${id}
        .value=${live(value ?? "")}
        ?disabled=${disabled}
        @change=${(e: Event) => this.change(f, (e.target as HTMLSelectElement).value || null)}
      >
        <option value="" ?selected=${!value}>
          ${this.tr("settings.grid_area_pick")}
        </option>
        ${areas.map(
          (a) =>
            html`<option value=${a.value} ?selected=${a.value === value}>
              ${a.label}
            </option>`,
        )}
      </select>
      ${value ? nothing : this.gridAreaNeeded()}
      ${
        this.view?.capacity_tariff && value
          ? html`<div class="muted small">
              ${this.tr(
                this.view.capacity_tariff.incl_vat === false
                  ? "settings.capacity_tariff_excl"
                  : "settings.capacity_tariff",
                {
                  eur: formatNumber(
                    this.view.capacity_tariff.eur_per_kw_year,
                    0.01,
                    this.locale,
                  ),
                  min: formatNumber(
                    this.view.capacity_tariff.min_kw ?? 2.5,
                    0.1,
                    this.locale,
                  ),
                },
              )}
            </div>`
          : nothing
      }
    </div>`;
  }

  /** The supplier: a search list with only the suppliers of the chosen country. */
  private supplierPick(
    f: SettingField,
    id: string,
    value: string | null,
    disabled: boolean,
  ): TemplateResult {
    const cf = this.fieldByKey("tariff_country");
    const country =
      (cf ? (this.shown(cf) as string | null) : null) ??
      this.view?.tariff_country ??
      null;
    const options: PickOption[] = (f.choices ?? [])
      .filter(
        (c) =>
          !c.country || !country || c.country === country || c.value === value,
      )
      .map((c) => ({
        value: c.value,
        label: c.label ?? this.tr("settings.own"),
        popular: c.popular,
        meta: c.kind ? this.tr(`settings.contract_kind.${c.kind}`) : undefined,
      }));
    const pinned = (f.choices ?? [])
      .filter((c) => !c.country)
      .map((c) => c.value);
    const all = options.filter((o) => !pinned.includes(o.value)).length;
    // A fixed contract in Belgium: no rules yet; a note.
    const unsupported = this.view?.supplier_unsupported === true;
    // Core 0.13: no fixed fee in the table (Belgium) and no own Vast per maand.
    const noFee =
      this.view?.tariffs_missing?.includes("fixed_per_day") === true &&
      !this.fieldByKey("tariff_fixed_month")?.value;
    const supplierName =
      (f.choices ?? []).find((c) => c.value === value)?.label ?? value ?? "";
    // One column, right-aligned like every other field: the notes go under the field, so the
    // field does not jump to the left when there is a note (6-12).
    return html`<div class="areapick supplier">
      ${this.supplierPickInner(f, id, value, disabled, options, pinned, all)}${
        unsupported
          ? html`<span class="warnline" role="note"
              >${this.tr("settings.supplier_unsupported")}</span
            >`
          : nothing
      }${
        this.view?.tariffs_missing?.includes("supplier_values")
          ? html`<span class="warnline" role="note"
              >${this.tr("settings.supplier_values_missing")}</span
            >`
          : nothing
      }${
        noFee
          ? html`<span class="warnline" role="note"
              >${this.tr("settings.table_missing_fee", { supplier: supplierName })}</span
            >`
          : nothing
      }
    </div>`;
  }

  private supplierPickInner(
    f: SettingField,
    id: string,
    value: string | null,
    disabled: boolean,
    options: PickOption[],
    pinned: string[],
    all: number,
  ): TemplateResult {
    return html`<zephyr-pick
      id=${id}
      .options=${options}
      .pinned=${pinned}
      .value=${value}
      .label=${this.label(f.key)}
      .placeholder=${this.tr("settings.supplier_search")}
      .titles=${{
        popular: this.tr("settings.supplier_popular"),
        all: this.tr("settings.supplier_all", { n: all }),
        none: this.tr("settings.supplier_none"),
      }}
      ?disabled=${disabled}
      @pick=${(e: CustomEvent<string>) => this.change(f, e.detail)}
    ></zephyr-pick>`;
  }

  private multi(
    f: SettingField,
    id: string,
    value: string[],
    disabled: boolean,
  ): TemplateResult {
    return html`<div
      id=${id}
      class="chips"
      role="group"
      aria-label=${this.label(f.key)}
    >
      ${f.options.map(
        (o) =>
          html`<button
            type="button"
            class="chip"
            aria-pressed=${value.includes(o) ? "true" : "false"}
            ?disabled=${disabled}
            @click=${() => {
              const next = toggleChoice(value, o, f.options);
              if (next.length) this.change(f, next);
              else this.localError(f, "choose_one");
            }}
          >
            ${this.tr(`settings.options.${o}`)}
          </button>`,
      )}
    </div>`;
  }

  private choices(f: SettingField): EntityChoice[] {
    if (f.key === "price_forecast_entity") return this.forecastChoices(f);
    return entityChoices(this.states, f.domain, f.device_class);
  }

  /** Price forecast: sensors of jeroen.nl and DynTarNL first, with the source in the name. */
  private forecastChoices(f: SettingField): EntityChoice[] {
    const sourceOf = (id: string): string | null => {
      const p = (this.platforms?.[id] ?? "").toLowerCase();
      if (p === "dyntarnl" || id.startsWith("sensor.dyntarnl"))
        return "DynTarNL";
      if (p.includes("jeroen") || id.includes("jeroen")) return "jeroen.nl";
      return null;
    };
    const all = entityChoices(this.states, f.domain, f.device_class);
    const found = all
      .filter((c) => sourceOf(c.id))
      .map((c) => {
        const src = sourceOf(c.id)!;
        const has = c.name
          .toLowerCase()
          .includes(src.split(".")[0].toLowerCase());
        return has ? c : { ...c, name: `${c.name} · ${src}` };
      });
    return [...found, ...all.filter((c) => !sourceOf(c.id))];
  }

  @state() private pickFor: string | null = null;
  @state() private pickQuery = "";
  @state() private pickIndex = 0;

  /** Entity picker with its own list: filters on any part of the name and the id (works in the apps too). */
  private picker(
    f: SettingField,
    id: string,
    text: string,
    disabled: boolean,
    pick: (entityId: string | null, raw: string) => void,
  ): TemplateResult {
    const choices = this.choices(f);
    const open = this.pickFor === id;
    const hits = open ? searchChoices(choices, this.pickQuery) : [];
    const commit = (raw: string) => {
      this.pickFor = null;
      const other = wrongDomain(raw, f.domain);
      const resolved = resolveEntity(raw, choices);
      if (!resolved && other) {
        this.domainErrors = { ...this.domainErrors, [f.key]: f.domain };
        this.localError(f, "entity_domain");
        return;
      }
      pick(resolved, raw);
    };
    const choose = (c: EntityChoice) => {
      this.pickFor = null;
      pick(c.id, c.id);
    };
    return html`<span class="pickwrap">
      <input
        id=${id}
        class="pick"
        type="text"
        role="combobox"
        aria-expanded=${open && hits.length ? "true" : "false"}
        aria-controls=${`${id}-list`}
        aria-autocomplete="list"
        placeholder=${this.tr("settings.choose_entity")}
        autocomplete="off"
        .value=${open ? this.pickQuery : text}
        ?disabled=${disabled}
        aria-invalid=${this.errors[f.key] ? "true" : "false"}
        @focus=${(e: Event) => {
          this.pickFor = id;
          this.pickQuery = "";
          this.pickIndex = 0;
          (e.target as HTMLInputElement).select();
        }}
        @input=${(e: Event) => {
          this.pickQuery = (e.target as HTMLInputElement).value;
          this.pickIndex = 0;
        }}
        @keydown=${(e: KeyboardEvent) => {
          if (!open) return;
          if (e.key === "ArrowDown")
            this.pickIndex = Math.min(hits.length - 1, this.pickIndex + 1);
          else if (e.key === "ArrowUp")
            this.pickIndex = Math.max(0, this.pickIndex - 1);
          else if (e.key === "Enter") {
            if (hits[this.pickIndex] && this.pickQuery.trim())
              choose(hits[this.pickIndex]);
            else commit(this.pickQuery);
          } else if (e.key === "Escape") this.pickFor = null;
          else return;
          e.preventDefault();
        }}
        @blur=${() => {
          if (this.pickFor !== id) return;
          const raw = this.pickQuery;
          this.pickFor = null;
          if (raw.trim()) commit(raw);
        }}
      />
      ${
        open && hits.length
          ? html`<ul class="picklist" id=${`${id}-list`} role="listbox">
              ${hits.map(
                (c, i) =>
                  html`<li
                    role="option"
                    aria-selected=${i === this.pickIndex ? "true" : "false"}
                    class=${i === this.pickIndex ? "on" : ""}
                    @mousedown=${(e: Event) => {
                      e.preventDefault(); // keep the focus until the choice is made
                      choose(c);
                    }}
                  >
                    <span>${c.name}</span><small>${c.id}</small>
                  </li>`,
              )}
            </ul>`
          : nothing
      }
    </span>`;
  }

  private entity(
    f: SettingField,
    id: string,
    value: string | null,
    disabled: boolean,
  ): TemplateResult {
    const current = value
      ? (this.choices(f).find((c) => c.id === value) ?? {
          id: value,
          name: this.friendlyName(value) ?? value,
        })
      : null;
    // OPDRACHT-ui-netbewaking-velden-en-sensorveld §2: the name in the field, the full id below it.
    const named = current && current.name !== current.id;
    return html`<span
      class="entitycol"
      title=${current ? choiceLabel(current) : ""}
      ><span class="entityrow">
        ${this.picker(
          f,
          id,
          current ? (named ? current.name : current.id) : "",
          disabled,
          (entityId, raw) => {
            if (entityId) this.change(f, entityId);
            else if (!raw.trim()) {
              if (f.optional) this.change(f, null);
              else this.localError(f, "required");
            } else this.localError(f, "entity_missing");
          },
        )}
        ${
          value && f.optional
            ? html`<button
                type="button"
                class="clear"
                ?disabled=${disabled}
                aria-label=${this.tr("settings.clear")}
                @click=${() => this.change(f, null)}
              >
                ×
              </button>`
            : nothing
        }
      </span>
      ${named && this.pickFor !== id ? html`<small class="eid">${current.id}</small>` : nothing}</span
    >`;
  }

  /** Where an inverter lies: in the list ``solar_shed_entities`` = shed, else roof (house picture). */
  private solarSpot(entity: string): "roof" | "shed" {
    const shed = this.fieldByKey("solar_shed_entities");
    const list = (shed ? this.shown(shed) : null) as string[] | null;
    return list?.includes(entity) ? "shed" : "roof";
  }

  private setSolarSpot(entity: string, spot: "roof" | "shed"): void {
    const shed = this.fieldByKey("solar_shed_entities");
    if (!shed) return;
    const list = ((this.shown(shed) as string[] | null) ?? []).filter(
      (e) => e !== entity,
    );
    this.change(shed, spot === "shed" ? [...list, entity] : list);
  }

  private entities(
    f: SettingField,
    id: string,
    value: string[],
    disabled: boolean,
  ): TemplateResult {
    return html`<div class="multi">
      ${
        value.length
          ? html`<ul class="elist">
              ${value.map(
                (e) =>
                  html`<li>
                    <span class="ename"
                      >${this.friendlyName(e) ?? e}${
                        this.friendlyName(e)
                          ? html`<small>${e}</small>`
                          : nothing
                      }</span
                    >
                    ${
                      f.key === "solar_power_entities"
                        ? html`<span
                            class="seg"
                            role="group"
                            aria-label=${this.tr("settings.solar_where")}
                          >
                            ${(["roof", "shed"] as const).map(
                              (w) =>
                                html`<button
                                  type="button"
                                  class=${this.solarSpot(e) === w ? "on" : ""}
                                  ?disabled=${disabled}
                                  @click=${() => this.setSolarSpot(e, w)}
                                >
                                  ${this.tr(`settings.solar_where_${w}`)}
                                </button>`,
                            )}
                          </span>`
                        : nothing
                    }
                    <button
                      type="button"
                      class="x"
                      ?disabled=${disabled}
                      aria-label=${`${this.tr("settings.remove")}: ${this.friendlyName(e) ?? e}`}
                      @click=${() =>
                        this.change(
                          f,
                          value.filter((v) => v !== e),
                        )}
                    >
                      ×
                    </button>
                  </li>`,
              )}
            </ul>`
          : nothing
      }
      ${this.picker(f, id, "", disabled, (entityId, raw) => {
        if (entityId) {
          if (!value.includes(entityId)) this.change(f, [...value, entityId]);
        } else if (raw.trim()) this.localError(f, "entity_missing");
      })}
    </div>`;
  }

  /** The general SOC limits as saved, for the own limits per set. */
  private generalSoc(): { min: number; max: number } | null {
    const fields = this.view?.groups.flatMap((x) => x.fields) ?? [];
    const v = (k: string) => fields.find((f) => f.key === k)?.value;
    const min = Number(v("min_soc"));
    const max = Number(v("max_soc"));
    return Number.isFinite(min) && Number.isFinite(max) && v("min_soc") != null
      ? { min, max }
      : null;
  }

  static override styles = css`
    .topts {
      display: flex;
      flex-direction: column;
      gap: 8px;
      margin-top: 8px;
    }
    .topt {
      display: flex;
      gap: 10px;
      align-items: flex-start;
      cursor: pointer;
    }
    .topt input {
      width: 18px;
      height: 18px;
      min-width: 18px;
      margin: 2px 0 0;
      padding: 0;
      flex: none;
    }
    .topt b {
      font-weight: 600;
    }
    .topt small {
      font-weight: 400;
      color: var(--z-muted);
    }
    .topt span {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .topt small {
      font-size: 12px;
      line-height: 1.35;
    }
    .topt a {
      color: inherit;
    }
    button.linkish {
      background: none;
      border: 0;
      padding: 0;
      color: var(--primary-color, #3ba7c4);
      font: inherit;
      cursor: pointer;
      text-decoration: underline;
    }
    .about a {
      color: var(--primary-color, #3ba7c4);
    }
    .about .donate {
      display: flex;
      flex-wrap: wrap;
      gap: 20px;
      align-items: center;
      justify-content: space-between;
      margin-top: 16px;
      padding: 16px;
      border: 1px solid var(--divider-color, #2b312e);
      border-radius: 12px;
    }
    .about .donate > div {
      flex: 1 1 260px;
    }
    .about h3 {
      margin: 0 0 6px;
      font-size: 1rem;
    }
    .about .donate p {
      margin: 0 0 12px;
    }
    .about figure {
      position: relative;
    }
    .about .exp {
      display: flex;
      gap: 10px;
      align-items: flex-start;
      margin: 14px 0;
      cursor: pointer;
    }
    .about .exp input {
      width: 18px;
      height: 18px;
      margin: 2px 0 0;
      flex: none;
    }
    .about .exp span {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .about .secret {
      position: absolute;
      left: 50%;
      bottom: -22px;
      width: 80px;
      height: 18px;
      transform: translateX(-50%);
      background: none;
      border: 0;
      padding: 0;
      cursor: default;
      -webkit-tap-highlight-color: transparent;
    }
    .about .kofi {
      display: inline-block;
      padding: 8px 16px;
      border-radius: 999px;
      background: #ff5e5b;
      color: #fff;
      font-weight: 600;
      text-decoration: none;
    }
    .about figure {
      margin: 0;
      text-align: center;
    }
    .about .qr {
      width: 132px;
      height: 132px;
      border-radius: 8px;
      display: block;
    }
    .about figcaption {
      margin-top: 6px;
      font-size: 0.8rem;
      opacity: 0.7;
    }
    :host {
      display: block;
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .card {
      background: var(--z-card);
      border: 1px solid var(--z-border);
      border-radius: 16px;
      padding: 20px 24px;
      min-width: 0;
    }
    .skeleton {
      min-height: 300px;
    }
    .layout {
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      align-items: flex-start;
    }
    .groups {
      flex: 1 1 240px;
      max-width: 300px;
      padding: 10px;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .groups button {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      width: 100%;
      min-height: 44px;
      padding: 10px 14px;
      border: 0;
      border-radius: 10px;
      background: transparent;
      color: var(--z-text);
      font: inherit;
      font-size: 14px;
      text-align: left;
      cursor: pointer;
    }
    .groups button.on {
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .groups button {
      flex-direction: column;
      align-items: flex-start;
      justify-content: center;
      gap: 1px;
      text-align: left;
    }
    .groups small {
      font-size: 12px;
      font-weight: 400;
      color: var(--z-muted);
    }
    .groups button.on small {
      color: inherit;
      opacity: 0.7;
    }
    .subtabs {
      display: flex;
      gap: 2px;
      padding: 4px;
      align-self: flex-start;
      max-width: 100%;
      overflow-x: auto;
      border: 1px solid var(--z-border);
      border-radius: 999px;
      background: var(--z-track);
    }
    .subtabs button {
      display: flex;
      align-items: center;
      gap: 6px;
      min-height: 36px;
      padding: 0 16px;
      border: 0;
      border-radius: 999px;
      background: transparent;
      color: var(--z-text);
      font: inherit;
      font-weight: 600;
      white-space: nowrap;
      cursor: pointer;
    }
    .subtabs button.on {
      background: var(--z-text);
      color: var(--z-on-text);
    }
    .subtabs button:focus-visible {
      outline: 2px solid var(--z-charge);
      outline-offset: 2px;
    }
    .subtabs .dot {
      display: inline-block;
      width: 7px;
      height: 7px;
    }
    .groups button:focus-visible,
    .info:focus-visible {
      outline: 2px solid var(--z-charge);
      outline-offset: 2px;
    }
    .fields {
      flex: 999 1 520px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    h2 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .note {
      margin: 0;
      padding: 10px 14px;
      border-radius: 10px;
      background: var(--z-info-bg);
      font-size: 14px;
      line-height: 1.5;
    }
    .note a {
      margin-left: 6px;
      color: var(--z-charge);
      font-weight: 600;
    }
    .muted {
      margin: 0;
      font-size: 13px;
      color: var(--z-muted);
      line-height: 1.5;
    }
    ul {
      list-style: none;
      margin: 0;
      padding: 0;
    }
    li {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 10px 24px;
      padding: 16px 0;
      border-top: 1px solid var(--z-border);
    }
    li.inactive .control {
      opacity: 0.5;
    }
    .text {
      flex: 1 1 300px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 0;
    }
    .labelrow {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    label {
      font-weight: 600;
      font-size: 15px;
    }
    .info {
      width: 24px;
      height: 24px;
      padding: 0;
      border-radius: 50%;
      border: 1px solid var(--z-charge);
      background: var(--z-card);
      color: var(--z-charge);
      font: inherit;
      font-size: 13px;
      font-weight: 700;
      font-style: italic;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .info.on {
      background: var(--z-charge);
      color: #fff;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--z-deliver);
    }
    .help {
      font-size: 13px;
      line-height: 1.5;
      color: var(--z-muted);
    }
    .more {
      margin-top: 6px;
      padding: 12px 14px;
      border-radius: 10px;
      background: var(--z-info-bg);
      font-size: 13px;
      line-height: 1.6;
      white-space: pre-line;
      max-width: 640px;
    }
    .meta.own {
      color: var(--z-warn-text, #d9b48a);
    }
    .meta {
      font-size: 12px;
      color: var(--z-muted);
    }
    .meta.warn {
      color: var(--z-warn-text);
    }
    .control {
      flex: 0 1 auto;
      display: flex;
      align-items: center;
      min-height: 44px;
    }
    .num {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    input,
    select {
      min-height: 40px;
      box-sizing: border-box;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 8px;
      background: var(--z-bg);
      color: var(--z-text);
      font: inherit;
      font-size: 14px;
    }
    input {
      width: 110px;
      text-align: right;
      font-variant-numeric: tabular-nums;
    }
    select {
      max-width: 280px;
    }
    .unit {
      font-size: 13px;
      color: var(--z-muted);
      min-width: 44px;
    }
    .entity {
      font-size: 14px;
      max-width: 320px;
      overflow-wrap: anywhere;
      text-align: right;
    }
    .vac {
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding: 14px 16px;
      border-radius: 12px;
      border: 1px solid var(--z-border);
      background: var(--z-bg);
      margin-bottom: 8px;
    }
    .vac.on {
      border-color: var(--z-charge);
      background: var(--z-info-bg);
    }
    .vachead {
      display: flex;
      gap: 12px;
      align-items: flex-start;
    }
    .vachead p {
      margin: 2px 0 0;
      font-size: 13px;
      color: var(--z-muted);
    }
    .vacdot {
      width: 12px;
      height: 12px;
      margin-top: 4px;
      border-radius: 50%;
      background: var(--z-muted);
      flex: none;
    }
    .vac.on .vacdot {
      background: var(--z-charge);
    }
    .vaccal {
      margin: 8px 0 4px;
      padding-top: 8px;
      border-top: 1px solid var(--z-border);
      font-variant-numeric: tabular-nums;
    }
    .vaccal > span:first-child {
      display: block;
      font-size: 12px;
    }
    .vaccal ul {
      margin: 4px 0 0;
      padding: 0;
      list-style: none;
      font-size: 13px;
    }
    .vacrow {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px 12px;
      font-size: 14px;
    }
    .vacrow input {
      min-width: 220px;
      min-height: 40px;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: var(--z-card);
      color: var(--z-text);
      font: inherit;
    }
    .vacrow button {
      min-height: 40px;
      padding: 0 16px;
      border-radius: 10px;
      font: inherit;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }
    .pending,
    .saved {
      font-size: 11px;
      padding: 1px 8px;
      border-radius: 999px;
      background: var(--z-info-bg);
      color: var(--z-muted);
    }
    .saved {
      color: var(--z-good-text, var(--z-text));
      background: var(--z-good-bg, var(--z-info-bg));
    }
    .error {
      margin: 0;
      font-size: 13px;
      color: var(--z-bad-text, #b3261e);
    }
    [aria-invalid="true"] {
      border-color: var(--z-bad-text, #b3261e);
    }
    .link {
      padding: 0;
      border: 0;
      background: none;
      color: var(--z-charge);
      font: inherit;
      font-weight: 600;
      cursor: pointer;
      text-align: left;
    }
    ul.house {
      list-style: none;
      margin: 0 0 8px;
      padding: 0;
    }
    ul.house li {
      display: grid;
      grid-template-columns: 200px 1fr;
      gap: 10px 20px;
      padding: 14px 0;
      border-bottom: 1px solid var(--z-border);
    }
    .hname {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      text-align: left;
      justify-self: stretch;
      justify-content: flex-start;
    }
    .applintro {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 16px;
    }
    .applintro p {
      margin: 0;
    }
    .applintro button {
      flex: none;
    }
    .hname .confirm {
      font-size: 12.5px;
      color: var(--z-warn-text);
    }
    .hname .link.small {
      font-size: 12px;
      padding: 0;
    }
    .link.danger {
      color: #ff8a8a;
    }
    .nameline {
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }
    .hname .pen {
      flex: none;
      min-height: 0;
      padding: 0 2px;
      border: 0;
      border-radius: 4px;
      background: none;
      box-shadow: none;
      color: var(--z-muted);
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }
    .hname .pen:hover,
    .hname .pen:focus-visible {
      color: var(--z-text);
    }
    .hname .nameinput {
      width: 100%;
      max-width: 200px;
      font-weight: 600;
    }
    .hname small.warn {
      color: var(--z-warn-text);
    }
    .hname small.error {
      color: var(--z-error, #ff8a8a);
    }
    .hname small {
      color: var(--z-muted);
      font-size: 12px;
      font-weight: 400;
    }
    .parts {
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
    }
    .part {
      font: inherit;
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid var(--z-line, var(--divider-color));
      background: transparent;
      color: var(--secondary-text-color);
      cursor: pointer;
    }
    .part.on {
      background: var(--z-accent-soft, rgba(3, 169, 244, 0.15));
      border-color: var(--z-accent, var(--primary-color));
      color: var(--primary-text-color);
    }
    .part:disabled {
      cursor: default;
      opacity: 0.6;
    }
    .hfields {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 10px 14px;
      align-items: end;
    }
    .hfields label {
      font-weight: 400;
      text-align: left;
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 12.5px;
      color: var(--z-muted);
    }
    .hfields input[type="time"] {
      min-height: 40px;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: var(--z-card);
      color: var(--z-text);
      font: inherit;
    }
    .hfields label.check {
      flex-direction: row;
      align-items: center;
      gap: 8px;
      min-height: 40px;
      color: var(--z-text);
      font-size: 13.5px;
    }
    .hfields label.wide {
      grid-column: 1 / -1;
    }
    .hfields input[type="checkbox"] {
      width: 20px;
      height: 20px;
      min-width: 0;
      min-height: 0;
      margin: 0;
      accent-color: var(--z-charge);
    }
    @media (max-width: 700px) {
      ul.house li {
        grid-template-columns: 1fr;
      }
    }
    .hfields select {
      min-height: 40px;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: var(--z-card);
      color: var(--z-text);
      font: inherit;
    }
    .setsblk {
      margin: 0 0 14px;
      border: 1px solid var(--z-border);
      border-radius: 12px;
    }
    .sbh {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 4px 12px;
      padding: 12px 14px 6px;
    }
    .sbh span {
      color: var(--z-muted);
      font-size: 12.5px;
    }
    .setsblk ul li {
      flex-wrap: nowrap;
      align-items: center;
      gap: 12px;
      padding: 10px 14px;
    }
    .setsblk li.off {
      opacity: 0.6;
    }
    .sn {
      min-width: 140px;
      font-weight: 600;
    }
    .sm {
      flex: 1;
      min-width: 0;
      color: var(--z-muted);
      font-size: 13px;
    }
    .ph {
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
      white-space: nowrap;
    }
    .ph.L1 {
      background: color-mix(in srgb, #f2a900 22%, transparent);
    }
    .ph.L2 {
      background: color-mix(in srgb, #3d7be6 26%, transparent);
    }
    .ph.L3 {
      background: color-mix(in srgb, #16917a 28%, transparent);
    }
    .ph.unk {
      background: var(--z-track);
      color: var(--z-muted);
    }
    .pen {
      display: inline-grid;
      place-items: center;
      width: 30px;
      height: 30px;
      padding: 0;
      border: 1px solid var(--z-border);
      border-radius: 8px;
      background: none;
      color: var(--z-muted);
      font: inherit;
      cursor: pointer;
    }
    .setsblk .warnl {
      margin: 0;
      padding: 0 14px 12px;
      color: var(--z-warn-text);
      font-size: 12.5px;
    }
    @media (max-width: 600px) {
      .setsblk ul li {
        flex-wrap: wrap;
      }
      .sm {
        flex-basis: 100%;
        order: 3;
      }
    }
    li.pbox {
      display: block;
      margin: 8px 0 4px;
      padding: 12px 14px;
      border: 1px solid var(--z-border);
      border-radius: 12px;
      background: var(--z-track);
    }
    .pgrid {
      display: grid;
      grid-template-columns: 40px minmax(0, 1fr);
      gap: 8px 10px;
      align-items: center;
      margin-top: 10px;
    }
    .pgrid.pair {
      grid-template-columns: 40px minmax(0, 1fr) minmax(0, 1fr);
    }
    .pgrid .ph {
      color: var(--z-muted);
      font-size: 11.5px;
      font-weight: 600;
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }
    .pcell {
      min-width: 0;
    }
    .pcell .entityrow,
    .pcell .pickwrap {
      display: flex;
      width: 100%;
      min-width: 0;
    }
    .pcell .pickwrap {
      flex: 1;
    }
    .pcell input.pick {
      width: 100%;
      max-width: none;
    }
    .sr {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip: rect(0 0 0 0);
    }
    li.cbox {
      display: block;
      margin: 8px 0 4px;
      padding: 12px 14px 4px;
      border: 1px solid var(--z-border);
      border-radius: 12px;
      background: var(--z-track);
    }
    li.cbox > ul > li:first-child,
    li.cbox li.or + li {
      border-top: 0;
    }
    .cbh {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
    }
    .cbh b {
      font-size: 15px;
    }
    .cbh span,
    .cbd {
      color: var(--z-muted);
      font-size: 12.5px;
    }
    .cbd {
      margin: 4px 0 8px;
    }
    li.or {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 2px 0;
      border-top: 0;
      color: var(--z-muted);
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.06em;
    }
    li.or::before,
    li.or::after {
      content: "";
      flex: 1;
      height: 1px;
      background: var(--z-border);
    }
    li.subhead {
      display: flex;
      flex-direction: column;
      gap: 2px;
      padding: 14px 0 0;
    }
    li.sbox > .warnline {
      margin: 0 0 10px;
    }
    li.tbox .cbh {
      justify-content: flex-start;
      align-items: center;
    }
    li.tbox > .warnline {
      margin: 0 0 10px;
    }
    li.tbox .more {
      white-space: normal;
    }
    ul.tmore {
      margin: 0;
      padding-left: 18px;
    }
    ul.tmore li {
      display: list-item;
      padding: 2px 0;
      border: 0;
    }
    .dir {
      margin-left: 10px;
      min-width: 9.5em;
      color: var(--z-muted);
      font-size: 12.5px;
      white-space: nowrap;
    }
    .tip {
      display: block;
      margin-top: 4px;
      color: var(--z-muted);
      font-size: 12.5px;
    }
    .tip.on {
      color: var(--z-accent, #4a8cff);
    }
    .src {
      color: var(--z-muted);
      font-size: 11.5px;
    }
    .src.warn {
      color: var(--z-warn-text);
    }
    .cnow {
      display: block;
      margin-top: 2px;
    }
    .cnow.curtailed {
      color: var(--z-text);
      font-weight: 600;
    }
    li.srcwide {
      display: block;
      padding-top: 0;
    }
    .srcwhy {
      margin: -2px 0 6px 34px;
    }
    .srchow summary {
      cursor: pointer;
      font-weight: 600;
      margin-top: 6px;
    }
    .srchow p {
      margin: 6px 0 0;
    }
    .meta.bad {
      color: var(--z-bad-text);
      font-weight: 600;
    }
    .srclist {
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin-top: 4px;
    }
    .psrc {
      display: grid;
      grid-template-columns: 18px 1fr auto;
      align-items: center;
      gap: 10px;
      width: 100%;
      text-align: left;
      padding: 10px 12px;
      border-radius: 10px;
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-text);
      font: inherit;
      cursor: pointer;
    }
    .psrc.on {
      border-color: var(--z-accent, #6ea8ff);
      background: color-mix(in srgb, var(--z-accent, #6ea8ff) 10%, transparent);
    }
    .psrc.off {
      cursor: default;
      opacity: 0.55;
    }
    .psrc .radio {
      width: 14px;
      height: 14px;
      border-radius: 50%;
      border: 2px solid var(--z-muted);
      box-sizing: border-box;
    }
    .psrc.on .radio {
      border: 4px solid var(--z-accent, #6ea8ff);
    }
    .sname a {
      margin-left: 4px;
      color: var(--z-muted);
      text-decoration: none;
      font-size: 13px;
    }
    .sname a:hover {
      color: var(--z-text);
    }
    .sname small {
      display: block;
      font-size: 11.5px;
      color: var(--z-muted);
    }
    .chips {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }
    .chips .kindsub {
      flex-basis: 100%;
    }
    .areapick.supplier .warnline {
      max-width: 420px;
      text-align: left;
    }
    .areapick {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 4px;
      text-align: right;
    }
    .chip {
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 11.5px;
      white-space: nowrap;
      background: var(--z-track);
      color: var(--z-muted);
    }
    .chip.good {
      background: color-mix(in srgb, #5fb37f 22%, transparent);
      color: #8fd3a8;
    }
    .chip.bad {
      background: color-mix(in srgb, #e06c6c 22%, transparent);
      color: #f0a0a0;
    }
    .chip.warn {
      background: color-mix(in srgb, #e8954a 22%, transparent);
      color: #f2b885;
    }
    .chip.rec {
      background: color-mix(in srgb, var(--z-accent, #6ea8ff) 25%, transparent);
      color: var(--z-text);
    }
    .srcchange {
      align-self: flex-start;
      padding: 2px 0 0;
    }
    .linkbtn {
      background: none;
      border: 0;
      padding: 0 0 0 6px;
      color: var(--z-accent, #6ea8ff);
      font: inherit;
      cursor: pointer;
      text-decoration: underline;
    }
    .warnline {
      color: var(--z-warn-text, #7a4a06);
      background: var(--z-warn-bg, #fdf0dc);
      border-radius: 8px;
      padding: 6px 10px;
      font-size: 12.5px;
    }
    .pickwrap {
      position: relative;
      display: inline-block;
      flex: 1 1 auto;
      min-width: 0;
    }
    .pickwrap .pick {
      width: 100%;
    }
    .picklist {
      position: absolute;
      z-index: 5;
      left: 0;
      right: 0;
      top: calc(100% + 4px);
      margin: 0;
      padding: 0;
      list-style: none;
      background: var(--z-card);
      border: 1px solid var(--z-border);
      border-radius: 10px;
      box-shadow: 0 8px 20px rgba(0, 0, 0, 0.12);
      max-height: 300px;
      overflow: auto;
    }
    .picklist li {
      display: flex;
      flex-direction: column;
      padding: 8px 10px;
      border-top: 1px solid var(--z-border);
      cursor: pointer;
    }
    .picklist li:first-child {
      border-top: 0;
    }
    .picklist li.on,
    .picklist li:hover {
      background: color-mix(in srgb, var(--z-charge) 10%, var(--z-card));
    }
    .picklist small {
      color: var(--z-muted);
      font-size: 11.5px;
      word-break: break-all;
    }
    .entityrow {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    /* Wide enough for long sensor names (OPDRACHT-ui-netbewaking-velden-en-sensorveld §2). */
    input.pick {
      width: 280px;
      max-width: 70vw;
      text-align: left;
    }
    /* Every sensor field the same width at rest; wider while choosing (name and id fit). */
    .entityrow > .pickwrap,
    .multi .pickwrap {
      flex: 0 0 auto;
      width: 280px;
      max-width: 70vw;
      transition: width 0.15s ease;
    }
    .entityrow > .pickwrap:focus-within,
    .multi .pickwrap:focus-within {
      width: clamp(280px, 32vw, 520px);
    }
    .multi .pickwrap .pick {
      width: 100%;
    }
    /* A sensor field keeps its width; the help text next to it wraps instead. */
    .control:has(.entitycol) {
      flex-shrink: 0;
    }
    .entitycol {
      display: inline-flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 3px;
      min-width: 0;
    }
    .eid {
      max-width: 280px;
      font-size: 11.5px;
      color: var(--z-muted);
      word-break: break-all;
      padding-left: 2px;
    }
    .clear,
    .x {
      width: 32px;
      height: 32px;
      padding: 0;
      border: 0;
      border-radius: 50%;
      background: transparent;
      color: var(--z-muted);
      font-size: 18px;
      cursor: pointer;
    }
    .multi {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 8px;
    }
    /* Chosen sensors under each other, as wide as the field, name with the id below (07-12). */
    .elist {
      list-style: none;
      margin: 0;
      padding: 0;
      display: flex;
      flex-direction: column;
      gap: 6px;
      width: 100%;
    }
    /* A field with chosen sensors: wider on a desktop, so a name fits on one line; the picker
       below just as wide. */
    .multi:has(.elist) {
      width: clamp(280px, 32vw, 440px);
      max-width: 70vw;
      align-items: stretch;
    }
    .multi:has(.elist) .pickwrap,
    .multi:has(.elist) .pickwrap:focus-within {
      width: 100%;
      max-width: none;
    }
    .elist li {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 7px 8px 7px 12px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: color-mix(in srgb, var(--z-charge) 10%, transparent);
    }
    .seg.theme button {
      font-size: 13px;
      padding: 5px 14px;
    }
    .seg {
      display: inline-flex;
      border: 1px solid var(--z-border);
      border-radius: 999px;
      overflow: hidden;
      flex: none;
    }
    .seg button {
      border: 0;
      background: transparent;
      color: var(--z-muted);
      font: inherit;
      font-size: 12px;
      padding: 3px 10px;
      cursor: pointer;
    }
    .seg button.on {
      background: var(--z-text);
      color: var(--z-bg);
      font-weight: 600;
    }
    .ename {
      flex: 1;
      min-width: 0;
      font-size: 13px;
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .ename small {
      display: block;
      font-weight: 400;
      font-size: 11.5px;
      color: var(--z-muted);
      word-break: break-all;
    }
    .aircos {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-bottom: 14px;
    }
    .aircos h3 {
      margin: 0;
      font-size: 16px;
    }
    .aircos p {
      margin: 0;
    }
    /* OPDRACHT-afknijpen-meerdere-omvormers */
    .invs {
      margin: 4px 0 8px;
    }
    .inv {
      background: var(--z-card);
    }
    .inv.fixed {
      border: 1px dashed color-mix(in srgb, var(--z-muted) 55%, transparent);
      background: transparent;
    }
    .inv.fixed .hint {
      display: block;
      font-size: 12.5px;
    }
    .inv .aname {
      flex: 0 1 240px;
    }
    .inv.fixed .achead {
      justify-content: flex-start;
      margin-bottom: 4px;
    }
    .inv .achead .link {
      margin-left: auto;
    }
    .fixname {
      font-size: 15px;
    }
    .role {
      flex: none;
      padding: 2px 9px;
      border: 1px solid var(--z-border);
      border-radius: 99px;
      color: var(--z-muted);
      font-size: 12px;
      white-space: nowrap;
    }
    .role.regulator {
      color: var(--z-charge);
      border-color: color-mix(in srgb, var(--z-charge) 45%, transparent);
    }
    .role.unit {
      color: var(--z-warn-text);
      border-color: color-mix(in srgb, var(--z-warn-text) 45%, transparent);
    }
    .role.export_limit {
      color: var(--z-export);
      border-color: color-mix(in srgb, var(--z-export) 45%, transparent);
    }
    .ac {
      border: 1px solid var(--z-border);
      border-radius: 12px;
      padding: 12px 14px;
    }
    .achead {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 10px;
    }
    .aname {
      flex: 1;
      min-width: 0;
      max-width: 320px;
      padding: 6px 8px;
      border: 1px solid transparent;
      border-radius: 8px;
      background: transparent;
      color: var(--z-text);
      font: inherit;
      font-size: 15px;
      font-weight: 600;
      text-align: left;
    }
    .aname:hover,
    .aname:focus {
      border-color: var(--z-border);
    }
    .agrid {
      display: grid;
      grid-template-columns: minmax(120px, 190px) 1fr;
      gap: 8px 12px;
      align-items: start;
      font-size: 13px;
    }
    .agrid > label,
    .agrid > .alabel {
      padding-top: 8px;
      color: var(--z-muted);
      font-size: 13px;
      font-weight: 500;
    }
    .tbox {
      grid-column: 1 / -1;
      margin-top: 4px;
      padding: 12px 14px;
      border-radius: 10px;
      background: color-mix(in srgb, var(--z-charge) 12%, transparent);
      border: 1px solid color-mix(in srgb, var(--z-charge) 35%, transparent);
      display: grid;
      gap: 10px;
    }
    .agrid .chips {
      justify-content: flex-start;
      flex-wrap: wrap;
    }
    .achead .link {
      font-size: 13px;
      font-weight: 500;
      color: var(--z-muted);
    }
    .afield {
      display: flex;
      flex-direction: column;
      gap: 3px;
      min-width: 0;
    }
    .afield > .linkish {
      align-self: flex-start;
      padding: 0;
    }
    .afield .hint {
      color: var(--z-muted);
      font-size: 12px;
    }
    .addac {
      padding: 10px;
      border: 1px dashed var(--z-border);
      border-radius: 12px;
      background: none;
      color: var(--z-muted);
      font: inherit;
      cursor: pointer;
    }
    @media (max-width: 600px) {
      .agrid {
        grid-template-columns: 1fr;
      }
      .agrid > label,
      .agrid > .alabel {
        padding-top: 0;
      }
    }
    .chips {
      display: flex;
      flex-wrap: wrap;
      justify-content: flex-end;
      gap: 6px;
      margin: 0;
      padding: 0;
      list-style: none;
    }
    .chip {
      display: inline-flex;
      align-items: center;
      gap: 2px;
      min-height: 36px;
      padding: 0 12px;
      border: 1px solid var(--z-border);
      border-radius: 999px;
      background: var(--z-bg);
      color: var(--z-text);
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }
    li.chip {
      padding: 0 2px 0 12px;
      border-top: 1px solid var(--z-border);
    }
    .chip[aria-pressed="true"],
    .chip.on {
      background: var(--z-info-bg);
      border-color: var(--z-charge);
      font-weight: 600;
    }
    .bar {
      position: sticky;
      bottom: 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding: 12px 14px;
      border-radius: 12px;
      background: var(--z-card);
      border: 1px solid var(--z-charge);
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
    }
    .barrow {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-size: 14px;
    }
    .buttons {
      display: flex;
      gap: 8px;
    }
    .buttons button {
      min-height: 40px;
      padding: 0 16px;
      border-radius: 10px;
      font: inherit;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }
    .ghost {
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-text);
    }
    .primary {
      border: 0;
      background: var(--z-text);
      color: var(--z-on-text);
    }
    /* Off: an outlined track like the input fields, with a muted knob; on: the accent colour. The
       right edge lines up with the input fields (the unit column is 44 px + 6 px gap). */
    .switch {
      width: 48px;
      height: 28px;
      margin-right: 50px;
      padding: 0;
      border-radius: 999px;
      border: 1px solid var(--z-border);
      background: var(--z-track);
      position: relative;
      cursor: pointer;
      box-sizing: border-box;
    }
    .switch span {
      position: absolute;
      top: 3px;
      left: 3px;
      width: 20px;
      height: 20px;
      border-radius: 50%;
      background: var(--z-text);
      opacity: 0.55;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
      transition: left 0.15s;
    }
    .switch[aria-checked="true"] {
      background: var(--z-charge);
      border-color: var(--z-charge);
    }
    .switch[aria-checked="true"] span {
      left: 23px;
      background: #fff;
      opacity: 1;
    }
    :disabled {
      cursor: not-allowed;
    }
    @media (max-width: 700px) {
      .card {
        padding: 16px;
      }
      .groups {
        max-width: none;
        flex-direction: row;
        flex-wrap: wrap;
      }
      .groups small {
        display: none;
      }
      .groups button {
        width: auto;
      }
      .control {
        width: 100%;
      }
      .entitycol,
      .entityrow,
      .control .pickwrap {
        width: 100%;
      }
      .entityrow {
        display: flex;
      }
      .multi:has(.elist) {
        width: 100%;
        max-width: none;
      }
      .control .pickwrap,
      .entityrow > .pickwrap,
      .multi .pickwrap,
      .entityrow > .pickwrap:focus-within,
      .multi .pickwrap:focus-within {
        flex: 1;
        width: auto;
        max-width: none;
        min-width: 0;
      }
      input.pick {
        width: 100%;
        max-width: none;
      }
    }

    .sfprev {
      grid-column: 1 / -1;
      width: 100%;
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 10px 14px;
      margin: -4px 0 8px;
      border-radius: 10px;
      background: var(--z-track);
      list-style: none;
    }
    .sfprev .sfrow {
      display: flex;
      width: 100%;
      justify-content: space-between;
      gap: 12px;
      font-size: 14px;
    }
    .sfprev .num {
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }
    .sfprev b.good,
    .sfprev b.useit {
      color: var(--z-export);
    }
    .sfprev b.bad {
      color: var(--z-deliver);
    }
  `;
}

declare global {
  interface HTMLElementTagNameMap {
    "zephyr-settings": ZephyrSettings;
  }
}

/** OPDRACHT-ui-opslag-niet-gepubliceerd: the warning under a tariff field the supplier does not publish. */
export function missingKey(key: string): string {
  if (key === "tariff_markup_import") return "settings.table_missing_import";
  if (key === "tariff_markup_export" || key === "tariff_markup_export_in_saldo")
    return "settings.table_missing_export";
  if (key === "tariff_certificates_kwh")
    return "settings.table_missing_certificates";
  return "settings.table_missing_other";
}

/** The supplier's name when it does not publish the markup on purchase and the user left it empty; else null. */
export function missingImportMarkup(
  view: SettingsView | undefined,
): string | null {
  const fields = (view?.groups ?? []).flatMap((g) => g.fields);
  const f = fields.find((x) => x.key === "tariff_markup_import");
  if (
    !f?.table ||
    f.table.value !== null ||
    (f.in_use !== null && f.in_use !== undefined)
  )
    return null;
  const supplier = fields.find((x) => x.key === "tariff_supplier");
  return (
    supplier?.choices?.find((c) => c.value === view?.supplier)?.label ??
    view?.supplier ??
    ""
  );
}
