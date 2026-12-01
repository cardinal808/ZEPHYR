// More air conditioners not from the battery (OPDRACHT-meerdere-aircos §6): pure helpers for
// Instellingen → Grote verbruikers (group key `corrections`) and the card Now.
import type { EntityChoice } from "./settings-edit";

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
}

/** What the form edits; ``id`` empty for a new one (the backend gives it one). */
export interface AircoDraft {
  id: string;
  name: string;
  energy_entity: string;
  power_entity: string;
  voltage_entity: string;
  climate_entity: string;
  floor: string;
  /** UI only: the outdoor unit (card) it belongs to; the same counter = the same unit. */
  group: string;
}

/** The meter fields: one per outdoor unit, the same for every indoor unit on it. */
export const METER_FIELDS = [
  "energy_entity",
  "power_entity",
  "voltage_entity",
] as const;

export const AIRCO_FIELDS = [
  "energy_entity",
  "power_entity",
  "voltage_entity",
  "climate_entity",
] as const;
export type AircoField = (typeof AIRCO_FIELDS)[number];

export function toDrafts(list: AircoSetting[]): AircoDraft[] {
  return list.map((a) => ({
    id: a.id,
    name: a.name ?? "",
    energy_entity: a.energy_entity ?? "",
    power_entity: a.power_entity ?? "",
    voltage_entity: a.voltage_entity ?? "",
    climate_entity: a.climate_entity ?? "",
    floor: a.floor ?? "",
    group: a.energy_entity ? `e:${a.energy_entity}` : `a:${a.id}`,
  }));
}

let nextGroup = 0;

/** A new air conditioner; with `on`, an extra indoor unit on that one's outdoor unit (its meters). */
export function newDraft(on?: AircoDraft): AircoDraft {
  return {
    id: "",
    name: "",
    energy_entity: on?.energy_entity ?? "",
    power_entity: on?.power_entity ?? "",
    voltage_entity: on?.voltage_entity ?? "",
    climate_entity: "",
    floor: "",
    group: on ? on.group : `n:${++nextGroup}`,
  };
}

/** Indices per outdoor unit, in the order of their first indoor unit. */
export function aircoGroups(list: AircoDraft[]): number[][] {
  const by = new Map<string, number[]>();
  list.forEach((d, i) => {
    const g = by.get(d.group);
    if (g) g.push(i);
    else by.set(d.group, [i]);
  });
  return [...by.values()];
}

const POWER_UNITS = new Set(["W", "kW"]);
const CURRENT_UNITS = new Set(["A", "mA"]);

/** W/kW → power, A/mA → current, else null (as the backend, OPDRACHT §1b). */
export function meterKind(
  unit: unknown,
  deviceClass: unknown = null,
): MeterKind | null {
  if (typeof unit === "string" && POWER_UNITS.has(unit)) return "power";
  if (typeof unit === "string" && CURRENT_UNITS.has(unit)) return "current";
  if (
    (unit === null || unit === undefined) &&
    (deviceClass === "power" || deviceClass === "current")
  )
    return deviceClass;
  return null;
}

type States =
  Record<string, { attributes?: Record<string, unknown> }> | undefined;

/** The kind of the chosen meter from its state ("bad" for another unit, null when none or unknown). */
export function draftMeterKind(
  d: AircoDraft,
  states: States,
): MeterKind | "bad" | null {
  if (!d.power_entity) return null;
  const a = states?.[d.power_entity]?.attributes;
  if (!a) return null;
  return meterKind(a.unit_of_measurement, a.device_class) ?? "bad";
}

/** Required fields per air conditioner; key ``<index>.<field>``. */
export function draftErrors(
  drafts: AircoDraft[],
  states: States,
): Record<string, string> {
  const out: Record<string, string> = {};
  drafts.forEach((d, i) => {
    if (!d.energy_entity) out[`${i}.energy_entity`] = "required";
    if (draftMeterKind(d, states) === "bad")
      out[`${i}.power_entity`] = "bad_unit";
  });
  return out;
}

/** The list for ``zephyr/aircos/update``; a voltage only goes with a current meter. */
export function toPayload(
  drafts: AircoDraft[],
  states: States,
): Record<string, unknown>[] {
  return drafts.map((d) => {
    const current = draftMeterKind(d, states) === "current";
    return {
      ...(d.id ? { id: d.id } : {}),
      name: d.name.trim(),
      energy_entity: d.energy_entity,
      power_entity: d.power_entity || null,
      voltage_entity: current ? d.voltage_entity || null : null,
      climate_entity: d.climate_entity || null,
      floor: d.floor || null,
    };
  });
}

export function draftsChanged(a: AircoDraft[], b: AircoDraft[]): boolean {
  return JSON.stringify(a) !== JSON.stringify(b);
}

/** Choices with the suggested ones first, in the suggestions' order. */
export function suggestedFirst(
  choices: EntityChoice[],
  suggested: string[] = [],
): EntityChoice[] {
  const rank = new Map(suggested.map((id, i) => [id, i]));
  return [...choices].sort((a, b) => {
    const ra = rank.get(a.id) ?? Infinity;
    const rb = rank.get(b.id) ?? Infinity;
    return ra === rb ? 0 : ra - rb;
  });
}

/** Name of an air conditioner: its own, else "Airco" for one, "Airco n" for more. */
export function aircoName(
  name: string | null | undefined,
  index: number,
  count: number,
  base: string,
): string {
  if (name && name.trim()) return name.trim();
  return count > 1 ? `${base} ${index + 1}` : base;
}

/** Air conditioners on one meter (multi-split, OPDRACHT-ui-airco-gedeelde-meter): the others with the same counter. */
export function sharedWith(list: AircoDraft[], i: number): number[] {
  const e = list[i]?.energy_entity;
  if (!e) return [];
  return list.flatMap((d, j) => (j !== i && d.energy_entity === e ? [j] : []));
}

/**
 * As the backend's `meter_warning`, but on the draft (so it shows while editing):
 * - `power_differs`: same counter, another power meter than the first of the group (that one is used);
 * - `power_shared`: same power meter as an air conditioner with another counter (it would count twice).
 */
export function meterWarning(
  list: AircoDraft[],
  i: number,
): { code: "power_differs" | "power_shared"; first: number } | null {
  const d = list[i];
  if (!d) return null;
  const group = [i, ...sharedWith(list, i)].sort((a, b) => a - b);
  const first = group[0];
  if (
    first !== i &&
    d.power_entity &&
    list[first].power_entity &&
    d.power_entity !== list[first].power_entity
  )
    return { code: "power_differs", first };
  if (d.power_entity) {
    const j = list.findIndex(
      (o, k) =>
        k !== i &&
        o.power_entity === d.power_entity &&
        o.energy_entity !== d.energy_entity,
    );
    if (j >= 0) return { code: "power_shared", first: j };
  }
  return null;
}

/** "Slaapkamer", "Slaapkamer en Werkkamer", "A, B en C". */
export function nameList(names: string[], and: string): string {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} ${and} ${names[names.length - 1]}`;
}
