// The air conditioner that may not run on the battery, in the card Now (SPEC-ui-airco §3.1, UI-A1).
import { watts } from "./format";
import { t, type Lang } from "./i18n";

export interface Excluded {
  active: boolean;
  power_w: number;
  excluded_w: number;
  mode: string | null;
  action: string | null;
  blocked_modes: string[];
  has_climate: boolean;
  seconds_since_step: number | null;
  mean_step_interval_s: number | null;
  last_step_kwh: number;
  quality: "ok" | "fading" | "starting" | "no_climate";
  /** Every air conditioner (0.8.116); the fields above are the total and airco 1. */
  items?: ExcludedItem[];
}

export interface ExcludedItem {
  id: string;
  name: string | null;
  floor: string | null;
  power_w: number;
  active: boolean;
  quality?: string;
  /** ``power`` (W meter), ``current`` (A meter) or ``counter`` (estimate). */
  power_source?: string;
  /** Other air conditioners on the same meter; power_w is then the whole meter's. */
  shared_with?: string[];
}

/** Items per meter: a shared meter once, its names joined with " + " (power of the meter, once). */
export function meterGroups<T extends { id: string; shared_with?: string[] }>(
  items: T[],
): T[][] {
  const seen = new Set<string>();
  const out: T[][] = [];
  for (const a of items) {
    if (seen.has(a.id)) continue;
    const ids = new Set([a.id, ...(a.shared_with ?? [])]);
    const group = items.filter((b) => ids.has(b.id));
    for (const b of group) seen.add(b.id);
    out.push(group);
  }
  return out;
}

/** Below this the air conditioner has no power yet (W). */
const NO_POWER_W = 10;

/**
 * An air conditioner that runs but has no power yet: no W or A meter and no counter step since a
 * restart. ``id`` of the consumer on Stroom; without ``items`` (older backend) only airco 1.
 */
export function aircoPending(
  ex: Excluded | null | undefined,
  id: string,
): boolean {
  if (!ex) return false;
  const item = ex.items?.find((i) => i.id === id);
  if (item)
    return (
      item.active &&
      item.power_w < NO_POWER_W &&
      (item.power_source ?? "counter") === "counter"
    );
  return (
    !ex.items?.length && id === "airco" && ex.active && ex.power_w < NO_POWER_W
  );
}

export interface AircoLine {
  text: string;
  /** The line is about a load that may use the battery (shown grey). */
  allowed: boolean;
  /** Show the label "estimate" with its explanation. */
  estimate: string | null;
  icon: "heat" | "cool" | null;
  /** With more than one: the ones running, "Woonkamer 1.200 W · Slaapkamer 380 W". */
  detail?: string | null;
  /** Running without power yet: the label "schatting volgt" (OPDRACHT-meerdere-aircos, Bjorn 30-11). */
  pending?: boolean;
}

const IDLE = new Set(["idle", "off"]);

/** Power in whole watts, "1.234 W" (Bjorn 28-11). */
function kw(w: number, locale: string): string {
  return watts(w, locale);
}

/** The line for the card Now, or null when there is nothing to say (not set up, or the airco is off). */
export function aircoLine(
  ex: Excluded | null | undefined,
  lang: Lang,
  locale: string,
): AircoLine | null {
  if (!ex) return null;
  const icon = ex.mode === "heat" ? "heat" : ex.mode === "cool" ? "cool" : null;
  const items = ex.items ?? [];
  const many = items.length > 1;
  if (ex.active) {
    let text =
      ex.power_w > 0
        ? t(lang, many ? "airco.blocked_many" : "airco.blocked", {
            kw: kw(ex.power_w, locale),
          })
        : t(lang, many ? "airco.blocked_many_unknown" : "airco.blocked_on");
    if (ex.excluded_w > 0 && ex.excluded_w < ex.power_w - 50)
      text += ` ${t(lang, "airco.kept_off", { kw: kw(ex.excluded_w, locale) })}`;
    const estimate =
      ex.quality === "fading" || ex.quality === "starting"
        ? t(lang, "airco.estimate_more", {
            kwh: new Intl.NumberFormat(locale, {
              maximumFractionDigits: 2,
            }).format(ex.last_step_kwh || 0.25),
          })
        : null;
    const label = (a: ExcludedItem) =>
      a.name || t(lang, "airco.nth", { n: items.indexOf(a) + 1 });
    const detail = many
      ? meterGroups(items)
          .filter((g) => g.some((a) => a.active))
          .map(
            (g) =>
              `${g.map(label).join(" + ")} ${
                g.every((a) => aircoPending(ex, a.id))
                  ? t(lang, "airco.on_pending")
                  : kw(g[0].power_w, locale)
              }`,
          )
          .join(" · ")
      : null;
    const pending = !many && ex.power_w <= 0;
    return {
      text,
      allowed: false,
      estimate: pending ? null : estimate,
      icon,
      detail,
      pending,
    };
  }
  if (
    ex.has_climate &&
    ex.mode &&
    ex.mode !== "off" &&
    ex.action &&
    !IDLE.has(ex.action)
  ) {
    return {
      text: t(lang, "airco.allowed", {
        mode: t(lang, `settings.options.${ex.mode}`).toLowerCase(),
      }),
      allowed: true,
      estimate: null,
      icon,
    };
  }
  return null;
}

/**
 * For the house picture, where each consumer has its own place: a shared meter's power stays with
 * the first air conditioner of the group; the others get 0 W and `shared_note` (so sums count the
 * meter once and the picture says "gedeelde meter" there).
 */
export function countOnce<
  T extends {
    id: string;
    power_w: number | null;
    today_kwh: number | null;
    shared_with?: string[];
  },
>(devices: T[]): (T & { shared_note?: boolean })[] {
  const done = new Set<string>();
  return devices.map((d) => {
    if (!d.shared_with?.length) return d;
    if (d.shared_with.some((id) => done.has(id))) {
      done.add(d.id);
      return { ...d, power_w: 0, today_kwh: 0, shared_note: true };
    }
    done.add(d.id);
    return d;
  });
}
