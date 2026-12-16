/** OPDRACHT-afknijpen-meerdere-omvormers: the inverters ZEPHYR curtails at a negative export price. */

export type InverterKind = "limit" | "switch" | "export_limit";
export type InverterRole = "regulator" | "unit" | "export_limit";

export const INVERTER_KINDS: readonly InverterKind[] = [
  "limit",
  "switch",
  "export_limit",
];

/** As `settings/get` gives it (`curtail_inverters`). */
export interface InverterSetting {
  id: string;
  name: string;
  kind: InverterKind;
  entity: string;
  rated_w: number | null;
  role?: InverterRole;
  /** OPDRACHT-ui-omvormer-schakelaar-en-minimum: only with `kind: "limit"`; absent on an older backend. */
  switch_entity?: string | null;
  /** What it still delivers at 0 %, W (0–2000). */
  min_w?: number | null;
}

/** One inverter being edited; ``id`` empty for a new one. */
export interface InverterDraft {
  id: string;
  name: string;
  kind: InverterKind;
  entity: string;
  /** As typed; "" = none. */
  rated: string;
  /** On/off switch next to the limit ("" = none). */
  sw: string;
  /** Power at 0 %, as typed ("" = 0). */
  min: string;
}

/** On the Now card (`now.curtail.inverters`). */
export interface InverterNow {
  id: string;
  name: string | null;
  kind: InverterKind;
  role: InverterRole;
  rated_w: number | null;
  curtailed: boolean;
  percent: number | null;
  off: boolean;
  /** Switched off by ZEPHYR (negative price), with its switch. */
  off_by_zephyr?: boolean;
  /** Just switched on again: starting up. */
  starting?: boolean;
}

/** The backend knows the switch and the minimum (it sends the fields). */
export function switchSupported(list: InverterSetting[]): boolean {
  return list.some((i) => "switch_entity" in i);
}

export function toInverterDrafts(list: InverterSetting[]): InverterDraft[] {
  return list.map((i) => ({
    id: i.id,
    name: i.name ?? "",
    kind: i.kind,
    entity: i.entity ?? "",
    rated: i.rated_w ? String(Math.round(i.rated_w)) : "",
    sw: i.switch_entity ?? "",
    min: i.min_w ? String(Math.round(i.min_w)) : "",
  }));
}

export function newInverter(): InverterDraft {
  return {
    id: "",
    name: "",
    kind: "limit",
    entity: "",
    rated: "",
    sw: "",
    min: "",
  };
}

/** The power at 0 % in W (0–2000, steps of 10), or null when not a valid number. */
export function minOf(d: InverterDraft): number | null {
  if (!d.min.trim()) return 0;
  const v = Number(d.min.replace(",", "."));
  return Number.isFinite(v) && v >= 0 && v <= 2000
    ? Math.round(v / 10) * 10
    : null;
}

export function ratedOf(d: InverterDraft): number | null {
  const v = Number(d.rated.replace(",", "."));
  return d.rated.trim() && Number.isFinite(v) && v > 0 ? v : null;
}

/** The role, as the backend gives it: the largest limit with a rated power regulates. */
export function inverterRoles(list: InverterDraft[]): InverterRole[] {
  let reg = -1;
  list.forEach((d, i) => {
    const w = ratedOf(d);
    if (
      d.kind === "limit" &&
      w !== null &&
      (reg < 0 || w > (ratedOf(list[reg]) ?? 0))
    )
      reg = i;
  });
  return list.map((d, i) =>
    d.kind === "export_limit"
      ? "export_limit"
      : i === reg
        ? "regulator"
        : "unit",
  );
}

export function invertersChanged(
  a: InverterDraft[],
  b: InverterDraft[],
): boolean {
  return JSON.stringify(a) !== JSON.stringify(b);
}

/** Checks before sending; the same keys as the backend (`index.entity`, `index.rated_w`). */
export function inverterErrors(list: InverterDraft[]): Record<string, string> {
  const errors: Record<string, string> = {};
  list.forEach((d, i) => {
    const domain = d.kind === "limit" ? "number" : "switch";
    if (!d.entity) errors[`${i}.entity`] = "required";
    else if (!d.entity.startsWith(`${domain}.`))
      errors[`${i}.entity`] = `not_${domain}`;
    if (d.rated.trim() && ratedOf(d) === null)
      errors[`${i}.rated_w`] = "bad_number";
    else if (d.kind === "limit" && ratedOf(d) === null)
      errors[`${i}.rated_w`] = "required";
    if (d.kind === "limit" && d.sw) {
      if (!d.sw.startsWith("switch."))
        errors[`${i}.switch_entity`] = "not_switch";
      if (minOf(d) === null) errors[`${i}.min_w`] = "bad_min";
    }
  });
  return errors;
}

/** For the update; `withSwitch` only when the backend knows the fields. */
export function inverterPayload(
  list: InverterDraft[],
  withSwitch = false,
): Record<string, unknown>[] {
  return list.map((d) => {
    const sw = d.kind === "limit" && d.sw ? d.sw : null;
    return {
      ...(d.id ? { id: d.id } : {}),
      name: d.name.trim(),
      kind: d.kind,
      entity: d.entity,
      rated_w: d.kind === "export_limit" ? null : ratedOf(d),
      ...(withSwitch
        ? { switch_entity: sw, min_w: sw ? minOf(d) || null : null }
        : {}),
    };
  });
}
