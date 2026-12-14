// The edit dialog of a set (OPDRACHT-ui-sets-naam-fase §2): name, phase and what helps to recognise it.
// Shared by Accu and Instellingen → Accu en grenzen.
import {
  LitElement,
  css,
  html,
  nothing,
  type PropertyValues,
  type TemplateResult,
} from "lit";
import { property, state } from "lit/decorators.js";

import { element } from "./define";
import { percent, signedWatts } from "./format";
import { t, type Lang } from "./i18n";
import {
  energyLine,
  meterChoices,
  meterDraft,
  meterPayload,
  powerLine,
  sameMeter,
  type MeterPowerMode,
  type SetMeterConfig,
} from "./set-meter";
import { setLabel, type FuseGroupName, type Phase, type SetInfo } from "./sets";

type OwnKey =
  "min_soc" | "max_soc" | "max_charge" | "max_deliver" | "capacity_kwh";
type OwnValues = Partial<Record<OwnKey, number | null>>;

/** The own settings of a set as text for the inputs. */
export function ownDraft(
  s: SetInfo | undefined,
  locale: string,
): Record<OwnKey, string> {
  const txt = (v: number | null | undefined) =>
    v == null
      ? ""
      : String(v).replace(".", locale.startsWith("nl") ? "," : ".");
  return {
    min_soc: txt(s?.min_soc),
    max_soc: txt(s?.max_soc),
    max_charge: txt(s?.max_charge),
    max_deliver: txt(s?.max_deliver),
    capacity_kwh: txt(s?.capacity_override_kwh),
  };
}

/** Typed text to numbers: empty is null (the general value), not a number is NaN. */
export function ownValues(d: Record<OwnKey, string>): OwnValues {
  const out: OwnValues = {};
  for (const [k, raw] of Object.entries(d) as [OwnKey, string][]) {
    const t = raw.trim().replace(",", ".");
    out[k] = t ? Number(t) : null;
  }
  return out;
}

/** Per field what is wrong, as the backend checks it (B24): an own minimum only above the general,
 * an own maximum only below it and at least 10 above the minimum. */
export function ownErrors(
  v: OwnValues,
  general: { min: number; max: number } | null,
): Partial<Record<OwnKey, string>> {
  const e: Partial<Record<OwnKey, string>> = {};
  const bad = (x: number | null | undefined, lo: number, hi: number) =>
    x != null && (!Number.isFinite(x) || x < lo || x > hi);
  if (bad(v.min_soc, 5, 90)) e.min_soc = "range_min";
  else if (v.min_soc != null && general && v.min_soc <= general.min)
    e.min_soc = "above_general";
  if (bad(v.max_soc, 50, 100)) e.max_soc = "range_max";
  else if (v.max_soc != null && general && v.max_soc >= general.max)
    e.max_soc = "below_general";
  else if (
    v.max_soc != null &&
    v.max_soc < (v.min_soc ?? general?.min ?? 0) + 10
  )
    e.max_soc = "gap";
  if (bad(v.max_charge, 0, 10_000)) e.max_charge = "range_w";
  if (bad(v.max_deliver, 0, 10_000)) e.max_deliver = "range_w";
  if (bad(v.capacity_kwh, 0.1, 100)) e.capacity_kwh = "range_kwh";
  return e;
}

/** What to send: only the keys the backend gave, only when changed. */
export function ownPayload(
  s: SetInfo,
  v: OwnValues,
  use: boolean,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  if ("use" in s && use !== (s.use !== false)) out.use = use;
  const pairs: [OwnKey, keyof SetInfo][] = [
    ["min_soc", "min_soc"],
    ["max_soc", "max_soc"],
    ["max_charge", "max_charge"],
    ["max_deliver", "max_deliver"],
    ["capacity_kwh", "capacity_override_kwh"],
  ];
  for (const [k, from] of pairs)
    if (from in s && (v[k] ?? null) !== ((s[from] as number | null) ?? null))
      out[k] = v[k] ?? null;
  return out;
}

@element("zephyr-set-edit")
export class ZephyrSetEdit extends LitElement {
  @property({ attribute: false }) set?: SetInfo;
  /** The other sets: *Groep* only matters with another set on the same phase. */
  @property({ attribute: false }) others: SetInfo[] = [];
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property({ attribute: false }) save?: (
    sets: {
      id: string;
      name: string | null;
      phase: Phase | null;
      group?: FuseGroupName | null;
      cycles_before?: number | null;
      meter?: SetMeterConfig | null;
      use?: boolean;
      min_soc?: number | null;
      max_soc?: number | null;
      max_charge?: number | null;
      max_deliver?: number | null;
      capacity_kwh?: number | null;
    }[],
  ) => Promise<void>;
  /** HA states, for the sensor lists of the meter (OPDRACHT-ac-meter-per-set §A). */
  @property({ attribute: false }) states?: Record<
    string,
    { state?: string; attributes?: Record<string, unknown> }
  >;
  /** §B: start *Rendement uit historie* (no ``use``) or switch its use in the planner. */
  @property({ attribute: false }) meterHistory?: (
    id: string,
    use?: boolean,
  ) => Promise<void>;
  /** Reload the sets; every 3 s while open, for the live power. */
  @property({ attribute: false }) reload?: () => Promise<void>;
  @state() private draftName = "";
  @state() private draftPhase: Phase | null = null;
  /** OPDRACHT-groepszekering-per-fase §2: the circuit; null = by its phase. */
  @state() private draftGroup: FuseGroupName | null = null;
  @state() private draftCycles = "";
  /** The general SOC limits (*Accu en grenzen*), for the placeholders and the checks. */
  @property({ attribute: false }) general: { min: number; max: number } | null =
    null;
  @state() private own: Record<OwnKey, string> = ownDraft(undefined, "en");
  @state() private draftUse = true;
  @state() private draftAcPv: "auto" | "yes" | "no" = "auto";
  @state() private busy = false;
  @state() private editError: string | null = null;
  @state() private copied = false;
  /** OPDRACHT-ac-meter-per-set §A: the meter as typed; open when the set has one. */
  @state() private draftMeter: SetMeterConfig = meterDraft(null);
  @state() private meterOpen = false;
  @state() private historyBusy = false;
  private forId: string | null = null;
  private liveTimer: number | undefined;

  override connectedCallback(): void {
    super.connectedCallback();
    window.clearInterval(this.liveTimer);
    this.liveTimer = window.setInterval(() => void this.reload?.(), 3000);
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    window.clearInterval(this.liveTimer);
  }

  protected override willUpdate(changed: PropertyValues<this>): void {
    // Fill the form once per set; a reload of the same set keeps what is typed.
    if (changed.has("set") && this.set && this.set.id !== this.forId) {
      this.forId = this.set.id;
      this.draftName = this.set.name ?? "";
      this.draftPhase = this.set.phase ?? null;
      this.draftGroup = this.set.group ?? null;
      this.draftMeter = meterDraft(this.set.meter);
      this.own = ownDraft(this.set, this.locale);
      this.draftUse = this.set.use !== false;
      this.draftAcPv = this.set.ac_pv_inverter ?? "auto";
      this.meterOpen = !!this.set.meter;
      this.draftCycles =
        this.set.cycles_before == null
          ? ""
          : String(this.set.cycles_before).replace(
              ".",
              this.locale.startsWith("nl") ? "," : ".",
            );
      this.editError = null;
      this.copied = false;
    }
  }

  protected override firstUpdated(): void {
    this.renderRoot.querySelector<HTMLInputElement>("#se-name")?.focus();
  }

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  private close(): void {
    this.dispatchEvent(new CustomEvent("close"));
  }

  /** The typed cycles as a number; null when empty, NaN when not a number in range. */
  /** OPDRACHT-mix-4000 §2: only for a set with a PV-IN AC port (`ac_pv_inverter_found` not null). */
  private renderAcPv(s: SetInfo): TemplateResult | typeof nothing {
    if (s.ac_pv_inverter_found == null || !("ac_pv_inverter" in s))
      return nothing;
    const auto = this.tr(
      s.ac_pv_inverter_found ? "sets.acpv.auto_found" : "sets.acpv.auto_none",
    );
    return html`<div class="own">
      <h3>${this.tr("sets.acpv.title")}</h3>
      <span class="seg" role="radiogroup">
        ${(["auto", "yes", "no"] as const).map(
          (m) =>
            html`<button
              type="button"
              role="radio"
              aria-checked=${this.draftAcPv === m}
              class=${this.draftAcPv === m ? "on" : ""}
              ?disabled=${this.busy}
              @click=${() => (this.draftAcPv = m)}
            >
              ${m === "auto" ? auto : this.tr(`sets.acpv.${m}`)}
            </button>`,
        )}
      </span>
      <p class="cyhelp muted">${this.tr("sets.acpv.help")}</p>
    </div>`;
  }

  /** *Gebruik en grenzen*: only the fields the backend knows (their keys are in the set). */
  private renderOwn(s: SetInfo): TemplateResult | typeof nothing {
    if (!("use" in s)) return nothing;
    const own = ownValues(this.own);
    const err = ownErrors(own, this.general);
    const g = this.general;
    const field = (
      key: OwnKey,
      unit: string,
      placeholder: string,
      help?: string,
    ) =>
      html`<label for=${`se-${key}`}>${this.tr(`sets.own.${key}`)}</label>
        <div>
          <div class="namebox cycles">
            <input
              id=${`se-${key}`}
              type="text"
              inputmode="decimal"
              placeholder=${placeholder}
              .value=${this.own[key]}
              ?disabled=${this.busy || !this.draftUse}
              @input=${(e: Event) =>
                (this.own = {
                  ...this.own,
                  [key]: (e.target as HTMLInputElement).value,
                })}
            />
            <span class="count">${unit}</span>
          </div>
          ${
            err[key]
              ? html`<p class="cyhelp err" role="alert">
                  ${this.tr(`sets.own.err_${err[key]}`, {
                    min: g?.min ?? "–",
                    max: g?.max ?? "–",
                  })}
                </p>`
              : help
                ? html`<p class="cyhelp muted">${help}</p>`
                : nothing
          }
        </div>`;
    const fwMin = (own.min_soc ?? 0) > 50;
    const fwMax = (own.max_soc ?? 100) < 70;
    return html`<div class="own">
      <h3>${this.tr("sets.own.title")}</h3>
      <label class="use">
        <input
          type="checkbox"
          .checked=${this.draftUse}
          ?disabled=${this.busy}
          @change=${(e: Event) => (this.draftUse = (e.target as HTMLInputElement).checked)}
        />
        <span>
          <b>${this.tr("sets.own.use")}</b>
          <small class="muted"
            >${this.tr(this.draftUse ? "sets.own.use_on" : "sets.own.use_off")}</small
          >
        </span>
      </label>
      ${
        this.draftUse
          ? html`<div class="form">
              ${field(
                "min_soc",
                "%",
                g ? this.tr("sets.own.general", { v: g.min }) : "",
                fwMin ? this.tr("sets.own.firmware_range") : undefined,
              )}
              ${
                "max_soc" in s
                  ? field(
                      "max_soc",
                      "%",
                      g ? this.tr("sets.own.general", { v: g.max }) : "",
                      this.tr(
                        fwMax ? "sets.own.firmware_range" : "sets.own.soc_help",
                      ),
                    )
                  : nothing
              }
              ${field("max_charge", "W", this.tr("sets.own.as_set"))}
              ${field("max_deliver", "W", this.tr("sets.own.as_set"))}
              ${
                "capacity_override_kwh" in s
                  ? field(
                      "capacity_kwh",
                      "kWh",
                      s.capacity_auto_kwh
                        ? this.tr("sets.own.auto", {
                            v: String(s.capacity_auto_kwh).replace(
                              ".",
                              this.locale.startsWith("nl") ? "," : ".",
                            ),
                          })
                        : "",
                    )
                  : nothing
              }
            </div>`
          : nothing
      }
    </div>`;
  }

  private cyclesValue(): number | null {
    const raw = this.draftCycles.trim().replace(",", ".");
    if (!raw) return null;
    const v = Number(raw);
    return Number.isFinite(v) && v >= 0 && v <= 100_000 ? v : NaN;
  }

  private async saveEdit(): Promise<void> {
    if (!this.set || !this.save) return;
    const cycles = this.cyclesValue();
    if (Number.isNaN(cycles)) return;
    const own = ownValues(this.own);
    if (Object.keys(ownErrors(own, this.general)).length) return;
    this.busy = true;
    this.editError = null;
    try {
      await this.save([
        {
          id: this.set.id,
          name: this.draftName.trim() || null,
          phase: this.draftPhase,
          group: this.draftGroup,
          ...("cycles_before" in this.set ? { cycles_before: cycles } : {}),
          ...ownPayload(this.set, own, this.draftUse),
          ...("ac_pv_inverter" in this.set &&
          this.draftAcPv !== (this.set.ac_pv_inverter ?? "auto")
            ? { ac_pv_inverter: this.draftAcPv }
            : {}),
          // Only with a backend that knows the meter, and only when it changed.
          ...("meter" in this.set && this.meterChanged()
            ? { meter: meterPayload(this.draftMeter) }
            : {}),
        },
      ]);
      await this.reload?.();
      this.close();
    } catch (err) {
      this.editError = (err as { message?: string })?.message ?? String(err);
    } finally {
      this.busy = false;
    }
  }

  private meterChanged(): boolean {
    return !sameMeter(
      meterPayload(this.draftMeter),
      meterPayload(meterDraft(this.set?.meter)),
    );
  }

  /** The power line; with a wrong sign it says whether to turn *Invert* on or off. */
  private powerLineFor(
    pw: Parameters<typeof powerLine>[0],
    inverted: boolean,
  ): ReturnType<typeof powerLine> {
    const line = powerLine(pw);
    return line && pw?.issue === "sign" && inverted
      ? { ...line, key: "meter.check.power_sign_off" }
      : line;
  }

  private setMeter(patch: Partial<SetMeterConfig>): void {
    this.draftMeter = { ...this.draftMeter, ...patch };
  }

  /** A sensor list for a meter field; keeps a saved sensor that is (no longer) in the list. */
  private sensorSelect(
    id: string,
    kind: "power" | "energy" | "soc",
    value: string | null,
    pick: (v: string | null) => void,
  ): TemplateResult {
    const choices = meterChoices(this.states, kind);
    if (value && !choices.some((c) => c.id === value))
      choices.unshift({ id: value, name: value });
    return html`<select
      id=${id}
      class="sensor"
      ?disabled=${this.busy}
      @change=${(e: Event) =>
        pick((e.target as HTMLSelectElement).value || null)}
    >
      <option value="" ?selected=${!value}>
        ${this.tr(kind === "soc" ? "meter.none" : "meter.choose")}
      </option>
      ${choices.map(
        (c) =>
          html`<option value=${c.id} ?selected=${c.id === value}>
            ${c.name}
          </option>`,
      )}
    </select>`;
  }

  /** The line under a field: what the saved meter reads now (§A ``check``). */
  private checkLine(
    line: { key: string; ok: boolean } | null,
    params: Record<string, string | number>,
    unsaved: boolean,
  ): TemplateResult | typeof nothing {
    if (unsaved)
      return html`<p class="mline">${this.tr("meter.check.save_first")}</p>`;
    if (!line) return nothing;
    return html`<p class="mline ${line.ok ? "ok" : "warn"}">
      ${line.ok ? "✓ " : ""}${this.tr(line.key, params)}
    </p>`;
  }

  /** §A: *Meter (optioneel)*, collapsed until opened or when the set has one. */
  private renderMeter(s: SetInfo): TemplateResult | typeof nothing {
    if (!("meter" in s)) return nothing;
    const d = this.draftMeter;
    const saved = meterDraft(s.meter);
    const check = s.meter?.check ?? {};
    const pw = check.power;
    const w = (v: number | null | undefined) =>
      v == null ? "–" : signedWatts(v, this.locale);
    const powerParams = {
      meter: w(pw?.meter_w),
      set: w(pw?.set_w),
      pct: pw?.diff_pct ?? "–",
    };
    const powerUnsaved =
      d.power_mode !== saved.power_mode ||
      d.power_entity !== saved.power_entity ||
      d.power_in_entity !== saved.power_in_entity ||
      d.power_out_entity !== saved.power_out_entity;
    const energyParams = (since: string | null | undefined) => ({
      since: since
        ? new Date(since).toLocaleDateString(this.locale, {
            day: "numeric",
            month: "short",
            year: "numeric",
          })
        : "",
    });
    return html`<details
      class="meter"
      ?open=${this.meterOpen}
      @toggle=${(e: Event) =>
        (this.meterOpen = (e.target as HTMLDetailsElement).open)}
    >
      <summary>
        <span>${this.tr("meter.title")}</span>
        ${s.meter ? html`<span class="badge">${this.tr("meter.on")}</span>` : nothing}
      </summary>
      <p class="hint">${this.tr("meter.intro")}</p>
      <div class="form">
        <span class="lab">${this.tr("meter.power")}</span>
        <div class="seg" role="group" aria-label=${this.tr("meter.power")}>
          ${(["none", "signed", "split"] as MeterPowerMode[]).map(
            (m) =>
              html`<button
                type="button"
                class=${d.power_mode === m ? "on" : ""}
                aria-pressed=${d.power_mode === m ? "true" : "false"}
                ?disabled=${this.busy}
                @click=${() => this.setMeter({ power_mode: m })}
              >
                ${this.tr(`meter.mode_${m}`)}
              </button>`,
          )}
        </div>
        ${
          d.power_mode === "signed"
            ? html`<label for="sm-power"
                  >${this.tr("meter.power_entity")}</label
                >
                <div>
                  ${this.sensorSelect(
                    "sm-power",
                    "power",
                    d.power_entity,
                    (v) => this.setMeter({ power_entity: v }),
                  )}
                  ${this.checkLine(this.powerLineFor(pw, saved.invert), powerParams, powerUnsaved)}
                  <label class="check">
                    <input
                      type="checkbox"
                      .checked=${d.invert}
                      ?disabled=${this.busy}
                      @change=${(e: Event) =>
                        this.setMeter({
                          invert: (e.target as HTMLInputElement).checked,
                        })}
                    />
                    ${this.tr("meter.invert_label")}
                  </label>
                </div>`
            : nothing
        }
        ${
          d.power_mode === "split"
            ? html`<label for="sm-pin">${this.tr("meter.power_in")}</label>
                <div>
                  ${this.sensorSelect(
                    "sm-pin",
                    "power",
                    d.power_in_entity,
                    (v) => this.setMeter({ power_in_entity: v }),
                  )}
                </div>
                <label for="sm-pout">${this.tr("meter.power_out")}</label>
                <div>
                  ${this.sensorSelect(
                    "sm-pout",
                    "power",
                    d.power_out_entity,
                    (v) => this.setMeter({ power_out_entity: v }),
                  )}
                  ${this.checkLine(this.powerLineFor(pw, saved.invert), powerParams, powerUnsaved)}
                </div>`
            : nothing
        }
        <label for="sm-ein">${this.tr("meter.energy_in")}</label>
        <div>
          ${this.sensorSelect("sm-ein", "energy", d.energy_in_entity, (v) =>
            this.setMeter({ energy_in_entity: v }),
          )}
          ${
            d.energy_in_entity
              ? this.checkLine(
                  energyLine(check.energy_in),
                  energyParams(check.energy_in?.history_since),
                  d.energy_in_entity !== saved.energy_in_entity,
                )
              : nothing
          }
        </div>
        <label for="sm-eout">${this.tr("meter.energy_out")}</label>
        <div>
          ${this.sensorSelect("sm-eout", "energy", d.energy_out_entity, (v) =>
            this.setMeter({ energy_out_entity: v }),
          )}
          ${
            d.energy_out_entity
              ? this.checkLine(
                  energyLine(check.energy_out),
                  energyParams(check.energy_out?.history_since),
                  d.energy_out_entity !== saved.energy_out_entity,
                )
              : nothing
          }
        </div>
        <label for="sm-soc"
          >${this.tr("meter.soc")}
          <span class="sub">${this.tr("meter.soc_sub")}</span></label
        >
        <div>
          ${this.sensorSelect("sm-soc", "soc", d.soc_entity, (v) =>
            this.setMeter({ soc_entity: v }),
          )}
        </div>
      </div>
      ${this.renderHistory(s)}
    </details>`;
  }

  /** §B: *Rendement uit historie*, once both energy counters are saved. */
  private renderHistory(s: SetInfo): TemplateResult | typeof nothing {
    const saved = s.meter;
    if (
      !saved?.energy_in_entity ||
      !saved.energy_out_entity ||
      !this.meterHistory
    )
      return nothing;
    const h = s.meter_history ?? null;
    const pe = s.planner_efficiency ?? null;
    const pct = (v: number | null | undefined) =>
      v == null ? "–" : percent(v * 100, this.locale);
    const run = async (use?: boolean) => {
      this.historyBusy = true;
      try {
        await this.meterHistory?.(s.id, use);
      } catch (err) {
        this.editError = (err as { message?: string })?.message ?? String(err);
      } finally {
        this.historyBusy = false;
      }
    };
    const running = h?.state === "running" || this.historyBusy;
    const done = h?.state === "done";
    const months = done ? (h.months ?? []) : [];
    const lo = Math.min(...months.map((m) => m.efficiency), 1);
    const floor = Math.max(0, Math.floor(lo * 10) / 10 - 0.1);
    const monthName = (m: string) =>
      new Date(`${m}-15T12:00:00Z`).toLocaleDateString(this.locale, {
        month: "short",
      });
    return html`<div class="hist">
      <h4>${this.tr("meter.history.title")}</h4>
      <p class="hint">${this.tr("meter.history.intro")}</p>
      ${
        h?.state === "error"
          ? html`<p class="mline warn">
              ${this.tr(`meter.history.error_${h.error ?? "no_statistics"}`)}
            </p>`
          : nothing
      }
      ${
        done
          ? html`<div class="res">
              <div>
                <span class="sub">${this.tr("meter.history.efficiency")}</span>
                <b class="big">${pct(h.efficiency)}</b>
                <span class="sub"
                  >${
                    h.method === "same_soc" && h.spread
                      ? this.tr("meter.history.periods", {
                          n: h.periods ?? 0,
                          lo: pct(h.spread[0]),
                          hi: pct(h.spread[1]),
                        })
                      : this.tr("meter.history.approx", { days: h.days ?? 0 })
                  }</span
                >
              </div>
              <div>
                <span class="sub">${this.tr("meter.history.standby")}</span>
                <b class="big"
                  >${h.standby_w == null ? "–" : `${Math.round(h.standby_w)} W`}</b
                >
                <span class="sub"
                  >${
                    h.standby_w == null
                      ? ""
                      : this.tr("meter.history.per_day", {
                          kwh: ((h.standby_w * 24) / 1000).toLocaleString(
                            this.locale,
                            { maximumFractionDigits: 2 },
                          ),
                        })
                  }</span
                >
              </div>
              ${
                months.length
                  ? html`<div>
                      <span class="sub"
                        >${this.tr("meter.history.per_month")}</span
                      >
                      <div
                        class="bars"
                        role="img"
                        aria-label=${this.tr("meter.history.per_month")}
                      >
                        ${months.map(
                          (m) =>
                            html`<div class="bar">
                              <b>${pct(m.efficiency)}</b>
                              <i
                                style=${`height:${Math.max(4, ((m.efficiency - floor) / (1 - floor)) * 64)}px`}
                              ></i>
                              <span>${monthName(m.month)}</span>
                            </div>`,
                        )}
                      </div>
                    </div>`
                  : nothing
              }
            </div>`
          : nothing
      }
      <div class="hactions">
        ${
          done
            ? html`<button
                type="button"
                class=${h.in_use ? "ghost" : "primary"}
                ?disabled=${running}
                @click=${() => void run(!h.in_use)}
              >
                ${this.tr(h.in_use ? "meter.history.stop_use" : "meter.history.use")}
              </button>`
            : nothing
        }
        <button
          type="button"
          class="ghost"
          ?disabled=${running || this.meterChanged()}
          @click=${() => void run()}
        >
          ${this.tr(
            running
              ? "meter.history.running"
              : h
                ? "meter.history.again"
                : "meter.history.start",
          )}
        </button>
        ${
          pe
            ? html`<span class="sub"
                >${this.tr(`meter.history.planner_${pe.source}`, {
                  pct: pct(pe.eta_in * pe.eta_out),
                })}</span
              >`
            : nothing
        }
      </div>
    </div>`;
  }

  /** OPDRACHT-groepszekering-per-fase: only with another set on the same phase, or when a group is set. */
  private showGroup(): boolean {
    if (this.draftGroup || this.set?.group) return true;
    if (!this.draftPhase) return this.others.length > 0;
    return this.others.some((o) => !o.phase || o.phase === this.draftPhase);
  }

  private renderGroup(): TemplateResult {
    return html`<span class="lab">${this.tr("sets.group")}</span>
      <div>
        <div class="seg" role="group" aria-label=${this.tr("sets.group")}>
          ${([null, "A", "B", "C", "D"] as (FuseGroupName | null)[]).map(
            (g) =>
              html`<button
                type="button"
                class=${this.draftGroup === g ? "on" : ""}
                aria-pressed=${this.draftGroup === g ? "true" : "false"}
                ?disabled=${this.busy}
                @click=${() => (this.draftGroup = g)}
              >
                ${g ?? this.tr("sets.group_by_phase")}
              </button>`,
          )}
        </div>
        <p class="hint">
          ${this.tr(this.draftGroup ? "sets.group_hint_own" : "sets.group_hint_phase", { group: this.draftGroup ?? "" })}
        </p>
      </div>`;
  }

  /** Edit dialog: name, phase and what helps to recognise the set (OPDRACHT-ui-sets-naam-fase §2). */
  protected override render(): TemplateResult {
    const s = this.set;
    if (!s) return html``;
    const label = setLabel(s, this.uiLang);
    return html`<div
      class="overlay"
      @click=${(e: Event) => {
        if (e.target === e.currentTarget && !this.busy) this.close();
      }}
      @keydown=${(e: KeyboardEvent) => {
        if (e.key === "Escape" && !this.busy) this.close();
      }}
    >
      <div
        class="dialog card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="se-title"
      >
        <div class="head">
          <h2 id="se-title">${this.tr("sets.edit_title", { name: label })}</h2>
          <button
            type="button"
            class="x"
            aria-label=${this.tr("sets.close")}
            @click=${() => this.close()}
          >
            ×
          </button>
        </div>
        <div class="form">
          <label for="se-name">${this.tr("sets.name")}</label>
          <div class="namebox">
            <input
              id="se-name"
              type="text"
              maxlength="30"
              placeholder=${this.tr("sets.set", { n: s.number })}
              .value=${this.draftName}
              ?disabled=${this.busy}
              @input=${(e: Event) => (this.draftName = (e.target as HTMLInputElement).value)}
            />
            <span class="count">${this.draftName.length}/30</span>
          </div>
          <span class="lab">${this.tr("sets.phase")}</span>
          <div class="seg" role="group" aria-label=${this.tr("sets.phase")}>
            ${(["L1", "L2", "L3", null] as (Phase | null)[]).map(
              (p) =>
                html`<button
                  type="button"
                  class=${this.draftPhase === p ? "on" : ""}
                  aria-pressed=${this.draftPhase === p ? "true" : "false"}
                  ?disabled=${this.busy}
                  @click=${() => (this.draftPhase = p)}
                >
                  ${p ?? this.tr("sets.phase_dont_know")}
                </button>`,
            )}
          </div>
          ${this.showGroup() ? this.renderGroup() : nothing}
          ${
            "cycles_before" in s
              ? html`<label for="se-cycles"
                    >${this.tr("sets.cycles_before")}</label
                  >
                  <div>
                    <div class="namebox cycles">
                      <input
                        id="se-cycles"
                        type="text"
                        inputmode="decimal"
                        placeholder="0"
                        .value=${this.draftCycles}
                        ?disabled=${this.busy}
                        aria-describedby="se-cycles-help"
                        @input=${(e: Event) =>
                          (this.draftCycles = (
                            e.target as HTMLInputElement
                          ).value)}
                      />
                    </div>
                    ${
                      Number.isNaN(this.cyclesValue())
                        ? html`<p class="cyhelp err" role="alert">
                            ${this.tr("sets.cycles_before_bad")}
                          </p>`
                        : html`<p class="cyhelp muted" id="se-cycles-help">
                            ${this.tr("sets.cycles_before_help")}
                          </p>`
                    }
                  </div>`
              : nothing
          }
        </div>
        ${this.renderAcPv(s)} ${this.renderOwn(s)} ${this.renderMeter(s)}
        <div class="ident">
          <h3>${this.tr("sets.recognise")}</h3>
          ${
            s.read_only_elsewhere
              ? html`<p class="infoline" role="note">
                  ${this.tr("sets.read_only_elsewhere")}
                </p>`
              : nothing
          }
          <dl>
            <dt>${this.tr("sets.model")}</dt>
            <dd>
              ${s.model}${s.packs.length ? ` · ${this.tr(s.packs.length === 1 ? "sets.packs_1" : "sets.packs_n", { n: s.packs.length })}` : ""}
            </dd>
            <dt>${this.tr("sets.serial")}</dt>
            <dd>
              <span class="mono">${s.serial ?? "–"}</span>
              ${
                s.serial
                  ? html`<button
                      type="button"
                      class="small ghost"
                      @click=${async () => {
                        try {
                          await navigator.clipboard.writeText(s.serial ?? "");
                          this.copied = true;
                        } catch {
                          this.copied = false;
                        }
                      }}
                    >
                      ${this.tr(this.copied ? "sets.copied" : "sets.copy")}
                    </button>`
                  : nothing
              }
            </dd>
            <dt>${this.tr("sets.ip")}</dt>
            <dd class="mono">${s.host ?? "–"}</dd>
            <dt>${this.tr("sets.power_now")}</dt>
            <dd>
              <b
                >${s.power_w === null ? "–" : signedWatts(s.power_w, this.locale)}</b
              >
              <span class="live"><i></i>${this.tr("sets.live")}</span>
            </dd>
          </dl>
          <p class="muted small">${this.tr("sets.recognise_help")}</p>
        </div>
        ${this.editError ? html`<p class="err" role="alert">${this.editError}</p>` : nothing}
        <div class="actions">
          <button
            type="button"
            class="ghost"
            ?disabled=${this.busy}
            @click=${() => this.close()}
          >
            ${this.tr("sets.cancel")}
          </button>
          <button
            type="button"
            class="primary"
            ?disabled=${this.busy || Number.isNaN(this.cyclesValue())}
            @click=${() => void this.saveEdit()}
          >
            ${this.tr("sets.save")}
          </button>
        </div>
      </div>
    </div>`;
  }

  static override styles = css`
    .infoline {
      margin: 0 0 10px;
      padding: 8px 12px;
      border-radius: 10px;
      background: rgba(59, 167, 196, 0.1);
      font-size: 0.85rem;
      line-height: 1.45;
    }
    details.meter {
      margin-top: 16px;
      border: 1px solid var(--divider-color, #2b312e);
      border-radius: 12px;
      padding: 10px 14px;
    }
    details.meter summary {
      cursor: pointer;
      font-weight: 600;
      display: flex;
      gap: 8px;
      align-items: center;
    }
    details.meter .badge {
      font-size: 0.75rem;
      font-weight: 500;
      padding: 1px 8px;
      border-radius: 999px;
      background: rgba(95, 192, 139, 0.15);
      color: #5fc08b;
    }
    details.meter .form {
      margin-top: 8px;
    }
    select.sensor {
      width: 100%;
      max-width: 420px;
      padding: 7px 8px;
      border-radius: 8px;
      border: 1px solid var(--divider-color, #333a37);
      background: var(--card-background-color, #202523);
      color: inherit;
      font: inherit;
    }
    .mline {
      margin: 4px 0 0;
      font-size: 0.8rem;
      opacity: 0.8;
    }
    .mline.ok {
      color: #5fc08b;
      opacity: 1;
    }
    .mline.warn {
      color: #e0a64a;
      opacity: 1;
    }
    label.check {
      display: flex;
      gap: 6px;
      align-items: center;
      font-size: 0.85rem;
      margin-top: 6px;
    }
    .sub {
      display: block;
      font-size: 0.78rem;
      opacity: 0.65;
      font-weight: 400;
    }
    .hist {
      margin-top: 14px;
      padding: 12px 14px;
      border-radius: 10px;
      background: rgba(127, 127, 127, 0.06);
    }
    .hist h4 {
      margin: 0 0 4px;
    }
    .hist .res {
      display: flex;
      flex-wrap: wrap;
      gap: 24px;
      margin: 10px 0;
    }
    .hist .big {
      display: block;
      font-size: 1.5rem;
    }
    .hist .bars {
      display: flex;
      gap: 8px;
      align-items: flex-end;
      margin-top: 4px;
    }
    .hist .bar {
      display: flex;
      flex-direction: column;
      align-items: center;
      font-size: 0.72rem;
    }
    .hist .bar b {
      font-weight: 500;
    }
    .hist .bar i {
      display: block;
      width: 30px;
      border-radius: 4px 4px 0 0;
      background: var(--primary-color, #3ba7c4);
    }
    .hist .bar span {
      opacity: 0.65;
    }
    .hactions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
    }
    .hactions button {
      padding: 6px 14px;
      border-radius: 999px;
      border: 1px solid var(--divider-color, #3a423e);
      background: transparent;
      color: inherit;
      font: inherit;
      cursor: pointer;
    }
    .hactions button.primary {
      background: var(--primary-color, #3ba7c4);
      border-color: var(--primary-color, #3ba7c4);
      color: #06222b;
      font-weight: 600;
    }
    .hint {
      margin: 4px 0 0;
      color: var(--z-muted);
      font-size: 12.5px;
    }
    :host {
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .card {
      padding: 20px 24px;
      border: 1px solid var(--z-border);
      border-radius: 16px;
      background: var(--z-card);
    }
    .head {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px 12px;
    }
    h2 {
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .muted {
      color: var(--z-muted);
      font-size: 13px;
    }
    .small {
      font-size: 12px;
    }
    .overlay {
      position: fixed;
      inset: 0;
      z-index: 10;
      display: grid;
      place-items: center;
      padding: 16px;
      background: rgb(0 0 0 / 55%);
    }
    .dialog {
      width: min(560px, 100%);
      max-height: calc(100vh - 32px);
      overflow: auto;
    }
    .dialog h2 {
      margin: 0;
    }
    .dialog .x {
      border: 0;
      background: none;
      color: var(--z-muted);
      font-size: 22px;
      cursor: pointer;
    }
    .form,
    .ident dl {
      display: grid;
      grid-template-columns: 140px 1fr;
      gap: 12px 14px;
      align-items: center;
      margin: 16px 0 0;
      font-size: 13px;
    }
    .form label,
    .form .lab,
    .ident dt {
      color: var(--z-muted);
    }
    .ident dd {
      margin: 0;
    }
    .namebox {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: var(--z-card);
    }
    .namebox input {
      flex: 1;
      min-width: 0;
      padding: 9px 0;
      border: 0;
      background: none;
      color: var(--z-text);
      font: inherit;
      outline: none;
    }
    .namebox:focus-within {
      border-color: var(--z-charge);
    }
    .toplab {
      align-self: start;
      padding-top: 9px;
    }
    .namebox.cycles {
      width: 120px;
    }
    .namebox.ownin {
      width: 190px;
    }
    .cyhelp {
      margin: 6px 0 0;
      font-size: 13px;
    }
    .cyhelp.err {
      color: var(--z-warn-text);
    }
    .count {
      color: var(--z-muted);
      font-size: 12px;
    }
    .own {
      margin-top: 14px;
      padding-top: 10px;
      border-top: 1px solid var(--divider-color, #333a37);
    }
    .own h3 {
      margin: 0 0 8px;
      font-size: 14px;
    }
    .own label.use {
      display: flex;
      gap: 10px;
      align-items: flex-start;
      margin-bottom: 10px;
      cursor: pointer;
    }
    .own label.use span {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .own label.use small {
      font-size: 12px;
    }
    .seg {
      display: inline-flex;
      flex-wrap: wrap;
      width: fit-content;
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
    .ident {
      margin-top: 16px;
      padding-top: 12px;
      border-top: 1px solid var(--z-border);
    }
    .ident h3 {
      margin: 0;
      color: var(--z-muted);
      font-size: 12px;
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }
    .ident dl {
      gap: 8px 14px;
      margin-top: 8px;
    }
    .mono {
      font-family: ui-monospace, monospace;
    }
    .live {
      margin-left: 8px;
      color: var(--z-muted);
      font-size: 12px;
    }
    .live i {
      display: inline-block;
      width: 7px;
      height: 7px;
      margin-right: 5px;
      border-radius: 50%;
      background: var(--z-export);
    }
    .actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 16px;
    }
    .actions button,
    .ident button {
      min-height: 36px;
      padding: 0 14px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: none;
      color: var(--z-text);
      font: inherit;
      cursor: pointer;
    }
    .ident button.small {
      min-height: 26px;
      margin-left: 6px;
      padding: 0 8px;
      font-size: 12px;
    }
    .actions button.primary {
      border-color: var(--z-text);
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .err {
      color: var(--z-warn-text);
      font-size: 13px;
    }
    @media (max-width: 520px) {
      .form,
      .ident dl {
        grid-template-columns: 1fr;
        gap: 4px;
      }
    }
  `;
}

declare global {
  interface HTMLElementTagNameMap {
    "zephyr-set-edit": ZephyrSetEdit;
  }
}
