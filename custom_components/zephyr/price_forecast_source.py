"""The price forecast in Home Assistant: jeroen.nl or DynTarNL (OPDRACHT-prijsvoorspelling-jeroen).

Reads the sensor of ha-jeroen-nl (chosen by the user; nothing is fetched from jeroen.nl by
ZEPHYR), extends the planner's horizon with it (``core/price_forecast.py``), keeps one forecast
run a day for the backtest (private: only in ZEPHYR's own storage, never in diagnostics or
exports) and works out its quality against the real prices.

DynTarNL (4-12): when its integration is installed, ZEPHYR asks its action ``dyntarnl.get_prices``
every hour and keeps one forecast run a day of it too, whichever source the planner uses. So the
two can be compared on the same days (``compare_sources``). Choosing a DynTarNL sensor as the
forecast entity makes the planner use DynTarNL's forecast.

EpexPredictor (7-12, opt-in): with *Measure EpexPredictor* on, ZEPHYR asks its public API every
6 h and keeps a run a day. Chosen as the source (OPDRACHT-prijsverwachting-bronkeuze) the planner
uses it too.

The source (``price_forecast_source``): ``sensor`` (a sensor such as jeroen.nl's; a DynTarNL
sensor there still means DynTarNL), ``dyntarnl``, ``epex`` or ``off``. ``candidates`` lists what
can be chosen, with the measured quality of each. ``compare_all`` sets all
sources side by side on the quarters they all forecast. Only its documented output is used.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, tzinfo
from typing import Any, Final

import aiohttp
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PRICE_FORECAST_ANCHOR,
    CONF_PRICE_FORECAST_DAYS,
    CONF_PRICE_FORECAST_ENTITY,
    CONF_PRICE_FORECAST_EPEX,
    CONF_PRICE_FORECAST_MODE,
    CONF_PRICE_FORECAST_SOURCE,
    CONF_PRICE_FORECAST_VALUE,
    CONF_TARIFF_COUNTRY,
    DOMAIN,
    FORECAST_SOURCES,
    LOGGER,
)
from .core.forecast_blend import MIN_SOURCES, blend_run, source_errors, source_skill
from .core.forecast_quality import (
    BAND_MIN_DAYS,
    OFFSET_RUNS,
    BandRow,
    band_scale,
    choose_source,
    day_metrics,
    mean_metrics,
    offset_stats,
    persistent_offset,
    price_kind,
    scaled_inside,
    to_market,
)
from .core.price_forecast import (
    MODE_INDICATIVE,
    MODE_OFF,
    MODES,
    QUARTER,
    VALUE_LOW,
    VALUES,
    Anchor,
    Extension,
    Forecast,
    ForecastSlot,
    anchor,
    anchored,
    converted,
    extend_markets,
    forecast_margin,
    parse_dyntarnl,
    parse_epex,
    parse_forecast,
    run_age_now_h,
    scaled,
    source_from_entity,
)

ISSUE_FORMAT: Final = "price_forecast_format"
ISSUE_OFFSET: Final = "price_forecast_offset"
"""OPDRACHT-prijsverwachting §2.1.3: a source is off by a known part (e.g. the energy tax)."""
TAIL_HOURS: Final = 72
"""How far the chart's ``tail`` of forecast quarters after the plan reaches, from now."""
BAND_DAYS: Final = 14
"""Days of runs the band scale is learned from (§2.3)."""
ENERGY_TAX_2026: Final = 0.09161
"""Fallback when the tariffs are not known yet (the planner gives the day's own)."""
KEEP_RUNS: Final = timedelta(days=120)
SAVE_AFTER_HOUR: Final = 6
SOURCE: Final = {"name": "jeroen.nl", "url": "https://jeroen.nl"}
DYNTARNL: Final = "dyntarnl"
DYNTARNL_SOURCE: Final = {"name": "DynTarNL", "url": "https://github.com/mvanrijnen/ha-dyntarNL"}
DYNTARNL_EVERY: Final = timedelta(hours=1)
"""DynTarNL fetches its forecasts every 6 h by default; asking every hour is cheap (its own cache)."""
COMPARE_DAYS: Final = 30
EPEX: Final = "epex"
BLEND: Final = "blend"
BLEND_SOURCE: Final = {"name": "ZEPHYR-mix"}
"""The combination of the other forecasts (``core.forecast_blend``): measured only for now."""
BLEND_JD: Final = "blend_jd"
BLENDS: Final[dict[str, tuple[str, tuple[str, ...] | None]]] = {
    BLEND: (BLEND_SOURCE["name"], None),
    BLEND_JD: ("ZEPHYR-mix (jeroen.nl + DynTarNL)", ("dyntarnl", "jeroen")),
}
"""The blends measured: name shown, and the sources they take (None: all). The second leaves
EpexPredictor out, since DynTarNL already uses it; measured side by side to see which is better."""
EPEX_SOURCE: Final = {"name": "EpexPredictor", "url": "https://github.com/b3nn0/EpexPredictor"}
EPEX_URL: Final = "https://epexpredictor.batzill.com/prices"
"""Its free public API (no guarantees, fair use): asked only with the option on, every 6 h."""
EPEX_EVERY: Final = timedelta(hours=6)
EPEX_TIMEOUT: Final = 30


_SOURCE_NAMES: Final = {"jeroen": SOURCE["name"], DYNTARNL: DYNTARNL_SOURCE["name"], EPEX: EPEX_SOURCE["name"]}


def _span(forecast: Forecast | None) -> dict[str, str | None]:
    """First and last forecast quarter (diagnostics; times only, no prices)."""
    if forecast is None or not forecast.slots:
        return {"first": None, "last": None}
    return {"first": forecast.slots[0].start.isoformat(), "last": forecast.slots[-1].start.isoformat()}


def _log_answer(name: str, response: Any, raw: Forecast) -> None:
    """Debug: the shape of a source's answer (keys, records, first and last time), never its prices."""
    if not LOGGER.isEnabledFor(10):  # DEBUG
        return
    keys = sorted(response) if isinstance(response, Mapping) else type(response).__name__
    records = None
    if isinstance(response, Mapping):
        found = response.get("records", response.get("prices"))
        records = len(found) if isinstance(found, list) else None
    first, last = _span(raw).values()
    LOGGER.debug(
        "%s answered: keys %s, %s records, %s forecast quarters %s – %s, issues %s",
        name,
        keys,
        records,
        len(raw.slots),
        first,
        last,
        raw.issues,
    )


RUN_VERSION = 2
"""2: the band is bare like ``market`` (before 0.8.96 it was kept all-in, OPDRACHT-band-prijsverwachting)."""


def _repair_run(run: dict[str, Any]) -> dict[str, Any]:
    """A run kept before 0.8.96: its band was all-in and cannot be turned back (the sensor's
    line is not kept), so ``market`` stands in for it; the error per day ahead stays right."""
    if run.get("v", 1) >= RUN_VERSION:
        return run
    slots = []
    for slot in run.get("slots", []):
        start, market, low, high = slot
        slots.append([start, market, low, high] if low <= market <= high else [start, market, market, market])
    return {**run, "slots": slots, "v": RUN_VERSION}


LOW_BAND_MAX: Final = 1.5
"""BEVINDING-prijsverwachting-laag-band-x4: the most the learned band widens with *Low*."""


_PART_TEXT: Final = {
    "nl": {
        "energy_tax": "de energiebelasting (€ {tax}) te veel",
        "minus_energy_tax": "de energiebelasting (€ {tax}) te weinig",
        "energy_tax_incl_vat": "de energiebelasting met btw (€ {tax_vat}) te veel",
        "minus_energy_tax_incl_vat": "de energiebelasting met btw (€ {tax_vat}) te weinig",
        "vat_on_market": "btw over de marktprijs (±{vat} % te hoog)",
    },
    "en": {
        "energy_tax": "the energy tax (€ {tax}) too much",
        "minus_energy_tax": "the energy tax (€ {tax}) too little",
        "energy_tax_incl_vat": "the energy tax with VAT (€ {tax_vat}) too much",
        "minus_energy_tax_incl_vat": "the energy tax with VAT (€ {tax_vat}) too little",
        "vat_on_market": "VAT on the market price (±{vat} % too high)",
    },
}


def offset_part_text(part: str, energy_tax: float, vat: float, language: str) -> str:
    """The part an offset looks like, as text for the repair (never the raw key)."""
    texts = _PART_TEXT["nl" if language.startswith("nl") else "en"]
    template = texts.get(part)
    if template is None:
        return "een vaste afwijking" if language.startswith("nl") else "a fixed offset"
    return template.format(tax=f"{energy_tax:.3f}", tax_vat=f"{energy_tax * (1 + vat):.3f}", vat=round(vat * 100))


class PriceForecastSource:
    def __init__(self, hass: HomeAssistant, entry_id: str, options: Mapping[str, Any]) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry_id}.price_forecast")
        self.runs: list[dict[str, Any]] = []
        self._loaded = False
        self.last: Extension | None = None
        self.forecast: Forecast | None = None
        self._extended: Forecast | None = None
        """The forecast as the horizon was extended with (aligned, band scaled): its quarters after
        the used ones are the chart's ``tail``."""
        self._margin_quality: tuple[tuple[datetime, str | None], dict[str, Any]] | None = None
        self.margin_run_age_h: float | None = None
        """Hours since the run, as the last margins used it (OPDRACHT-marge-runleeftijd-tot-nu)."""
        self.compare: dict[str, Any] | None = None
        self.dyntarnl: Forecast | None = None
        """The last DynTarNL forecast (None: not installed or not asked yet)."""
        self.dyntarnl_runs: list[dict[str, Any]] = []
        self.dyntarnl_error: str | None = None
        self.dyntarnl_kind: str = "market"
        """§2.1: the kind of DynTarNL's ``price_raw`` (``forecast_quality.KINDS``)."""
        self.dyntarnl_kind_how: dict[str, Any] = {"how": "documented"}
        """How the kind was found: ``documented`` (its README: bare, excl. VAT), ``published`` (its
        published quarters next to the known market price) or ``stored`` (an earlier finding)."""
        self.dyntarnl_asked = False
        """The first ask of DynTarNL since the start is done (until then the list says *being fetched*)."""
        self.epex_asked = False
        self.epex: Forecast | None = None
        """The last EpexPredictor forecast (None: off or not asked yet)."""
        self.epex_runs: list[dict[str, Any]] = []
        self.blend_runs: list[dict[str, Any]] = []
        """The daily blend of the sources' runs of that day (measured like a source, not chosen)."""
        self.blend_jd_runs: list[dict[str, Any]] = []
        """The same of jeroen.nl and DynTarNL only."""
        self.epex_error: str | None = None
        self.epex_kind: str = "market"
        self.epex_kind_how: dict[str, Any] = {"how": "documented"}
        """Its OpenAPI: ``total`` without surcharge or tax is the bare market price; checked against
        the known quarters like DynTarNL's."""
        self.tax_parts: Callable[[], tuple[float, float]] = lambda: (ENERGY_TAX_2026, 0.21)
        """(energy tax excl. VAT, VAT rate) of today; set by the planner from the tariffs."""
        self.actual: Callable[[datetime], float | None] = lambda _t: None
        """The real market price of a past quarter (set by the planner, from the cost log)."""
        self._known: dict[datetime, float] = {}
        """The known (Nord Pool) market prices of the horizon, by quarter start."""
        self.offsets: dict[str, dict[str, Any] | None] = {}
        """Per source the fixed offset over its last runs (OPDRACHT-melding-prijsverwachting-vaste-afwijking)."""
        self.offset_runs: dict[str, list[dict[str, Any]]] = {}
        """Per source the newest runs' first day: median, ratio, one side, part (diagnostics)."""
        self.anchor: Anchor | None = None
        """§2.5: the level difference at the last known prices (measured always, applied when on)."""
        self._scales: dict[int, float] = {}
        self._scales_at: datetime | None = None
        """§2.1.3 per source: the fixed offset of its last run's first day, or None."""
        self._found_sensor: str | None = None
        """A forecast sensor found while none is chosen (its runs are kept for the comparison)."""
        self._sensor_looked: datetime | None = None
        self.apply_options(options)

    def apply_options(self, options: Mapping[str, Any]) -> None:
        self.entity: str | None = options.get(CONF_PRICE_FORECAST_ENTITY) or None
        source = options.get(CONF_PRICE_FORECAST_SOURCE)
        self.source: str = source if source in FORECAST_SOURCES else source_from_entity(self.entity)
        mode = options.get(CONF_PRICE_FORECAST_MODE, MODE_INDICATIVE)
        self.mode: str = mode if mode in MODES else MODE_INDICATIVE
        if self.source == "off" or (self.source == "sensor" and not self.entity):
            self.mode = MODE_OFF
        self.days: int = int(options.get(CONF_PRICE_FORECAST_DAYS, 1))
        value = options.get(CONF_PRICE_FORECAST_VALUE, VALUE_LOW)
        self.value: str = value if value in VALUES else VALUE_LOW
        self.anchor_on: bool = bool(options.get(CONF_PRICE_FORECAST_ANCHOR, False))
        was_on = getattr(self, "epex_on", False)
        # Chosen as the source, EpexPredictor is asked whether *Measure* is on or not.
        self.epex_on: bool = bool(options.get(CONF_PRICE_FORECAST_EPEX, False)) or self.source == EPEX
        if self.epex_on and not was_on and getattr(self, "_started", False):
            self._on_epex_tick(dt_util.utcnow())  # just switched on: ask now, not in 6 h
        self.epex_region: str = "BE" if options.get(CONF_TARIFF_COUNTRY) == "BE" else "NL"
        if self.source == DYNTARNL and getattr(self, "_started", False) and self.dyntarnl is None:
            self._on_dyntarnl_tick(dt_util.utcnow())  # just chosen: ask now, not in an hour

    @property
    def active(self) -> bool:
        return self.mode != MODE_OFF and self.uses is not None

    @property
    def uses(self) -> str | None:
        """The forecast the planner uses: ``jeroen`` (a sensor), ``dyntarnl``, ``epex`` or None."""
        if self.source in (DYNTARNL, EPEX):
            return self.source
        if self.source != "sensor" or not self.entity:
            return None
        return DYNTARNL if self._dyntarnl_sensor(self.entity) else "jeroen"

    def _dyntarnl_sensor(self, entity_id: str) -> bool:
        entry = er.async_get(self.hass).async_get(entity_id)
        return (entry is not None and entry.platform == DYNTARNL) or entity_id.startswith("sensor.dyntarnl")

    def _runs_of(self, name: str | None) -> list[dict[str, Any]]:
        if name == BLEND:
            return self.blend_runs
        if name == BLEND_JD:
            return self.blend_jd_runs
        return self.dyntarnl_runs if name == DYNTARNL else self.epex_runs if name == EPEX else self.runs

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.runs = [_repair_run(r) for r in data.get("runs", []) if isinstance(r, dict)]
        self.dyntarnl_runs = [r for r in data.get("dyntarnl_runs", []) if isinstance(r, dict)]
        self.epex_runs = [r for r in data.get("epex_runs", []) if isinstance(r, dict)]
        self.blend_runs = [r for r in data.get("blend_runs", []) if isinstance(r, dict)]
        self.blend_jd_runs = [r for r in data.get("blend_jd_runs", []) if isinstance(r, dict)]
        epex_kind = data.get("epex_kind")
        if isinstance(epex_kind, dict) and epex_kind.get("kind"):
            self.epex_kind = str(epex_kind["kind"])
            self.epex_kind_how = {**(epex_kind.get("how") or {}), "how": "stored"}
        kind = data.get("dyntarnl_kind")
        if isinstance(kind, dict) and kind.get("kind"):
            self.dyntarnl_kind = str(kind["kind"])
            self.dyntarnl_kind_how = {**(kind.get("how") or {}), "how": "stored"}
        self._loaded = True

    def async_start(self) -> Callable[[], None]:
        """Ask DynTarNL now (after the setup) and every hour; a no-op without its integration."""
        self._started = True
        unsubs = [
            async_call_later(self.hass, 60, self._on_dyntarnl_tick),
            async_track_time_interval(self.hass, self._on_dyntarnl_tick, DYNTARNL_EVERY),
            async_call_later(self.hass, 90, self._on_epex_tick),
            async_track_time_interval(self.hass, self._on_epex_tick, EPEX_EVERY),
        ]

        def stop() -> None:
            for unsub in unsubs:
                unsub()

        return stop

    @callback
    def _on_dyntarnl_tick(self, _now: datetime) -> None:
        if self.hass.services.has_service(DYNTARNL, "get_prices"):
            self.hass.async_create_background_task(self.async_refresh_dyntarnl(), "zephyr: DynTarNL price forecast")

    async def async_refresh_dyntarnl(self) -> None:
        """Ask DynTarNL for its prices with the forecast; keep a run a day for the comparison."""
        response: Any = None
        for data in ({"energy": "electricity"}, {}):
            try:
                response = await self.hass.services.async_call(DYNTARNL, "get_prices", data, blocking=True, return_response=True)
                break
            except Exception as err:  # another version may take other fields
                self.dyntarnl_error = type(err).__name__
        self.dyntarnl_asked = True
        if response is None:
            return
        self.dyntarnl_error = None
        raw = parse_dyntarnl(response)
        _log_answer("DynTarNL", response, raw)
        if not raw.slots:
            # An answer without forecast quarters: its own error, not "not asked yet".
            self.dyntarnl_error = raw.issues[0] if raw.issues else "no_forecast"
        energy_tax, vat = self.tax_parts()
        # §2.1: what kind of price is price_raw? From its published quarters next to the known price.
        pairs = [(value, known) for start, value in raw.published if (known := self._known_at(start)) is not None]
        found = price_kind(pairs, energy_tax, vat)
        if found is not None and (found[0] != self.dyntarnl_kind or self.dyntarnl_kind_how.get("how") != "published"):
            self.dyntarnl_kind, self.dyntarnl_kind_how = found
            LOGGER.info("DynTarNL price kind: %s (%s)", self.dyntarnl_kind, self.dyntarnl_kind_how)
            if self._loaded:
                self._store.async_delay_save(self._data, 10)
        kind = self.dyntarnl_kind
        forecast = raw if kind == "market" else converted(raw, lambda v: to_market(v, kind, energy_tax, vat))
        self.dyntarnl = forecast
        if forecast.slots:
            self._keep_run(forecast, dt_util.utcnow(), self.dyntarnl_runs)
        self.check_offsets()

    @callback
    def _on_epex_tick(self, _now: datetime) -> None:
        # Asked only when *Measure EpexPredictor* is on or it is the chosen source (no outside
        # requests otherwise); switching it on asks at once (see apply_options).
        if not self.epex_on:
            return
        self.hass.async_create_background_task(self.async_refresh_epex(), "zephyr: EpexPredictor price forecast")

    async def async_refresh_epex(self) -> None:
        """Ask EpexPredictor's public API; keep a run a day for the comparison (measured only)."""
        params = {"region": self.epex_region, "unit": "EUR_PER_KWH", "timezone": "UTC"}
        try:
            session = async_get_clientsession(self.hass)
            async with session.get(EPEX_URL, params=params, timeout=aiohttp.ClientTimeout(total=EPEX_TIMEOUT)) as resp:
                if resp.status != 200:
                    self.epex_error = f"http_{resp.status}"
                    return
                response = await resp.json(content_type=None)
        except Exception as err:
            self.epex_error = type(err).__name__
            return
        finally:
            self.epex_asked = True
        self.epex_error = None
        raw = parse_epex(response, dt_util.utcnow())
        _log_answer("EpexPredictor", response, raw)
        if not raw.slots:
            self.epex_error = raw.issues[0] if raw.issues else "no_forecast"
        energy_tax, vat = self.tax_parts()
        pairs = [(value, known) for start, value in raw.published if (known := self._known_at(start)) is not None]
        found = price_kind(pairs, energy_tax, vat)
        if found is not None and (found[0] != self.epex_kind or self.epex_kind_how.get("how") != "published"):
            self.epex_kind, self.epex_kind_how = found
            LOGGER.info("EpexPredictor price kind: %s (%s)", self.epex_kind, self.epex_kind_how)
            if self._loaded:
                self._store.async_delay_save(self._data, 10)
        kind = self.epex_kind
        forecast = raw if kind == "market" else converted(raw, lambda v: to_market(v, kind, energy_tax, vat))
        self.epex = forecast
        if forecast.slots:
            # OPDRACHT-prijsvoorspelling-jeroen-meten-ook-als-niet-gekozen: every source present is
            # measured, chosen or not (before: only with *Measure* on or chosen).
            self._keep_run(forecast, dt_util.utcnow(), self.epex_runs)

    def _known_at(self, start: datetime) -> float | None:
        known = self._known.get(start)
        return known if known is not None else self.actual(start)

    @property
    def uses_dyntarnl(self) -> bool:
        """The planner uses DynTarNL's forecast (chosen, or a DynTarNL sensor chosen)."""
        return self.uses == DYNTARNL

    @property
    def measured_sensor(self) -> str | None:
        """The forecast sensor (jeroen.nl's format) whose runs are kept: the chosen one, else the first
        found (OPDRACHT-prijsvoorspelling-jeroen-meten-ook-als-niet-gekozen)."""
        if self.source == "sensor" and self.entity and not self._dyntarnl_sensor(self.entity):
            return self.entity
        return self._found_sensor

    def _measure_sensor(self, now: datetime) -> None:
        """Keep a run a day of the forecast sensor, chosen or not: every source present is measured.
        A sensor not chosen is looked for at most once an hour while the day has no run yet; its run is
        the forecast as the sensor gives it."""
        local = dt_util.as_local(now)
        if not self._loaded or local.hour < SAVE_AFTER_HOUR or any(r.get("day") == local.date().isoformat() for r in self.runs):
            return
        chosen = self.source == "sensor" and self.entity and not self._dyntarnl_sensor(self.entity)
        if not chosen:
            hour = now.replace(minute=0, second=0, microsecond=0)
            if self._sensor_looked == hour:
                return
            self._sensor_looked = hour
            self._found_sensor = next(iter(self._forecast_sensors()), None)
        entity = self.measured_sensor
        state = self.hass.states.get(entity) if entity else None
        if state is None:
            return
        forecast = parse_forecast(state.state, state.attributes)
        if forecast.readable and forecast.slots:
            self._keep_run(forecast, now, self.runs)

    def extend(self, markets: Sequence[tuple[datetime, float, bool]], now: datetime, tz: tzinfo) -> Extension | None:
        """The horizon with the forecast, or None when the source is off."""
        self._measure_sensor(now)
        uses = self.uses
        if not self.active or uses is None:
            self.last = None
            return None
        if uses == DYNTARNL:
            forecast = self.dyntarnl or Forecast()
        elif uses == EPEX:
            forecast = self.epex or Forecast()
        else:
            assert self.entity is not None
            state = self.hass.states.get(self.entity)
            forecast = parse_forecast(None if state is None else state.state, {} if state is None else state.attributes)
        self.forecast = forecast
        if not forecast.readable:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_FORMAT,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_FORMAT,
                translation_placeholders={
                    "entity": self.entity or _SOURCE_NAMES.get(uses, uses),
                    # OPDRACHT-prijsverwachting-bron-blijft-niet-staan §3: point at a sensor that has one.
                    "suggestion": next((e for e in self._forecast_sensors() if e != self.entity), "—"),
                },
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_FORMAT)
        self._known = {start: market for start, market, indicative in markets if not indicative}
        # §2.5: align with the last known prices (measured always; applied only when switched on).
        if self._known:
            self.anchor = anchor(self._known, forecast.slots, tz)
            if self.anchor_on and self.anchor.basis != "none":
                forecast = anchored(forecast, self.anchor.d, max(self._known) + QUARTER)
        else:
            self.anchor = None
        # §2.3: the band as learned (after 7 days), per day ahead; worked out once an hour.
        hour = now.replace(minute=0, second=0, microsecond=0)
        if self._scales_at != hour:
            self._scales = self.band_scales(self._runs_of(uses))
            self._scales_at = hour
            self.check_offsets()
        scales = self._scales
        if scales:
            today = dt_util.as_local(now).date()
            # BEVINDING-prijsverwachting-laag-band-x4: with *Low* the planner takes the bottom of the
            # band; a band widened up to 4× put it near € 0 all-in. The margin of #546 already makes
            # the planner careful with a forecast, so with *Low* the band widens at most 1.5×.
            cap = LOW_BAND_MAX if self.value == VALUE_LOW else None

            def scale_for(slot: Any) -> float | None:
                f = scales.get((dt_util.as_local(slot.start).date() - today).days)
                return f if f is None or cap is None else min(f, cap)

            forecast = scaled(forecast, scale_for)
        self._extended = forecast
        self.last = extend_markets(markets, forecast, now, tz, self.days, self.value)
        return self.last

    # --- runs for the backtest (§3.6) ---------------------------------------------------

    def _keep_run(self, forecast: Forecast, now: datetime, runs: list[dict[str, Any]]) -> None:
        """One run a day after 06:00 (before the day's prices are published), into ``runs``."""
        if not self._loaded or not forecast.slots or dt_util.as_local(now).hour < SAVE_AFTER_HOUR:
            return
        made = (forecast.made or forecast.slots[0].start).isoformat()
        day = dt_util.as_local(now).date().isoformat()
        if any(r.get("day") == day for r in runs):
            return  # one run a day
        runs.append(
            {
                "day": day,
                "made": made,
                "v": RUN_VERSION,
                "slots": [[s.start.isoformat(), round(s.market, 6), round(s.low, 6), round(s.high, 6)] for s in forecast.slots],
            }
        )
        oldest = (dt_util.as_local(now).date() - KEEP_RUNS).isoformat()
        runs[:] = [r for r in runs if r.get("day", "") >= oldest]
        self._update_blend(now)
        self._store.async_delay_save(self._data, 10)
        LOGGER.debug("Price forecast: run of %s kept (%d quarters)", made, len(forecast.slots))

    def _update_blend(self, now: datetime) -> None:
        """The blend of today's runs (``core.forecast_blend``), made again when a source's run of
        today comes in; weights and offsets only from earlier days."""
        day = dt_util.as_local(now).date().isoformat()
        sources = self._source_runs()
        local_day = lambda moment: dt_util.as_local(moment).date()  # noqa: E731
        skills: dict[str, Any] | None = None
        errors: Any = None
        oldest = (dt_util.as_local(now).date() - KEEP_RUNS).isoformat()
        for blend, (_, only) in BLENDS.items():
            today = {n: run for n, runs in sources.items() if only is None or n in only for run in runs if run.get("day") == day}
            if len(today) < MIN_SOURCES or (only is not None and len(today) < len(only)):
                continue
            target = self._runs_of(blend)
            old = next((r for r in target if r.get("day") == day), None)
            if old is not None and old.get("sources") == sorted(today):
                continue
            if skills is None:
                skills = {n: source_skill(runs, self.actual, local_day, day) for n, runs in sources.items()}
                errors = source_errors(sources, self.actual, local_day, day)
            blended = blend_run(day, now.isoformat(), today, skills, local_day, RUN_VERSION, errors)
            if blended is None:
                continue
            target[:] = [r for r in target if r.get("day") != day and r.get("day", "") >= oldest] + [blended]
            LOGGER.debug("Price forecast: %s of %s (%d quarters)", blend, ", ".join(blended["sources"]), len(blended["slots"]))

    def _data(self) -> dict[str, Any]:
        return {
            "runs": self.runs,
            "dyntarnl_runs": self.dyntarnl_runs,
            "dyntarnl_kind": {"kind": self.dyntarnl_kind, "how": self.dyntarnl_kind_how},
            "epex_runs": self.epex_runs,
            "blend_runs": self.blend_runs,
            "blend_jd_runs": self.blend_jd_runs,
            "epex_kind": {"kind": self.epex_kind, "how": self.epex_kind_how},
        }

    def _rows(
        self, runs: Sequence[dict[str, Any]], actual: Callable[[datetime], float | None], days: int
    ) -> dict[int, dict[str, list[tuple[datetime, float, float, float, float]]]]:
        """Per day ahead and run: (start, market, low, high, real) of the quarters with a real price."""
        since = (dt_util.now().date() - timedelta(days=days)).isoformat()
        out: dict[int, dict[str, list[tuple[datetime, float, float, float, float]]]] = {}
        for run in runs:
            if run.get("day", "") < since:
                continue
            run_day = datetime.fromisoformat(run["day"]).date()
            for start, market, low, high in run.get("slots", []):
                moment = datetime.fromisoformat(start)
                real = actual(moment)
                if real is None:
                    continue
                ahead = (dt_util.as_local(moment).date() - run_day).days
                out.setdefault(ahead, {}).setdefault(run["day"], []).append((moment, market, low, high, real))
        return out

    @staticmethod
    def _whole_days(rows: Sequence[tuple[datetime, float, float, float, float]]) -> list[list[tuple[datetime, float, float, float, float]]]:
        """The rows split per local day, only days with all their quarters (92, 96 or 100)."""
        per_day: dict[Any, list[tuple[datetime, float, float, float, float]]] = {}
        for row in rows:
            per_day.setdefault(dt_util.as_local(row[0]).date(), []).append(row)
        whole = []
        for day, items in per_day.items():
            start = dt_util.start_of_local_day(day)
            quarters = round((dt_util.start_of_local_day(day + timedelta(days=1)) - start).total_seconds() / 900)
            if len({r[0] for r in items}) == quarters:
                whole.append(sorted(items))
        return whole

    def quality(
        self, actual: Callable[[datetime], float | None], days: int = 30, runs: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        """Per day ahead: mean absolute error (€/kWh, bare), the share inside the band (raw and
        scaled, §2.3) and the order within whole days (§2.2)."""
        rows_by = self._rows(self.runs if runs is None else runs, actual, days)
        shift = self._run_anchors(self.runs if runs is None else runs, actual, days)
        band = self._rows(self.runs if runs is None else runs, actual, BAND_DAYS)
        out: dict[str, Any] = {}
        for ahead, per_run in sorted(rows_by.items()):
            rows = [r for items in per_run.values() for r in items]
            whole = [day for items in per_run.values() for day in self._whole_days(items)]
            band_rows = [BandRow(r[1], r[2], r[3], r[4]) for items in band.get(ahead, {}).values() for r in items]
            learned = len(band.get(ahead, {})) >= BAND_MIN_DAYS
            factor = band_scale(band_rows) if learned else 1.0
            out[str(ahead)] = {
                "quarters": len(rows),
                "mean_error": round(sum(abs(r[1] - r[4]) for r in rows) / len(rows), 4),
                # §2.5: the error had the run been aligned with the 6 hours of real prices before it.
                "mean_error_anchored": round(
                    sum(abs(r[1] + shift(r[0], day) - r[4]) for day, items in per_run.items() for r in items) / len(rows), 4
                ),
                "inside_band": round(sum(1 for r in rows if r[2] <= r[4] <= r[3]) / len(rows), 3),
                "inside_band_raw": scaled_inside(band_rows, 1.0),
                "band_scale": round(factor, 3),
                # The factor the planner uses: with *Low* at most ``LOW_BAND_MAX``.
                "band_scale_used": round(min(factor, LOW_BAND_MAX) if self.value == VALUE_LOW else factor, 3),
                "band_days": len(band.get(ahead, {})),
                "inside_band_scaled": scaled_inside(band_rows, factor) if learned else None,
                **mean_metrics([day_metrics([r[1] for r in d], [r[4] for r in d]) for d in whole]),
            }
            for key in ("inside_band_raw", "inside_band_scaled"):
                if out[str(ahead)][key] is not None:
                    out[str(ahead)][key] = round(out[str(ahead)][key], 3)
        return out

    def _run_anchors(
        self, runs: Sequence[dict[str, Any]], actual: Callable[[datetime], float | None], days: int
    ) -> Callable[[datetime, str], float]:
        """§2.5 measured on the kept runs: per run the shift ``anchored`` would have given each
        quarter, from the real prices of the 6 hours before its first quarter."""
        since = (dt_util.now().date() - timedelta(days=days)).isoformat()
        tz = dt_util.get_default_time_zone()
        found: dict[str, tuple[float, datetime]] = {}
        for run in runs:
            if run.get("day", "") < since or not run.get("slots"):
                continue
            slots = [
                ForecastSlot(t, t + QUARTER, market, low, high, True)
                for start, market, low, high in run["slots"]
                if (t := datetime.fromisoformat(start))
            ]
            first = min(s.start for s in slots)
            known = {t: v for i in range(1, 25) if (v := actual(t := first - QUARTER * i)) is not None}
            a = anchor(known, slots, tz)
            found[run["day"]] = (a.d, first)

        def shift(moment: datetime, day: str) -> float:
            d, first = found.get(day, (0.0, moment))
            w = max(0.0, 1.0 - max((moment - first).total_seconds(), 0.0) / 86400)
            return d * w

        return shift

    def band_scales(self, runs: Sequence[dict[str, Any]]) -> dict[int, float]:
        """§2.3: per day ahead the learned band factor, only with ``BAND_MIN_DAYS`` days of runs."""
        band = self._rows(runs, self.actual, BAND_DAYS)
        out: dict[int, float] = {}
        for ahead, per_run in band.items():
            if len(per_run) >= BAND_MIN_DAYS:
                out[ahead] = band_scale([BandRow(r[1], r[2], r[3], r[4]) for items in per_run.values() for r in items])
        return out

    def _recent_offsets(self, runs: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """The first day of the newest runs with real prices (newest first), up to ``OFFSET_RUNS``."""
        energy_tax, vat = self.tax_parts()
        rows = self._rows(runs, self.actual, BAND_DAYS).get(1, {})
        out: list[dict[str, Any]] = []
        for day in sorted(rows, reverse=True)[:OFFSET_RUNS]:
            stats = offset_stats([(r[1], r[4]) for r in rows[day]], energy_tax, vat)
            if stats is not None:
                out.append({"run": day, **stats})
        return out

    def check_offsets(self) -> None:
        """§2.1.3: a repair per source with the same fixed offset in its last ``OFFSET_RUNS`` runs;
        never corrected automatically (OPDRACHT-melding-prijsverwachting-vaste-afwijking).

        A source ZEPHYR fetches itself (DynTarNL, EpexPredictor) has no settings: its advice is that
        nothing needs doing. One that is ±21 % high there is a model that was high, not VAT: only
        in the diagnostics, no repair."""
        energy_tax, vat = self.tax_parts()
        language = str(self.hass.config.language or "en")
        for name, runs, label in (
            (DYNTARNL, self.dyntarnl_runs, DYNTARNL_SOURCE["name"]),
            ("jeroen", self.runs, SOURCE["name"]),
            (EPEX, self.epex_runs, EPEX_SOURCE["name"]),
        ):
            recent = self._recent_offsets(runs)
            self.offset_runs[name] = recent
            found = persistent_offset(recent)
            own = name != "jeroen"
            if found is not None and own and found["part"] == "vat_on_market":
                found = {**found, "repair": False, "high_pct": round(((found.get("ratio") or 1.0) - 1) * 100)}
            self.offsets[name] = found
            issue = f"{ISSUE_OFFSET}_{name}"
            if found is None or found.get("repair") is False:
                ir.async_delete_issue(self.hass, DOMAIN, issue)
                continue
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=f"{ISSUE_OFFSET}_own" if own else ISSUE_OFFSET,
                translation_placeholders={
                    "source": label,
                    "amount": f"{found['amount']:.3f}",
                    "part": offset_part_text(found["part"], energy_tax, vat, language),
                    "runs": str(OFFSET_RUNS),
                },
            )

    def compare_sources(self, actual: Callable[[datetime], float | None], days: int = COMPARE_DAYS) -> dict[str, Any] | None:
        """Which forecast was better: jeroen.nl against DynTarNL on the quarters both forecast
        (the same run day and quarter), per day ahead. Only error figures, no forecast values
        (jeroen.nl's are private). §2.4: the choice by offset, order, level, then mean error. None
        without runs of both."""
        if not self.runs or not self.dyntarnl_runs:
            return None
        since = (dt_util.now().date() - timedelta(days=days)).isoformat()
        theirs = {(r["day"], s[0]): s[1] for r in self.dyntarnl_runs if r.get("day", "") >= since for s in r.get("slots", [])}
        stats: dict[int, list[tuple[datetime, float, float, float]]] = {}
        days_seen: set[str] = set()
        for run in self.runs:
            if run.get("day", "") < since:
                continue
            run_day = datetime.fromisoformat(run["day"]).date()
            for start, market, *_ in run.get("slots", []):
                other = theirs.get((run["day"], start))
                if other is None:
                    continue
                moment = datetime.fromisoformat(start)
                real = actual(moment)
                if real is None:
                    continue
                days_seen.add(run["day"])
                ahead = (dt_util.as_local(moment).date() - run_day).days
                stats.setdefault(ahead, []).append((moment, market, other, real))
        out: dict[str, Any] = {"days": len(days_seen), "per_day_ahead": {}}
        total_j = total_d = 0.0
        count = 0
        early: dict[str, list[dict[str, Any]]] = {"jeroen": [], DYNTARNL: []}
        for ahead, rows in sorted(stats.items()):
            n = len(rows)
            mae_j = sum(abs(r[1] - r[3]) for r in rows) / n
            mae_d = sum(abs(r[2] - r[3]) for r in rows) / n
            total_j += mae_j * n
            total_d += mae_d * n
            count += n
            whole = self._whole_days([(r[0], r[1], r[2], 0.0, r[3]) for r in rows])
            j = mean_metrics([day_metrics([r[1] for r in d], [r[4] for r in d]) for d in whole])
            d = mean_metrics([day_metrics([r[2] for r in day], [r[4] for r in day]) for day in whole])
            item: dict[str, Any] = {
                "quarters": n,
                "jeroen_mean_error": round(mae_j, 4),
                "dyntarnl_mean_error": round(mae_d, 4),
                "jeroen_bias": round(sum(r[1] - r[3] for r in rows) / n, 4),
                "dyntarnl_bias": round(sum(r[2] - r[3] for r in rows) / n, 4),
                "dyntarnl_closer": round(sum(1 for r in rows if abs(r[2] - r[3]) < abs(r[1] - r[3])) / n, 3),
                "whole_days": j["days"],
            }
            for key in ("rank_corr", "cheap_hit", "dear_hit", "level_bias", "spread_error"):
                item[f"jeroen_{key}"], item[f"dyntarnl_{key}"] = j[key], d[key]
                if j[key] is not None and d[key] is not None:
                    lower_is_better = key in ("level_bias", "spread_error")
                    a, b = (abs(j[key]), abs(d[key])) if lower_is_better else (-j[key], -d[key])
                    item[f"{key}_better"] = "jeroen" if a < b else "dyntarnl" if b < a else "equal"
            out["per_day_ahead"][str(ahead)] = item
            if 1 <= ahead <= 3:
                early["jeroen"].append(j)
                early[DYNTARNL].append(d)
        if count:
            out["jeroen_mean_error"] = round(total_j / count, 4)
            out["dyntarnl_mean_error"] = round(total_d / count, 4)

            def avg(items: list[dict[str, Any]], key: str) -> float | None:
                values = [float(i[key]) for i in items if i.get(key) is not None]
                return sum(values) / len(values) if values else None

            choice = choose_source(
                {
                    "jeroen": {
                        "suspect": self.offsets.get("jeroen") is not None,
                        "rank_corr": avg(early["jeroen"], "rank_corr"),
                        "level_bias": avg(early["jeroen"], "level_bias"),
                        "mean_error": out["jeroen_mean_error"],
                    },
                    DYNTARNL: {
                        "suspect": self.offsets.get(DYNTARNL) is not None,
                        "rank_corr": avg(early[DYNTARNL], "rank_corr"),
                        "level_bias": avg(early[DYNTARNL], "level_bias"),
                        "mean_error": out["dyntarnl_mean_error"],
                    },
                },
                len(days_seen),
            )
            out["better"] = choice["better"]
            out["choice"] = choice
        return out

    def _source_runs(self) -> dict[str, list[dict[str, Any]]]:
        """The sources' own runs (the blend left out)."""
        return {name: runs for name, runs in (("jeroen", self.runs), (DYNTARNL, self.dyntarnl_runs), (EPEX, self.epex_runs)) if runs}

    def _all_runs(self) -> dict[str, list[dict[str, Any]]]:
        """The sources and the blend, for the comparison."""
        return {**self._source_runs(), **{name: runs for name in BLENDS if (runs := self._runs_of(name))}}

    def compare_all(self, actual: Callable[[datetime], float | None], days: int = COMPARE_DAYS) -> dict[str, Any] | None:
        """All sources with runs side by side, on the quarters they all forecast (same run day and
        quarter), per day ahead: mean error, bias, order and level per source, and the §2.4 choice.
        Error figures only. None with fewer than two sources."""
        sources = self._all_runs()
        if len(self._source_runs()) < 2:
            return None
        names = sorted(sources)
        since = (dt_util.now().date() - timedelta(days=days)).isoformat()
        values = {
            name: {(r["day"], s[0]): s[1] for r in runs if r.get("day", "") >= since for s in r.get("slots", [])}
            for name, runs in sources.items()
        }
        common = set.intersection(*(set(v) for v in values.values()))
        stats: dict[int, list[tuple[datetime, list[float], float]]] = {}
        days_seen: set[str] = set()
        for day, start in common:
            moment = datetime.fromisoformat(start)
            real = actual(moment)
            if real is None:
                continue
            days_seen.add(day)
            ahead = (dt_util.as_local(moment).date() - datetime.fromisoformat(day).date()).days
            stats.setdefault(ahead, []).append((moment, [values[n][(day, start)] for n in names], real))
        out: dict[str, Any] = {"sources": names, "days": len(days_seen), "per_day_ahead": {}}
        early: dict[str, list[dict[str, Any]]] = {n: [] for n in names}
        totals = dict.fromkeys(names, 0.0)
        count = 0
        for ahead, rows in sorted(stats.items()):
            n_rows = len(rows)
            count += n_rows
            item: dict[str, Any] = {"quarters": n_rows}
            for i, name in enumerate(names):
                mae = sum(abs(r[1][i] - r[2]) for r in rows) / n_rows
                totals[name] += mae * n_rows
                whole = self._whole_days([(r[0], r[1][i], 0.0, 0.0, r[2]) for r in rows])
                metrics = mean_metrics([day_metrics([x[1] for x in d], [x[4] for x in d]) for d in whole])
                item[name] = {
                    "mean_error": round(mae, 4),
                    "bias": round(sum(r[1][i] - r[2] for r in rows) / n_rows, 4),
                    **{k: metrics[k] for k in ("rank_corr", "cheap_hit", "dear_hit", "level_bias", "spread_error")},
                }
                item["whole_days"] = metrics["days"]
                if 1 <= ahead <= 3:
                    early[name].append(metrics)
            out["per_day_ahead"][str(ahead)] = item
        if count:
            out["mean_error"] = {name: round(totals[name] / count, 4) for name in names}

            def avg(items: list[dict[str, Any]], key: str) -> float | None:
                found = [float(i[key]) for i in items if i.get(key) is not None]
                return sum(found) / len(found) if found else None

            choice = choose_source(
                {
                    name: {
                        "suspect": self.offsets.get(name) is not None,
                        "rank_corr": avg(early[name], "rank_corr"),
                        "level_bias": avg(early[name], "level_bias"),
                        "mean_error": out["mean_error"][name],
                    }
                    for name in names
                    if name not in BLENDS  # measured, not (yet) a choice
                },
                len(days_seen),
            )
            out["better"], out["choice"] = choice["better"], choice
        return out

    def _forecast_sensors(self) -> list[str]:
        """Sensors whose attributes hold a readable forecast (DynTarNL's left out: its own choice)."""
        out = []
        for state in self.hass.states.async_all("sensor"):
            if self._dyntarnl_sensor(state.entity_id):
                continue
            forecast = parse_forecast(state.state, state.attributes)
            if forecast.readable and forecast.slots:
                out.append(state.entity_id)
        return sorted(out)

    def candidates(self, actual: Callable[[datetime], float | None]) -> dict[str, Any]:
        """What can be chosen as the price forecast, with how far ahead it reaches and its measured
        quality (OPDRACHT-prijsverwachting-bronkeuze). Error figures only, no forecast values."""
        now = dt_util.utcnow()

        def ahead(forecast: Forecast | None) -> float | None:
            if forecast is None or not forecast.slots:
                return None
            return round(max(0.0, (forecast.slots[-1].end - now).total_seconds() / 3600), 1)

        def made(forecast: Forecast | None) -> str | None:
            return None if forecast is None or forecast.made is None else forecast.made.isoformat()

        compared = self.compare_all(actual) or {}
        errors = compared.get("mean_error") or {}
        better = (compared.get("choice") or {}).get("better")

        def measured(name: str) -> dict[str, Any]:
            runs = self._runs_of(name)
            return {
                "runs": len(runs),
                "quality": self.quality(actual, runs=runs) if runs else {},
                "mean_error": errors.get(name),
                "best": better == name,
            }

        sensors: list[dict[str, Any]] = []
        for state in self.hass.states.async_all("sensor"):
            if self._dyntarnl_sensor(state.entity_id):
                continue  # DynTarNL is its own choice
            forecast = parse_forecast(state.state, state.attributes)
            if not forecast.readable or not forecast.slots:
                continue
            sensors.append(
                {
                    "source": "sensor",
                    "entity": state.entity_id,
                    "name": state.attributes.get("friendly_name") or state.entity_id,
                    "hours_ahead": ahead(forecast),
                    "made": made(forecast),
                    # The kept runs are of the sensor measured (chosen or found); another has none yet.
                    **(
                        measured("jeroen")
                        if state.entity_id == self.measured_sensor
                        else {"runs": 0, "quality": {}, "mean_error": None, "best": False}
                    ),
                }
            )
        sensors.sort(key=lambda c: (c["entity"] != self.entity, -(c["hours_ahead"] or 0), c["entity"]))
        return {
            "source": self.source,
            "entity": self.entity,
            "uses": self.uses,
            "candidates": [
                *sensors,
                {
                    "source": DYNTARNL,
                    "name": DYNTARNL_SOURCE["name"],
                    "url": DYNTARNL_SOURCE["url"],
                    "available": (dyntarnl_on := self.hass.services.has_service(DYNTARNL, "get_prices")),
                    "pending": dyntarnl_on and not self.dyntarnl_asked,
                    "hours_ahead": ahead(self.dyntarnl),
                    "made": made(self.dyntarnl),
                    "error": self.dyntarnl_error,
                    **measured(DYNTARNL),
                },
                {
                    "source": EPEX,
                    "name": EPEX_SOURCE["name"],
                    "url": EPEX_SOURCE["url"],
                    "available": True,  # a public API, nothing to install
                    "region": self.epex_region,
                    "pending": self.epex_on and not self.epex_asked,
                    "off": not self.epex_on,  # not asked: *Measure* off and not the chosen source
                    "hours_ahead": ahead(self.epex),
                    "made": made(self.epex),
                    "error": self.epex_error,
                    **measured(EPEX),
                },
            ],
        }

    def panel(self, actual: Callable[[datetime], float | None]) -> dict[str, Any]:
        """§2.6, Diagnose: the quality per source and day ahead, the comparison and the choice, and a
        fixed offset per source. Error figures only, no forecast values (jeroen.nl's are private)."""
        return {
            "mode": self.mode,
            "source": self.source,
            "uses": self.uses,
            "uses_dyntarnl": self.uses_dyntarnl,
            "anchor_on": self.anchor_on,
            "sources": {
                "jeroen": {
                    "name": SOURCE["name"],
                    "runs": len(self.runs),
                    "quality": self.quality(actual),
                    "suspect_offset": self.offsets.get("jeroen"),
                },
                DYNTARNL: {
                    "name": DYNTARNL_SOURCE["name"],
                    "runs": len(self.dyntarnl_runs),
                    "quality": self.quality(actual, runs=self.dyntarnl_runs),
                    "suspect_offset": self.offsets.get(DYNTARNL),
                },
                EPEX: {
                    "name": EPEX_SOURCE["name"],
                    "on": True,  # measured always now
                    "runs": len(self.epex_runs),
                    "quality": self.quality(actual, runs=self.epex_runs),
                    "suspect_offset": self.offsets.get(EPEX),
                },
                **{name: self._blend_view(actual, name) for name in BLENDS},
            },
            "compare": self.compare_sources(actual),
            # All sources with runs, on the quarters they all forecast (EpexPredictor included).
            "compare_all": self.compare_all(actual),
        }

    def diagnostics(self, actual: Callable[[datetime], float | None]) -> dict[str, Any]:
        """Summaries only: the raw forecast stays private (jeroen.nl terms)."""
        ext, forecast = self.last, self.forecast
        return {
            "entity": self.entity,
            "source": self.source,
            "uses": self.uses,
            "mode": self.mode,
            "days": self.days,
            "value": self.value,
            "used_slots": 0 if ext is None else len(ext.used),
            "first": None if ext is None or not ext.used else ext.used[0].start.isoformat(),
            "last": None if ext is None or not ext.used else ext.used[-1].start.isoformat(),
            "made": None if forecast is None or forecast.made is None else forecast.made.isoformat(),
            # §2.5: hours between the run and its first used quarter, and the alignment.
            "run_age_h": None
            if ext is None or not ext.used or forecast is None or forecast.made is None
            else round((ext.used[0].start - forecast.made).total_seconds() / 3600, 1),
            "anchor": None if self.anchor is None else {**self.anchor.as_dict(), "applied": self.anchor_on and self.anchor.basis != "none"},
            "reason": None if ext is None else ext.reason,
            "issues": [] if forecast is None else forecast.issues,
            "band_all_in": 0 if forecast is None else forecast.band_all_in,
            "compare": self.compare,
            "runs_stored": len(self.runs),
            "quality": self.quality(actual),
            "uses_dyntarnl": self.uses_dyntarnl,
            "dyntarnl": {
                "available": self.hass.services.has_service(DYNTARNL, "get_prices"),
                "error": self.dyntarnl_error,
                "made": None if self.dyntarnl is None or self.dyntarnl.made is None else self.dyntarnl.made.isoformat(),
                "slots": 0 if self.dyntarnl is None else len(self.dyntarnl.slots),
                **_span(self.dyntarnl),
                "asked": self.dyntarnl_asked,
                "issues": [] if self.dyntarnl is None else self.dyntarnl.issues,
                "runs_stored": len(self.dyntarnl_runs),
                "quality": self.quality(actual, runs=self.dyntarnl_runs),
                # §2.1: what kind of price DynTarNL gives, how that was found, and a fixed offset.
                "price_kind": self.dyntarnl_kind,
                "price_kind_how": self.dyntarnl_kind_how,
                "suspect_offset": self.offsets.get(DYNTARNL),
                "offset_runs": self.offset_runs.get(DYNTARNL, []),
            },
            "suspect_offset": self.offsets.get("jeroen"),
            "offset_runs": self.offset_runs.get("jeroen", []),
            "compare_sources": self.compare_sources(actual),
            "epex": {
                "on": True,  # measured always now
                "region": self.epex_region,
                "error": self.epex_error,
                "made": None if self.epex is None or self.epex.made is None else self.epex.made.isoformat(),
                "slots": 0 if self.epex is None else len(self.epex.slots),
                **_span(self.epex),
                "asked": self.epex_asked,
                "issues": [] if self.epex is None else self.epex.issues,
                "runs_stored": len(self.epex_runs),
                "quality": self.quality(actual, runs=self.epex_runs),
                "price_kind": self.epex_kind,
                "price_kind_how": self.epex_kind_how,
                "suspect_offset": self.offsets.get(EPEX),
                "offset_runs": self.offset_runs.get(EPEX, []),
            },
            "blend": self._blend_view(actual),
            "blend_jd": self._blend_view(actual, BLEND_JD),
            "compare_all": self.compare_all(actual),
        }

    def _blend_view(self, actual: Callable[[datetime], float | None], name: str = BLEND) -> dict[str, Any]:
        """A blend's runs, quality and its last weights per day ahead (no prices)."""
        runs = self._runs_of(name)
        last = runs[-1] if runs else None
        return {
            "name": BLENDS[name][0],
            "measured_only": True,
            "runs": len(runs),
            "quality": self.quality(actual, runs=runs) if runs else {},
            "last_day": None if last is None else last.get("day"),
            "last_sources": None if last is None else last.get("sources"),
            "last_weights": None if last is None else last.get("weights"),
        }

    def margins(self, actual: Callable[[datetime], float | None]) -> dict[str, float]:
        """OPDRACHT-plan-wacht-op-verwachte-prijs: per local day with used forecast quarters, the
        €/kWh (bare) its prices may be off: the measured error of that day ahead of the source in
        use, larger for an old run. The quality is worked out once an hour."""
        ext, forecast = self.last, self.forecast
        if ext is None or not ext.used or forecast is None:
            return {}
        hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        if self._margin_quality is None or self._margin_quality[0] != (hour, self.uses):
            self._margin_quality = ((hour, self.uses), self.quality(actual, runs=self._runs_of(self.uses)))
        quality = self._margin_quality[1]
        made = forecast.made or ext.used[0].start
        run_day = dt_util.as_local(made).date()
        # OPDRACHT-marge-runleeftijd-tot-nu: the run's age now (not at its first used quarter, as the
        # chart's run_age_h): the factor for an old run only when no new forecast came in for a day.
        age = run_age_now_h(forecast.made, dt_util.utcnow())
        self.margin_run_age_h = age
        out: dict[str, float] = {}
        for slot in ext.used:
            day = dt_util.as_local(slot.start).date()
            if day.isoformat() not in out:
                out[day.isoformat()] = forecast_margin(quality, (day - run_day).days, age)
        return out

    def chart(self) -> dict[str, Any] | None:
        """The forecast quarters used, with the band, for the panel's price chart (§3.5)."""
        ext, forecast = self.last, self.forecast
        if ext is None or not ext.used:
            return None
        made = None if forecast is None or forecast.made is None else forecast.made
        return {
            "source": {DYNTARNL: DYNTARNL_SOURCE, EPEX: EPEX_SOURCE}.get(self.uses or "", SOURCE),
            "value": self.value,
            # §2.6: how old the run is at its first used quarter, and the alignment when applied. Not the
            # age the margin uses (hours since the run: planner.settings.forecast_run_age_now_h).
            "made": None if made is None else made.isoformat(),
            "run_age_h": None if made is None else round((ext.used[0].start - made).total_seconds() / 3600, 1),
            "anchor": None
            if self.anchor is None or not self.anchor_on or self.anchor.basis == "none"
            else {"d": round(self.anchor.d, 4), "basis": self.anchor.basis},
            "slots": [{"start": s.start.isoformat(), "market": s.market, "low": s.low, "high": s.high} for s in ext.used],
            # BEVINDING-prijsverwachting-laag-band-x4: how much wider the band is per day than the source
            # gives it (as the planner uses it, with *Low* at most LOW_BAND_MAX); only days above 1×.
            "band_scales": self._chart_scales(ext.used),
            "tail": self._chart_tail(ext.used[-1].start),
        }

    def _chart_tail(self, last_used: datetime) -> list[dict[str, Any]]:
        """OPDRACHT-plan-view-derde-dag (vervolg): the forecast quarters after the used ones, up to
        ``TAIL_HOURS`` from now and without a gap; only for the chart, the plan does not use them."""
        forecast = self._extended
        if forecast is None:
            return []
        until = dt_util.utcnow() + timedelta(hours=TAIL_HOURS)
        by_start = {s.start: s for s in forecast.slots}
        out: list[dict[str, Any]] = []
        t = last_used + QUARTER
        while t < until and (slot := by_start.get(t)) is not None:
            out.append({"start": slot.start.isoformat(), "market": slot.market, "low": slot.low, "high": slot.high})
            t += QUARTER
        return out

    def _chart_scales(self, used: list[Any]) -> dict[str, float]:
        today = dt_util.as_local(dt_util.now()).date()
        cap = LOW_BAND_MAX if self.value == VALUE_LOW else None
        out: dict[str, float] = {}
        for slot in used:
            day = dt_util.as_local(slot.start).date()
            f = self._scales.get((day - today).days) if self._scales else None
            if f is not None and cap is not None:
                f = min(f, cap)
            if f is not None and f > 1.0:
                out[day.isoformat()] = round(f, 2)
        return out
