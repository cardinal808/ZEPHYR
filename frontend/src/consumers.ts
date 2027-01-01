// OPDRACHT-ui-verbruikers-een-lijst: one list *Consumers* instead of *Appliances* and *Large
// consumers*. One consumer has a kind and four independent choices (plan, battery, forecast, grid);
// the kind only sets the defaults. Contract: `zephyr/consumers` (+ `/update`, `/remove`).
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";
import { element } from "./define";
import { HVAC_MODES, type SetsBreaker } from "./aircos-edit";
import { t, type Lang } from "./i18n";
import "./pick";
import { displayTime } from "./time-input";
import type { PickOption } from "./pick";

export type Kind =
  | "dishwasher"
  | "washer"
  | "dryer_heat_pump"
  | "dryer_condenser"
  | "boiler_electric"
  | "boiler_heatpump"
  | "airco"
  | "heat_pump"
  | "ev"
  | "quooker"
  | "other";

export const KINDS: Kind[] = [
  "dishwasher",
  "washer",
  "dryer_heat_pump",
  "dryer_condenser",
  "boiler_electric",
  "boiler_heatpump",
  "airco",
  "heat_pump",
  "ev",
  "quooker",
  "other",
];

export type PlanMode = "none" | "run" | "energy" | "external";
export type Forecast = "learn" | "outdoor" | "irregular";
export type TimeMode = "ready" | "start" | "cheapest";

export interface ConsumerEntities {
  power?: string | null;
  energy?: string | null;
  extra_energy?: string[] | null;
  /** #888: more power meters of a large consumer (a backup heater), added up. Always [] on an
   * appliance. An empty string is a new row without a choice yet; it is not sent. */
  extra_power?: string[] | null;
  voltage?: string | null;
  climate?: string | null;
  switch?: string | null;
}

/** One consumer as `zephyr/consumers` gives it. */
export interface Consumer {
  id: string;
  /** "appliance" for a washer, dishwasher or dryer; a large consumer otherwise. */
  store?: string;
  name: string;
  kind: Kind;
  entities: ConsumerEntities;
  plan_mode: PlanMode;
  not_from_battery: boolean;
  excluded_modes: string[];
  forecast: Forecast;
  heating_limit_c?: number | null;
  cooling_limit_c?: number | null;
  outdoor_entity?: string | null;
  sets_breaker: SetsBreaker | null;
  floor?: string | null;
  outside?: boolean;
  max_power_w?: number | null;
  // run
  time_mode?: TimeMode;
  time?: string | null;
  /** *Ready at* only: not before this time (window over midnight allowed). */
  time_from?: string | null;
  after_washer?: string | null;
  // energy
  power_w?: number | null;
  kwh_per_day?: number | null;
  ready_at?: string[];
  interruptible?: boolean;
  switch_by_zephyr?: boolean;
  learned?: { runs: number; days: number };
  /** #817, per programme without a power sensor: kWh and minutes of one programme; null = the
   * kind's default. */
  run_kwh?: number | null;
  run_minutes?: number | null;
  /** #939: a sensor with the chosen programme's duration, or when it is done; read when planning. */
  duration_entity?: string | null;
  /** #817: what the planner counts with per programme, and where it comes from. */
  profile?: {
    kwh: number;
    minutes: number;
    source: "learned" | "filled" | "default";
  } | null;
  learned_power_w?: number | null;
  learned_kwh_day?: number | null;
  /** `zephyr_control`: owned by ZEPHYR Control, read only. */
  by?: string | null;
  /** Per choice what is missing, e.g. `{"plan_mode.energy": ["power_meter"]}`. */
  needs?: Record<string, string[]>;
  /** The other consumer on the same meter (on both of the pair), else null. Absent on an older backend. */
  duplicate?: { id: string; name: string } | null;
  /** OPDRACHT-verbruiker-opslaan-faalt §3 (#720): keys of `entities` whose entity is not in Home
   * Assistant (any more): energy, power, voltage, climate, switch, `extra_energy.N` or
   * `extra_power.N`. */
  missing_entities?: string[];
  /** On a merged appliance: the id of the large consumer inside it (no longer a row of its own). */
  merged_with?: string | null;
  /** Two large consumers on one device (#612): false on the one that does not count. */
  counted?: boolean;
  /** Owned by ZEPHYR Control while Control is not loaded: it may be removed with `force`. */
  control_gone?: boolean;
}

export type KindDefaults = Pick<
  Consumer,
  "plan_mode" | "not_from_battery" | "excluded_modes" | "forecast"
> &
  Partial<Pick<Consumer, "time_mode" | "interruptible">>;

/** Audit 5.3: the weather choice shows when a consumer follows the outdoor temperature, or when one
 * was chosen (so it can be set back to automatic). */
export function showsWeather(
  weather: { chosen: string | null },
  list: Pick<Consumer, "forecast">[],
): boolean {
  return Boolean(weather.chosen) || list.some((c) => c.forecast === "outdoor");
}

export interface ConsumersView {
  consumers: Consumer[];
  kinds: Partial<Record<Kind, KindDefaults>>;
  can_edit?: boolean;
  /** The user's own order; absent on a backend that does not keep it (then no *Order* button). */
  order?: ConsumerOrder | null;
  /** Audit 5.3: the weather forecast for the outdoor temperature; chosen null = automatic (used). */
  weather?: { chosen: string | null; used: string | null } | null;
}

/** Groups top to bottom, and per group the consumer ids top to bottom. Whatever is missing
 * follows in the default order (groups) or by name (consumers). */
export interface ConsumerOrder {
  groups: string[];
  items: Record<string, string[]>;
}

/** Which plan modes a kind can have (the backend answers `not_for_kind` otherwise). */
export function allowedModes(kind: Kind): PlanMode[] {
  if (
    ["dishwasher", "washer", "dryer_heat_pump", "dryer_condenser"].includes(
      kind,
    )
  )
    return ["run"];
  if (kind === "ev") return ["external"];
  if (kind === "airco") return ["none"];
  if (kind === "other") return ["none", "run", "energy"];
  return ["none", "energy"];
}

/** The fields `zephyr/consumers/update` takes; view-only fields (learned, needs, by, …) stay out. */
const SEND: (keyof Consumer)[] = [
  "id",
  "name",
  "kind",
  "entities",
  "plan_mode",
  "not_from_battery",
  "excluded_modes",
  "forecast",
  "sets_breaker",
  "floor",
  "heating_limit_c",
  "cooling_limit_c",
  "outdoor_entity",
  "time_mode",
  "time",
  "time_from",
  "after_washer",
  "power_w",
  "kwh_per_day",
  "ready_at",
  "interruptible",
  "switch_by_zephyr",
  "run_kwh",
  "run_minutes",
  "duration_entity",
];

/** Fields a user can clear (*Niet vóór* off, no dryer link, no place): sent as null. */
const CLEARABLE: (keyof Consumer)[] = [
  "run_kwh",
  "run_minutes",
  "duration_entity",
  "sets_breaker",
  "floor",
  "time_from",
  "after_washer",
  "outdoor_entity",
];

/** What is sent to save a consumer: only the known fields, a new one without id, and per plan mode
 * only its own fields. */
export function payload(c: Consumer): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const key of SEND)
    if (c[key] !== undefined && c[key] !== null) out[key] = c[key];
  // The backend keeps a field that is not sent: a cleared choice goes as null, else it came back.
  for (const key of CLEARABLE) if (c[key] === null) out[key] = null;
  if (!c.id) delete out.id;
  // #888: a new row without a choice is not a meter.
  if (c.entities.extra_power)
    out.entities = {
      ...c.entities,
      extra_power: c.entities.extra_power.filter((e) => !!e),
    };
  if (c.plan_mode !== "run")
    for (const k of [
      "time_mode",
      "time",
      "time_from",
      "after_washer",
      "run_kwh",
      "run_minutes",
      "duration_entity",
    ])
      delete out[k];
  if (c.plan_mode === "run" && c.time_mode !== "ready") delete out.time_from;
  if (c.plan_mode !== "energy")
    for (const k of ["power_w", "kwh_per_day", "ready_at", "interruptible"])
      delete out[k];
  if (c.plan_mode !== "run" && c.plan_mode !== "energy")
    delete out.switch_by_zephyr;
  return out;
}

/** The kinds that run in programmes (start advice); a dryer can follow the washer. */
export function isDryer(k: Kind): boolean {
  return k === "dryer_heat_pump" || k === "dryer_condenser";
}

/** Apply the kind's defaults to the four choices (*Use the defaults?* → yes). */
export function withDefaults(
  c: Consumer,
  d: KindDefaults | undefined,
): Consumer {
  if (!d) return c;
  return {
    ...c,
    plan_mode: d.plan_mode,
    not_from_battery: d.not_from_battery,
    excluded_modes: [...d.excluded_modes],
    forecast: d.forecast,
    ...(d.time_mode ? { time_mode: d.time_mode } : {}),
    ...(d.interruptible !== undefined
      ? { interruptible: d.interruptible }
      : {}),
  };
}

/** What is lost when the plan mode switches between per run and the others (runs or days). */
export function learnedLost(
  saved: Consumer | undefined,
  draft: Consumer,
): { what: "runs" | "days"; n: number } | null {
  if (!saved) return null;
  const wasRun = saved.plan_mode === "run";
  if (wasRun === (draft.plan_mode === "run")) return null;
  const n = wasRun ? (saved.learned?.runs ?? 0) : (saved.learned?.days ?? 0);
  return n > 0 ? { what: wasRun ? "runs" : "days", n } : null;
}

/** OPDRACHT-verbruiker-opslaan-faalt §3: the meter kinds of the sensors that are gone, once each
 * (an extra counter counts as an energy counter). */
export function goneMeters(c: Pick<Consumer, "missing_entities">): string[] {
  const kinds = (c.missing_entities ?? []).map((k) =>
    k.startsWith("extra_energy.")
      ? "energy"
      : k.startsWith("extra_power.")
        ? "power"
        : k,
  );
  return [...new Set(kinds)];
}

/** #888: extra power meters only for a large consumer, not for an appliance. */
export function takesExtraPower(c: Pick<Consumer, "store">): boolean {
  return c.store !== "appliance";
}

/** The error key of the extra power meters (`in_use`, `not_power`, `not_found`), shown at the list. */
export const EXTRA_POWER_ERROR = "entities.extra_power";

/** #817: the fields kWh and duration per programme show without a power sensor, or while ZEPHYR
 * has learned nothing yet. */
export function showsRunProfile(c: Consumer): boolean {
  return (
    c.plan_mode === "run" &&
    (!c.entities.power || (c.profile != null && c.profile.source !== "learned"))
  );
}

/** Whether a choice is possible: `needs` names what is missing for it. */
export function missing(c: Consumer, choice: string): string[] {
  return c.needs?.[choice] ?? [];
}

export type MeterKind =
  "power" | "energy" | "voltage" | "climate" | "switch" | "duration";

export interface EntityState {
  state?: string;
  attributes?: Record<string, unknown>;
}

const UNITS: Partial<Record<MeterKind, string[]>> = {
  energy: ["wh", "kwh", "mwh"],
  power: ["w", "kw"],
  voltage: ["v"],
};

/** Does this entity fit the meter? Energy: an energy sensor that counts up (total or
 * total_increasing); power, voltage: by device class. A sensor without a device class but with the
 * right unit fits too. */
export function fitsMeter(
  id: string,
  st: EntityState,
  kind: MeterKind,
): boolean {
  const a = st.attributes ?? {};
  if (kind === "climate") return id.startsWith("climate.");
  if (kind === "switch")
    return id.startsWith("switch.") || id.startsWith("input_boolean.");
  if (!id.startsWith("sensor.")) return false;
  const dc = typeof a.device_class === "string" ? a.device_class : null;
  // #939: a programme's duration, or the time it is done.
  if (kind === "duration") return dc === "duration" || dc === "timestamp";
  const unit = String(a.unit_of_measurement ?? "").toLowerCase();
  if (dc === kind)
    return (
      kind !== "energy" ||
      a.state_class === "total" ||
      a.state_class === "total_increasing"
    );
  return !dc && (UNITS[kind] ?? []).includes(unit);
}

/** The options for a meter picker: by friendly name, the id as grey text and searchable. With `all`
 * every sensor. The current value always stays in the list. */
export function meterOptions(
  states: Record<string, EntityState>,
  kind: MeterKind,
  current: string | null | undefined,
  all = false,
): PickOption[] {
  const any = all && kind !== "climate" && kind !== "switch";
  // A saved meter that HA does not know (now) stays visible by its id.
  const missing: PickOption[] =
    current && !states[current] ? [{ value: current, label: current }] : [];
  return [
    ...missing,
    ...Object.entries(states)
      .filter(
        ([id, st]) =>
          id === current ||
          (any ? id.startsWith("sensor.") : fitsMeter(id, st, kind)),
      )
      .map(([id, st]) => {
        const name = String(st.attributes?.friendly_name ?? id);
        return {
          value: id,
          label: name,
          meta: name === id ? undefined : id,
          search: id,
        };
      })
      .sort(
        (a, b) =>
          a.label.localeCompare(b.label) || a.value.localeCompare(b.value),
      ),
  ];
}

/** The pair to offer *Merge* for, on the appliance's row: it has the runs, the other one is the
 * large consumer. Not when either belongs to ZEPHYR Control or the list cannot be edited. */
export function mergeOffer(
  c: Consumer,
  list: Consumer[],
): { appliance_id: string; consumer_id: string; other: string } | null {
  const twin = c.duplicate;
  if (!twin || c.plan_mode !== "run" || c.merged_with || c.by) return null;
  const other = list.find((o) => o.id === twin.id);
  if (other?.by) return null;
  return { appliance_id: c.id, consumer_id: twin.id, other: twin.name };
}

/** The list with the large consumer of a pair right after its appliance, so the notice sits
 * between the two. */
export function pairUp(list: Consumer[]): Consumer[] {
  const twinOf = new Map<string, string>();
  for (const c of list)
    if (c.plan_mode === "run" && c.duplicate) twinOf.set(c.duplicate.id, c.id);
  const out: Consumer[] = [];
  for (const c of list) {
    if (twinOf.has(c.id) && list.some((a) => a.id === twinOf.get(c.id)))
      continue;
    out.push(c);
    const twin = c.plan_mode === "run" ? c.duplicate?.id : undefined;
    const t = twin ? list.find((o) => o.id === twin) : undefined;
    if (t) out.push(t);
  }
  return out;
}

export type GroupKey = "white" | "climate" | "water" | "ev" | "other";

const GROUP_OF: Record<Kind, GroupKey> = {
  dishwasher: "white",
  washer: "white",
  dryer_heat_pump: "white",
  dryer_condenser: "white",
  airco: "climate",
  heat_pump: "climate",
  boiler_electric: "water",
  boiler_heatpump: "water",
  quooker: "water",
  ev: "ev",
  other: "other",
};
const GROUPS: GroupKey[] = ["white", "climate", "water", "ev", "other"];

/** The list in groups by kind, each by name;
 * empty groups are left out. The large consumer of a pair stays right after its appliance. */
export function groupList(
  list: Consumer[],
  order?: ConsumerOrder | null,
): { key: GroupKey; items: Consumer[] }[] {
  const paired = new Set(
    list
      .filter((c) => c.plan_mode === "run" && c.duplicate)
      .map((c) => c.duplicate!.id),
  );
  const group = (c: Consumer): GroupKey => GROUP_OF[c.kind];
  const byName = (a: Consumer, b: Consumer) =>
    a.name.localeCompare(b.name, undefined, { numeric: true });
  const at = (ids: string[] | undefined, id: string) => {
    const i = ids?.indexOf(id) ?? -1;
    return i < 0 ? Infinity : i;
  };
  const groups = [
    ...(order?.groups ?? []).filter((g): g is GroupKey =>
      GROUPS.includes(g as GroupKey),
    ),
    ...GROUPS,
  ].filter((g, i, all) => all.indexOf(g) === i);
  return groups
    .map((key) => ({
      key,
      items: pairUp(
        list
          .filter((c) => group(c) === key && !paired.has(c.id))
          .sort((a, b) => {
            const ids = order?.items[key];
            return at(ids, a.id) - at(ids, b.id) || byName(a, b);
          }),
      ).flatMap((c) => {
        const twin =
          c.plan_mode === "run" && c.duplicate
            ? list.find((o) => o.id === c.duplicate!.id)
            : undefined;
        return twin ? [c, twin] : [c];
      }),
    }))
    .filter((g) => g.items.length);
}

/** `list` with the item at `from` moved to `to`. */
export function moved<T>(list: T[], from: number, to: number): T[] {
  if (to < 0 || to >= list.length || from === to) return list;
  const out = [...list];
  const [x] = out.splice(from, 1);
  out.splice(to, 0, x);
  return out;
}

/** The kinds a consumer can switch to: a merged one keeps its runs. */
export function kindsFor(c: Consumer): Kind[] {
  return c.merged_with
    ? KINDS.filter((k) => allowedModes(k).includes("run"))
    : KINDS;
}

type Chip = {
  key: string;
  tone: string;
  params?: Record<string, string>;
};

/** The chips in the list, in a fixed order. */
export function chips(c: Consumer): Chip[] {
  const out: Chip[] = [];
  if (c.plan_mode === "run")
    out.push(
      c.time_mode === "cheapest" || !c.time
        ? { key: "consumers.chip_run_cheapest", tone: "p" }
        : {
            key:
              c.time_mode === "start"
                ? "consumers.chip_run_start"
                : c.time_from
                  ? "consumers.chip_run_window"
                  : "consumers.chip_run_ready",
            tone: "p",
            params: { time: c.time, from: c.time_from ?? "" },
          },
    );
  if (c.plan_mode === "run" && c.profile)
    out.push({ key: `consumers.chip_profile_${c.profile.source}`, tone: "b" });
  if (c.plan_mode === "energy")
    out.push(
      c.ready_at?.length
        ? {
            key: "consumers.chip_energy_ready",
            tone: "p",
            params: { time: c.ready_at.join(", ") },
          }
        : { key: "consumers.chip_energy_cheapest", tone: "p" },
    );
  if (c.plan_mode === "external")
    out.push({ key: "consumers.chip_external", tone: "p" });
  if (c.kind === "airco" && c.entities.climate) {
    if (c.excluded_modes.length)
      out.push({ key: "consumers.chip_modes", tone: "b" });
  } else if (c.not_from_battery)
    out.push({ key: "consumers.chip_not_battery", tone: "b" });
  if (c.forecast === "outdoor")
    out.push({ key: "consumers.chip_outdoor", tone: "t" });
  if (c.forecast === "irregular")
    out.push({ key: "consumers.chip_irregular", tone: "i" });
  if (c.sets_breaker) out.push({ key: "consumers.chip_breaker", tone: "g" });
  if (c.plan_mode !== "none" && c.entities.switch && c.switch_by_zephyr)
    out.push({ key: "consumers.chip_switch", tone: "g" });
  return out;
}

const ICON: Record<Kind, string> = {
  dishwasher: "mdi:dishwasher",
  washer: "mdi:washing-machine",
  dryer_heat_pump: "mdi:tumble-dryer",
  dryer_condenser: "mdi:tumble-dryer",
  boiler_electric: "mdi:water-boiler",
  boiler_heatpump: "mdi:water-boiler",
  airco: "mdi:air-conditioner",
  heat_pump: "mdi:heat-pump",
  ev: "mdi:ev-station",
  quooker: "mdi:kettle",
  other: "mdi:power-plug",
};

type Call = (msg: Record<string, unknown>) => Promise<unknown>;

@element("zephyr-consumers")
export class ZephyrConsumers extends LitElement {
  @property({ attribute: false }) view?: ConsumersView;
  @property({ attribute: false }) uiLang: Lang = "nl";
  @property({ attribute: false }) call?: Call;
  /** Entity ids per domain for the pickers. */
  /** The HA states, for the meter pickers (friendly name, device class, unit). */
  @property({ attribute: false }) states: Record<string, EntityState> = {};
  /** ZEPHYR is reloading after a save: the list stays, with a note. */
  @property({ type: Boolean }) reloading = false;
  /** Pickers that show all sensors instead of the fitting ones. */
  @state() private allSensors = new Set<string>();
  /** Called after a save or remove, to reload the list. */
  @property({ attribute: false }) changed?: () => void;
  @state() private open: string | null = null;
  @state() private draft: Consumer | null = null;
  @state() private ask: "defaults" | "lost" | null = null;
  @state() private picking = false;
  @state() private errors: Record<string, string> = {};
  @state() private busy = false;
  /** The order being changed (*Order* mode), else null. */
  @state() private ordering: ConsumerOrder | null = null;
  private dragging: { group: string; id: string } | null = null;
  /** Per appliance id the error of its *Merge*. */
  @state() private mergeErr: Record<string, string> = {};
  @state() private weatherBusy = false;
  @state() private weatherErr: string | null = null;

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  private kindName(k: Kind): string {
    return this.tr(`consumers.kinds.${k}`);
  }

  protected override render(): TemplateResult {
    const list = pairUp(this.view?.consumers ?? []);
    return html`<div class="head">
        <p class="muted">${this.tr("consumers.intro")}</p>
        <span class="btns">
          ${
            this.ordering
              ? html`<button
                    type="button"
                    @click=${() => (this.ordering = null)}
                  >
                    ${this.tr("consumers.cancel")}
                  </button>
                  <button
                    type="button"
                    class="pri"
                    ?disabled=${this.busy}
                    @click=${() => void this.saveOrder()}
                  >
                    ${this.tr("consumers.order_done")}
                  </button>`
              : this.view?.can_edit !== false
                ? html`${
                      this.view?.order !== undefined && list.length > 1
                        ? html`<button
                            type="button"
                            @click=${() => this.startOrdering(list)}
                          >
                            ${this.tr("consumers.order")}
                          </button>`
                        : nothing
                    }
                    <button
                      type="button"
                      class="pri"
                      @click=${() => (this.picking = !this.picking)}
                    >
                      + ${this.tr("consumers.add")}
                    </button>`
                : nothing
          }
        </span>
      </div>
      ${this.reloading ? html`<p class="reloading" role="status">${this.tr("consumers.reloading")}</p>` : nothing}
      ${this.picking ? this.renderKinds() : nothing}
      ${this.draft && !this.open ? this.renderForm(this.draft, undefined) : nothing}
      ${
        this.ordering
          ? this.renderOrdering(list)
          : groupList(list, this.view?.order).map(
              (g) =>
                html`<h4 class="grp">
                    ${this.tr(`consumers.groups.${g.key}`)}
                    <span class="muted">${g.items.length}</span>
                  </h4>
                  <ul class="list">
                    ${g.items.map((c) =>
                      this.open === c.id && this.draft
                        ? html`<li class="openrow">
                            ${this.renderForm(this.draft, c)}
                          </li>`
                        : html`${this.renderRow(c)}${this.renderDuplicate(c, list)}`,
                    )}
                  </ul>`,
            )
      }
      ${this.ordering ? nothing : this.renderWeather(list)}`;
  }

  /** Audit 5.3: the weather forecast, under the list when a consumer follows the outdoor
   * temperature or one is chosen. Saving reloads ZEPHYR (the forecast is read at the start). */
  private renderWeather(list: Consumer[]): TemplateResult | typeof nothing {
    const w = this.view?.weather;
    if (!w || !showsWeather(w, list)) return nothing;
    const options = Object.keys(this.states)
      .filter((e) => e.startsWith("weather."))
      .sort();
    const label = (id: string): string =>
      String(this.states[id]?.attributes?.friendly_name ?? id);
    const auto = w.used && !w.chosen ? w.used : options[0];
    const save = async (value: string): Promise<void> => {
      if (!this.call) return;
      this.weatherBusy = true;
      this.weatherErr = null;
      try {
        const r = (await this.call({
          type: "zephyr/consumers/weather",
          weather_entity: value || null,
        })) as { ok?: boolean; errors?: Record<string, string> } | null;
        if (r && r.ok === false) {
          this.weatherErr = r.errors?.weather_entity ?? "invalid";
          return;
        }
        this.changed?.();
      } catch (err) {
        this.weatherErr = (err as { code?: string }).code ?? "invalid";
      } finally {
        this.weatherBusy = false;
      }
    };
    return html`<div class="weather">
      <label for="c-weather">${this.tr("aircos.weather")}</label>
      <select
        id="c-weather"
        ?disabled=${this.view?.can_edit === false || this.weatherBusy}
        @change=${(e: Event) =>
          void save((e.target as HTMLSelectElement).value)}
      >
        <option value="" ?selected=${!w.chosen}>
          ${this.tr("aircos.weather_auto", { name: auto ? label(auto) : "–" })}
        </option>
        ${options.map(
          (o) =>
            html`<option value=${o} ?selected=${o === w.chosen}>
              ${label(o)}
            </option>`,
        )}
      </select>
      ${
        this.weatherErr
          ? html`<small class="warn" role="alert"
              >${this.tr(`aircos.errors.${this.weatherErr}`)}</small
            >`
          : html`<span class="hint">${this.tr("aircos.weather_hint")}</span>`
      }
    </div>`;
  }

  private renderRow(c: Consumer): TemplateResult {
    const meter = c.entities.power ?? c.entities.energy ?? "";
    return html`<li>
      <button type="button" class="row" @click=${() => this.edit(c)}>
        <ha-icon class="ic" .icon=${ICON[c.kind]}></ha-icon>
        <span class="txt">
          <b>${c.name}</b>
          <small
            >${this.kindName(c.kind)}${meter ? ` · ${meter}` : ""}${c.by ? ` · ${this.tr("consumers.by_control")}` : ""}</small
          >
          ${
            c.counted === false && c.duplicate
              ? html`<small class="notcounted"
                  >${this.tr("consumers.not_counted", { name: c.duplicate.name })}</small
                >`
              : nothing
          }
          ${this.renderGone(c)}
          <span class="chips">
            ${chips(c).map(
              (ch) =>
                html`<span class="chip ${ch.tone}"
                  >${this.tr(ch.key, this.timeParams(ch.params))}</span
                >`,
            )}
          </span>
        </span>
        <span class="muted">›</span>
      </button>
    </li>`;
  }

  /** OPDRACHT-verbruiker-opslaan-faalt §3: a chosen sensor that is not in Home Assistant (any more). */
  private renderGone(c: Consumer): TemplateResult | typeof nothing {
    const gone = goneMeters(c);
    if (!gone.length) return nothing;
    const what = gone
      .map((k) => this.tr(`consumers.meter_kind.${k}`))
      .join(", ");
    return html`<small class="warn" role="note"
      >${this.tr("consumers.gone", { what })}</small
    >`;
  }

  private startOrdering(list: Consumer[]): void {
    const groups = groupList(list, this.view?.order);
    this.close();
    this.picking = false;
    this.ordering = {
      groups: groups.map((g) => g.key),
      items: Object.fromEntries(
        groups.map((g) => [g.key, g.items.map((c) => c.id)]),
      ),
    };
  }

  private moveGroup(i: number, to: number): void {
    if (!this.ordering) return;
    this.ordering = {
      ...this.ordering,
      groups: moved(this.ordering.groups, i, to),
    };
  }

  private moveItem(group: string, from: number, to: number): void {
    if (!this.ordering) return;
    const ids = this.ordering.items[group] ?? [];
    this.ordering = {
      ...this.ordering,
      items: { ...this.ordering.items, [group]: moved(ids, from, to) },
    };
  }

  /** *Order* mode: the groups with arrows at the heading, each consumer with a handle to drag
   * (within its group) and arrows. */
  private renderOrdering(list: Consumer[]): TemplateResult {
    const o = this.ordering!;
    const byId = new Map(list.map((c) => [c.id, c]));
    const arrows = (
      i: number,
      n: number,
      move: (to: number) => void,
      name: string,
    ) =>
      html`<span class="arrows">
        <button
          type="button"
          class="ar"
          ?disabled=${i === 0}
          aria-label=${`${name}: ${this.tr("consumers.up")}`}
          @click=${() => move(i - 1)}
        >
          ▲
        </button>
        <button
          type="button"
          class="ar"
          ?disabled=${i === n - 1}
          aria-label=${`${name}: ${this.tr("consumers.down")}`}
          @click=${() => move(i + 1)}
        >
          ▼
        </button>
      </span>`;
    return html`<p class="muted small">${this.tr("consumers.order_hint")}</p>
      ${o.groups.map((g, gi) => {
        const ids = o.items[g] ?? [];
        const name = this.tr(`consumers.groups.${g}`);
        return html`<div class="ogrp">
          <h4 class="grp">
            ${name}
            ${arrows(gi, o.groups.length, (to) => this.moveGroup(gi, to), name)}
          </h4>
          <ul class="list olist">
            ${ids.map((id, i) => {
              const c = byId.get(id);
              if (!c) return nothing;
              return html`<li
                class="orow"
                draggable="true"
                @dragstart=${(e: DragEvent) => {
                  this.dragging = { group: g, id };
                  e.dataTransfer?.setData("text/plain", id);
                }}
                @dragover=${(e: DragEvent) => {
                  if (this.dragging?.group === g) e.preventDefault();
                }}
                @drop=${(e: DragEvent) => {
                  e.preventDefault();
                  const d = this.dragging;
                  this.dragging = null;
                  if (d?.group === g) this.moveItem(g, ids.indexOf(d.id), i);
                }}
                @dragend=${() => (this.dragging = null)}
              >
                <span class="handle" aria-hidden="true">⠿</span>
                <ha-icon class="ic" .icon=${ICON[c.kind]}></ha-icon>
                <b>${c.name}</b>
                ${arrows(i, ids.length, (to) => this.moveItem(g, i, to), c.name)}
              </li>`;
            })}
          </ul>
        </div>`;
      })}`;
  }

  private async saveOrder(): Promise<void> {
    if (!this.call || !this.ordering) return;
    this.busy = true;
    try {
      await this.call({ type: "zephyr/consumers/order", ...this.ordering });
      this.ordering = null;
      this.changed?.();
    } catch (err) {
      this.errors = { order: (err as { code?: string }).code ?? "invalid" };
    } finally {
      this.busy = false;
    }
  }

  /** Under the appliance of a pair on the same meter: one notice with *Merge*. */
  private renderDuplicate(
    c: Consumer,
    list: Consumer[],
  ): TemplateResult | typeof nothing {
    const m = mergeOffer(c, list);
    if (!m || this.view?.can_edit === false) return nothing;
    const err = this.mergeErr[c.id];
    return html`<li class="dup" role="note">
      <ha-icon class="ic" icon="mdi:link-variant"></ha-icon>
      <span class="txt">
        <b>${this.tr("consumers.duplicate", { name: c.name })}</b>
        <small
          >${this.tr("consumers.duplicate_hint", { other: m.other })}</small
        >
        ${err ? html`<small class="warn">${this.tr(`consumers.err.${err}`)}</small>` : nothing}
      </span>
      <button
        type="button"
        class="pri"
        ?disabled=${this.busy}
        @click=${() => void this.merge(m.appliance_id, m.consumer_id)}
      >
        ${this.tr("consumers.merge")}
      </button>
    </li>`;
  }

  private async merge(
    appliance_id: string,
    consumer_id: string,
  ): Promise<void> {
    if (!this.call) return;
    this.busy = true;
    const fail = (code: string) =>
      (this.mergeErr = { ...this.mergeErr, [appliance_id]: code });
    try {
      const r = (await this.call({
        type: "zephyr/consumers/merge",
        appliance_id,
        consumer_id,
      })) as { ok?: boolean; errors?: Record<string, string> } | null;
      if (r && r.ok === false) {
        const code = Object.values(r.errors ?? {})[0] ?? "invalid";
        fail(code);
        if (code === "not_found" || code === "merged") this.changed?.();
        return;
      }
      this.mergeErr = {};
      this.changed?.();
    } catch (err) {
      fail((err as { code?: string }).code ?? "invalid");
    } finally {
      this.busy = false;
    }
  }

  private renderKinds(): TemplateResult {
    return html`<div
      class="kinds"
      role="group"
      aria-label=${this.tr("consumers.pick_kind")}
    >
      ${KINDS.map(
        (k) =>
          html`<button type="button" class="kind" @click=${() => this.add(k)}>
            <ha-icon .icon=${ICON[k]}></ha-icon>${this.kindName(k)}
          </button>`,
      )}
    </div>`;
  }

  private add(kind: Kind): void {
    this.picking = false;
    this.open = null;
    this.errors = {};
    this.draft = withDefaults(
      {
        id: "",
        name: this.kindName(kind),
        kind,
        entities: {},
        plan_mode: "none",
        not_from_battery: false,
        excluded_modes: [],
        forecast: "learn",
        sets_breaker: null,
        time_mode: "ready",
        time: "07:00",
        ready_at: [],
        interruptible: kind === "boiler_electric",
        switch_by_zephyr: false,
      },
      this.view?.kinds[kind],
    );
  }

  private edit(c: Consumer): void {
    this.picking = false;
    this.errors = {};
    this.open = c.id;
    this.draft = structuredClone(c);
  }

  private set(patch: Partial<Consumer>): void {
    if (this.draft) this.draft = { ...this.draft, ...patch };
  }

  private seg<T extends string>(
    values: T[],
    current: T | null | undefined,
    pick: (v: T) => void,
    label: (v: T) => string,
    disabled: (v: T) => boolean = () => false,
  ): TemplateResult {
    return html`<span class="seg">
      ${values.map(
        (v) =>
          html`<button
            type="button"
            class=${v === current ? "on" : ""}
            ?disabled=${disabled(v)}
            aria-pressed=${v === current ? "true" : "false"}
            @click=${() => pick(v)}
          >
            ${label(v)}
          </button>`,
      )}
    </span>`;
  }

  /** A meter picker: the fitting entities by friendly name (search on name and id), with *Show all
   * sensors* for a sensor that has no device class or unit. */
  private entityInput(
    value: string | null | undefined,
    kind: MeterKind,
    pick: (v: string | null) => void,
  ): TemplateResult {
    const all = this.allSensors.has(kind);
    const options = meterOptions(this.states, kind, value, all);
    // Read only (ZEPHYR Control, or a user without rights): shown, not changed.
    const ro = !!this.draft?.by || this.view?.can_edit === false;
    return html`<span class="mpick">
      <zephyr-pick
        .options=${value ? [{ value: "", label: this.tr("consumers.no_meter") }, ...options] : options}
        .pinned=${value ? [""] : []}
        .value=${value ?? null}
        .label=${this.tr(`consumers.meter_kind.${kind}`)}
        .placeholder=${this.tr("consumers.pick_meter")}
        .titles=${{ none: this.tr("consumers.no_hits") }}
        ?disabled=${ro}
        @pick=${(e: CustomEvent<string>) => pick(e.detail || null)}
      ></zephyr-pick>
      ${
        // OPDRACHT-verbruiker-opslaan-faalt §3: the chosen sensor is not in Home Assistant (any more).
        value && Object.keys(this.states).length && !this.states[value]
          ? html`<small class="warn" role="note"
              >${this.tr("consumers.gone_one")}</small
            >`
          : nothing
      }
      ${
        ro || kind === "climate" || kind === "switch"
          ? nothing
          : html`<button
              type="button"
              class="link"
              @click=${() => {
                const next = new Set(this.allSensors);
                if (all) next.delete(kind);
                else next.add(kind);
                this.allSensors = next;
              }}
            >
              ${this.tr(all ? "consumers.fitting_sensors" : "consumers.all_sensors")}
            </button>`
      }
    </span>`;
  }

  /** #888: the extra power meters under the power meter, each with a button to take it away, and
   * a button for one more (mock 29-12). */
  private renderExtraPower(d: Consumer, ro: boolean): TemplateResult {
    const list = d.entities.extra_power ?? [];
    const put = (next: string[]) =>
      this.set({ entities: { ...d.entities, extra_power: next } });
    const err = this.errors[EXTRA_POWER_ERROR];
    return html`${list.map(
      (e, i) =>
        html`<label>${i === 0 ? this.tr("consumers.extra_power") : ""}</label>
          <span class="xrow">
            ${this.entityInput(e || null, "power", (v) =>
              put(list.map((x, j) => (j === i ? (v ?? "") : x))),
            )}
            ${
              ro
                ? nothing
                : html`<button
                    type="button"
                    class="xdel"
                    aria-label=${this.tr("consumers.extra_power_remove")}
                    title=${this.tr("consumers.extra_power_remove")}
                    @click=${() => put(list.filter((_, j) => j !== i))}
                  >
                    ✕
                  </button>`
            }
          </span>`,
    )}
    ${
      err
        ? html`<span></span
            ><small class="warn" role="alert"
              >${this.tr(`consumers.extra_power_err.${err}`)}</small
            >`
        : nothing
    }
    ${
      ro
        ? nothing
        : html`<span></span
            ><span class="mpick">
              <button
                type="button"
                class="link"
                @click=${() => put([...list, ""])}
              >
                + ${this.tr("consumers.extra_power_add")}
              </button>
              <small class="muted"
                >${this.tr("consumers.extra_power_help")}</small
              >
            </span>`
    }`;
  }

  private renderForm(d: Consumer, saved: Consumer | undefined): TemplateResult {
    const ro = !!d.by || this.view?.can_edit === false;
    return html`<form class="form" @submit=${(e: Event) => e.preventDefault()}>
      ${
        d.by
          ? html`<p class="bynote" role="note">
              ${this.tr(d.control_gone ? "consumers.control_gone_note" : "consumers.control_note")}
            </p>`
          : nothing
      }
      ${
        d.counted === false && d.duplicate
          ? html`<p class="bynote" role="note">
              ${this.tr("consumers.not_counted_long", { name: d.duplicate.name })}
            </p>`
          : nothing
      }
      <div class="f">
        <label>${this.tr("consumers.name")}</label>
        <input
          class="in"
          .value=${d.name}
          ?disabled=${ro}
          @input=${(e: Event) => this.set({ name: (e.target as HTMLInputElement).value })}
        />
        <label>${this.tr("consumers.kind")}</label>
        <select
          class="in"
          ?disabled=${ro}
          @change=${(e: Event) => this.switchKind((e.target as HTMLSelectElement).value as Kind)}
        >
          ${kindsFor(d).map((k) => html`<option value=${k} ?selected=${k === d.kind}>${this.kindName(k)}</option>`)}
        </select>
        <label>${this.tr("consumers.power_meter")}</label>
        ${this.entityInput(d.entities.power, "power", (v) => this.set({ entities: { ...d.entities, power: v } }))}
        ${takesExtraPower(d) ? this.renderExtraPower(d, ro) : nothing}
        <label>${this.tr("consumers.energy_meter")}</label>
        ${this.entityInput(d.entities.energy, "energy", (v) => this.set({ entities: { ...d.entities, energy: v } }))}
        ${
          d.merged_with
            ? html`<span></span
                ><small class="muted merged"
                  >${this.tr("consumers.merged_meter")}</small
                >`
            : nothing
        }
        ${
          d.kind === "ev" &&
          d.id &&
          this.view?.consumers.some((c) => c.id === d.id)
            ? html`<label>${this.tr("reserve.title")}</label>
                <button
                  type="button"
                  class="link"
                  @click=${() =>
                    this.dispatchEvent(
                      new CustomEvent("zephyr-reserve", {
                        detail: d.id,
                        bubbles: true,
                        composed: true,
                      }),
                    )}
                >
                  ${this.tr("reserve.open")}
                </button>`
            : nothing
        }
        <label>${this.tr("consumers.floor")}</label>
        <select
          class="in"
          ?disabled=${ro}
          @change=${(e: Event) =>
            this.set({ floor: (e.target as HTMLSelectElement).value || null })}
        >
          <option value="" ?selected=${!d.floor}>
            ${this.tr("consumers.floor_auto")}
          </option>
          ${(
            ["ground", "first", "attic", "basement", "shed", "outside"] as const
          ).map(
            (f) =>
              html`<option value=${f} ?selected=${d.floor === f}>
                ${this.tr(f === "outside" ? "consumers.outside" : `settings.floors.${f}`)}
              </option>`,
          )}
        </select>
        ${
          d.kind === "airco"
            ? html`<label>${this.tr("consumers.climate")}</label>
                ${this.entityInput(d.entities.climate, "climate", (v) => this.set({ entities: { ...d.entities, climate: v } }))}`
            : nothing
        }
      </div>
      ${this.renderPlan(d, ro)} ${this.renderBattery(d, ro)}
      ${this.renderForecast(d, ro)} ${this.renderGrid(d, ro)}
      ${
        Object.keys(this.errors).some((k) => k !== EXTRA_POWER_ERROR)
          ? html`<p class="warn">
              ${Object.entries(this.errors)
                .filter(([k]) => k !== EXTRA_POWER_ERROR)
                .map(([k, v]) => this.tr(`consumers.err.${v}`, { field: k }))
                .join(" ")}
            </p>`
          : nothing
      }
      ${this.ask === "defaults" ? this.renderAskDefaults(d) : nothing}
      ${this.ask === "lost" ? this.renderAskLost(d, saved) : nothing}
      <div class="acts">
        ${
          saved && (!d.by || d.control_gone)
            ? html`<button type="button" @click=${() => void this.removeOne(d)}>
                ${this.tr(d.by ? "consumers.remove_anyway" : "consumers.remove")}
              </button>`
            : nothing
        }
        <button type="button" @click=${() => this.close()}>
          ${this.tr("consumers.cancel")}
        </button>
        ${
          ro
            ? nothing
            : html`<button
                type="button"
                class="pri"
                ?disabled=${this.busy}
                @click=${() => this.trySave(d, saved)}
              >
                ${this.tr("consumers.save")}
              </button>`
        }
      </div>
    </form>`;
  }

  /** A block: open with its controls, or closed with the choice as text. */
  private block(
    title: string,
    summary: string,
    body: TemplateResult,
    open: boolean,
  ): TemplateResult {
    return html`<details class="blk" ?open=${open}>
      <summary><b>${title}</b><span>${summary}</span></summary>
      ${body}
    </details>`;
  }

  private renderPlan(d: Consumer, ro: boolean): TemplateResult {
    const modes = allowedModes(d.kind);
    const needs = (m: PlanMode) => missing(d, `plan_mode.${m}`);
    const greyHint = modes.filter((m) => needs(m).length);
    const body = html`<div class="f">
      <label>${this.tr("consumers.how")}</label>
      ${this.seg(
        modes,
        d.plan_mode,
        (m) => this.set({ plan_mode: m }),
        (m) => this.tr(`consumers.plan_mode.${m}`),
        (m) => ro || needs(m).length > 0,
      )}
      ${
        greyHint.length
          ? html`<span class="hint"
              >${greyHint
                .map((m) =>
                  this.tr("consumers.needs_hint", {
                    choice: this.tr(`consumers.plan_mode.${m}`),
                    what: needs(m)
                      .map((n) => this.tr(`consumers.need.${n}`))
                      .join(", "),
                  }),
                )
                .join(" ")}</span
            >`
          : nothing
      }
      ${d.plan_mode === "run" ? this.runFields(d, ro) : nothing}
      ${d.plan_mode === "energy" ? this.energyFields(d, ro) : nothing}
      ${d.plan_mode === "run" || d.plan_mode === "energy" ? this.switchFields(d, ro) : nothing}
    </div>`;
    return this.block(
      this.tr("consumers.block_plan"),
      this.tr(`consumers.plan_mode.${d.plan_mode}`),
      body,
      d.plan_mode === "run" || d.plan_mode === "energy",
    );
  }

  /** Chip parameters with times written the way the language does (8:00 PM in English). */
  private timeParams(p?: Record<string, string>): Record<string, string> {
    const out: Record<string, string> = {};
    for (const [k, v] of Object.entries(p ?? {}))
      out[k] = /^\d{1,2}:\d{2}$/.test(v) ? displayTime(v, this.uiLang) : v;
    return out;
  }

  private runFields(d: Consumer, ro: boolean): TemplateResult {
    const tm = d.time_mode ?? "ready";
    const washers = (this.view?.consumers ?? []).filter(
      (c) => c.kind === "washer",
    );
    return html`<label>${this.tr("consumers.when")}</label>
      <span class="line">
        ${this.seg<TimeMode>(
          ["ready", "start", "cheapest"],
          tm,
          (v) =>
            this.set({
              time_mode: v,
              time: v === "cheapest" ? null : (d.time ?? "07:00"),
            }),
          (v) => this.tr(`consumers.time_mode.${v}`),
          () => ro,
        )}
        ${
          tm !== "cheapest"
            ? html`<zephyr-time
                .value=${d.time ?? "07:00"}
                .uiLang=${this.uiLang}
                ?disabled=${ro}
                @change=${(e: CustomEvent<string>) => this.set({ time: e.detail })}
              ></zephyr-time>`
            : nothing
        }
      </span>
      ${
        tm === "ready"
          ? html`<label>${this.tr("consumers.not_before")}</label>
              <span class="line">
                <label class="chk">
                  <input
                    type="checkbox"
                    .checked=${!!d.time_from}
                    ?disabled=${ro}
                    @change=${(e: Event) =>
                      this.set({
                        time_from: (e.target as HTMLInputElement).checked
                          ? "20:00"
                          : null,
                      })}
                  />
                  ${this.tr("consumers.not_before_on")}
                </label>
                ${
                  d.time_from
                    ? html`<zephyr-time
                        .value=${d.time_from}
                        .uiLang=${this.uiLang}
                        ?disabled=${ro}
                        @change=${(e: CustomEvent<string>) => this.set({ time_from: e.detail })}
                      ></zephyr-time>`
                    : nothing
                }
              </span>`
          : nothing
      }
      <span class="hint"
        >${
          tm === "ready" && d.time_from
            ? this.tr("consumers.time_hint.window", {
                from: displayTime(d.time_from, this.uiLang),
                time: displayTime(d.time ?? "07:00", this.uiLang),
              })
            : this.tr(`consumers.time_hint.${tm}`)
        }</span
      >
      ${
        isDryer(d.kind) && washers.length
          ? html`<label>${this.tr("consumers.after_washer")}</label>
              <select
                class="in"
                ?disabled=${ro}
                @change=${(e: Event) => this.set({ after_washer: (e.target as HTMLSelectElement).value || null })}
              >
                <option value="">${this.tr("consumers.not_after")}</option>
                ${washers.map((w) => html`<option value=${w.id} ?selected=${w.id === d.after_washer}>${w.name}</option>`)}
              </select>`
          : nothing
      }
      ${showsRunProfile(d) ? this.runProfileFields(d, ro) : nothing}
      ${d.plan_mode === "run" ? this.durationField(d) : nothing}`;
  }

  /** #817: kWh and duration of one programme, the kind's default as placeholder; empty = default. */
  private runProfileFields(d: Consumer, ro: boolean): TemplateResult {
    const p = d.profile;
    const field = (
      key: "run_kwh" | "run_minutes",
      unit: string,
      fallback: number | undefined,
      step: string,
    ) =>
      html`<span class="line"
        ><input
          class="in num"
          type="number"
          min=${key === "run_kwh" ? "0.01" : "1"}
          max=${key === "run_kwh" ? "20" : "1440"}
          step=${step}
          ?disabled=${ro}
          .value=${d[key] != null ? String(d[key]) : ""}
          placeholder=${fallback != null ? this.tr("consumers.run_default", { v: String(fallback) }) : ""}
          @change=${(e: Event) => {
            const raw = (e.target as HTMLInputElement).value;
            this.set({
              [key]: raw === "" ? null : Number(raw),
            } as Partial<Consumer>);
          }}
        />
        ${unit}</span
      >`;
    const def = p?.source === "default" || p == null;
    return html`<label>${this.tr("consumers.run_kwh")}</label>
      ${field("run_kwh", "kWh", def ? p?.kwh : undefined, "0.01")}
      <label>${this.tr("consumers.run_minutes")}</label>
      ${field("run_minutes", this.tr("consumers.minutes"), def ? p?.minutes : undefined, "1")}
      <span></span>
      <span class="hint"
        >${this.tr(d.entities.power ? "consumers.run_profile_hint_learn" : "consumers.run_profile_hint")}</span
      >`;
  }

  /** #939: *Duur uit entiteit*, a duration or done-at sensor read when a programme is planned. */
  private durationField(d: Consumer): TemplateResult {
    return html`<label>${this.tr("consumers.duration_entity")}</label>
      ${this.entityInput(d.duration_entity, "duration", (v) =>
        this.set({ duration_entity: v }),
      )}
      <span></span>
      <span class="hint">${this.tr("consumers.duration_entity_hint")}</span>`;
  }

  private energyFields(d: Consumer, ro: boolean): TemplateResult {
    const fixed = (d.ready_at ?? []).length > 0;
    const num = (
      v: number | null | undefined,
      learned: number | null | undefined,
      unit: string,
      key: "kwh_per_day" | "power_w",
    ) =>
      html`<span class="line"
        ><input
          class="in num"
          type="number"
          step="any"
          ?disabled=${ro}
          .value=${v != null ? String(v) : ""}
          placeholder=${learned != null ? this.tr("consumers.learned_value", { v: String(learned) }) : ""}
          @change=${(e: Event) => {
            const raw = (e.target as HTMLInputElement).value;
            this.set({
              [key]: raw === "" ? null : Number(raw),
            } as Partial<Consumer>);
          }}
        />
        ${unit}</span
      >`;
    return html`<label>${this.tr("consumers.when")}</label>
      <span class="line">
        ${this.seg<"cheapest" | "ready">(
          ["cheapest", "ready"],
          fixed ? "ready" : "cheapest",
          (v) => this.set({ ready_at: v === "ready" ? ["07:00"] : [] }),
          (v) => this.tr(`consumers.energy_when.${v}`),
          () => ro,
        )}
        ${
          fixed
            ? (d.ready_at ?? []).map(
                (time, i) =>
                  html`<zephyr-time
                    .value=${time}
                    .uiLang=${this.uiLang}
                    ?disabled=${ro}
                    @change=${(e: CustomEvent<string>) => {
                      const next = [...(d.ready_at ?? [])];
                      next[i] = e.detail;
                      this.set({ ready_at: next.filter(Boolean) });
                    }}
                  ></zephyr-time>`,
              )
            : nothing
        }
        ${
          fixed && (d.ready_at ?? []).length < 2 && !ro
            ? html`<button
                type="button"
                class="small"
                @click=${() => this.set({ ready_at: [...(d.ready_at ?? []), "18:00"] })}
              >
                + ${this.tr("consumers.add_time")}
              </button>`
            : nothing
        }
      </span>
      <span class="hint"
        >${this.tr(fixed ? "consumers.energy_hint.ready" : "consumers.energy_hint.cheapest")}</span
      >
      <label>${this.tr("consumers.kwh_per_day")}</label>
      ${num(d.kwh_per_day, d.learned_kwh_day, "kWh", "kwh_per_day")}
      <label>${this.tr("consumers.power")}</label>
      ${num(d.power_w, d.learned_power_w, "W", "power_w")}
      <span></span>
      <label class="check"
        ><input
          type="checkbox"
          .checked=${!!d.interruptible}
          ?disabled=${ro}
          @change=${(e: Event) => this.set({ interruptible: (e.target as HTMLInputElement).checked })}
        />${this.tr("consumers.interruptible")}</label
      >`;
  }

  private switchFields(d: Consumer, ro: boolean): TemplateResult {
    const sw = d.entities.switch;
    return html`<label>${this.tr("consumers.switch")}</label>
      ${this.entityInput(sw, "switch", (v) => this.set({ entities: { ...d.entities, switch: v } }))}
      ${
        sw
          ? html`<span></span>
              <label class="check"
                ><input
                  type="checkbox"
                  .checked=${!!d.switch_by_zephyr}
                  ?disabled=${ro}
                  @change=${(e: Event) => this.set({ switch_by_zephyr: (e.target as HTMLInputElement).checked })}
                />${this.tr("consumers.switch_by_zephyr")}</label
              >
              <span class="hint"
                >${d.switch_by_zephyr ? this.tr("consumers.switch_warn", { entity: sw }) : this.tr(d.plan_mode === "run" ? "consumers.switch_off_run" : "consumers.switch_off_energy")}</span
              >`
          : nothing
      }`;
  }

  private renderBattery(d: Consumer, ro: boolean): TemplateResult {
    const perMode = d.kind === "airco" && !!d.entities.climate;
    const summary = perMode
      ? d.excluded_modes.length
        ? this.tr("consumers.per_mode", {
            modes: d.excluded_modes
              .map((m) => this.tr(`consumers.modes.${m}`))
              .join(", "),
          })
        : this.tr("consumers.from_battery")
      : this.tr(
          d.not_from_battery
            ? "consumers.not_from_battery"
            : "consumers.from_battery",
        );
    const body = perMode
      ? html`<div class="f">
          <label>${this.tr("consumers.not_battery_at")}</label>
          <span class="seg">
            ${HVAC_MODES.map((m) => {
              const on = d.excluded_modes.includes(m);
              return html`<button
                type="button"
                class=${on ? "on" : ""}
                ?disabled=${ro}
                @click=${() => {
                  const next = on
                    ? d.excluded_modes.filter((x) => x !== m)
                    : [...d.excluded_modes, m];
                  this.set({
                    excluded_modes: HVAC_MODES.filter((x) => next.includes(x)),
                    not_from_battery: next.length > 0,
                  });
                }}
              >
                ${this.tr(`consumers.modes.${m}`)}
              </button>`;
            })}
          </span>
          <span class="hint">${this.tr("consumers.no_mode_hint")}</span>
        </div>`
      : html`<div class="f">
          <span></span>
          <label class="check"
            ><input
              type="checkbox"
              .checked=${d.not_from_battery}
              ?disabled=${ro}
              @change=${(e: Event) => this.set({ not_from_battery: (e.target as HTMLInputElement).checked })}
            />${this.tr("consumers.not_from_battery")}</label
          >
        </div>`;
    return this.block(
      this.tr("consumers.block_battery"),
      summary,
      body,
      perMode,
    );
  }

  private renderForecast(d: Consumer, ro: boolean): TemplateResult {
    const needOut = missing(d, "forecast.outdoor");
    const learned = d.learned?.days ?? 0;
    const summary =
      d.forecast === "learn" && learned
        ? this.tr("consumers.learn_days", { n: learned })
        : this.tr(`consumers.forecast.${d.forecast}`);
    const body = html`<div class="f">
      <label>${this.tr("consumers.how")}</label>
      ${this.seg<Forecast>(
        ["learn", "outdoor", "irregular"],
        d.forecast,
        (v) => this.set({ forecast: v }),
        (v) => this.tr(`consumers.forecast.${v}`),
        (v) =>
          ro ||
          (v === "outdoor" && needOut.length > 0) ||
          (v === "irregular" && !d.not_from_battery),
      )}
      ${
        d.forecast === "outdoor"
          ? html`<label>${this.tr("consumers.heating_limit")}</label>
              <span class="line"
                ><input
                  class="in num"
                  type="number"
                  min="10"
                  max="22"
                  .value=${String(d.heating_limit_c ?? 16)}
                  ?disabled=${ro}
                  @change=${(e: Event) => this.set({ heating_limit_c: Number((e.target as HTMLInputElement).value) })}
                />
                °C</span
              >`
          : nothing
      }
      ${!d.not_from_battery ? html`<span class="hint">${this.tr("consumers.irregular_needs")}</span>` : nothing}
    </div>`;
    return this.block(
      this.tr("consumers.block_forecast"),
      summary,
      body,
      d.forecast === "outdoor",
    );
  }

  private renderGrid(d: Consumer, ro: boolean): TemplateResult {
    const values: ("none" | SetsBreaker)[] = ["none", "L1", "L2", "L3", "all"];
    const cur = d.sets_breaker ?? "none";
    const need = missing(d, "sets_breaker");
    const body = html`<div class="f">
      <label>${this.tr("consumers.sets_breaker")}</label>
      ${this.seg(
        values,
        cur,
        (v) => this.set({ sets_breaker: v === "none" ? null : v }),
        (v) => this.tr(`consumers.breaker.${v}`),
        () => ro || need.length > 0,
      )}
      ${need.length ? html`<span class="hint">${this.tr("consumers.breaker_needs")}</span>` : nothing}
    </div>`;
    return this.block(
      this.tr("consumers.block_grid"),
      this.tr(`consumers.breaker_sum.${cur === "none" ? "none" : "on"}`, {
        phase: this.tr(`consumers.breaker.${cur}`),
      }),
      body,
      !!d.sets_breaker,
    );
  }

  private renderAskDefaults(d: Consumer): TemplateResult {
    const def = this.view?.kinds[d.kind];
    return html`<div class="dlg" role="dialog">
      <b
        >${this.tr("consumers.take_defaults", { kind: this.kindName(d.kind) })}</b
      >
      ${
        def
          ? html`<p class="muted">
              ${this.tr(`consumers.plan_mode.${def.plan_mode}`)} ·
              ${this.tr(def.not_from_battery ? "consumers.not_from_battery" : "consumers.from_battery")}
              · ${this.tr(`consumers.forecast.${def.forecast}`)}
            </p>`
          : nothing
      }
      <div class="acts">
        <button type="button" @click=${() => (this.ask = null)}>
          ${this.tr("consumers.keep")}
        </button>
        <button
          type="button"
          class="pri"
          @click=${() => {
            this.draft = withDefaults(d, def);
            this.ask = null;
          }}
        >
          ${this.tr("consumers.take")}
        </button>
      </div>
    </div>`;
  }

  private renderAskLost(
    d: Consumer,
    saved: Consumer | undefined,
  ): TemplateResult {
    const lost = learnedLost(saved, d);
    if (!lost) return html``;
    return html`<div class="dlg warnbox" role="alertdialog">
      ${this.tr("consumers.learned_lost", { name: d.name, what: this.tr(`consumers.lost_${lost.what}`, { n: lost.n }) })}
      <div class="acts">
        <button type="button" @click=${() => (this.ask = null)}>
          ${this.tr("consumers.cancel")}
        </button>
        <button type="button" class="pri" @click=${() => void this.save(d)}>
          ${this.tr("consumers.save")}
        </button>
      </div>
    </div>`;
  }

  private switchKind(kind: Kind): void {
    if (!this.draft || kind === this.draft.kind) return;
    this.draft = { ...this.draft, kind };
    this.ask = "defaults";
  }

  private trySave(d: Consumer, saved: Consumer | undefined): void {
    if (learnedLost(saved, d)) this.ask = "lost";
    else void this.save(d);
  }

  private async save(d: Consumer): Promise<void> {
    if (!this.call) return;
    this.busy = true;
    this.ask = null;
    try {
      const r = (await this.call({
        type: "zephyr/consumers/update",
        consumer: payload(d),
      })) as { ok?: boolean; errors?: Record<string, string> } | null;
      if (r && r.ok === false) {
        this.errors = r.errors ?? {};
        return;
      }
      this.close();
      this.changed?.();
    } catch (err) {
      this.errors = { id: (err as { code?: string }).code ?? "invalid" };
    } finally {
      this.busy = false;
    }
  }

  private async removeOne(d: Consumer): Promise<void> {
    if (
      !this.call ||
      !confirm(
        this.tr(
          d.merged_with
            ? "consumers.remove_merged"
            : d.by
              ? "consumers.remove_anyway_confirm"
              : "consumers.remove_confirm",
          { name: d.name },
        ),
      )
    )
      return;
    try {
      await this.call({
        type: "zephyr/consumers/remove",
        consumer_id: d.id,
        ...(d.by && d.control_gone ? { force: true } : {}),
      });
    } catch (err) {
      const code = (err as { code?: string }).code;
      this.errors = { id: code === "owned_by_control" ? code : "invalid" };
      return;
    }
    this.close();
    this.changed?.();
  }

  private close(): void {
    this.open = null;
    this.draft = null;
    this.ask = null;
    this.errors = {};
  }

  static override styles = css`
    :host {
      display: block;
    }
    .head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    .muted {
      color: var(--z-muted);
      margin: 0;
    }
    button {
      font: inherit;
      color: var(--z-text);
      background: transparent;
      border: 1px solid var(--z-border);
      border-radius: 999px;
      padding: 5px 13px;
      cursor: pointer;
    }
    button.pri {
      background: var(--z-text);
      color: var(--z-card);
      border-color: var(--z-text);
      font-weight: 600;
    }
    button:disabled {
      opacity: 0.4;
      cursor: default;
    }
    button.small {
      padding: 2px 10px;
      font-size: 12.5px;
    }
    .list {
      list-style: none;
      margin: 0;
      padding: 0;
    }
    .btns {
      display: flex;
      gap: 8px;
      flex-shrink: 0;
    }
    .btns button {
      white-space: nowrap;
    }
    .orow {
      display: grid;
      grid-template-columns: 18px 26px 1fr auto;
      gap: 10px;
      align-items: center;
      padding: 8px 4px;
      cursor: grab;
    }
    .handle {
      color: var(--z-muted);
      font-size: 16px;
    }
    .arrows {
      display: inline-flex;
      gap: 4px;
      margin-left: auto;
    }
    .ar {
      font: inherit;
      font-size: 11px;
      width: 28px;
      height: 26px;
      border-radius: 6px;
      border: 1px solid var(--z-border);
      background: none;
      color: var(--z-text);
      cursor: pointer;
    }
    .ar:disabled {
      opacity: 0.3;
      cursor: default;
    }
    .ogrp .grp {
      width: 100%;
    }
    .small {
      font-size: 13px;
    }
    .grp {
      display: flex;
      gap: 8px;
      align-items: baseline;
      margin: 18px 0 2px;
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--z-muted);
    }
    .grp .muted {
      font-weight: 400;
      letter-spacing: 0;
    }
    .list > li + li {
      border-top: 1px solid var(--z-border);
    }
    .row {
      display: grid;
      grid-template-columns: 34px 1fr auto;
      gap: 10px;
      align-items: center;
      width: 100%;
      text-align: left;
      border: 0;
      border-radius: 0;
      padding: 12px 0;
    }
    .ic {
      --mdc-icon-size: 20px;
      width: 30px;
      height: 30px;
      border-radius: 8px;
      background: var(--z-track);
      display: grid;
      place-items: center;
    }
    .txt b {
      display: block;
    }
    .txt small {
      color: var(--z-muted);
      font-size: 12px;
    }
    .dup {
      display: flex;
      gap: 10px;
      align-items: center;
      margin: -2px 0 6px 0;
      padding: 10px 12px;
      border: 1px dashed var(--z-accent, #2bd4a4);
      border-radius: 10px;
    }
    .dup .txt {
      display: flex;
      flex-direction: column;
      gap: 2px;
      flex: 1;
    }
    .dup small {
      color: var(--z-muted);
    }
    .dup small.warn {
      color: var(--z-warn, #e0a040);
    }
    .chips {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      margin-top: 5px;
    }
    .chip {
      font-size: 11.5px;
      padding: 2px 9px;
      border-radius: 999px;
      background: var(--z-track);
    }
    .chip.p {
      background: color-mix(in srgb, var(--z-charge) 30%, transparent);
    }
    .chip.b {
      background: color-mix(in srgb, var(--z-deliver) 30%, transparent);
    }
    .chip.t {
      background: color-mix(in srgb, var(--z-export) 30%, transparent);
    }
    .chip.i {
      background: color-mix(in srgb, var(--z-hold) 30%, transparent);
    }
    .chip.g {
      background: color-mix(in srgb, var(--z-solar) 25%, transparent);
    }
    .kinds {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin: 12px 0;
    }
    .kind {
      display: inline-flex;
      gap: 6px;
      align-items: center;
      --mdc-icon-size: 18px;
    }
    .form {
      border: 1px solid var(--z-border);
      border-radius: 12px;
      padding: 12px 14px;
      margin: 10px 0;
    }
    .f {
      display: grid;
      grid-template-columns: 170px 1fr;
      gap: 8px 14px;
      align-items: center;
      margin: 8px 0;
    }
    .mpick {
      display: flex;
      flex-direction: column;
      gap: 2px;
      min-width: 0;
    }
    .mpick zephyr-pick {
      min-width: 0;
    }
    .xrow {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      min-width: 0;
    }
    .xrow .mpick {
      flex: 1;
    }
    .xdel {
      flex: none;
      width: 32px;
      height: 32px;
      min-height: 32px;
      padding: 0;
      border-radius: 50%;
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-muted);
      cursor: pointer;
    }
    .link {
      align-self: flex-start;
      font: inherit;
      font-size: 12px;
      background: none;
      border: 0;
      padding: 2px 0;
      color: var(--z-accent, #5b7fb3);
      cursor: pointer;
    }
    .notcounted {
      display: block;
      color: var(--z-warn, #e0a040);
    }
    .bynote {
      margin: 0 0 10px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--z-surface-2, rgba(127, 127, 127, 0.08));
      font-size: 13px;
    }
    .reloading {
      margin: 8px 0;
      font-size: 13px;
      color: var(--z-muted);
    }
    .in {
      font: inherit;
      color: var(--z-text);
      background: transparent;
      border: 1px solid var(--z-border);
      border-radius: 8px;
      padding: 6px 9px;
      min-width: 0;
    }
    .in.time {
      width: 7em;
    }
    .in.num {
      width: 8em;
    }
    .chk {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 13px;
      cursor: pointer;
    }
    .line {
      display: inline-flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
    }
    .weather {
      display: grid;
      gap: 4px;
      margin-top: 16px;
    }
    .weather select {
      max-width: 360px;
    }
    .hint {
      grid-column: 2;
      font-size: 12px;
      color: var(--z-muted);
    }
    .check {
      display: flex;
      gap: 8px;
      align-items: center;
    }
    .seg {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 2px;
      padding: 2px;
      border: 1px solid var(--z-border);
      border-radius: 999px;
      justify-self: start;
    }
    .seg button {
      border: 0;
      padding: 3px 11px;
      font-size: 12.5px;
      color: var(--z-muted);
    }
    .seg button.on {
      background: var(--z-text);
      color: var(--z-card);
    }
    .blk {
      border: 1px solid var(--z-border);
      border-radius: 10px;
      margin: 10px 0;
      padding: 0 14px;
    }
    .blk summary {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      padding: 10px 0;
      cursor: pointer;
      list-style: none;
    }
    .blk summary span {
      color: var(--z-muted);
      font-size: 12.5px;
    }
    .acts {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 12px;
    }
    .dlg {
      border: 1px solid var(--z-border);
      border-radius: 12px;
      padding: 12px 14px;
      margin: 10px 0;
      background: var(--z-track);
    }
    .warnbox,
    .warn {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
      border-radius: 10px;
      padding: 10px 12px;
    }
    @media (max-width: 560px) {
      .f {
        grid-template-columns: 1fr;
      }
      .hint {
        grid-column: 1;
      }
    }
  `;
}
