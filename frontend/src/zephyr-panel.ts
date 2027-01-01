// ZEPHYR panel (M6, SPEC-ui). UI-1: header, menu and the three cards of *Now* on the Plan screen.
import { fileName, isIos } from "./download";
import type { SolarForecastView } from "./solar-forecast";
import { planOff } from "./plan-off";
import type { RunInput } from "./plan";
import type { ForecastPanelView } from "./forecast-quality";
import {
  type LinkEvent,
  type LinkStatus,
  linkStep,
  NOT_LOADED_RETRY_MS,
} from "./reload";
import { element } from "./define";
import {
  LitElement,
  css,
  html,
  nothing,
  svg,
  type PropertyValues,
  type TemplateResult,
} from "lit";
import { property, state } from "lit/decorators.js";

import {
  clock,
  day,
  euro,
  euroKwh,
  kwh,
  minutesUntil,
  percent,
  sameDay,
  watts,
  number,
  numberFormat,
  dateFormat,
  localeFor,
} from "./format";
import { language, t, type Lang } from "./i18n";
import { wsErrorText } from "./ws-error";
import { BUILD_MARKER, PANEL_BUILD, panelStale } from "./build";
import type { ConsumersView } from "./consumers";
import { aircoLine, consumerName } from "./airco";
import {
  blockDays,
  blocksFor,
  blockSun,
  TINY_DEMAND_KWH,
  dayKey,
  dayOffset,
  days,
  quartersOf,
  solarCharge,
  SOLAR_LINE_KWH,
  stats,
  type Period,
  type PlanBlock,
  type PlanView,
  type WhyNote,
  type FlexBlock,
  flexBattery,
  flexVia,
  blockGroups,
  daysLater,
} from "./plan";
import { hassNeedsDraw } from "./hass-draw";
import { Steady, steadyStyles } from "./steady";
import { storedPeriod } from "./prices-plan";
import "./prices-plan";
import "./sets";
import type { BatteryDaysView, SetsView } from "./sets";
import "./settings";
import { priceReplaced, supplierLabel } from "./settings";
import type {
  ForecastSourcesView,
  PriceSourcesView,
  SettingsView,
} from "./settings";
import type { SetResult } from "./settings-edit";
import { blockerText, type EventsView } from "./diag";
import { setLabel, setNames, socBand, socFill } from "./sets";
import "./reservation";
import { missingImportMarkup } from "./settings";
import { type BatteryChoice, type FlexLoad, loadKey } from "./reservation";
import "./diagnostics";
import "./savings";
import "./appliances";
import { plannable } from "./appliances";
import type { AppliancesView, PlanOptions } from "./appliances";
import "./stroom";
import type { StroomView } from "./stroom";
import type { PlanCheckView } from "./diag";
import type {
  BackfillRequest,
  BackfillResult,
  RepairRequest,
  RepairResult,
  SavingsView,
} from "./savings";
import type { ExportResult, SelfUseAction } from "./diagnostics";
import {
  blockerIntegration,
  elsewhereBlocker,
  elsewhereName,
  type ElsewhereItem,
  type ElsewhereView,
} from "./elsewhere";
import { selfUseShown, type SelfUseView } from "./self-use";
import {
  normalizeSmallPower,
  type RawSmallPower,
  type SmallPowerAction,
  type SmallPowerView,
} from "./small-power";
import { actionFill, isDark, theme, THEME_EVENT } from "./theme";
import {
  NOW_ROW_MIN_W,
  nowNote,
  batteryEta,
  storedCost,
  nowBattery,
  nowFlows,
  nowRows,
  p1Display,
  versionState,
  zephyrUpdate,
  type NowRow,
  type NowSource,
  type UpdateState,
  nowShadowNote,
  planShadowBar,
} from "./now";
import type {
  HomeAssistant,
  Now,
  PanelInfo,
  PlanNow,
  SubscribeEvent,
} from "./types";

const NO_RUNS: RunInput[] = [];

type View = "plan" | "stroom" | "sets" | "savings" | "settings" | "diagnostics";
type Status = LinkStatus;

const DEFAULT_STATIC = "/zephyr_static";
const FONTS: [string, number, string][] = [
  ["Inter", 400, "inter-latin-400-normal.woff2"],
  ["Inter", 600, "inter-latin-600-normal.woff2"],
  ["Inter", 700, "inter-latin-700-normal.woff2"],
  ["Space Grotesk", 700, "space-grotesk-latin-700-normal.woff2"],
];

/** @font-face must live in the document, not in the shadow root. Once per page. */
function loadFonts(base: string): void {
  const id = "zephyr-fonts";
  if (document.getElementById(id)) return;
  const style = document.createElement("style");
  style.id = id;
  style.textContent = FONTS.map(
    ([family, weight, file]) =>
      `@font-face{font-family:"${family}";font-style:normal;font-weight:${weight};font-display:swap;src:url("${base}/fonts/${file}") format("woff2");}`,
  ).join("\n");
  document.head.appendChild(style);
}

/** Settings groups the panel does not show (the backend still has them). */
const HIDDEN_GROUPS = ["testing"];

/** Every set's model has measured small-power values (the model table): the test card can go. */
export function smallPowerMeasured(
  view: SettingsView | null | undefined,
): boolean {
  const f = view?.groups
    .flatMap((g) => g.fields)
    .find((x) => x.key === "min_power_deliver");
  return f?.auto_source === "model";
}

/** The headline of the next step by its day: today, tomorrow, or the weekday. */
export function nextHeadlineKey(
  offset: number,
): "next.at" | "next.tomorrow" | "next.on_day" {
  if (offset <= 0) return "next.at";
  return offset === 1 ? "next.tomorrow" : "next.on_day";
}

@element("zephyr-panel")
export class ZephyrPanel extends LitElement {
  @property({ attribute: false }) hass?: HomeAssistant;
  @property({ type: Boolean }) narrow = false;
  @property({ attribute: false }) panel?: PanelInfo;

  @state() private now?: Now;
  /** Room for the widest recent values on the card *Nu*. */
  private readonly steady = new Steady();
  @state() private status: Status = "loading";
  @state() private view: View = "plan";
  @state() private clockMs = Date.now();
  @state() private planView?: PlanView;
  @state() private setsView?: SetsView;
  @state() private selfUse?: SelfUseView;
  @state() private smallPower?: SmallPowerView;
  /** OPDRACHT-prijsverwachting §2.6: the forecast quality per source (Diagnose). */
  @state() private solarForecast?: SolarForecastView;
  @state() private forecastQuality?: ForecastPanelView;
  @state() private batteryDays?: BatteryDaysView;
  private batteryDaysAt = 0;
  @state() private settingsView?: SettingsView;
  @state() private period: Period = storedPeriod();
  @state() private eventsView?: EventsView;
  @state() private savingsView?: SavingsView;
  @state() private stroomView?: StroomView;
  @state() private appliancesView?: AppliancesView;
  /** OPDRACHT-ui-verbruikers-een-lijst: null while the backend has no `zephyr/consumers` yet. */
  @state() private consumersView: ConsumersView | null = null;
  @state() private consumersReloading = false;
  /** Group to open in Instellingen (a link from elsewhere, e.g. the negative-price notice). */
  @state() private openGroup: string | null = null;
  private appliancesFor: number | null = null;
  @state() private planCheck?: PlanCheckView;
  @state() private confirmLive = false;
  /** OPDRACHT-ui-integratie-leest-alleen: other integrations with ZEPHYR's sets; undefined without the backend. */
  @state() private elsewhereView?: ElsewhereView;
  @state() private elsewhereAsk: ElsewhereItem | null = null;
  @state() private confirmUpdate = false;
  @state() private controlBusy = false;
  @state() private controlError: string | null = null;
  @state() private pendingMode: string | null = null;
  private pendingTimer?: number;

  private setsTimer?: number;

  private planFor = "";
  private planBusy = false;
  private planTimer?: number;

  private unsubscribe?: () => Promise<void>;
  private subscribing = false;
  private retryTimer?: number;
  /** Start of a reload (or of the first subscribe), for the 60 s grace; null once data came. */
  private reloadSince: number | null = null;
  private clockTimer?: number;
  private watchedConnection?: HomeAssistant["connection"];

  private get base(): string {
    return this.panel?.config?.static ?? DEFAULT_STATIC;
  }

  private get uiLang(): Lang {
    // OPDRACHT-taal-instelling: ZEPHYR's own choice first, else the language of Home Assistant.
    const chosen = this.now?.ui_language;
    if (chosen === "nl" || chosen === "en") return chosen;
    return language(this.hass?.locale?.language ?? this.hass?.language);
  }

  private get locale(): string {
    // Dates, times and numbers in ZEPHYR's language (in Dutch 24 hours), also when Home
    // Assistant's own language is another.
    return localeFor(
      this.uiLang,
      this.hass?.locale?.language ?? this.hass?.language,
    );
  }

  private get timeZone(): string {
    return (
      this.hass?.config.time_zone ??
      Intl.DateTimeFormat().resolvedOptions().timeZone
    );
  }

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  override connectedCallback(): void {
    super.connectedCallback();
    window.addEventListener(THEME_EVENT, this.applyTheme);
    loadFonts(this.base);
    this.clockTimer = window.setInterval(
      () => (this.clockMs = Date.now()),
      30_000,
    );
    // The running quarter moves on even without a new plan.
    this.planTimer = window.setInterval(
      () => void this.loadPlan(true),
      300_000,
    );
    if (this.hass) void this.subscribe();
  }

  private readonly applyTheme = (): void => {
    this.toggleAttribute("dark", isDark(this, this.hass?.themes?.darkMode));
  };

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    window.removeEventListener(THEME_EVENT, this.applyTheme);
    window.clearInterval(this.clockTimer);
    window.clearInterval(this.planTimer);
    window.clearInterval(this.setsTimer);
    window.clearTimeout(this.retryTimer);
    this.watch(undefined);
    void this.stop();
  }

  /** When the panel last drew for a change of HA's states alone (see `shouldUpdate`). */
  private statesDrawnAt = 0;

  /**
   * HA gives the panel a new `hass` on every state change of any entity: with many sensors
   * several times a second. ZEPHYR's own data comes through its subscription, so a change of the
   * states alone does not redraw the panel; the entity pickers get fresh states at most every
   * 5 s (OPDRACHT-SPOED-paneel-chrome-cpu-geheugen-loopt-op: the page did not respond).
   */
  protected override shouldUpdate(changed: PropertyValues<this>): boolean {
    if (changed.size !== 1 || !changed.has("hass")) return true;
    const at = Date.now();
    const draw = hassNeedsDraw(
      changed.get("hass") as HomeAssistant | undefined,
      this.hass,
      at - this.statesDrawnAt,
    );
    if (draw === "states") this.statesDrawnAt = at;
    return draw !== false;
  }

  protected override updated(changed: PropertyValues<this>): void {
    if (!changed.has("hass") || !this.hass) return;
    this.applyTheme();
    if (this.hass.connection !== this.watchedConnection)
      this.watch(this.hass.connection);
    if (
      !this.unsubscribe &&
      !this.subscribing &&
      this.status !== "disconnected"
    )
      void this.subscribe();
  }

  // --- connection ------------------------------------------------------------

  private readonly onReady = (): void => {
    this.status = "loading";
    void this.subscribe();
  };

  private readonly onDisconnected = (): void => {
    this.unsubscribe = undefined;
    this.status = "disconnected";
  };

  private watch(connection: HomeAssistant["connection"] | undefined): void {
    this.watchedConnection?.removeEventListener("ready", this.onReady);
    this.watchedConnection?.removeEventListener(
      "disconnected",
      this.onDisconnected,
    );
    this.watchedConnection = connection;
    connection?.addEventListener("ready", this.onReady);
    connection?.addEventListener("disconnected", this.onDisconnected);
  }

  private async subscribe(): Promise<void> {
    if (!this.hass || this.subscribing || this.unsubscribe) return;
    this.subscribing = true;
    window.clearTimeout(this.retryTimer);
    try {
      this.unsubscribe =
        await this.hass.connection.subscribeMessage<SubscribeEvent>(
          (event) => this.onEvent(event),
          {
            type: "zephyr/subscribe",
          },
        );
    } catch (err) {
      if ((err as { code?: string }).code === "not_loaded") {
        this.link({ type: "not_loaded", at: Date.now() });
      } else this.retry(NOT_LOADED_RETRY_MS);
    } finally {
      this.subscribing = false;
    }
  }

  private async stop(): Promise<void> {
    const unsubscribe = this.unsubscribe;
    this.unsubscribe = undefined;
    try {
      await unsubscribe?.();
    } catch {
      // Already closed by Home Assistant.
    }
  }

  /** Fetch prices and plan when there is a new plan (or when ``force``). */
  /** For the RTE on the card Accu; changes slowly, so at most every 15 minutes. */
  private async loadBatteryDays(): Promise<void> {
    if (!this.hass || Date.now() - this.batteryDaysAt < 15 * 60_000) return;
    this.batteryDaysAt = Date.now();
    try {
      this.batteryDays = await this.hass.callWS<BatteryDaysView>({
        type: "zephyr/battery_days",
      });
      this.batteryDaysAt = Date.now();
    } catch {
      // Older backend or not loaded yet: no RTE.
    }
  }

  /** ``switch.zephyr_force_charge`` on or off (OPDRACHT-ui-laden-forceren), then the plan again. */
  private forceCharge = async (on: boolean): Promise<void> => {
    await this.callService("switch", on ? "turn_on" : "turn_off", {
      entity_id: "switch.zephyr_force_charge",
    });
    window.setTimeout(() => void this.loadPlan(true), 1500);
  };

  private async loadPlan(force = false): Promise<void> {
    const now = this.now;
    if (!this.hass || !now?.price_entity || this.planBusy) {
      if (now && !now.price_entity) this.planView = undefined;
      return;
    }
    const key = now.plan?.calculated_at ?? "none";
    if (!force && key === this.planFor) return;
    this.planBusy = true;
    try {
      this.planView = await this.hass.callWS<PlanView>({ type: "zephyr/plan" });
      this.planFor = key;
      void this.loadFlexible();
      if (!this.settingsView) void this.loadSettings();
    } catch {
      // Not loaded or no price source: the cards above already say so.
    } finally {
      this.planBusy = false;
    }
  }

  /** Appliances and their planned runs, fetched again when the revision changes. */
  /** *Consumers*: only an older backend (`unknown_command`) falls back to the two old lists. While
   * ZEPHYR reloads (`not_loaded`, or any other error) the screen stays and we try again, up to 30 s. */
  private async loadConsumers(attempt = 0): Promise<void> {
    if (!this.hass) return;
    try {
      this.consumersView = await this.hass.callWS<ConsumersView>({
        type: "zephyr/consumers",
      });
      this.consumersReloading = false;
    } catch (err) {
      if ((err as { code?: string })?.code === "unknown_command") {
        this.consumersView = null;
        this.consumersReloading = false;
        return;
      }
      if (attempt < 12) {
        this.consumersReloading = true;
        window.setTimeout(() => void this.loadConsumers(attempt + 1), 2500);
      } else this.consumersReloading = false;
    }
  }

  private async loadAppliances(): Promise<void> {
    const rev = this.now?.appliances_revision;
    if (
      !this.hass ||
      rev === null ||
      rev === undefined ||
      rev === this.appliancesFor
    )
      return;
    this.appliancesFor = rev;
    try {
      this.appliancesView = await this.hass.callWS<AppliancesView>({
        type: "zephyr/appliances",
      });
    } catch {
      this.appliancesFor = null;
    }
  }

  private planAppliance = async (
    id: string,
    options: PlanOptions,
  ): Promise<void> => {
    if (!this.hass) return;
    try {
      this.appliancesView = await this.hass.callWS<AppliancesView>({
        type: "zephyr/appliances/plan",
        appliance: id,
        ...options,
      });
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    }
  };

  private clearAppliance = async (
    id: string,
    indices: number[] = [],
  ): Promise<void> => {
    if (!this.hass) return;
    try {
      // One run at a time (the last planned first); without indices all runs of the appliance.
      if (!indices.length)
        this.appliancesView = await this.hass.callWS<AppliancesView>({
          type: "zephyr/appliances/clear",
          appliance: id,
        });
      for (const index of indices)
        this.appliancesView = await this.hass.callWS<AppliancesView>({
          type: "zephyr/appliances/clear",
          index,
        });
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    }
  };

  /** Planned runs for the chart: name, start (fixed or advised) and duration. */
  /** SPOED Chrome 159.0.8154.108: the same list as long as the appliances did not change, so the
   * chart does not draw itself again on every message from Zephyr. */
  /** The clock to the minute: every "now" message sets ``clockMs``, and the appliance buttons need
   * no more than minutes, so they are not drawn again (with their estimate) on every message. */
  private minuteMs(): number {
    return this.clockMs - (this.clockMs % 60_000);
  }

  private runsFor?: AppliancesView;
  private runsCache: RunInput[] = [];

  private runInputs(): RunInput[] {
    if (planOff("runs")) return NO_RUNS;
    const v = this.appliancesView;
    if (v === this.runsFor) return this.runsCache;
    this.runsFor = v;
    this.runsCache = this.buildRunInputs(v);
    return this.runsCache;
  }

  private buildRunInputs(v: AppliancesView | undefined): RunInput[] {
    if (!v) return NO_RUNS;
    const names = new Map(v.appliances.map((a) => [a.id, a]));
    return v.planned.flatMap((p) => {
      const start = p.fixed_start ?? p.best_start;
      const a = names.get(p.appliance);
      return start && a
        ? [
            {
              name: a.name,
              start,
              minutes: p.minutes ?? a.minutes,
              fixed: p.fixed_start !== null,
            },
          ]
        : [];
    });
  }

  /** Own name and phase per set (OPDRACHT-ui-sets-naam-fase); shown only, no restart. */
  /** Integration of each entity (from HA's entity registry), for suggestions in the settings. */
  private entityPlatforms(): Record<string, string> {
    const reg = (
      this.hass as unknown as {
        entities?: Record<string, { platform?: string }>;
      }
    )?.entities;
    if (!reg) return {};
    const out: Record<string, string> = {};
    for (const [id, e] of Object.entries(reg))
      if (e.platform && id.startsWith("sensor.")) out[id] = e.platform;
    return out;
  }

  private saveSets = async (
    sets: {
      id: string;
      name: string | null;
      phase: string | null;
      cycles_before?: number | null;
    }[],
  ): Promise<void> => {
    if (!this.hass) return;
    await this.hass.callWS({ type: "zephyr/sets/update", sets });
  };

  /** OPDRACHT-ac-meter-per-set §B: without ``use`` start *Rendement uit historie*, with it switch its use. */

  private setOffgrid = async (
    id: string,
    mode: "on" | "off",
  ): Promise<void> => {
    if (!this.hass) return;
    // "set_id", not "id": callWS uses "id" for the message number.
    await this.hass.callWS({ type: "zephyr/sets/offgrid", set_id: id, mode });
    await this.refreshSets();
  };

  /** OPDRACHT-ui-grens-set-verhogen: the set's own charge limit to the model's maximum. */
  private raiseCharge = async (id: string): Promise<void> => {
    if (!this.hass) return;
    await this.hass.callWS({ type: "zephyr/sets/charge_max", set_id: id });
    await this.refreshSets();
  };

  /** With more sets, their own names are needed outside Accu too (Plan, Diagnose): load them once. */
  private namesLoading = false;
  private async loadSetNames(): Promise<void> {
    if (!this.hass || this.setsView || this.namesLoading) return;
    this.namesLoading = true;
    try {
      this.setsView = await this.hass.callWS<SetsView>({ type: "zephyr/sets" });
    } catch {
      // Without names "Set n" stays.
    } finally {
      this.namesLoading = false;
    }
  }

  /** The sets, whatever screen is open (Instellingen, the edit dialog). */
  private async loadElsewhere(): Promise<void> {
    if (!this.hass) return;
    try {
      this.elsewhereView = await this.hass.callWS<ElsewhereView>({
        type: "zephyr/elsewhere",
      });
    } catch {
      this.elsewhereView = undefined; // an older backend: no block, no buttons
    }
  }

  /** *… leest alleen* (readOnly) or *Bevestiging intrekken*; then the block and the blockers again. */
  private ackElsewhere = async (
    integration: string,
    readOnly: boolean,
  ): Promise<void> => {
    if (!this.hass) return;
    this.elsewhereView = await this.hass.callWS<ElsewhereView>({
      type: "zephyr/elsewhere/ack",
      integration,
      read_only: readOnly,
    });
    void this.refreshSets();
  };

  private async refreshSets(): Promise<void> {
    if (!this.hass) return;
    void this.loadElsewhere();
    try {
      this.setsView = await this.hass.callWS<SetsView>({ type: "zephyr/sets" });
    } catch {
      // Keep what there is.
    }
  }

  private async loadSets(): Promise<void> {
    if (!this.hass || this.view !== "sets") return;
    try {
      this.setsView = await this.hass.callWS<SetsView>({ type: "zephyr/sets" });
      this.batteryDays = await this.hass.callWS<BatteryDaysView>({
        type: "zephyr/battery_days",
      });
    } catch {
      // Not loaded: the banner says so.
    }
  }

  private async loadStroom(): Promise<void> {
    if (!this.hass || this.view !== "stroom") return;
    try {
      this.stroomView = await this.hass.callWS<StroomView>({
        type: "zephyr/stroom",
      });
    } catch {
      // keep the last view; the header shows when the connection is gone
    }
  }

  private async loadSavings(): Promise<void> {
    if (!this.hass || this.view !== "savings") return;
    try {
      this.savingsView = await this.hass.callWS<SavingsView>({
        type: "zephyr/savings",
      });
    } catch {
      // Not loaded: the banner says so.
    }
  }

  private backfillSavings = async (
    req: BackfillRequest | null,
  ): Promise<BackfillResult> => {
    if (!this.hass) return { ok: false, error: "no_connection" };
    const result = await this.hass.callWS<BackfillResult>(
      req
        ? { type: "zephyr/savings/backfill", ...req }
        : { type: "zephyr/savings/backfill", clear: true },
    );
    if (result.ok) await this.loadSavings();
    return result;
  };

  private repairDay = async (req: RepairRequest): Promise<RepairResult> => {
    if (!this.hass) return { ok: false, error: "no_connection" };
    const result = await this.hass.callWS<RepairResult>({
      type: "zephyr/savings/repair_day",
      ...req,
    });
    if (result.ok) await this.loadSavings();
    return result;
  };

  /** OPDRACHT-teller-dag-corrigeren: a suspect solar day is right; do not report it again. */
  private confirmDay = async (date: string): Promise<boolean> => {
    if (!this.hass) return false;
    const result = await this.hass.callWS<{ ok: boolean }>({
      type: "zephyr/savings/confirm_day",
      date,
    });
    if (result.ok) await this.loadSavings();
    return result.ok;
  };

  private settingsAsked = false;

  private async loadSettings(): Promise<void> {
    if (!this.hass) return;
    try {
      const view = await this.hass.callWS<SettingsView>({
        type: "zephyr/settings/get",
      });
      // *Testfase* is not shown in the panel; its switch stays in the HA options.
      this.settingsView = {
        ...view,
        groups: view.groups.filter((g) => !HIDDEN_GROUPS.includes(g.key)),
      };
    } catch {
      // Not loaded: the banner says so.
    }
    if (this.view === "settings")
      try {
        this.solarForecast = await this.hass.callWS<SolarForecastView>({
          type: "zephyr/solar_forecast",
        });
      } catch {
        // An older backend: no preview under the setting.
      }
  }

  private async loadEvents(): Promise<void> {
    void this.loadElsewhere();
    if (!this.hass || this.view !== "diagnostics") return;
    try {
      this.eventsView = await this.hass.callWS<EventsView>({
        type: "zephyr/events",
      });
      this.planCheck = await this.hass.callWS<PlanCheckView>({
        type: "zephyr/plan_check",
        days: 14,
      });
    } catch {
      // Not loaded: the banner says so.
    }
    await this.loadSelfUse();
    await this.loadSmallPower();
    try {
      this.forecastQuality = await this.hass.callWS<ForecastPanelView>({
        type: "zephyr/price_forecast",
      });
    } catch {
      this.forecastQuality = undefined; // an older backend or no planner: no card
    }
    try {
      this.solarForecast = await this.hass.callWS<SolarForecastView>({
        type: "zephyr/solar_forecast",
      });
    } catch {
      this.solarForecast = undefined; // an older backend (#831): no card
    }
  }

  /** Small power (OPDRACHT-meting-klein-vermogen): no card with an older backend. */
  private async loadSmallPower(): Promise<void> {
    if (!this.hass) return;
    try {
      this.smallPower = normalizeSmallPower(
        await this.hass.callWS<RawSmallPower>({ type: "zephyr/small_power" }),
      );
    } catch {
      this.smallPower = undefined;
    }
    // While it runs: the live power and the step every 3 s.
    window.clearTimeout(this.smallPowerTimer);
    if (this.smallPower?.running && this.isConnected)
      this.smallPowerTimer = window.setTimeout(
        () => void this.loadSmallPower(),
        3000,
      );
  }
  private smallPowerTimer: number | undefined;

  private smallPowerAct = async (a: SmallPowerAction): Promise<void> => {
    if (!this.hass) return;
    this.smallPower = normalizeSmallPower(
      await this.hass.callWS<RawSmallPower>({
        type: `zephyr/measure_small_power/${a.kind}`,
      }),
    );
    if (this.smallPower?.running) await this.loadSmallPower();
  };

  /** The own-use measurement (card on Diagnose, shadow mode only); set numbers for its result. */
  private async loadSelfUse(): Promise<void> {
    if (!this.hass) return;
    try {
      this.selfUse = await this.hass.callWS<SelfUseView>({
        type: "zephyr/self_use",
      });
      const many = Object.keys(this.selfUse.last?.sets ?? {}).length > 1;
      if (this.selfUse.shadow && many && !this.setsView)
        this.setsView = await this.hass.callWS<SetsView>({
          type: "zephyr/sets",
        });
    } catch {
      // Older backend without the measurement: no card.
      this.selfUse = undefined;
    }
  }

  private selfUseAct = async (a: SelfUseAction): Promise<void> => {
    if (!this.hass) return;
    if (a.kind === "standby") {
      const entity = this.now?.entities.mode;
      if (!entity) return;
      await this.hass.callWS({
        type: "call_service",
        domain: "select",
        service: "select_option",
        service_data: { entity_id: entity, option: "standby" },
      });
    } else if (a.kind === "start") {
      this.selfUse = await this.hass.callWS<SelfUseView>({
        type: "zephyr/self_use/start",
        minutes: a.minutes,
      });
      return;
    } else {
      this.selfUse = await this.hass.callWS<SelfUseView>({
        type: "zephyr/self_use/stop",
      });
      return;
    }
    // The mode shows in the select within a few seconds; read again.
    await new Promise((r) => window.setTimeout(r, 1500));
    await this.loadSelfUse();
  };

  private get admin(): boolean {
    return Boolean(this.hass?.user?.is_admin);
  }

  /** Control through ZEPHYR's own entities (mode select, live switch), the same path as automations (SPEC-ui §3). */
  private async callService(
    domain: string,
    service: string,
    data: Record<string, unknown>,
  ): Promise<void> {
    if (!this.hass || this.controlBusy) return;
    this.controlBusy = true;
    this.controlError = null;
    try {
      await this.hass.callWS({
        type: "call_service",
        domain,
        service,
        service_data: data,
      });
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    } finally {
      this.controlBusy = false;
    }
  }

  /** OPDRACHT-ui-reservering: the fixed charging reservations (``get_plan`` → ``flexible.loads``). */
  @state() private flexLoads: Record<string, FlexLoad> = {};
  /** Per charge point the battery rule of its last reservation by hand. */
  @state() private batteryChoice: Record<string, BatteryChoice> = {};
  @state() private reserveFor: string | null = null;

  private async loadFlexible(): Promise<void> {
    if (!this.hass) return;
    try {
      const r = await this.hass.callWS<{
        response?: {
          flexible?: {
            loads?: Record<string, FlexLoad>;
            battery_choice?: Record<string, BatteryChoice>;
          } | null;
        };
      }>({
        type: "call_service",
        domain: "zephyr",
        service: "get_plan",
        service_data: {},
        return_response: true,
      });
      this.flexLoads = r.response?.flexible?.loads ?? {};
      this.batteryChoice = r.response?.flexible?.battery_choice ?? {};
    } catch {
      // An older backend or no plan yet: no reservations to show.
    }
  }

  private evConsumers(): {
    id: string;
    name: string;
    hasMeter: boolean;
    maxW: number | null;
  }[] {
    return (this.settingsView?.aircos ?? [])
      .filter((a) => a.kind === "ev")
      .map((a) => ({
        id: a.id,
        name: a.name || this.tr("aircos.kinds.ev"),
        hasMeter: Boolean(a.power_entity),
        maxW: a.max_power_w ?? null,
      }));
  }

  private saveReservation = async (
    data: Record<string, unknown>,
  ): Promise<void> => {
    if (!this.hass) return;
    await this.hass.callWS({
      type: "call_service",
      domain: "zephyr",
      service: "plan_flexible",
      service_data: data,
      return_response: true,
    });
    await this.loadFlexible();
  };

  private clearReservation = async (load: string): Promise<void> => {
    if (!this.hass) return;
    await this.hass.callWS({
      type: "call_service",
      domain: "zephyr",
      service: "clear_flexible",
      service_data: { load },
    });
    await this.loadFlexible();
  };

  /** Z9 on the tile: a grid conflict first, else a cheaper choice. */
  private tileFeedback(
    f: FlexLoad | undefined,
  ): TemplateResult | typeof nothing {
    if (f?.conflicts?.length)
      return html`<em class="rwarn">${this.tr("reserve.tile_conflict")}</em>`;
    if (f?.best && (f.saving ?? 0) > 0)
      return html`<em class="rbetter">
        ${this.tr("reserve.tile_cheaper", { saving: euro(f.saving ?? 0, this.locale) })}
      </em>`;
    return nothing;
  }

  /** One tile per charge point under the appliances; a tap opens the reservation. */
  /** OPDRACHT-externe-laadblokken §5: one line per fixed block from the API, also without a charge point tile. */
  /** What the battery may do in a reservation block, after its line; nothing when free. */
  private flexBatteryNote(b: FlexBlock): TemplateResult | typeof nothing {
    const note = flexBattery(b);
    if (!note) return nothing;
    const w = `${numberFormat(this.locale).format(Math.round(note.w))} W`;
    const key =
      note.key === "waits"
        ? "plan.flex_battery_waits"
        : note.key === "limit_per_set"
          ? "plan.flex_battery_limit_per_set"
          : "plan.flex_battery_limit";
    return html`<span class="muted"> · ${this.tr(key, { w })}</span>`;
  }

  private renderFlexList(flex: FlexBlock[]): TemplateResult | typeof nothing {
    if (!flex.length) return nothing;
    const n = (v: number) =>
      numberFormat(this.locale, { maximumFractionDigits: 1 }).format(v);
    return html`<div class="flexlist">
      <b>${this.tr("plan.flex_title")}</b>
      <ul>
        ${flex.map(
          (b) =>
            html`<li>
              <i class="flexdot" aria-hidden="true"></i>
              <span
                >${this.tr(
                  flexVia(b) ? "plan.flex_line_via" : "plan.flex_line",
                  {
                    name: b.name,
                    from: clock(b.start, this.locale, this.timeZone),
                    to: clock(b.end, this.locale, this.timeZone),
                    kw: n(b.kw),
                    kwh: kwh(b.kwh, this.locale, 1),
                    cost: b.cost != null ? euro(b.cost, this.locale) : "–",
                    via: flexVia(b) ?? "",
                  },
                )}${this.flexBatteryNote(b)}</span
              >
            </li>`,
        )}
      </ul>
    </div>`;
  }

  /** OPDRACHT-ui-eigen-geplande-verbruikers: loads ZEPHYR plans itself, one line each. */
  private renderOwnList(own: FlexBlock[]): TemplateResult | typeof nothing {
    if (!own.length) return nothing;
    const n = (v: number) =>
      numberFormat(this.locale, { maximumFractionDigits: 1 }).format(v);
    return html`<div class="flexlist">
      <b>${this.tr("plan.own_title")}</b>
      <ul>
        ${own.map(
          (b) =>
            html`<li>
              <i class="flexdot own" aria-hidden="true"></i>
              <span
                >${this.tr(
                  (b.blocks?.length ?? 0) > 1
                    ? "plan.own_line_parts"
                    : "plan.flex_line",
                  {
                    name: b.name,
                    from: clock(b.start, this.locale, this.timeZone),
                    to: clock(b.end, this.locale, this.timeZone),
                    kw: n(b.kw),
                    kwh: kwh(b.kwh, this.locale, 1),
                    cost: b.cost != null ? euro(b.cost, this.locale) : "–",
                    n: b.blocks?.length ?? 1,
                  },
                )}</span
              >
            </li>`,
        )}
      </ul>
    </div>`;
  }

  /** OPDRACHT-externe-laadblokken §6: the battery plan moved or held for a fixed block. */
  private flexWhyLines(notes: WhyNote[]): TemplateResult[] {
    return notes
      .filter(
        (
          n,
        ): n is Extract<
          WhyNote,
          { code: "moved_for_flex" | "hold_for_flex" }
        > => n.code === "moved_for_flex" || n.code === "hold_for_flex",
      )
      .map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr(
              `why.b.${n.code}${n.code === "moved_for_flex" && !n.to ? "_none" : ""}${n.code === "hold_for_flex" && n.rule === "hold" ? "_hold" : ""}${n.planned_by ? "" : "_plain"}`,
              {
                name: n.name,
                via: n.planned_by ?? "",
                from: clock(n.from, this.locale, this.timeZone),
                to: n.to ? clock(n.to, this.locale, this.timeZone) : "",
              },
            )}
          </p>`,
      );
  }

  private renderReserveTiles(): TemplateResult | typeof nothing {
    const evs = this.evConsumers();
    if (!evs.length) return nothing;
    const open = evs.find((e) => e.id === this.reserveFor);
    return html`<div class="reserve-row">
      ${evs.map((e) => {
        const block = this.flexLoads[loadKey(e.id)]?.request?.fixed_blocks?.[0];
        return html`<button
          type="button"
          class=${block ? "rtile on" : "rtile"}
          @click=${() => (this.reserveFor = e.id)}
        >
          <b>${e.name}</b>
          <span
            >${
              block
                ? this.tr("reserve.tile_on", {
                    from: this.when(block.start),
                    to: clock(block.end, this.locale, this.timeZone),
                  })
                : this.tr("reserve.tile_add")
            }</span
          >
          ${block ? this.tileFeedback(this.flexLoads[loadKey(e.id)]) : nothing}
        </button>`;
      })}
      ${
        open
          ? html`<zephyr-reservation
              .uiLang=${this.uiLang}
              .locale=${this.locale}
              .timeZone=${this.timeZone}
              .consumerId=${open.id}
              .name=${open.name}
              .hasMeter=${open.hasMeter}
              .measuredMaxW=${open.maxW}
              .saved=${this.flexLoads[loadKey(open.id)] ?? null}
              .lastChoice=${this.batteryChoice[open.id] ?? null}
              .save=${this.saveReservation}
              .clear=${this.clearReservation}
              @close=${() => (this.reserveFor = null)}
            ></zephyr-reservation>`
          : nothing
      }
    </div>`;
  }

  private setMode(mode: string): void {
    const entity = this.now?.entities.mode;
    if (!entity || mode === this.now?.mode) return;
    // Until the new mode shows (updates come every 2 s), the fast buttons wait: no double taps.
    this.pendingMode = mode;
    window.clearTimeout(this.pendingTimer);
    this.pendingTimer = window.setTimeout(
      () => (this.pendingMode = null),
      5000,
    );
    void this.callService("select", "select_option", {
      entity_id: entity,
      option: mode,
    });
  }

  private async setLive(on: boolean): Promise<void> {
    const entity = this.now?.entities.live;
    this.confirmLive = false;
    if (entity)
      await this.callService("switch", on ? "turn_on" : "turn_off", {
        entity_id: entity,
      });
  }

  /** The diagnostics as a zip (smaller than HA's .json, same content and redaction,
   * OPDRACHT-ui-diagnose-zip). */
  private downloadDiagnostics = async (): Promise<void> => {
    if (!this.hass || !this.eventsView) return;
    const sign = (path: string) =>
      this.hass!.callWS<{ path: string }>({
        type: "auth/sign_path",
        path,
        expires: 30,
      });
    const save = (href: string, name: string) => {
      const a = document.createElement("a");
      a.href = href;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
    };
    const zip = (await sign("/api/zephyr/diagnostics.zip")).path;
    // iOS app: the signed path itself (it cannot save a blob). Android app and browsers: a blob
    // with the server's name (the Android app saves a signed path as "<untitled>").
    if (
      isIos(
        navigator.userAgent,
        navigator.platform,
        navigator.maxTouchPoints ?? 0,
      )
    ) {
      save(zip, "");
      return;
    }
    const r = await fetch(zip);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const url = URL.createObjectURL(await r.blob());
    save(
      url,
      fileName(r.headers.get("Content-Disposition"), "zephyr-diagnostics.zip"),
    );
    window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };

  /** The cost log of this month as a CSV download in the browser (not a file on the HA server). */
  private exportCosts = async (): Promise<ExportResult> => {
    if (!this.hass) throw new Error("no connection");
    const result = await this.hass.callWS<{
      filename: string;
      rows: number;
      csv: string;
    }>({ type: "zephyr/costs/csv" });
    const url = URL.createObjectURL(
      new Blob([result.csv], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = result.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
    return { path: result.filename, rows: result.rows };
  };

  /** Vacation through ZEPHYR's own entities (switch and end time), like an automation would (B42). */
  private saveAppliances = async (
    updates: Record<string, unknown>[],
  ): Promise<void> => {
    if (!this.hass) return;
    try {
      await this.hass.callWS({
        type: "zephyr/appliances/update",
        appliances: updates,
      });
      this.appliancesFor = null; // ZEPHYR reloads; fetch again after
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    }
  };

  /** Removes an appliance (its subentry); ZEPHYR reloads (OPDRACHT-naam-apparaten-wijzigen §5). */
  private removeAppliance = async (id: string): Promise<void> => {
    if (!this.hass) return;
    try {
      await this.hass.callWS({
        type: "zephyr/appliances/remove",
        appliance_id: id,
      });
      this.appliancesFor = null;
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    }
  };

  /** A signed URL for an <img> of the HA API (the own house picture needs a login). */
  private signPath = async (path: string): Promise<string> => {
    if (!this.hass) throw new Error("no hass");
    const r = await this.hass.callWS<{ path: string }>({
      type: "auth/sign_path",
      path,
      expires: 86400,
    });
    return r.path;
  };

  private houseCall = async (
    msg: Record<string, unknown>,
  ): Promise<unknown> => {
    if (!this.hass) throw new Error("no hass");
    return this.hass.callWS(msg as { type: string });
  };

  private saveHouse = async (
    floors: Record<string, string>,
    hidden: string[],
  ): Promise<void> => {
    if (!this.hass) return;
    try {
      await this.hass.callWS({ type: "zephyr/house/layout", floors, hidden });
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    }
    await this.loadSettings();
  };

  private setVacation = async (
    on: boolean,
    until: string | null,
  ): Promise<void> => {
    const ent = this.settingsView?.vacation?.entities;
    if (!this.hass || !ent?.switch) return;
    this.controlError = null;
    try {
      if (on && until && ent.until)
        await this.hass.callWS({
          type: "call_service",
          domain: "datetime",
          service: "set_value",
          service_data: {
            entity_id: ent.until,
            datetime: `${until.replace("T", " ")}:00`,
          },
        });
      await this.hass.callWS({
        type: "call_service",
        domain: "switch",
        service: on ? "turn_on" : "turn_off",
        service_data: { entity_id: ent.switch },
      });
    } catch (err) {
      this.controlError = wsErrorText(err, this.uiLang);
    }
    await this.loadSettings();
  };

  private saveSettings = async (
    changes: Record<string, unknown>,
    reset: string[],
  ): Promise<SetResult> => {
    if (!this.hass) return { ok: false, errors: { base: "failed" } };
    const result = await this.hass.callWS<SetResult>({
      type: "zephyr/settings/set",
      changes,
      reset,
    });
    if (result.ok) {
      if (result.reload) {
        // ZEPHYR restarts: the first "now" after the reload fetches the settings again
        // (refreshView); these two only as an extra for a quick restart.
        window.setTimeout(() => void this.loadSettings(), 3000);
        window.setTimeout(() => void this.loadSettings(), 8000);
      } else void this.loadSettings();
    }
    return result;
  };

  /** Load the open screen again, without touching its timers. */
  private refreshView(): void {
    if (this.view === "sets") void this.loadSets();
    else if (this.view === "settings") {
      void this.loadSettings();
      void this.refreshSets();
    } else if (this.view === "savings") void this.loadSavings();
    else if (this.view === "stroom") void this.loadStroom();
    else if (this.view === "diagnostics") void this.loadEvents();
    // Plan: the settings once, for the notice about a replaced price source.
    else if (this.view === "plan" && !this.settingsView)
      void this.loadSettings();
  }

  private show(view: View): void {
    this.view = view;
    window.clearInterval(this.setsTimer);
    if (view === "sets") {
      void this.loadSets();
      this.setsTimer = window.setInterval(() => void this.loadSets(), 10_000);
    } else if (view === "settings") {
      void this.loadSettings();
      void this.loadConsumers();
      void this.refreshSets();
    } else if (view === "plan" && !this.settingsView) {
      void this.loadSettings();
    } else if (view === "savings") {
      void this.loadSavings();
      // The note "solar measured by the sets" needs the settings once.
      if (!this.settingsView) void this.loadSettings();
    } else if (view === "stroom") {
      void this.loadStroom();
      this.setsTimer = window.setInterval(() => void this.loadStroom(), 5_000);
    } else if (view === "diagnostics") {
      void this.loadEvents();
      // The house against the outdoor temperature comes with the settings.
      if (!this.settingsView) void this.loadSettings();
      this.setsTimer = window.setInterval(() => void this.loadEvents(), 15_000);
    }
  }

  /** Apply a connection event (reload.ts); true when the open screen should be fetched again. */
  private link(e: LinkEvent): boolean {
    const r = linkStep({ status: this.status, since: this.reloadSince }, e);
    this.status = r.state.status;
    this.reloadSince = r.state.since;
    if (r.retryMs !== undefined) this.retry(r.retryMs);
    return Boolean(r.refresh);
  }

  private retry(ms: number): void {
    window.clearTimeout(this.retryTimer);
    this.retryTimer = window.setTimeout(() => void this.subscribe(), ms);
  }

  private onEvent(event: SubscribeEvent): void {
    if (event.type === "now") {
      // Back after a reload: fetch the open screen again (settings, sets, …), so it shows what
      // was saved rather than the values from before the restart.
      this.now = event.data;
      if (this.pendingMode === event.data.mode) this.pendingMode = null;
      const back = this.link({ type: "now" });
      this.clockMs = Date.now();
      void this.loadPlan();
      void this.loadAppliances();
      void this.loadBatteryDays();
      if (event.data.sets_total > 1) void this.loadSetNames();
      // Plan: the settings once, for the notice about a replaced price source.
      if (this.view === "plan" && !this.settingsView && !this.settingsAsked) {
        this.settingsAsked = true;
        void this.loadSettings();
      }
      if (back) this.refreshView();
    } else if (event.type === "unloaded") {
      // The installation reloads; the server already closed this subscription.
      this.unsubscribe = undefined;
      this.link({ type: "unloaded", at: Date.now() });
    }
  }

  // --- render ----------------------------------------------------------------

  protected override render(): TemplateResult {
    return html`
      <div class="page">
        ${this.renderHeader()}
        <main>${this.renderBanner()} ${this.renderView()}</main>
      </div>
    `;
  }

  /** #758: HA hides its sidebar on a narrow screen and expects the panel to show the menu button. */
  private renderMenuButton(): TemplateResult | typeof nothing {
    const kind = menuButton(
      this.narrow,
      !!customElements.get("ha-menu-button"),
    );
    if (!kind) return nothing;
    if (kind === "ha")
      return html`<ha-menu-button
        .hass=${this.hass}
        .narrow=${this.narrow}
      ></ha-menu-button>`;
    return html`<button
      type="button"
      class="menubtn"
      aria-label=${this.tr("menu.sidebar")}
      @click=${() =>
        this.dispatchEvent(
          new Event("hass-toggle-menu", { bubbles: true, composed: true }),
        )}
    >
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
        <path d="M3,6H21V8H3V6M3,11H21V13H3V11M3,16H21V18H3V16Z" />
      </svg>
    </button>`;
  }

  private renderHeader(): TemplateResult {
    const now = this.now;
    const oneSet = (now?.sets_total ?? 1) <= 1;
    const items: [View, string][] = [
      ["plan", "menu.plan"],
      ["stroom", "menu.stroom"],
      ["sets", oneSet ? "menu.battery" : "menu.sets"],
      ["savings", "menu.savings"],
      ["settings", "menu.settings"],
      ["diagnostics", "menu.diagnostics"],
    ];
    return html`
      <header>
        <div class="brand">
          ${this.renderMenuButton()}
          <img src="${this.base}/logo.png" alt="" width="32" height="32" />
          <span>ZEPHYR</span>
        </div>
        <nav aria-label=${this.tr("menu.label")}>
          ${items.map(
            ([view, key]) =>
              html`<button
                type="button"
                class=${this.view === view ? "tab active" : "tab"}
                aria-current=${this.view === view ? "page" : "false"}
                @click=${() => this.show(view)}
              >
                ${this.tr(key)}
              </button>`,
          )}
        </nav>
        <div class="meta">
          ${now ? this.renderControls(now) : nothing} ${this.renderVersion()}
        </div>
      </header>
    `;
  }

  private renderControls(now: Now): TemplateResult {
    const canMode = this.admin && Boolean(now.entities?.mode);
    const canLive = this.admin && Boolean(now.entities?.live);
    const liveText = this.tr(now.live ? "header.live" : "header.shadow");
    const liveTitle = this.tr(
      now.live ? "header.live_title" : "header.shadow_title",
    );
    return html`${
      canMode
        ? html`<label class="chipselect">
            <span class="sr">${this.tr("control.mode")}</span>
            <select
              class="chip"
              ?disabled=${this.controlBusy}
              @change=${(e: Event) => this.setMode((e.target as HTMLSelectElement).value)}
            >
              ${now.modes.map((m) => html`<option value=${m} ?selected=${m === now.mode}>${this.tr(`mode.${m}`)}</option>`)}
            </select>
          </label>`
        : html`<span class="chip">${this.tr(`mode.${now.mode}`)}</span>`
    }
    ${
      canLive
        ? html`<span class="livewrap">
            <button
              type="button"
              class=${now.live ? "chip live" : "chip"}
              title=${liveTitle}
              aria-pressed=${now.live ? "true" : "false"}
              aria-expanded=${this.confirmLive ? "true" : "false"}
              ?disabled=${this.controlBusy}
              @click=${() => {
                // OPDRACHT-ui-kop-per-ongeluk-schaduw: both ways ask first, so a tap that
                // meant a tab cannot stop ZEPHYR.
                this.confirmLive = !this.confirmLive;
                if (this.confirmLive && !now.live) void this.loadElsewhere();
              }}
            >
              ${liveText}
            </button>
            ${
              this.confirmLive
                ? now.live
                  ? this.renderConfirmShadow()
                  : this.renderConfirmLive(now)
                : nothing
            }
            ${
              this.elsewhereAsk
                ? html`<zephyr-elsewhere-ask
                    .item=${this.elsewhereAsk}
                    .uiLang=${this.uiLang}
                    .locale=${this.locale}
                    @cancel=${() => (this.elsewhereAsk = null)}
                    @confirm=${async () => {
                      const i = this.elsewhereAsk!;
                      this.elsewhereAsk = null;
                      await this.ackElsewhere(i.integration, true);
                    }}
                  ></zephyr-elsewhere-ask>`
                : nothing
            }
          </span>`
        : html`<span class=${now.live ? "chip live" : "chip"} title=${liveTitle}
            >${liveText}</span
          >`
    }`;
  }

  /** Running version, an update (admins can install it) or *Herstart nodig* (SPEC-ui §4.1). */
  private renderVersion(): TemplateResult | typeof nothing {
    const running = this.panel?.config?.version;
    if (!running) return nothing;
    const v = versionState(
      running,
      zephyrUpdate(
        this.hass?.states as Record<string, UpdateState> | undefined,
      ),
    );
    if (v.kind === "version")
      return html`<span class="version" title=${BUILD_MARKER}
        >v${v.running}</span
      >`;
    if (v.kind === "restart")
      return this.admin
        ? html`<span class="livewrap verwrap">
            <button
              type="button"
              class="chip warn"
              aria-expanded=${this.confirmUpdate ? "true" : "false"}
              @click=${() => (this.confirmUpdate = !this.confirmUpdate)}
            >
              ${this.tr("version.restart")}
            </button>
            ${
              this.confirmUpdate
                ? this.renderConfirm(
                    this.tr("version.restart_title"),
                    this.tr("version.restart_text", {
                      running: v.running,
                      installed: v.installed,
                    }),
                    this.tr("version.restart_do"),
                    () => this.callService("homeassistant", "restart", {}),
                  )
                : nothing
            }
          </span>`
        : html`<span class="version"
            >${this.tr("version.restart_other", { running: v.running })}</span
          >`;
    if (!this.admin)
      return html`<span class="version"
        >${this.tr("version.update_other", { running: v.running, latest: v.latest })}</span
      >`;
    return html`<span class="livewrap verwrap">
      <button
        type="button"
        class="chip update"
        aria-expanded=${this.confirmUpdate ? "true" : "false"}
        ?disabled=${v.busy}
        @click=${() => (this.confirmUpdate = !this.confirmUpdate)}
      >
        ${v.busy ? this.tr("version.busy") : this.tr("version.update", { latest: v.latest })}
      </button>
      ${
        this.confirmUpdate && !v.busy
          ? this.renderConfirm(
              this.tr("version.update_title", { latest: v.latest }),
              this.tr("version.update_text", { running: v.running }),
              this.tr("version.update_do"),
              () =>
                this.callService("update", "install", { entity_id: v.entity }),
              v.url,
            )
          : nothing
      }
    </span>`;
  }

  private renderConfirm(
    title: string,
    text: string,
    action: string,
    run: () => Promise<void>,
    url: string | null = null,
  ): TemplateResult {
    return html`<div class="popover" role="dialog" aria-label=${title}>
      <strong>${title}</strong>
      <p>${text}</p>
      ${
        url
          ? html`<p>
              <a href=${url} target="_blank" rel="noreferrer"
                >${this.tr("version.notes")}</a
              >
            </p>`
          : nothing
      }
      <div class="row">
        <button
          type="button"
          class="ghost"
          @click=${() => (this.confirmUpdate = false)}
        >
          ${this.tr("control.cancel")}
        </button>
        <button
          type="button"
          class="primary"
          ?disabled=${this.controlBusy}
          @click=${async () => {
            await run();
            this.confirmUpdate = false;
          }}
        >
          ${action}
        </button>
      </div>
    </div>`;
  }

  /** The live blockers; the ones about another integration once per integration, with its button. */
  private blockerItems(blockers: string[]): TemplateResult[] {
    const items = this.elsewhereView?.integrations ?? [];
    const done = new Set<string>();
    const out: TemplateResult[] = [];
    for (const b of blockers) {
      const domain = blockerIntegration(b);
      const item = domain
        ? items.find((i) => i.integration === domain && !i.read_only)
        : undefined;
      if (!item) {
        out.push(
          html`<li>
            ${blockerText(b, this.uiLang, setNames(this.setsView))}
          </li>`,
        );
        continue;
      }
      if (done.has(item.integration)) continue;
      done.add(item.integration);
      out.push(
        html`<li>
          ${elsewhereBlocker(item, this.uiLang, this.locale)}
          ${
            this.admin
              ? html`<br /><button
                    type="button"
                    class="ghost ew"
                    @click=${() => (this.elsewhereAsk = item)}
                  >
                    ${this.tr("elsewhere.confirm", { name: elsewhereName(item) })}
                  </button>`
              : nothing
          }
        </li>`,
      );
    }
    return out;
  }

  /** Actief → Schaduw: the same small question as the other way. */
  private renderConfirmShadow(): TemplateResult {
    return html`<div
      class="popover"
      role="dialog"
      aria-label=${this.tr("control.shadow_title")}
    >
      <strong>${this.tr("control.shadow_title")}</strong>
      <p>${this.tr("control.shadow_text")}</p>
      <div class="row">
        <button
          type="button"
          class="ghost"
          @click=${() => (this.confirmLive = false)}
        >
          ${this.tr("control.cancel")}
        </button>
        <button
          type="button"
          class="primary"
          ?disabled=${this.controlBusy}
          @click=${() => void this.setLive(false)}
        >
          ${this.tr("control.shadow_start")}
        </button>
      </div>
    </div>`;
  }

  private renderConfirmLive(now: Now): TemplateResult {
    const blocked = now.blockers.length > 0;
    return html`<div
      class="popover"
      role="dialog"
      aria-label=${this.tr("control.live_title")}
    >
      <strong>${this.tr("control.live_title")}</strong>
      <p>${this.tr(blocked ? "control.live_blocked" : "control.live_text")}</p>
      ${
        blocked
          ? html`<ul>
              ${this.blockerItems(now.blockers)}
            </ul>`
          : nothing
      }
      <div class="row">
        <button
          type="button"
          class="ghost"
          @click=${() => (this.confirmLive = false)}
        >
          ${this.tr("control.cancel")}
        </button>
        <button
          type="button"
          class="primary"
          ?disabled=${blocked || this.controlBusy}
          @click=${() => void this.setLive(true)}
        >
          ${this.tr("control.live_start")}
        </button>
      </div>
    </div>`;
  }

  private renderBanner(): TemplateResult | typeof nothing {
    // OPDRACHT-ui-paneelversie-controle: this browser runs another bundle than the one on disk.
    const disk = this.panel?.config?.build;
    if (panelStale(disk))
      return html`<div class="banner" role="alert">
        ${this.tr("status.panel_stale", { panel: PANEL_BUILD, disk: disk ?? "", version: this.panel?.config?.version ?? "" })}
        <button type="button" class="link" @click=${() => location.reload()}>
          ${this.tr("status.reload")}
        </button>
      </div>`;
    if (this.controlError && this.status === "ok")
      return html`<div class="banner" role="alert">
        ${this.tr("control.failed", { error: this.controlError })}
        <button
          type="button"
          class="link"
          @click=${() => (this.controlError = null)}
        >
          ${this.tr("control.close")}
        </button>
      </div>`;
    switch (this.status) {
      case "not_loaded":
        return html`<div class="banner" role="status">
          ${this.tr("status.not_loaded")}
        </div>`;
      case "reloading":
        return html`<div class="banner info" role="status">
          ${this.tr("status.reloading")}
        </div>`;
      case "disconnected":
        return html`<div class="banner" role="status">
          ${this.tr("status.disconnected", { time: this.now ? clock(this.now.updated_at, this.locale, this.timeZone) : "–" })}
        </div>`;
      default:
        return nothing;
    }
  }

  private renderView(): TemplateResult {
    if (this.view === "plan") return this.renderPlan();
    if (this.view === "sets") {
      return html`<zephyr-sets
        class=${this.status === "ok" ? "" : "stale"}
        .view=${this.setsView}
        .fuseGroups=${this.now?.fuse_groups ?? null}
        .general=${this.now ? { min: this.now.min_soc, max: this.now.max_soc } : null}
        .sharedBreaker=${this.now?.shared_breaker ?? null}
        .days=${this.batteryDays}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        ?admin=${this.admin}
        .save=${this.saveSets}
        .setOffgrid=${this.setOffgrid}
        .raiseCharge=${this.raiseCharge}
        ?shadow=${this.now ? !this.now.live : false}
        .reload=${() => this.refreshSets()}
        .states=${this.hass?.states}
      ></zephyr-sets>`;
    }
    if (this.view === "settings") {
      return html`<zephyr-settings
        .solarForecast=${this.solarForecast}
        @zephyr-open-diagnostics=${() => this.show("diagnostics")}
        @zephyr-reserve=${(e: CustomEvent<string>) => {
          this.reserveFor = e.detail;
          this.show("plan");
        }}
        class=${this.status === "ok" ? "" : "stale"}
        ?reloading=${this.status === "reloading"}
        .view=${this.settingsView}
        .curtailNow=${this.curtailNowFor(this.now)}
        .sets=${this.setsView}
        .raiseCharge=${this.raiseCharge}
        ?shadow=${this.now ? !this.now.live : false}
        .version=${this.panel?.config?.version ?? ""}
        .loadForecastSources=${
          this.hass
            ? () =>
                this.hass!.callWS<ForecastSourcesView>({
                  type: "zephyr/price_forecast_sources",
                })
            : undefined
        }
        .loadPriceSources=${
          this.hass
            ? () =>
                this.hass!.callWS<PriceSourcesView>({
                  type: "zephyr/price_sources",
                })
            : undefined
        }
        .saveSets=${this.saveSets}
        .reloadSets=${() => this.refreshSets()}
        .elsewhere=${this.elsewhereView}
        .ackElsewhere=${this.admin ? this.ackElsewhere : undefined}
        ?live=${!!this.now?.live}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .friendlyName=${(id: string) => this.hass?.states?.[id]?.attributes?.friendly_name as string | undefined}
        .states=${this.hass?.states}
        .platforms=${this.entityPlatforms()}
        .save=${this.saveSettings}
        .setVacation=${this.setVacation}
        .saveHouse=${this.saveHouse}
        .houseCall=${this.houseCall}
        .sign=${this.signPath}
        .base=${this.base}
        .reload=${() => this.loadSettings()}
        .openGroup=${this.openGroup}
        .appliances=${this.appliancesView}
        .consumers=${this.consumersView}
        .consumersReloading=${this.consumersReloading}
        .consumersChanged=${() => {
          // A save reloads ZEPHYR: right away the old instance may still answer, so ask again after the
          // reload has begun and once more when it should be done (not_loaded is retried).
          this.consumersReloading = true;
          window.setTimeout(() => void this.loadConsumers(), 1500);
          window.setTimeout(() => void this.loadConsumers(), 6000);
          window.setTimeout(() => void this.loadSettings(), 3000);
        }}
        .saveAppliances=${this.saveAppliances}
        .removeAppliance=${this.removeAppliance}
      ></zephyr-settings>`;
    }
    if (this.view === "stroom") {
      return html`<zephyr-stroom
        class=${this.status === "ok" ? "" : "stale"}
        .now=${this.now}
        .view=${this.stroomView}
        .base=${this.base}
        .sign=${this.signPath}
        .states=${this.hass?.states}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
      ></zephyr-stroom>`;
    }
    if (this.view === "savings") {
      return html`<zephyr-savings
        class=${this.status === "ok" ? "" : "stale"}
        .view=${this.savingsView}
        .solarFromSets=${!!this.settingsView?.solar_from_sets}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        ?admin=${this.admin}
        .states=${this.hass?.states}
        .backfill=${this.backfillSavings}
        .repair=${this.repairDay}
        .confirmDay=${this.confirmDay}
        @zephyr-open-settings=${(e: CustomEvent<string>) => {
          this.openGroup = e.detail;
          this.show("settings");
        }}
      ></zephyr-savings>`;
    }
    if (this.view === "diagnostics") {
      return html`<zephyr-diagnostics
        class=${this.status === "ok" ? "" : "stale"}
        .view=${this.eventsView}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        ?admin=${this.admin}
        .download=${this.downloadDiagnostics}
        .exportCosts=${this.exportCosts}
        .refresh=${() => void this.loadEvents()}
        .planCheck=${this.planCheck}
        .planForecast=${this.planView?.price_forecast}
        .appliances=${this.appliancesView}
        .largeItems=${this.now?.excluded?.items}
        .selfUse=${selfUseShown(this.selfUse, this.now?.live) ? this.selfUse : undefined}
        .setNumbers=${Object.fromEntries((this.setsView?.sets ?? []).map((s) => [s.id, s.number]))}
        .setNames=${setNames(this.setsView)}
        .elsewhere=${this.elsewhereView}
        .readOnlySets=${(this.setsView?.sets ?? [])
          .filter((s) => s.read_only_elsewhere)
          .map((s) => setLabel(s, this.uiLang))}
        .selfUseAct=${this.selfUseAct}
        .smallPower=${this.smallPower}
        .smallPowerMeasured=${smallPowerMeasured(this.settingsView)}
        .houseTemp=${this.settingsView?.house_temperature ?? null}
        .forecast=${this.forecastQuality}
        .solarForecast=${this.solarForecast}
        .smallPowerAct=${this.smallPowerAct}
        @zephyr-open-settings=${(e: CustomEvent<string>) => {
          this.openGroup = e.detail;
          this.show("settings");
        }}
      ></zephyr-diagnostics>`;
    }
    return this.renderComing();
  }

  private renderComing(): TemplateResult {
    return html`<section class="card coming">
      ${this.tr("status.coming")}
    </section>`;
  }

  private renderPlan(): TemplateResult {
    const now = this.now;
    if (!now) {
      // Really not loaded: only the message, no cards that look like loading.
      if (this.status === "not_loaded") return html``;
      return html`<section class="cards" aria-busy="true">
        ${[0, 1, 2].map(() => html`<div class="card skeleton" aria-hidden="true"></div>`)}
      </section>`;
    }
    const stale = this.status === "ok" ? "" : "stale";
    const replaced = priceReplaced(this.settingsView);
    return html`${
      replaced
        ? html`<div class="banner" role="alert">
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
            <button
              type="button"
              class="link"
              @click=${() => this.show("settings")}
            >
              ${this.tr("settings.src_choose_other")}
            </button>
          </div>`
        : nothing
    }
    ${
      planOff("cards")
        ? nothing
        : html`<section
            class="cards ${stale}"
            aria-label=${this.tr("now.title")}
          >
            ${this.renderNow(now)} ${this.renderBattery(now)}
            ${this.renderNext(now)}
          </section>`
    }
    ${now.price_entity ? this.renderPlanParts(now, stale) : nothing}`;
  }

  private renderPlanParts(now: Now, stale: string): TemplateResult {
    let note: string | null = null;
    if (now.mode !== "dynamic_forecasting")
      note = this.tr("plan.mode_note", { mode: this.tr(`mode.${now.mode}`) });
    else if (planShadowBar(now)) note = this.tr("plan.shadow_note");
    const parts = html`<zephyr-appliances
      inline
      .view=${this.appliancesView}
      .quarters=${this.planView?.quarters ?? []}
      .uiLang=${this.uiLang}
      .locale=${this.locale}
      .timeZone=${this.timeZone}
      .clockMs=${this.minuteMs()}
      .plan=${this.planAppliance}
      .clear=${this.clearAppliance}
    ></zephyr-appliances>`;
    // SPOED Chrome 159.0.8154.108: the appliance list inside the chart card (as slotted content)
    // made that Chrome build hang in a garbage collection. It gets a card of its own below it.
    // The charge point tiles left the chart's slot too, into the same card with a heading.
    const showParts =
      !planOff("appliances") &&
      plannable(this.appliancesView?.appliances ?? []).length > 0;
    const tiles = planOff("tiles") ? nothing : this.renderReserveTiles();
    const flex = planOff("tiles") ? [] : (this.planView?.flex ?? []);
    const own = planOff("tiles") ? [] : (this.planView?.planned_loads ?? []);
    const appliances =
      showParts || tiles !== nothing || flex.length || own.length
        ? html`<section class="card appl-card ${stale}">
            <h2>${this.tr("plan.plan_card_title")}</h2>
            <p class="muted appl-sub">${this.tr("plan.plan_card_sub")}</p>
            <div class="appl-row">${showParts ? parts : nothing} ${tiles}</div>
            ${this.renderFlexList(flex)} ${this.renderOwnList(own)}
          </section>`
        : nothing;
    const duo =
      this.planView && !(planOff("blocks") && planOff("why"))
        ? html`<section class="duo ${stale}">
            ${planOff("blocks") ? nothing : this.renderBlocks(this.planView)}
            ${planOff("why") ? nothing : this.renderWhy(this.planView)}
          </section>`
        : nothing;
    if (planOff("chart"))
      return html`${note ? html`<div class="banner info" role="note">${note}</div>` : nothing}
      ${appliances} ${duo}`;
    return html`${note ? html`<div class="banner info" role="note">${note}</div>` : nothing}
      <zephyr-prices-plan
        class=${stale}
        .view=${this.planView}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        ?narrow=${this.narrow}
        .period=${this.period}
        .runs=${this.runInputs()}
        .missingMarkup=${missingImportMarkup(this.settingsView)}
        .breakerNames=${this.breakerNames()}
        @zephyr-period=${(e: CustomEvent<Period>) => (this.period = e.detail)}
        @zephyr-force-charge=${(e: CustomEvent<boolean>) =>
          void this.forceCharge(e.detail)}
        @zephyr-open-settings=${(e: CustomEvent<string>) => {
          this.openGroup = e.detail;
          this.show("settings");
        }}
      ></zephyr-prices-plan>
      ${appliances} ${duo}`;
  }

  /** OPDRACHT-zonnebonus-geen-accu-export: no battery export in the bonus window. */
  private bonusLines(notes: WhyNote[]): TemplateResult[] {
    return notes
      .filter(
        (n): n is Extract<WhyNote, { code: "no_export_bonus" }> =>
          n.code === "no_export_bonus",
      )
      .map((n) => {
        const supplier = supplierLabel(this.settingsView, n.supplier);
        return html`<p class="why-foot">
          ${this.tr(
            supplier ? "why.b.no_export_bonus" : "why.b.no_export_bonus_plain",
            {
              from: n.from,
              to: n.to,
              supplier,
            },
          )}
        </p>`;
      });
  }

  /** OPDRACHT-ui-gedeelde-automaat §3: the consumers on the sets' breaker, for the plan tooltip. */
  private breakerNames(): string {
    const all = this.settingsView?.aircos ?? [];
    return all
      .map((a, i) =>
        a.sets_breaker ? consumerName(all, i, this.uiLang) : null,
      )
      .filter((n): n is string => !!n)
      .join(", ");
  }

  /** IDEE-huis-op-buitentemperatuur: colder or milder than these weeks, so more or less house use. */
  private houseTempLines(notes: WhyNote[]): TemplateResult[] {
    return notes
      .filter(
        (n): n is Extract<WhyNote, { code: "house_temperature" }> =>
          n.code === "house_temperature",
      )
      .map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr(
              `why.b.house_temperature_${n.kwh >= 0 ? "more" : "less"}_${n.day === "today" ? "today" : "tomorrow"}`,
              { kwh: kwh(Math.abs(n.kwh), this.locale, 1) },
            )}
          </p>`,
      );
  }

  /** OPDRACHT-ui-verbruikers-een-lijst: a water heater gets less than is due before its deadline. */
  private boilerShortLines(notes: WhyNote[]): TemplateResult[] {
    return notes
      .filter(
        (n): n is Extract<WhyNote, { code: "boiler_short" }> =>
          n.code === "boiler_short",
      )
      .map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr("why.b.boiler_short", {
              name: n.name,
              planned: kwh(n.planned_kwh, this.locale, 1),
              need: kwh(n.need_kwh, this.locale, 1),
              until: n.until,
            })}
          </p>`,
      );
  }

  /** IDEE-laadstartkosten: a cheaper stretch not charged apart, because a new start costs more. */
  private skipStartLines(notes: WhyNote[]): TemplateResult[] {
    const cents = (v: number) =>
      `${numberFormat(this.locale, { maximumFractionDigits: 1 }).format(v * 100)} ct`;
    return notes
      .filter(
        (n): n is Extract<WhyNote, { code: "skip_start_cost" }> =>
          n.code === "skip_start_cost",
      )
      .map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr("why.b.skip_start_cost", {
              from: this.when(n.from),
              to: clock(n.to, this.locale, this.timeZone),
              price: euroKwh(n.price, this.locale),
              cost: cents(n.cost),
              gain: cents(n.gain),
              block_from: this.when(n.block_from),
              block_to: clock(n.block_to, this.locale, this.timeZone),
            })}
          </p>`,
      );
  }

  /** OPDRACHT-horizon-overmorgen §2: export pays most at a quarter with a solar bonus. */
  private exportBestLines(notes: WhyNote[]): TemplateResult[] {
    return notes
      .filter(
        (n): n is Extract<WhyNote, { code: "export_best" }> =>
          n.code === "export_best",
      )
      .map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr(
              n.compare_sell != null
                ? "why.b.export_best"
                : "why.b.export_best_only",
              {
                at: n.at,
                sell: euroKwh(n.sell, this.locale),
                pct: n.bonus_pct,
                compare_at: n.compare_at ?? "",
                compare_sell:
                  n.compare_sell != null
                    ? euroKwh(n.compare_sell, this.locale)
                    : "",
              },
            )}
          </p>`,
      );
  }

  /** OPDRACHT-onregelmatige-verbruiker §3: why there is a pause in grid charging. */
  private pausedLines(notes: WhyNote[]): TemplateResult[] {
    return notes
      .filter(
        (n): n is Extract<WhyNote, { code: "paused_for_excluded" }> =>
          n.code === "paused_for_excluded",
      )
      .map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr("why.b.paused_for_excluded", {
              kwh: kwh(n.kwh, this.locale, 1),
              from: this.when(n.from),
              to: clock(n.to, this.locale, this.timeZone),
            })}
          </p>`,
      );
  }

  /** "morgen" for tomorrow, the short weekday further on, nothing for today (blocks can run past tomorrow). */
  private dayWord(offset: number, iso: string): string {
    if (offset === 0) return "";
    if (offset === 1) return `${this.tr("blocks.tomorrow")} `;
    return `${dateFormat(this.locale, { weekday: "short", timeZone: this.timeZone }).format(new Date(iso))} `;
  }

  private range(b: PlanBlock): string {
    const from = clock(b.start, this.locale, this.timeZone);
    const to = clock(b.end, this.locale, this.timeZone);
    const d = blockDays(b.start, b.end, this.clockMs, this.timeZone);
    const endIso = new Date(new Date(b.end).getTime() - 1).toISOString();
    return `${d.from === null ? "" : this.dayWord(d.from, b.start)}${from}–${d.to === null ? "" : this.dayWord(d.to, endIso)}${to}`;
  }

  private shownBlocks(view: PlanView): PlanBlock[] {
    const tomorrow = days(view.quarters, this.timeZone)[1] ?? null;
    return blocksFor(
      view.blocks,
      this.period,
      new Date(this.clockMs).toISOString(),
      tomorrow,
      this.timeZone,
    );
  }

  private renderBlocks(view: PlanView): TemplateResult {
    const blocks = this.shownBlocks(view).slice(0, 12);
    return html`<article class="card">
      <h2>${this.tr(`blocks.title_${this.period}`)}</h2>
      ${
        blocks.length
          ? html`<ul class="blocks">
              ${this.blockDayGroups(blocks).map(
                (g) =>
                  html`${
                    g.heading
                      ? html`<li class="day" role="presentation">
                          ${g.heading}
                        </li>`
                      : nothing
                  }${g.blocks.map((b) => {
                    const sun = this.sunCovers(b, view);
                    return html`<li>
                      ${this.renderWhen(b)}
                      <span
                        class="swatch"
                        style="background:${actionFill(b.action)}"
                      ></span>
                      <span class="what"
                        >${sun ? this.tr("blocks.what_sun") : this.tr(`blocks.what_${b.action}`)}${b.indicative ? html` <em>(${this.tr("blocks.indicative")})</em>` : nothing}</span
                      >
                      <span class="detail"
                        >${
                          sun
                            ? this.sunDetail(b, sun)
                            : this.tr(`blocks.${b.action}`, {
                                kwh: kwh(b.kwh, this.locale),
                                price: euroKwh(b.price, this.locale),
                              })
                        }${
                          (b.solar_kwh ?? 0) >= SOLAR_LINE_KWH
                            ? html`<span class="sun"
                                >${this.tr("blocks.solar", { kwh: kwh(b.solar_kwh ?? 0, this.locale) })}</span
                              >`
                            : nothing
                        }</span
                      >
                    </li>`;
                  })}`,
              )}
            </ul>`
          : html`<p class="text">
              ${this.tr(this.period === "tomorrow" ? "blocks.none_tomorrow" : "blocks.none")}
            </p>`
      }
    </article>`;
  }

  /** #936: the blocks per start day, with a quiet heading (Vandaag, Morgen, za 3 jan) unless the
   * card title already says the one day shown. */
  private blockDayGroups(
    blocks: PlanBlock[],
  ): { heading: string | null; blocks: PlanBlock[] }[] {
    const groups = blockGroups(blocks, this.clockMs, this.timeZone);
    const implied =
      groups.length === 1 &&
      ((this.period === "today" && groups[0].offset === 0) ||
        (this.period === "tomorrow" && groups[0].offset === 1));
    return groups.map((g) => ({
      heading: implied ? null : this.dayHeading(g.offset, g.start),
      blocks: g.blocks,
    }));
  }

  private dayHeading(offset: number, iso: string): string {
    if (offset === 0) return this.tr("blocks.day_today");
    if (offset === 1) return this.tr("blocks.day_tomorrow");
    if (offset === -1) return this.tr("blocks.day_yesterday");
    return dateFormat(this.locale, {
      weekday: "short",
      day: "numeric",
      month: "short",
      timeZone: this.timeZone,
    }).format(new Date(iso));
  }

  /** "23:45–06:15 ⁺¹": the times, and a small +n when the block ends on a later day. */
  private renderWhen(b: PlanBlock): TemplateResult {
    const from = clock(b.start, this.locale, this.timeZone);
    const to = clock(b.end, this.locale, this.timeZone);
    const later = daysLater(b.start, b.end, this.timeZone);
    if (!later) return html`<span class="when">${from}–${to}</span>`;
    const endIso = new Date(new Date(b.end).getTime() - 1).toISOString();
    const full = this.tr("blocks.until", {
      when: `${this.dayWord(dayOffset(endIso, this.clockMs, this.timeZone), endIso)}${to}`.trim(),
    });
    return html`<span class="when" title=${full} aria-label=${`${from} ${full}`}
      >${from}–${to}<sup class="plus" aria-hidden="true">+${later}</sup></span
    >`;
  }

  /** A hold block in which the sun covers the house (OPDRACHT-ui-label-zon-dekt-huis); else null. */
  private sunCovers(b: PlanBlock, view: PlanView): ReturnType<typeof blockSun> {
    if (b.action !== "hold" && b.action !== "hold_export") return null;
    const sun = blockSun(b, view.quarters);
    return sun?.covers ? sun : null;
  }

  /** *Zon dekt het huis*: the surplus to the grid at the export price (H0), or the little that is left. */
  private sunDetail(
    b: PlanBlock,
    sun: NonNullable<ReturnType<typeof blockSun>>,
  ): string {
    const sell = sun.sell !== null ? euroKwh(sun.sell, this.locale) : null;
    return b.action === "hold_export" && sell
      ? this.tr("blocks.sun_export", { price: sell })
      : this.tr("blocks.sun_hold");
  }

  /** *Waarom dit plan* for a block where the sun covers the house. */
  private sunWhy(
    b: PlanBlock,
    sun: NonNullable<ReturnType<typeof blockSun>>,
  ): string {
    return sun.sell !== null && b.action === "hold_export"
      ? this.tr("why.b.sun_export", { price: euroKwh(sun.sell, this.locale) })
      : this.tr("why.b.sun_hold");
  }

  /** A hold block in which the house asks almost nothing: say so before the reason. */
  private tinyDemand(b: PlanBlock, view: PlanView): string {
    if (b.action !== "hold") return "";
    const sun = blockSun(b, view.quarters);
    return sun && sun.net_w / 4000 < TINY_DEMAND_KWH
      ? `${this.tr("why.b.tiny_demand", { w: Math.max(0, Math.round(sun.net_w / 10) * 10) })} `
      : "";
  }

  /** A time with "morgen" in front when it is not today. */
  private when(iso: string): string {
    const time = clock(iso, this.locale, this.timeZone);
    return `${this.dayWord(dayOffset(iso, this.clockMs, this.timeZone), iso)}${time}`;
  }

  /** The reason of a block in words, from its ``why`` (OPDRACHT-waarom-dit-plan). */
  private whyText(b: PlanBlock, notes: WhyNote[]): string {
    const w = b.why!;
    // Prices per kWh with three decimals; a gain (an amount) stays on two (1-1-2027).
    const e = (v: number | undefined) => euroKwh(v ?? 0, this.locale);
    const pct = (v: number | undefined) =>
      percent(v ?? 0, this.locale).replace(" ", "\u00a0");
    const out: string[] = [];
    const limit = () => {
      if (w.limit === "full")
        out.push(
          this.tr("why.b.limit_full", {
            time: this.when(b.end),
            soc: pct(w.soc_end),
          }),
        );
      else if (w.limit === "solar")
        out.push(
          this.tr("why.b.limit_solar", {
            kwh: kwh(w.solar_kwh_later ?? 0, this.locale, 1),
          }),
        );
      else if (w.limit === "enough" && w.soc_end !== undefined)
        out.push(this.tr("why.b.limit_enough", { soc: pct(w.soc_end) }));
    };
    switch (w.code) {
      case "charge_grid": {
        out.push(this.tr("why.b.cost", { cost: e(w.cost_in_battery) }));
        if (w.value_later !== undefined)
          out.push(
            this.tr(
              w.gain !== undefined && w.gain >= 0.05
                ? "why.b.later_gain"
                : "why.b.later",
              { later: e(w.value_later), gain: euro(w.gain ?? 0, this.locale) },
            ),
          );
        limit();
        const dearer = notes.find(
          (n) => n.code === "earlier_dearer" && n.before === b.start,
        );
        if (dearer && dearer.code === "earlier_dearer")
          out.push(
            this.tr("why.b.earlier_dearer", {
              time: this.when(dearer.before),
              price: e(dearer.price),
            }),
          );
        break;
      }
      case "charge_solar":
        out.push(this.tr("why.b.charge_solar"));
        limit();
        break;
      case "hold_for_later":
        out.push(
          this.tr(
            w.peak ? "why.b.hold_for_later_peak" : "why.b.hold_for_later",
            {
              from: this.when(w.later_from ?? b.end),
              later: e(w.value_later),
              peak: e(w.peak?.price),
              at: w.peak ? this.when(w.peak.start) : "",
            },
          ),
        );
        break;
      case "hold_wait_cheaper":
        out.push(
          this.tr("why.b.hold_wait_cheaper", {
            time: this.when(w.wait_for?.start ?? b.end),
            price: e(w.wait_for?.price),
          }),
        );
        break;
      case "hold_empty": {
        const buffer = notes.find((n) => n.code === "buffer");
        out.push(
          buffer && buffer.code === "buffer"
            ? this.tr("why.b.buffer", {
                buffer: pct(buffer.buffer_pct),
                min: pct(buffer.min_soc),
              })
            : this.tr("why.b.hold_empty"),
        );
        break;
      }
      case "deliver": {
        // OPDRACHT-waarom-leveren-prijs-blok: the price where the battery delivers against what the
        // charge cost; within a cent it is the last charge, with a small gain.
        const small =
          w.cost_in_battery !== undefined &&
          w.value_later !== undefined &&
          w.value_later <= w.cost_in_battery + 0.01;
        out.push(
          this.tr(
            w.cost_in_battery === undefined
              ? "why.b.deliver_start"
              : small
                ? "why.b.deliver_small"
                : "why.b.deliver",
            { later: e(w.value_later), cost: e(w.cost_in_battery) },
          ),
        );
        if (w.empty_from)
          out.push(
            this.tr("why.b.deliver_empty", { time: this.when(w.empty_from) }),
          );
        break;
      }
      case "export":
        out.push(
          this.tr(
            w.value_later !== undefined ? "why.b.export" : "why.b.export_plain",
            { price: e(b.price), later: e(w.value_later) },
          ),
        );
        break;
      case "hold_export":
        out.push(this.tr("why.b.hold_export", { price: e(w.value_later) }));
        break;
      case "deliver_room_solar":
      case "export_room_solar":
        out.push(
          this.tr("why.b.room_solar", {
            time: this.when(w.full_at ?? w.solar_from ?? b.end),
            kwh: kwh(w.surplus_kwh ?? w.room_kwh ?? 0, this.locale, 1),
            price: e(w.sell_then),
          }),
        );
        if (w.code === "export_room_solar")
          out.push(
            this.tr("why.b.room_export_solar", {
              now: e(w.sell_now ?? b.price),
              then: e(w.sell_then),
            }),
          );
        if (w.code === "export_room_solar" && (w.gain ?? 0) >= 0.05)
          out.push(
            this.tr("why.b.room_gain", {
              gain: euro(w.gain ?? 0, this.locale),
            }),
          );
        break;
      case "deliver_room_negative":
      case "export_room_negative":
        out.push(
          this.tr(
            w.code === "deliver_room_negative"
              ? "why.b.room_negative"
              : "why.b.room_negative_short",
            {
              from: this.when(w.neg_from ?? b.end),
              to: clock(w.neg_to ?? b.end, this.locale, this.timeZone),
              price: e(w.buy_min),
              kwh: kwh(w.room_kwh ?? 0, this.locale, 1),
            },
          ),
        );
        if (w.code === "export_room_negative" && (w.gain ?? 0) >= 0.05)
          out.push(
            this.tr("why.b.room_gain", {
              gain: euro(w.gain ?? 0, this.locale),
            }),
          );
        break;
      default:
        out.push(this.tr(`why.b.${w.code}`));
    }
    // OPDRACHT-plan-wacht-op-verwachte-prijs: a hold for a forecast price says so, with its margin.
    if (b.action === "hold") {
      const hold = notes.find(
        (n): n is Extract<WhyNote, { code: "hold_for_forecast" }> =>
          n.code === "hold_for_forecast",
      );
      const start = Date.parse(b.start);
      if (
        hold &&
        start <= Date.parse(hold.known_at) &&
        Date.parse(hold.known_at) < Date.parse(b.end)
      )
        out.push(
          this.tr("why.b.hold_for_forecast", {
            day: dateFormat(this.locale, {
              weekday: "long",
              timeZone: this.timeZone,
            }).format(new Date(hold.at)),
            forecast: e(hold.forecast_price),
            margin: `${Math.round(hold.margin * 100)} ct`,
            known: e(hold.known_price),
            when: this.when(hold.known_at),
          }),
        );
    }
    return out.join(" ");
  }

  /** Per block: what, then why (02-12). Null when the backend gives no reasons. */
  private renderWhyBlocks(view: PlanView): TemplateResult | null {
    const blocks = this.shownBlocks(view).filter((b) => b.why);
    if (!blocks.length) return null;
    const notes = view.why_notes ?? [];
    const shown = quartersOf(view.quarters, this.period, this.timeZone);
    // One formatter per moment, not a new Intl.DateTimeFormat per quarter (SPOED 17-12: ~1.5 s of
    // each 4 s in Chrome with frequent updates).
    const dayOf = (iso: string) => dayKey(iso, this.timeZone);
    const shownDays = new Set(shown.map((q) => dayOf(q.start)));
    const today = dayOf(new Date(this.clockMs).toISOString());
    const items = blocks.map((b) => {
      const empty = b.why!.code === "hold_empty" || b.why!.empty === true;
      const sun = empty ? null : this.sunCovers(b, view);
      const title = empty
        ? this.tr("why.b.empty_from", { time: this.when(b.start) })
        : sun
          ? `${this.tr("blocks.what_sun")} ${this.range(b)}`
          : `${this.tr(`blocks.what_${b.action === "hold_export" ? "hold" : b.action}`)} ${this.range(b)}`;
      const price =
        empty || sun || b.action === "hold_export"
          ? ""
          : ` · ${b.action === "deliver" ? this.tr("why.b.avg", { price: euroKwh(b.price, this.locale) }) : euroKwh(b.price, this.locale)}`;
      return html`<li class="wb">
        <span
          class="wbar"
          style="background:${empty ? "var(--z-empty)" : actionFill(b.action)}"
        ></span>
        <div>
          <b>${title}</b><span class="muted">${price}</span><br />
          <span class="muted"
            >${sun ? this.sunWhy(b, sun) : this.tinyDemand(b, view)}${sun ? "" : this.whyText(b, notes)}</span
          >
        </div>
      </li>`;
    });
    // Where the sun of each shown day goes (OPDRACHT-waarom-zon).
    for (const n of notes) {
      if (n.code !== "solar_day" || !shownDays.has(n.day) || n.kwh < 0.05)
        continue;
      const k = (v: number) => kwh(v, this.locale, 1);
      const parts = [
        n.to_battery_kwh >= 0.05
          ? this.tr("why.b.sun_to_battery", { kwh: k(n.to_battery_kwh) })
          : null,
        n.to_house_kwh >= 0.05
          ? this.tr("why.b.sun_to_house", { kwh: k(n.to_house_kwh) })
          : null,
        n.to_grid_kwh >= 0.05
          ? this.tr("why.b.sun_to_grid", { kwh: k(n.to_grid_kwh) })
          : null,
      ].filter((x): x is string => x !== null);
      const text =
        n.to_battery_kwh < 0.05
          ? this.tr("why.b.sun_no_battery", { parts: parts.join(", ") })
          : `${parts.join(", ")}.`;
      items.push(
        html`<li class="wb">
          <span class="wbar" style="background:var(--z-solar)"></span>
          <div>
            <b
              >${this.tr(
                n.day === today ? "why.b.sun_today" : "why.b.sun_day",
                {
                  day: day(`${n.day}T12:00:00Z`, this.locale, this.timeZone),
                  kwh: k(n.kwh),
                },
              )}</b
            ><br />
            <span class="muted">${text}</span>
          </div>
        </li>`,
      );
    }
    const noCharge = notes.find(
      (n): n is Extract<WhyNote, { code: "no_grid_charge" }> =>
        n.code === "no_grid_charge",
    );
    // OPDRACHT-plan-waarom-geen-netladen-winst: never a positive gain per kWh without context.
    const gainEur = noCharge?.best_gain_eur;
    // Audit #5: the reason the plan saw, not always "the spread is too small".
    const cause = noCharge?.cause;
    const noChargeText =
      cause === "full"
        ? this.tr("why.b.no_grid_charge_full")
        : cause === "covered"
          ? this.tr("why.b.no_grid_charge_covered")
          : gainEur !== undefined && gainEur > 0
            ? this.tr("why.b.no_grid_charge_small", {
                eur: euro(gainEur, this.locale),
              })
            : this.tr("why.b.no_grid_charge");
    const pair =
      noCharge?.charge_at && noCharge.use_at
        ? this.tr("why.b.no_grid_charge_pair", {
            t1: this.when(noCharge.charge_at),
            p1: euroKwh(noCharge.charge_price ?? 0, this.locale),
            t2: this.when(noCharge.use_at),
            p2: euroKwh(noCharge.use_price ?? 0, this.locale),
          })
        : "";
    if (noCharge && !blocks.some((b) => b.action === "charge"))
      items.push(
        html`<li class="wb">
          <span
            class="bar"
            style="background:${actionFill("charge")};opacity:.35"
          ></span>
          <div>
            <b>${this.tr("why.b.no_grid_charge_title")}</b><br />
            <span class="muted">${noChargeText} ${pair}</span>
            ${
              view.force_charge === null
                ? html`<button
                    type="button"
                    class="link"
                    @click=${() => void this.forceCharge(true)}
                  >
                    ${this.tr("plan.force_link")}
                  </button>`
                : nothing
            }
          </div>
        </li>`,
      );
    // The buffer is used on a dear stretch and refilled cheaply afterwards (0.8.210).
    const used = notes.find(
      (n): n is Extract<WhyNote, { code: "buffer_used" }> =>
        n.code === "buffer_used",
    );
    if (used && shownDays.has(dayOf(used.from)))
      items.push(
        html`<li class="wb">
          <span
            class="wbar"
            style="background:${actionFill("deliver")};opacity:.6"
          ></span>
          <div>
            <b
              >${this.tr("why.b.buffer_used_title", { time: this.when(used.from) })}</b
            ><br />
            <span class="muted"
              >${this.tr(used.refill_at ? "why.b.buffer_used" : "why.b.buffer_used_no_refill", { kwh: kwh(used.kwh, this.locale, 1), buffer: percent(used.buffer_pct, this.locale), time: used.refill_at ? this.when(used.refill_at) : "" })}</span
            >
          </div>
        </li>`,
      );
    // Making room (OPDRACHT-waarom-ruimte-maken): one line per reason for the shown days.
    // Per reason and per day (review #315): a line for today and one for tomorrow.
    const room = new Map<
      string,
      { reason: string; kwh: number; by: string | null }
    >();
    for (const n of notes) {
      if (n.code !== "make_room" || !n.kwh) continue;
      if (n.by && !shownDays.has(dayOf(n.by))) continue;
      const key = `${n.reason}|${n.by ? dayOf(n.by) : ""}`;
      const r = room.get(key) ?? { reason: n.reason, kwh: 0, by: null };
      r.kwh += n.kwh;
      if (n.by && (!r.by || n.by < r.by)) r.by = n.by;
      room.set(key, r);
    }
    const roomLines = [...room.values()]
      .filter((r) => r.kwh >= 0.1)
      .sort((a, b) => (a.by ?? "").localeCompare(b.by ?? ""))
      .map(
        ({ reason, ...r }) =>
          html`<p class="why-foot">
            ${this.tr(`why.b.room_foot_${reason}`, {
              kwh: kwh(r.kwh, this.locale, 1),
              time: r.by ? this.when(r.by) : "",
            })}
          </p>`,
      );
    const savings = notes.filter(
      (n): n is Extract<WhyNote, { code: "day_saving" }> =>
        n.code === "day_saving" && shownDays.has(n.day),
    );
    return html`<article class="card">
      <h2>${this.tr(`why.title_${this.period}`)}</h2>
      ${
        view.reason && this.period !== "tomorrow"
          ? html`<p class="text why-now">${view.reason[this.uiLang]}</p>`
          : nothing
      }
      <ul class="why wbs">
        ${items}
      </ul>
      ${roomLines} ${this.pausedLines(notes)} ${this.exportBestLines(notes)}
      ${this.flexWhyLines(notes)} ${this.houseTempLines(notes)}
      ${this.bonusLines(notes)} ${this.boilerShortLines(notes)}
      ${this.skipStartLines(notes)} ${this.renderForceCharge(view)}
      ${savings.map(
        (n) =>
          html`<p class="why-foot">
            ${this.tr(
              n.day === today ? "why.b.saving_today" : "why.b.saving_day",
              {
                day: day(`${n.day}T12:00:00Z`, this.locale, this.timeZone),
                cost: euro(n.cost, this.locale),
                without: euro(n.cost_no_battery, this.locale),
                saving: euro(n.cost_no_battery - n.cost, this.locale),
              },
            )}
          </p>`,
      )}
    </article>`;
  }

  /** Under *Waarom*: fill the battery on the cheapest quarters, also when it does not pay. */
  private renderForceCharge(view: PlanView): TemplateResult | typeof nothing {
    if (view.force_charge !== null || this.period === "tomorrow")
      return nothing;
    return html`<div class="forcerow">
      <div>
        <b>${this.tr("plan.force_title")}</b>
        <span class="muted small">${this.tr("plan.force_more")}</span>
      </div>
      <button
        type="button"
        class="ghost"
        @click=${() => void this.forceCharge(true)}
      >
        ${this.tr("plan.force")}
      </button>
    </div>`;
  }

  private renderWhy(view: PlanView): TemplateResult {
    const reasons = this.renderWhyBlocks(view);
    if (reasons) return reasons;
    const lines: string[] = [];
    // The plan's reason is about now: not for tomorrow.
    if (view.reason && this.period !== "tomorrow")
      lines.push(view.reason[this.uiLang]);
    const blocks = this.shownBlocks(view).filter((b) => !b.indicative);
    const charge = blocks
      .filter((b) => b.action === "charge")
      .sort((a, b) => a.price - b.price)[0];
    if (charge)
      lines.push(
        this.tr("why.cheapest", {
          time: this.range(charge),
          price: euroKwh(charge.price, this.locale),
        }),
      );
    else if (blocks.length) lines.push(this.tr("why.no_charge"));
    const future = quartersOf(view.quarters, this.period, this.timeZone).filter(
      (q) => !q.past,
    );
    // The sun charging the battery, per day (48 hours: today and tomorrow apart).
    for (const today of [true, false]) {
      const sun = solarCharge(
        blocks.filter(
          (b) => sameDay(b.start, this.clockMs, this.timeZone) === today,
        ),
        future,
      );
      if (sun)
        lines.push(
          this.tr("why.solar", {
            day: today ? "" : `${this.tr("blocks.tomorrow")} `,
            from: clock(sun.start, this.locale, this.timeZone),
            to: clock(sun.end, this.locale, this.timeZone),
            kwh: kwh(sun.kwh, this.locale),
          }),
        );
    }
    const peak = stats(future)?.max;
    if (peak && peak.action === "deliver") {
      const time = this.when(peak.start);
      lines.push(
        this.tr("why.peak", {
          time,
          price: euroKwh(peak.buy as number, this.locale),
        }),
      );
    }
    if (future.some((q) => q.indicative)) lines.push(this.tr("why.indicative"));
    return html`<article class="card">
      <h2>${this.tr(`why.title_${this.period}`)}</h2>
      <ul class="why">
        ${lines.map((line) => html`<li>${line}</li>`)}
      </ul>
      ${this.pausedLines(view.why_notes ?? [])}
      ${this.exportBestLines(view.why_notes ?? [])}
      ${this.flexWhyLines(view.why_notes ?? [])}
      ${this.bonusLines(view.why_notes ?? [])}
      ${this.houseTempLines(view.why_notes ?? [])}
      ${this.boilerShortLines(view.why_notes ?? [])}
    </article>`;
  }

  private renderNow(now: Now): TemplateResult {
    const action = now.action ?? "standby";
    // Shadow mode: every row from the computed scenario, like the title and the P1 (6-12).
    const battery = nowBattery(now);
    const power =
      battery !== null && Math.abs(battery) >= 10
        ? watts(battery, this.locale).replace(" ", "\u00a0")
        : "";
    const title = now.action
      ? this.tr(`action.${action}`)
      : this.tr("now.waiting");
    const showPower = Boolean(now.action && power);
    const powerRoom = showPower ? this.steady.widest("power", power) : "";
    const titleRoom = this.steady.widest(
      "title",
      showPower ? `${title} · ${power}` : title,
    );
    // One measurement for all flows; seven fixed rows by source so the card does not jump.
    const rows =
      now.grid_w !== null ? nowRows(nowFlows(now, "computed").paths) : [];
    const note = nowNote(now.reason_code);
    return html`<article class="card">
      <div class="label">
        <span class="dot" style="background:${actionFill(action)}"></span
        >${this.tr("now.title")}
      </div>
      <div class="now-top">
        <div class="big steady-title" data-room=${titleRoom}>
          <span
            >${title}${showPower ? html` · <span class="steady" data-room=${powerRoom}>${power}</span>` : nothing}</span
          >
        </div>
        ${now.grid_w !== null ? this.renderP1(now.grid_w, now.live ? null : (now.grid_measured_w ?? null), now.battery_w) : nothing}
      </div>
      ${rows.length ? this.renderNowRows(rows) : nothing}
      ${this.renderAirco(now)} ${this.renderCurtail(now)}
      ${
        now.curtail?.writing === false &&
        now.curtail.wanted !== null &&
        now.curtail.wanted !== undefined
          ? html`<p class="nownote">
              ${this.tr("now.curtail_shadow", { pct: Math.round(now.curtail.wanted) })}
            </p>`
          : nothing
      }
      ${
        note !== "hide" && now.reason
          ? html`<p class=${note === "warn" ? "nownote warn" : "nownote"}>
              ${now.reason[this.uiLang]}
            </p>`
          : nothing
      }
      ${nowShadowNote(now) ? html`<div class="foot"><span>${this.tr("now.shadow_note")}</span></div>` : nothing}
    </article>`;
  }

  /** #941: the export price now and whether ZEPHYR curtails, cached so Settings does not redraw on
   * every message (Chrome-freeze rule: no new objects in templates). */
  private curtailNowCache: { sell: number | null; active: boolean } | null =
    null;
  private curtailNowFor(
    now: Now | undefined | null,
  ): { sell: number | null; active: boolean } | null {
    const sell = now?.plan?.price_now?.export ?? null;
    const active = !!now?.curtail?.active;
    const c = this.curtailNowCache;
    if (c && c.sell === sell && c.active === active) return c;
    this.curtailNowCache = { sell, active };
    return this.curtailNowCache;
  }

  /** Curtailing now: the sets' own panels and each inverter that ZEPHYR holds back. */
  private renderCurtail(now: Now): TemplateResult | typeof nothing {
    const c = now.curtail;
    if (!c?.active || c.writing === false) return nothing;
    const rows: [string, string][] = [];
    if (c.export_blocked)
      rows.push([
        this.tr("now.curtail_sets"),
        this.tr("now.curtail_no_export"),
      ]);
    (c.inverters ?? []).forEach((inv, i) => {
      if (!inv.curtailed && !inv.off && !inv.off_by_zephyr && !inv.starting)
        return;
      const name =
        inv.name || this.tr("settings.inverters.name_n", { n: i + 1 });
      rows.push([
        name,
        inv.starting
          ? this.tr("now.curtail_starting")
          : inv.off_by_zephyr
            ? this.tr("now.curtail_off_zephyr")
            : inv.off
              ? this.tr("now.curtail_off")
              : inv.percent !== null
                ? this.tr("now.curtail_pct", { pct: Math.round(inv.percent) })
                : inv.kind === "export_limit"
                  ? this.tr("now.curtail_no_export")
                  : this.tr("now.curtail_off"),
      ]);
    });
    if (!rows.length) return nothing;
    return html`<div class="curtailed">
      <div class="ct">${this.tr("now.curtail_title")}</div>
      ${rows.map(
        ([name, how]) =>
          html`<div class="crow"><span>${name}</span><b>${how}</b></div>`,
      )}
    </div>`;
  }

  private renderAirco(now: Now): TemplateResult | typeof nothing {
    const line = aircoLine(now.excluded, this.uiLang, this.locale);
    if (!line) return nothing;
    const icon =
      line.icon === "heat"
        ? svg`<path d="M12 3c1 3 4 4.5 4 8.5a4 4 0 0 1-8 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 0-7.5Z"/>`
        : line.icon === "cool"
          ? svg`<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5 12 7l2.5-2.5M9.5 19.5 12 17l2.5 2.5"/>`
          : nothing;
    return html`<p class=${line.allowed ? "airco allowed" : "airco"}>
      ${line.icon ? html`<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>` : nothing}
      <span
        >${line.text}${
          line.estimate
            ? html` <span
                class="estimate"
                tabindex="0"
                title=${line.estimate}
                aria-label=${`${this.tr("airco.estimate")}: ${line.estimate}`}
                >${this.tr("airco.estimate")}</span
              >`
            : nothing
        }${
          line.pending
            ? html` <span
                class="estimate"
                tabindex="0"
                title=${this.tr("airco.pending_more")}
                aria-label=${`${this.tr("airco.pending")}: ${this.tr("airco.pending_more")}`}
                >${this.tr("airco.pending")}</span
              >`
            : nothing
        }${line.detail ? html`<span class="adetail">${line.detail}</span>` : nothing}</span
      >
    </p>`;
  }

  private renderNowRows(rows: NowRow[][]): TemplateResult {
    // The colour of the source, so each group has one colour.
    const colour: Record<NowSource, string> = {
      sun: "var(--z-solar)",
      grid: "var(--z-import)",
      batt: "var(--z-deliver)",
    };
    const row = (r: NowRow) =>
      html`<tr class=${r.w >= NOW_ROW_MIN_W ? "" : "zero"}>
        <th scope="row">
          <span class="sw" style="background:${colour[r.from]}"></span
          >${this.tr(`house.src_${r.from}`)} → ${this.tr(`house.dst_${r.to}`)}
        </th>
        <td>${number(r.w, this.locale, 0)} W</td>
      </tr>`;
    return html`<table class="nowrows">
      ${rows.map(
        (g, i) =>
          html`<tbody class=${i ? "out" : ""}>
            ${g.map(row)}
          </tbody>`,
      )}
    </table>`;
  }

  private renderP1(
    gridW: number,
    measuredW: number | null,
    batteryW: number | null = null,
  ): TemplateResult {
    const p = p1Display(gridW, this.locale);
    // Shadow mode: the value is computed (OPDRACHT-p1-profiel §7.3); the real meter next to it.
    const measured =
      measuredW === null ? null : p1Display(measuredW, this.locale).text;
    const hint =
      measured === null
        ? ""
        : this.tr("now.p1_computed_hint").replace("{measured}", measured);
    const label = this.tr(`now.p1_${p.kind}`);
    const measuredText =
      measured === null
        ? ""
        : `${this.tr("now.p1_computed")} · ${
            batteryW === null
              ? `${this.tr("now.p1_measured")} ${measured}`
              : this.tr("now.p1_measured_both", {
                  grid: measured,
                  battery: p1Display(batteryW, this.locale).text,
                })
          }`;
    return html`<div class="p1 ${p.kind}">
      <strong class="steady" data-room=${this.steady.widest("p1", p.text)}
        >${p.text}</strong
      >
      <span class="steady" data-room=${this.steady.widest("p1_label", label)}
        >${label}</span
      >
      ${
        measured === null
          ? nothing
          : html`<span
              class="measured steady"
              data-room=${this.steady.widest("p1_measured", measuredText)}
              tabindex="0"
              title=${hint}
              aria-label=${hint}
              >${measuredText}</span
            >`
      }
    </div>`;
  }

  private renderBattery(now: Now): TemplateResult {
    if (now.soc === null) {
      return html`<article class="card">
        <div class="label">${this.tr("battery.title")}</div>
        <p class="text">${this.tr("battery.unknown")}</p>
      </article>`;
    }
    const soc = Math.max(0, Math.min(100, now.soc));
    const buffer = Math.max(0, now.buffer_pct);
    const sets =
      now.sets_total <= 1
        ? now.sets_online >= 1
          ? this.tr("battery.set")
          : this.tr("battery.set_offline")
        : this.tr("battery.sets", {
            online: now.sets_online,
            total: now.sets_total,
          });
    return html`<article class="card">
      <div class="label battery-label">
        <span>${this.tr("battery.title")}</span
        ><span class="bsets"
          >${this.tr("battery.limits", { min: Math.round(now.min_soc), max: Math.round(now.max_soc) })}${
            buffer > 0
              ? ` · ${this.tr("battery.buffer", { value: Math.round(buffer) })}`
              : ""
          }
          · ${sets}</span
        >
      </div>
      <div class="big-row">
        <span class="big t-${socBand(soc)}">${percent(soc, this.locale)}</span>
        ${
          now.energy_kwh !== null && now.capacity_kwh !== null
            ? html`<span class="muted"
                >${this.tr("battery.of", { energy: kwh(now.energy_kwh, this.locale), capacity: kwh(now.capacity_kwh, this.locale) })}</span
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
        ${
          buffer > 0
            ? html`<div
                class="buffer"
                style="left:${now.min_soc}%;width:${Math.min(buffer, 100 - now.min_soc)}%"
              ></div>`
            : nothing
        }
        <div class="mark" style="left:${now.min_soc}%"></div>
        <div class="mark" style="left:${now.max_soc}%"></div>
      </div>
      <dl class="kv">
        ${
          now.energy_available
            ? html`<dt>${this.tr("battery.usable_k")}</dt>
                <dd title=${this.tr("battery.usable_title")}>
                  ${kwh(now.energy_available.ac_kwh, this.locale)}
                </dd>`
            : nothing
        }
        ${this.renderEta(now)} ${this.renderStoredCost(now)} ${this.renderRte()}
      </dl>
    </article>`;
  }

  /**
   * Two rows in the list under the bar: *Kostprijs inhoud* (cost log) and the estimate
   * *Uit de accu*.
   */
  private renderStoredCost(now: Now): TemplateResult | typeof nothing {
    const sc = storedCost(now);
    if (!sc) return nothing;
    return html`<dt>${this.tr("battery.stored_cost_k")}</dt>
      <dd
        title=${
          this.tr("battery.stored_cost_title") +
          (sc.partial_kwh !== null
            ? ` (${this.tr("battery.stored_cost_partial", { kwh: kwh(sc.partial_kwh, this.locale) })})`
            : "")
        }
      >
        ${euro(sc.cost, this.locale)}<span class="muted">
          ·
          ${this.tr("battery.stored_cost_avg_v", { ct: number(sc.avg_ct, this.locale, 1) })}</span
        >
      </dd>
      ${
        sc.out
          ? html`<dt>${this.tr("battery.stored_cost_out_k")}</dt>
              <dd
                title=${this.tr("battery.stored_cost_out_title", { rt: Math.round(sc.out.round_trip_pct) })}
              >
                ${this.tr("battery.stored_cost_out_v", { out: number(sc.out.ct, this.locale, 1) })}
              </dd>`
          : nothing
      }`;
  }

  /**
   * "Leeg over ±1 u 50 min · rond 19:26" while delivering, "Vol over …" while charging, nothing
   * when the battery stands still. At the power of now, so an estimate.
   */
  private renderEta(now: Now): TemplateResult | typeof nothing {
    const eta = batteryEta(now);
    if (!eta) return nothing;
    const h = Math.floor(eta.minutes / 60);
    const m = eta.minutes % 60;
    const span =
      eta.minutes >= 48 * 60
        ? this.tr("battery.eta_days", { d: Math.round(eta.minutes / 1440) })
        : h > 0
          ? this.tr("battery.eta_hm", { h, m })
          : this.tr("battery.eta_m", { m: Math.max(1, m) });
    const at = new Date(Date.now() + eta.minutes * 60000);
    const clockAt = dateFormat(this.locale, {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: this.timeZone,
      ...(eta.minutes >= 12 * 60 ? { weekday: "short" } : {}),
    }).format(at);
    return html`<dt>${this.tr(`battery.eta_${eta.kind}`)}</dt>
      <dd class="eta" title=${this.tr("battery.eta_title")}>
        ${span}<span class="muted"> · ${clockAt}</span>
      </dd>`;
  }

  /** Round-trip efficiency this week, the same figure as on the screen Accu. */
  private renderRte(): TemplateResult | typeof nothing {
    const week = this.batteryDays?.week;
    if (!week) return nothing;
    const value =
      week.efficiency === null
        ? "–"
        : percent(week.efficiency * 100, this.locale);
    // OPDRACHT-ac-meter-per-set §C: with a meter both, the socket first.
    const meter = week.efficiency_meter;
    const days =
      meter != null
        ? (week.efficiency_meter_days ?? week.efficiency_days ?? 7)
        : (week.efficiency_days ?? 7);
    return html`<dt>
        ${
          days === 7
            ? this.tr("battery.rte_week_k")
            : html`${this.tr("battery.rte_label")}
              (${this.tr("sets.days_n", { n: days })})`
        }
      </dt>
      <dd
        class="rte"
        title=${this.tr(meter != null ? "battery.rte_meter_title" : "battery.rte_title")}
      >
        ${
          meter != null
            ? html`${percent(meter * 100, this.locale)}
                <span class="muted"
                  >· ${this.tr("battery.rte_set_v", { value })}</span
                >`
            : value
        }
      </dd>`;
  }

  private renderNext(now: Now): TemplateResult {
    const plan = now.plan;
    const label = (extra = ""): TemplateResult =>
      html`<div class="label">
        <span
          class="dot"
          style="background:${actionFill(plan?.next?.action)}"
        ></span
        >${this.tr("next.title")}${extra}
      </div>`;
    if (!now.price_entity) {
      return html`<article class="card">
        ${label()}
        <p class="text">${this.tr("next.no_price_source")}</p>
      </article>`;
    }
    if (!plan) {
      return html`<article class="card">
        ${label()}
        <p class="text">${this.tr("status.loading")}</p>
      </article>`;
    }
    if (plan.state === "no_prices") {
      const since = plan.no_prices_since ?? plan.calculated_at;
      return html`<article class="card">
        ${label()}
        <p class="text warn">
          ${this.tr("next.no_prices", { time: since ? clock(since, this.locale, this.timeZone) : "–" })}
        </p>
      </article>`;
    }
    const next = plan.next;
    const priceNow = plan.price_now
      ? html`<div class="foot">
          <span
            >${this.tr("next.price_now", { price: euroKwh(plan.price_now.import, this.locale) })}</span
          >
        </div>`
      : nothing;
    if (!next) {
      return html`<article class="card">
        ${label()}
        <p class="text">${this.tr("next.none")}</p>
        ${priceNow}
      </article>`;
    }
    const minutes = minutesUntil(next.start, this.clockMs);
    const until =
      minutes <= 0
        ? this.tr("next.now")
        : this.tr("next.in", {
            time:
              minutes >= 60
                ? this.tr("next.hours", {
                    h: Math.floor(minutes / 60),
                    m: minutes % 60,
                  })
                : this.tr("next.minutes", { m: minutes }),
          });
    const time = clock(next.start, this.locale, this.timeZone);
    const action = this.tr(`action.${next.action}`);
    // Today, tomorrow, or the weekday: a step the day after tomorrow said "morgen" (1-1-2027).
    const offset = dayOffset(next.start, this.clockMs, this.timeZone);
    const key = nextHeadlineKey(offset);
    const headline =
      key !== "next.on_day"
        ? this.tr(key, { time, action })
        : this.tr("next.on_day", {
            day: dateFormat(this.locale, {
              weekday: "short",
              timeZone: this.timeZone,
            }).format(new Date(next.start)),
            time,
            action,
          });
    return html`<article class="card">
      ${label(` · ${until}`)}
      <div class="big">${headline}</div>
      <p class="text">${this.detail(plan)}</p>
      ${next.indicative ? html`<p class="text muted">${this.tr("next.indicative")}</p>` : nothing}
      ${priceNow}
    </article>`;
  }

  private detail(plan: PlanNow): string {
    const next = plan.next;
    if (!next) return "";
    const params = {
      kwh: kwh(next.kwh, this.locale),
      price: euroKwh(next.price, this.locale),
    };
    return this.tr(`next.${next.action}`, params);
  }

  static override styles = [
    theme,
    steadyStyles,
    css`
      .appl-sub {
        margin: 4px 0 10px;
        font-size: 13px;
      }
      .flexlist {
        margin-top: 14px;
        font-size: 13.5px;
      }
      .flexlist ul {
        list-style: none;
        margin: 6px 0 0;
        padding: 0;
      }
      .flexlist li {
        display: flex;
        align-items: baseline;
        gap: 8px;
        padding: 3px 0;
      }
      .flexdot {
        flex: none;
        width: 10px;
        height: 10px;
        border-radius: 3px;
        background: var(--z-flex);
      }
      .flexdot.own {
        background: var(--z-own);
      }
      .appl-row {
        display: flex;
        flex-wrap: wrap;
        align-items: stretch;
        gap: 10px;
        margin-top: 14px;
      }
      .appl-row .reserve-row {
        display: contents;
      }
      @media (max-width: 600px) {
        .appl-row .rtile {
          flex: 1 1 100%;
        }
      }
      .rwarn,
      .rbetter {
        font-style: normal;
        font-size: 0.8rem;
      }
      .rwarn {
        color: var(--warning-color, #e0a040);
      }
      .rbetter {
        color: #5fc08b;
      }
      .rtile {
        display: flex;
        flex-direction: column;
        align-items: flex-start;
        gap: 1px;
        min-width: 150px;
        padding: 9px 16px;
        border-radius: 14px;
        border: 1px solid var(--z-border);
        background: var(--z-card);
        color: var(--z-text);
        font: inherit;
        cursor: pointer;
        text-align: left;
      }
      .rtile span {
        color: var(--z-muted);
        font-size: 0.82rem;
      }
      .rtile.on {
        background: color-mix(in srgb, var(--z-charge) 10%, var(--z-card));
        border-color: color-mix(in srgb, var(--z-charge) 50%, var(--z-card));
      }
      :host {
        display: block;
        min-height: 100%;
        background: var(--z-bg);
        color: var(--z-text);
        font-family: var(--z-font);
        -webkit-font-smoothing: antialiased;
      }
      .page {
        min-height: 100vh;
        display: flex;
        flex-direction: column;
      }
      header {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 12px 28px;
        padding: 12px 32px;
        background: var(--z-card);
        border-bottom: 1px solid var(--z-border);
      }
      .menubtn {
        display: grid;
        place-items: center;
        width: 40px;
        height: 40px;
        margin-left: -8px;
        padding: 0;
        border: 0;
        border-radius: 50%;
        background: none;
        color: var(--z-text);
        cursor: pointer;
      }
      .menubtn svg {
        fill: currentColor;
      }
      ha-menu-button {
        margin-left: -8px;
        color: var(--z-text);
      }
      .brand {
        display: flex;
        align-items: center;
        gap: 10px;
        font-family: var(--z-font-head);
        font-weight: 700;
        font-size: 22px;
        letter-spacing: 0.12em;
      }
      .brand img {
        display: block;
        width: 32px;
        height: 32px;
      }
      nav {
        display: flex;
        flex-wrap: wrap;
        gap: 4px;
        flex: 1 1 auto;
      }
      .tab {
        min-height: 44px;
        padding: 0 16px;
        border: 0;
        border-radius: 999px;
        background: transparent;
        color: var(--z-text);
        font: inherit;
        font-size: 14px;
        cursor: pointer;
      }
      .tab:hover {
        background: var(--z-track);
      }
      .tab.active {
        background: var(--z-text);
        color: var(--z-on-text);
        font-weight: 600;
      }
      .tab:focus-visible {
        outline: 2px solid var(--z-charge);
        outline-offset: 2px;
      }
      .meta {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px 12px;
        font-size: 14px;
        color: var(--z-muted);
      }
      .chip {
        padding: 6px 12px;
        border-radius: 999px;
        border: 1px solid var(--z-border);
        color: var(--z-text);
      }
      .chip.live {
        background: var(--z-text);
        color: var(--z-on-text);
        border-color: var(--z-text);
      }
      button.chip,
      select.chip {
        font: inherit;
        font-size: inherit;
        background: var(--z-card);
        min-height: 36px;
        cursor: pointer;
      }
      button.chip.live {
        background: var(--z-text);
      }
      select.chip {
        padding-right: 28px;
      }
      .sr {
        position: absolute;
        width: 1px;
        height: 1px;
        overflow: hidden;
        clip: rect(0 0 0 0);
      }
      .livewrap {
        position: relative;
      }
      .popover {
        position: absolute;
        right: 0;
        top: calc(100% + 8px);
        z-index: 5;
        width: min(320px, 85vw);
        box-sizing: border-box;
        padding: 14px 16px;
        border-radius: 12px;
        background: var(--z-card);
        border: 1px solid var(--z-border);
        box-shadow: 0 6px 24px rgba(0, 0, 0, 0.18);
        font-size: 14px;
        line-height: 1.5;
        text-align: left;
      }
      .popover p {
        margin: 6px 0;
        color: var(--z-muted);
      }
      .popover .ew {
        margin-top: 6px;
        padding: 5px 12px;
        border: 1px solid var(--z-border);
        border-radius: 999px;
        color: var(--z-text);
        font-size: 13px;
      }
      .popover ul {
        margin: 0 0 6px;
        padding-left: 18px;
        color: var(--z-warn-text);
      }
      .popover .row {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
      }
      .popover .row {
        justify-content: flex-end;
        margin-top: 8px;
      }
      .popover button {
        min-height: 44px;
        padding: 0 16px;
        border-radius: 10px;
        font: inherit;
        font-size: 14px;
        font-weight: 600;
        cursor: pointer;
      }
      .ghost {
        border: 1px solid var(--z-border);
        background: var(--z-card);
        color: var(--z-text);
      }
      .primary {
        border: 0;
        background: var(--z-text);
        color: var(--z-on-text);
      }
      .banner .link {
        margin-left: 8px;
        border: 0;
        background: none;
        color: inherit;
        font: inherit;
        font-weight: 600;
        text-decoration: underline;
        cursor: pointer;
      }
      :disabled {
        opacity: 0.6;
        cursor: not-allowed;
      }
      .version {
        color: var(--z-muted);
        font-size: 13px;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
      }
      .chip.update {
        background: var(--z-charge);
        border-color: var(--z-charge);
        color: #fff;
      }
      .chip.warn {
        background: var(--z-warn-bg);
        border-color: var(--z-warn-bg);
        color: var(--z-warn-text);
      }
      .popover a {
        color: inherit;
      }
      @media (max-width: 900px) {
        /* The header wraps: the version button can be at the left edge. */
        .verwrap .popover {
          right: auto;
          left: 0;
        }
      }
      .nowrows {
        width: 100%;
        border-collapse: collapse;
        font-variant-numeric: tabular-nums;
        font-size: 14px;
      }
      .nowrows th {
        text-align: left;
        font-weight: 400;
        padding: 2px 0;
        white-space: nowrap;
      }
      .nowrows td {
        text-align: right;
        padding: 2px 0;
        white-space: nowrap;
      }
      .nowrows tbody.out tr:first-child th,
      .nowrows tbody.out tr:first-child td {
        border-top: 1px solid var(--z-border);
        padding-top: 6px;
      }
      .nowrows tbody:not(.out) tr:last-child th,
      .nowrows tbody:not(.out) tr:last-child td {
        padding-bottom: 6px;
      }
      .nowrows tr.zero {
        color: var(--z-muted);
        opacity: 0.75;
      }
      .nowrows .sw {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 2px;
        margin-right: 8px;
      }
      .flows {
        margin: 0;
        display: flex;
        flex-direction: column;
        gap: 2px;
        line-height: 1.5;
      }
      .nownote {
        margin: 10px 0 0;
        font-size: 13px;
        color: var(--z-muted);
      }
      .nownote.warn {
        color: var(--z-warn-text);
      }
      .curtailed {
        margin-top: 10px;
        padding-top: 8px;
        border-top: 1px solid var(--z-border);
        font-size: 14px;
      }
      .curtailed .ct {
        color: #ff8a8a;
        font-weight: 600;
        margin-bottom: 2px;
      }
      .curtailed .crow {
        display: flex;
        justify-content: space-between;
        gap: 12px;
      }
      .curtailed .crow b {
        color: #ff8a8a;
        font-weight: 600;
      }
      main {
        flex: 1;
        width: 100%;
        max-width: 1376px;
        margin: 0 auto;
        box-sizing: border-box;
        padding: 24px 32px 40px;
        display: flex;
        flex-direction: column;
        gap: 20px;
      }
      .banner {
        padding: 12px 16px;
        border-radius: 12px;
        background: var(--z-warn-bg);
        color: var(--z-warn-text);
        font-size: 14px;
        line-height: 1.5;
      }
      .banner.info {
        background: var(--z-info-bg);
        color: var(--z-text);
      }
      .cards {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
        gap: 16px;
      }
      .cards.stale,
      .duo.stale,
      zephyr-prices-plan.stale,
      zephyr-sets.stale,
      zephyr-settings.stale {
        opacity: 0.6;
        pointer-events: none;
      }
      .duo {
        display: flex;
        flex-wrap: wrap;
        gap: 16px;
      }
      .duo > .card {
        flex: 1 1 420px;
      }
      h2 {
        margin: 0;
        font-family: var(--z-font-head);
        font-size: 20px;
      }
      .blocks,
      .why {
        margin: 0;
        padding: 0;
        list-style: none;
        font-size: 14px;
        line-height: 1.5;
      }
      /* #936: one grid for the whole list, so the time column has one width for every row. */
      .blocks {
        display: grid;
        grid-template-columns: max-content 4px 1fr auto;
        column-gap: 12px;
      }
      .blocks li {
        display: grid;
        grid-column: 1 / -1;
        grid-template-columns: subgrid;
        align-items: center;
        padding: 10px 0;
        border-top: 1px solid var(--z-border);
      }
      .blocks li.day {
        display: block;
        padding: 12px 0 4px;
        border-top: 0;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        color: var(--z-muted);
      }
      .blocks li.day + li {
        border-top: 0;
      }
      .blocks .plus {
        margin-left: 2px;
        font-size: 10px;
        font-weight: 600;
        color: var(--z-muted);
        cursor: help;
      }
      .blocks .when {
        font-weight: 600;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
      }
      .blocks .swatch {
        width: 4px;
        height: 24px;
        border-radius: 2px;
      }
      @media (max-width: 700px) {
        .blocks {
          display: block;
        }
        .blocks li.day {
          display: block;
        }
        .blocks li {
          grid-template-columns: 4px 1fr auto;
          grid-template-areas: "sw when when" "sw what detail";
          gap: 2px 12px;
        }
        .blocks .when {
          grid-area: when;
        }
        .blocks .swatch {
          grid-area: sw;
          height: 100%;
        }
        .blocks .what {
          grid-area: what;
        }
        .blocks .detail {
          grid-area: detail;
        }
      }
      .blocks .detail {
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
        text-align: right;
      }
      .blocks .sun {
        display: block;
        color: var(--z-solar-text, var(--z-muted));
        font-size: 12px;
      }
      .blocks .sun::before {
        content: "";
        display: inline-block;
        width: 7px;
        height: 7px;
        margin-right: 5px;
        border-radius: 50%;
        background: var(--z-solar);
        vertical-align: 1px;
      }
      .blocks em {
        color: var(--z-muted);
        font-style: normal;
      }
      .why {
        display: flex;
        flex-direction: column;
        gap: 10px;
      }
      .why.wbs {
        gap: 14px;
      }
      .why li.wb {
        display: grid;
        grid-template-columns: 6px 1fr;
        gap: 12px;
        padding-left: 0;
      }
      .why li.wb::before {
        display: none;
      }
      .why li.wb .wbar {
        display: block;
        border-radius: 3px;
      }
      .why li.wb .muted {
        color: var(--z-muted);
      }
      .why-now {
        margin: 0 0 14px;
      }
      .forcerow {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        margin-top: 12px;
        padding-top: 12px;
        border-top: 1px solid var(--z-border);
      }
      .forcerow > div {
        display: flex;
        flex-direction: column;
        gap: 2px;
      }
      .forcerow button {
        flex: none;
        padding: 8px 16px;
        border: 1px solid var(--z-border);
        border-radius: 999px;
        background: transparent;
        color: var(--z-text);
        font: inherit;
        font-weight: 600;
        cursor: pointer;
      }
      .forcerow button:hover {
        border-color: var(--z-charge);
      }
      .why-foot {
        margin: 16px 0 0;
        padding-top: 12px;
        border-top: 1px solid var(--z-line, rgba(127, 127, 127, 0.2));
        font-size: 13px;
        color: var(--z-muted);
      }
      .why li {
        padding-left: 18px;
        position: relative;
      }
      .why li::before {
        content: "";
        position: absolute;
        left: 4px;
        top: 0.6em;
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: var(--z-muted);
      }
      .card {
        background: var(--z-card);
        border: 1px solid var(--z-border);
        border-radius: 16px;
        padding: 20px;
        display: flex;
        flex-direction: column;
        gap: 10px;
        min-width: 0;
      }
      .skeleton {
        min-height: 150px;
        background: linear-gradient(
          90deg,
          var(--z-card),
          var(--z-track),
          var(--z-card)
        );
        background-size: 200% 100%;
        animation: shimmer 1.4s linear infinite;
      }
      @keyframes shimmer {
        to {
          background-position: -200% 0;
        }
      }
      @media (prefers-reduced-motion: reduce) {
        .skeleton {
          animation: none;
        }
      }
      .coming {
        color: var(--z-muted);
        font-size: 15px;
      }
      .label {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--z-muted);
      }
      .dot {
        width: 10px;
        height: 10px;
        border-radius: 50%;
        flex: none;
      }
      .big {
        font-family: var(--z-font-head);
        font-size: 26px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
      }
      .now-top {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
      }
      /* The title may break over two lines; the P1 block stays on the right (04-12). */
      .now-top .big {
        flex: 1 1 auto;
        min-width: 0;
      }
      .now-top .p1 {
        flex: 0 0 auto;
      }
      .p1 {
        text-align: right;
        line-height: 1.15;
        white-space: nowrap;
      }
      .p1 strong {
        display: grid;
        font-family: var(--z-font-head);
        font-size: 20px;
        font-variant-numeric: tabular-nums;
      }
      .p1 .measured {
        display: grid;
        font-size: 11px;
        color: var(--z-muted);
        cursor: help;
      }
      .p1 span {
        font-size: 12px;
        color: var(--z-muted);
      }
      .p1.import strong {
        color: var(--z-import);
      }
      .p1.export strong {
        color: var(--z-export);
      }
      .rte {
        color: var(--z-text);
      }
      .big-row {
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        gap: 4px 10px;
      }
      .text {
        margin: 0;
        font-size: 14px;
        line-height: 1.5;
        color: var(--z-muted);
      }
      .airco {
        margin: 0;
        display: flex;
        align-items: flex-start;
        gap: 8px;
        line-height: 1.5;
        font-size: 14px;
        font-weight: 600;
        color: var(--z-text);
      }
      .airco .adetail {
        display: block;
        font-size: 13px;
        font-weight: 400;
        color: var(--z-muted);
      }
      .airco.allowed {
        font-weight: 400;
        color: var(--z-muted);
      }
      .airco svg {
        width: 18px;
        height: 18px;
        fill: none;
        stroke: currentColor;
        stroke-width: 1.8;
        stroke-linecap: round;
        stroke-linejoin: round;
        flex: none;
        margin-top: 1px;
      }
      .estimate {
        white-space: nowrap;
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-info-bg);
        font-size: 11px;
        font-weight: 600;
        cursor: help;
      }
      .text.warn {
        color: var(--z-warn-text);
        background: var(--z-warn-bg);
        padding: 10px 12px;
        border-radius: 10px;
      }
      .muted {
        font-size: 14px;
        color: var(--z-muted);
      }
      .battery-label {
        display: flex;
        justify-content: space-between;
        gap: 12px;
      }
      .bsets {
        font-weight: 400;
        letter-spacing: 0;
        text-transform: none;
      }
      .kv {
        display: grid;
        grid-template-columns: max-content 1fr;
        gap: 1px 12px;
        margin: 0;
        font-size: 13px;
        line-height: 1.4;
        font-variant-numeric: tabular-nums;
      }
      .kv dt {
        color: var(--z-muted);
      }
      .kv dd {
        margin: 0;
        color: var(--z-text);
        text-align: right;
      }
      .kv .muted {
        font-size: inherit;
        white-space: nowrap;
      }
      .foot {
        margin-top: auto;
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        gap: 4px 12px;
        font-size: 13px;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .bar {
        position: relative;
        height: 12px;
        background: var(--z-track);
        border-radius: 6px;
        overflow: hidden;
      }
      .fill {
        height: 100%;
        background: var(--z-text);
        border-radius: 6px;
      }
      .t-low {
        color: var(--z-soc-low, #e06c6c);
      }
      .t-mid {
        color: var(--z-soc-mid, #e3c45a);
      }
      .t-good {
        color: var(--z-soc-good, #5fb37f);
      }
      .buffer {
        position: absolute;
        top: 0;
        bottom: 0;
        background: repeating-linear-gradient(
          45deg,
          var(--z-hold-a) 0 3px,
          transparent 3px 6px
        );
        opacity: 0.8;
      }
      .mark {
        position: absolute;
        top: 0;
        bottom: 0;
        border-left: 2px solid var(--z-card);
      }
      @media (max-width: 700px) {
        header {
          padding: 10px 16px;
          row-gap: 14px;
        }
        /* OPDRACHT-ui-kop-per-ongeluk-schaduw: on a phone the mode and Actief get a row of their
           own above the tabs, 44 px high with room between, so a tap on a tab cannot land on them. */
        header .brand {
          order: 1;
        }
        header .meta {
          order: 2;
          flex: 1 1 100%;
          gap: 10px 12px;
          position: relative;
        }
        header .meta .livewrap {
          position: static;
        }
        header nav {
          order: 3;
          flex: 1 1 100%;
        }
        header .meta button.chip,
        header .meta select.chip {
          min-height: 44px;
          padding-left: 16px;
          padding-right: 16px;
        }
        header .meta select.chip {
          padding-right: 32px;
        }
        header .meta .livewrap .popover {
          right: auto;
          left: 0;
          top: 54px;
          width: min(360px, 100%);
        }
        main {
          padding: 16px;
        }
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "zephyr-panel": ZephyrPanel;
  }
}

/** #758: which menu button the header shows: HA's own on a narrow screen, ours if HA's is not defined, none on a wide screen. */
export function menuButton(
  narrow: boolean,
  haDefined: boolean,
): "ha" | "own" | null {
  if (!narrow) return null;
  return haDefined ? "ha" : "own";
}
