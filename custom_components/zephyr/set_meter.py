"""An own AC meter per set in Home Assistant (OPDRACHT-ac-meter-per-set §1, §2 live check, §4).

The settings are in the set's subentry (``meter``). Every 30 s the meter's power is compared with
the set's report; a difference that lasts 10 minutes goes into the log as ``set_meter_mismatch``
(diagnostics only, no notice). ``view`` gives the panel the settings and the line under each field.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .core.set_meter import (
    DEFAULT_RTE,
    ETA_MAX,
    HISTORY_DAYS,
    WINDOW_DAYS,
    MeterConfig,
    MeterHour,
    MismatchWatch,
    Reading,
    choose_efficiency,
    choose_set_efficiency,
    energy_issue,
    history_result,
    meter_power,
    meter_together,
    meter_week,
    meter_window,
    planner_etas,
    power_check,
    split_ratio,
)

if TYPE_CHECKING:
    from .coordinator import SetCoordinator

CONF_SET_METER: Final = "meter"
STORAGE_VERSION: Final = 1
CHECK_EVERY = timedelta(seconds=30)
LIVE_EVERY = timedelta(hours=1)
HISTORY_CACHE_S: Final = 3600.0


def _reading(hass: HomeAssistant, entity: str | None) -> Reading | None:
    if not entity:
        return None
    state = hass.states.get(entity)
    if state is None:
        return None
    try:
        value: float | None = float(state.state)
    except (TypeError, ValueError):
        value = None
    return Reading(value, state.attributes.get("unit_of_measurement"), state.attributes.get("state_class"))


class SetMeters:
    """The meters of the sets: their settings, the live check and the mismatch log."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinators: dict[str, SetCoordinator],
        log_event: Callable[..., None],
        entry_id: str = "",
        on_use: Callable[[], None] | None = None,
    ) -> None:
        from homeassistant.helpers.storage import Store

        self.hass = hass
        self.history: dict[str, dict[str, Any]] = {}
        self.window: dict[str, dict[str, Any]] = {}
        self.windows: dict[str, dict[str, Any]] = {}
        """Per set its rolling window (meter or own power over the SoC), for the planner."""
        """Per set what its rolling window rests on (meter entities, capacity) and since when: a change
        starts the window again (VOORSTEL-meter-rte-rollend-venster)."""
        self._live_day: Any = None
        self._live_due = True
        self.last_planner: dict[str, Any] | None = None
        """The last split of :meth:`planner_efficiency` (diagnostics)."""
        """OPDRACHT-ac-meter-per-set §B: per set the result of *Rendement uit historie* (kept)."""
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"zephyr.{entry_id}.set_meter_history")
        self._on_use = on_use or (lambda: None)
        self._jobs: set[str] = set()
        self.live: dict[str, dict[str, Any]] = {}
        """Per set the last 7 days from the meter (refreshed every hour), for the planner."""
        self.coordinators = coordinators
        self._log_event = log_event
        self.configs: dict[str, MeterConfig] = {}
        self.watches: dict[str, MismatchWatch] = {}
        self.last_mismatch: dict[str, dict[str, Any]] = {}
        """Per set the last ``set_meter_mismatch`` (for the diagnostics)."""
        self._since: dict[str, tuple[float, str | None]] = {}
        self._asking: set[str] = set()

    def load(self, key: str, data: Any) -> None:
        """The settings of set ``key`` from its subentry data (``meter``); None removes them."""
        cfg = MeterConfig.from_data(data)
        if cfg is None:
            self.configs.pop(key, None)
            self.watches.pop(key, None)
            return
        if self.configs.get(key) != cfg:
            self._live_due = True  # another meter: work the window out again soon
        self.configs[key] = cfg
        self.watches.setdefault(key, MismatchWatch())

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.history = {str(k): dict(v) for k, v in (stored.get("sets") or {}).items() if isinstance(v, dict)}
        self.window = {str(k): dict(v) for k, v in (stored.get("window") or {}).items() if isinstance(v, dict)}

    def _save(self) -> None:
        data = {"sets": self.history, "window": self.window}
        self.hass.async_create_task(self._store.async_save(data), "zephyr: set meter history")

    def async_start(self) -> Callable[[], None]:
        from homeassistant.helpers.event import async_call_later

        stops = [
            async_track_time_interval(self.hass, self._tick, CHECK_EVERY),
            async_track_time_interval(self.hass, self._refresh_live, LIVE_EVERY),
            # The first time a while after the start (the recorder is busy then).
            async_call_later(self.hass, 120, self._refresh_live),
        ]

        def stop_all() -> None:
            for stop in stops:
                stop()

        return stop_all

    async def _refresh_live(self, _now: datetime | None = None) -> None:
        """The efficiency from the meters over a rolling window of ``WINDOW_DAYS``, for the planner
        (VOORSTEL-meter-rte-rollend-venster): once a night (checked hourly), after the start and after
        a meter changed. A set whose meter or capacity changed starts its window again."""
        today = dt_util.now().date()
        if _now is not None and not self._live_due and (self._live_day == today or dt_util.now().hour < 3):
            return
        self._live_due = False
        self._live_day = today
        if not self.coordinators:
            return
        end = dt_util.utcnow()
        since = {key: self._window_since(key, end) for key in self.coordinators}
        week = await self.async_week(end - timedelta(days=WINDOW_DAYS), end, since=since)
        before = self._counted()
        # Every set's window: the meter's for the sets with one, the set's own power over the SoC
        # for the others (OPDRACHT rendement: one rule for the planner).
        self.windows = dict(week["sets"])
        self.live = {k: v for k, v in week["sets"].items() if v.get("meter")}
        # The planner reads this on its next plan; a new window asks for one now, so its battery and
        # the panel say the same thing.
        if self._counted() != before:
            self._on_use()

    def _counted(self) -> dict[str, tuple[str, float]]:
        """Per set what the planner takes now (source, round trip)."""
        return {k: self._per_set(k)[:2] for k in self.coordinators}

    def _per_set(self, key: str, capacity: float | None = None) -> tuple[str, float, float | None]:
        """(source, round trip, stand-by W or None) of set ``key`` for the planner: its meter's window
        when it counts, else its own power over the SoC in the window, else ``DEFAULT_RTE``."""
        if capacity is None:
            coordinator = self.coordinators.get(key)
            capacity = (coordinator.snapshot().capacity_kwh or 0.0) if coordinator is not None else 0.0
        chosen = self._choice(key, capacity)
        if chosen["efficiency"] is not None:
            return "meter", float(chosen["efficiency"]), chosen.get("standby_w")
        own = choose_set_efficiency(self.windows.get(key) or {}, capacity)
        if own is not None:
            return "set", own, None
        return "default", DEFAULT_RTE, None

    def _window_since(self, key: str, now: datetime) -> datetime | None:
        """Since when set ``key``'s window may count: None (all of it) unless its meter or capacity
        changed since a window was last worked out; then from that moment."""
        cfg = self.configs.get(key)
        coordinator = self.coordinators.get(key)
        capacity = (coordinator.snapshot().capacity_kwh or 0.0) if coordinator is not None else 0.0
        rests_on = [cfg.energy_in_entity if cfg else None, cfg.energy_out_entity if cfg else None, round(capacity, 1)]
        known = self.window.get(key)
        if known is None or not capacity:
            if capacity:
                self.window[key] = {"rests_on": rests_on, "since": None}
                self._save()
            return None
        if known.get("rests_on") != rests_on:
            known = self.window[key] = {"rests_on": rests_on, "since": now.isoformat(timespec="seconds")}
            self._save()
        since = known.get("since")
        return datetime.fromisoformat(since) if since else None

    def start_history(self, key: str) -> bool:
        """§B: work out the efficiency from the meter's history in the background; False: no meter."""
        cfg = self.configs.get(key)
        if cfg is None or not cfg.has_energy:
            return False
        if key not in self._jobs:
            self._jobs.add(key)
            in_use = bool(self.history.get(key, {}).get("in_use"))
            self.history[key] = {**self.history.get(key, {}), "state": "running", "in_use": in_use}
            self.hass.async_create_task(self._history(key, cfg), "zephyr: set meter history")
        return True

    async def _history(self, key: str, cfg: MeterConfig) -> None:
        try:
            end = dt_util.utcnow()
            start = end - timedelta(days=HISTORY_DAYS)
            soc = cfg.soc_entity or self._set_entity(key, "state_of_charge")
            power = self._set_entity(key, "power")
            entities = {e for e in (cfg.energy_in_entity, cfg.energy_out_entity, soc, power) if e}
            rows = await self._hourly(entities, start, end)

            def value(entity: str | None, moment: datetime, field: str) -> float | None:
                row = rows.get(entity or "", {}).get(moment)
                raw = row.get(field) if row else None
                return None if raw is None else float(raw)

            starts = sorted(set(rows.get(cfg.energy_in_entity or "", {})) | set(rows.get(cfg.energy_out_entity or "", {})))
            hours = [
                MeterHour(
                    start=moment,
                    meter_in=value(cfg.energy_in_entity, moment, "change"),
                    meter_out=value(cfg.energy_out_entity, moment, "change"),
                    soc=value(soc, moment, "mean"),
                    set_w=value(power, moment, "mean"),
                )
                for moment in starts
            ]
            tz = dt_util.get_default_time_zone()
            result = history_result(hours, lambda m: m.astimezone(tz).strftime("%Y-%m"))
        except Exception:
            LOGGER.exception("Set meter history failed")
            result = {"state": "error", "error": "no_statistics"}
        finally:
            self._jobs.discard(key)
        in_use = bool(self.history.get(key, {}).get("in_use")) and result.get("state") == "done"
        self.history[key] = {**result, "calculated": dt_util.utcnow().isoformat(timespec="seconds"), "in_use": in_use}
        self._save()
        if in_use:
            self._on_use()

    def history_view(self, key: str) -> dict[str, Any] | None:
        result = self.history.get(key)
        return None if result is None else dict(result)

    def use_history(self, key: str, use: bool) -> bool:
        """§B *Gebruiken in de planner*: False when there is no result to use."""
        result = self.history.get(key)
        if result is None or (use and result.get("state") != "done"):
            return False
        result["in_use"] = use
        self._save()
        self._on_use()
        return True

    def planner_efficiency(
        self,
        learned_in: float,
        learned_out: float,
        self_use_w: float,
        reported: tuple[float, float] | None = None,
        manual: float | None = None,
    ) -> dict[str, Any]:
        """The round trip and stand-by the planner uses, by one rule (OPDRACHT rendement, 21-12):
        1. ``manual`` (the setting *Rendement heen en terug*), when filled in;
        2. else per set: its meter's rolling window when it counts, else its own power over the SoC
           in the window, else ``DEFAULT_RTE`` (the sets' reports per band overestimate it);
        weighted by capacity and split over charging and delivering like the set's reports
        (``reported``, within ``SPLIT_RATIO``; else evenly). ``source``: ``manual``, ``meter``,
        ``set`` or ``default`` (the best of the sets); ``basis``: what it rests on, for the panel."""
        split_in, split_out = reported if reported is not None else (learned_in, learned_out)
        capacities = {k: c.snapshot().capacity_kwh or 0.0 for k, c in self.coordinators.items()}
        total = sum(capacities.values())
        if manual is not None:
            rte = min(max(float(manual), 0.5), ETA_MAX * ETA_MAX)
            eta = round(rte**0.5, 4)
            basis: dict[str, Any] = {"source": "manual", "rte": round(rte, 4)}
            self.last_planner = {"source": "manual", "rte": round(rte, 4), "eta_in": eta, "eta_out": eta, "basis": basis}
            return {"eta_in": eta, "eta_out": eta, "drain_w": self_use_w, "source": "manual", "basis": basis}
        weighted = 0.0
        drain = 0.0
        per_set: dict[str, dict[str, Any]] = {}
        sources: set[str] = set()
        days: list[int] = []
        in_kwh = 0.0
        froms: list[str] = []
        tos: list[str] = []
        for key, capacity in capacities.items():
            share = capacity / total if total > 0 else 1 / max(len(capacities), 1)
            source, rte, standby = self._per_set(key, capacity)
            sources.add(source)
            window = self.windows.get(key) or {}
            coordinator = self.coordinators.get(key)
            label = str(coordinator.number) if coordinator is not None else key
            per_set[label] = {"source": source, "share": round(share, 3), "efficiency": round(rte, 4), **self._window_span(key)}
            weighted += rte * share
            drain += float(standby) if standby is not None else self_use_w * share
            if source == "meter":
                days.append(int(window.get("efficiency_meter_days") or 0))
                in_kwh += float(window.get("meter_in_kwh") or 0.0)
            elif source == "set":
                days.append(int(window.get("efficiency_days") or 0))
                in_kwh += float(window.get("set_in_kwh") or 0.0)
            if source != "default" and window.get("from") and window.get("to"):
                froms.append(str(window["from"]))
                tos.append(str(window["to"]))
        if not capacities:
            weighted = DEFAULT_RTE
            sources = {"default"}
        best = next(x for x in ("meter", "set", "default") if x in sources)
        eta_in, eta_out = planner_etas(split_in, split_out, weighted)
        basis = {
            "source": best,
            "rte": round(weighted, 4),
            "days": max(days) if days else None,
            "in_kwh": round(in_kwh, 1) if days else None,
            "window_from": min(froms) if froms else None,
            "window_to": max(tos) if tos else None,
            "mixed": len(sources) > 1,
        }
        # OPDRACHT-planner-rendement-splitsing §3: what the split was made of, for the diagnostics.
        self.last_planner = {
            "source": best,
            "learned_in": round(learned_in, 4),
            "learned_out": round(learned_out, 4),
            "reported_in": round(split_in, 4),
            "reported_out": round(split_out, 4),
            "ratio_used": round(split_ratio(split_in, split_out), 4),
            "rte_meter": round(weighted, 4),
            "eta_in": eta_in,
            "eta_out": eta_out,
            "basis": basis,
            "sets": per_set,
        }
        return {"eta_in": eta_in, "eta_out": eta_out, "drain_w": round(drain, 1), "source": best, "basis": basis}

    def _choice(self, key: str, capacity: float | None = None) -> dict[str, Any]:
        if capacity is None:
            coordinator = self.coordinators.get(key)
            capacity = (coordinator.snapshot().capacity_kwh or 0.0) if coordinator is not None else 0.0
        return choose_efficiency(self.live.get(key) or {}, capacity)

    def source_of(self, key: str) -> str:
        """Where the planner's efficiency for set ``key`` comes from: ``meter``, ``set`` (its own
        power over the SoC) or ``default``."""
        return self._per_set(key)[0]

    def basis_of(self, key: str) -> dict[str, Any] | None:
        """For the panel and the diagnostics: what the meter choice used and why (``why.live``:
        ``used``, ``too_few_days``, ``too_little_energy``, ``soc_change``, ``implausible``)."""
        if key not in self.configs and key not in self.live:
            return None
        chosen = self._choice(key)
        return {
            "source": chosen["source"],
            "efficiency": chosen["efficiency"],
            "why": chosen["why"],
            **self._window_span(key),
        }

    def _window_span(self, key: str) -> dict[str, Any]:
        """The rolling window: its days, first and last day, kWh in, and since when after a change."""
        live = self.live.get(key) or {}
        return {
            "live_in_kwh": live.get("meter_in_kwh"),
            "live_days": live.get("efficiency_meter_days"),
            "window_days": WINDOW_DAYS,
            "window_from": live.get("from"),
            "window_to": live.get("to"),
            "window_since": (self.window.get(key) or {}).get("since"),
        }

    def _set_power(self, key: str) -> float | None:
        coordinator = self.coordinators.get(key)
        report = coordinator.snapshot().report if coordinator is not None else None
        return None if report is None else float(report.battery_power_ac)

    def power(self, key: str) -> float | None:
        """The meter's W with the set's sign (+ charging); None without one or unreadable."""
        cfg = self.configs.get(key)
        if cfg is None or not cfg.has_power:
            return None
        read = {e: r for e in (cfg.power_entity, cfg.power_in_entity, cfg.power_out_entity) if e and (r := _reading(self.hass, e))}
        return meter_power(cfg, read)[0]

    @callback
    def _tick(self, _now: datetime) -> None:
        now = time.monotonic()
        for key, watch in self.watches.items():
            meter_w, set_w = self.power(key), self._set_power(key)
            if watch.update(meter_w, set_w, now) and meter_w is not None and set_w is not None:
                coordinator = self.coordinators.get(key)
                big = max(abs(meter_w), abs(set_w))
                entry = {
                    "set": coordinator.number if coordinator is not None else None,
                    "diff_w": round(meter_w - set_w),
                    "diff_pct": round(abs(meter_w - set_w) / big * 100) if big else 0,
                }
                self.last_mismatch[key] = {"at": dt_util.utcnow().isoformat(timespec="seconds"), **entry}
                self._log_event("set_meter_mismatch", **entry)
                LOGGER.info("Set %s: its meter and its report differ by %s W for 10 minutes", entry["set"], entry["diff_w"])

    def _history_since(self, entity: str | None) -> str | None:
        """The first month of the counter in HA's long-term statistics (cached; fetched in the background)."""
        if not entity:
            return None
        cached = self._since.get(entity)
        if (cached is None or time.monotonic() - cached[0] > HISTORY_CACHE_S) and entity not in self._asking:
            self._asking.add(entity)
            self.hass.async_create_task(self._ask_history(entity), "zephyr: meter history")
        return cached[1] if cached else None

    async def _ask_history(self, entity: str) -> None:
        since: str | None = None
        try:
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                dt_util.utcnow() - timedelta(days=400),
                None,
                {entity},
                "month",
                None,
                {"change"},
            )
            first = next(iter(rows.get(entity) or []), None)
            if first is not None:
                begin = first.get("start")
                moment = begin if isinstance(begin, datetime) else dt_util.utc_from_timestamp(float(begin or 0))
                since = dt_util.as_local(moment).date().isoformat()
        except Exception:  # no recorder: no history to show
            LOGGER.debug("No statistics of a set meter counter", exc_info=True)
        finally:
            self._asking.discard(entity)
        self._since[entity] = (time.monotonic(), since)

    def view(self, key: str) -> dict[str, Any] | None:
        """``meter`` of a set in ``zephyr/sets``: the settings and ``check`` per field (None: no meter)."""
        cfg = self.configs.get(key)
        if cfg is None:
            return None
        check: dict[str, Any] = {}
        if cfg.has_power:
            read = {e: r for e in (cfg.power_entity, cfg.power_in_entity, cfg.power_out_entity) if e and (r := _reading(self.hass, e))}
            meter_w, issue = meter_power(cfg, read)
            watch = self.watches.get(key)
            check["power"] = power_check(meter_w, issue, self._set_power(key), watch.since if watch else None, time.monotonic())
        for field, entity in (("energy_in", cfg.energy_in_entity), ("energy_out", cfg.energy_out_entity)):
            if entity:
                issue = energy_issue(_reading(self.hass, entity))
                check[field] = {"ok": issue is None, "history_since": self._history_since(entity), "issue": issue}
        return {**cfg.as_data(), "check": check}

    async def _hourly(self, entities: set[str], start: datetime, end: datetime) -> dict[str, dict[datetime, dict[str, Any]]]:
        """Hourly statistics rows per entity, by the hour's start (UTC)."""
        try:
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                start,
                end,
                entities,
                "hour",
                {"energy": "kWh", "power": "W"},  # a meter in Wh or a power in kW reads right
                {"change", "mean"},
            )
        except Exception:
            LOGGER.debug("No hourly statistics for the set meters", exc_info=True)
            return {}
        out: dict[str, dict[datetime, dict[str, Any]]] = {}
        for entity, items in rows.items():
            for row in items:
                begin = row.get("start")
                moment = begin if isinstance(begin, datetime) else dt_util.utc_from_timestamp(float(begin or 0))
                out.setdefault(entity, {})[dt_util.as_utc(moment)] = dict(row)
        return out

    def _set_entity(self, key: str, suffix: str) -> str | None:
        from homeassistant.helpers import entity_registry as er

        coordinator = self.coordinators.get(key)
        if coordinator is None:
            return None
        return er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{coordinator.serial}_{suffix}")

    def _power_sensor(self, entity: str | None, hours: int) -> dict[str, Any]:
        """OPDRACHT-set1-vermogenssensor-uit §2/§4: why *RTE (set)* and standby are missing.
        ``power_sensor``: ``missing`` (no such entity), ``off`` (turned off), ``no_statistics``
        (on, but no hours yet) or ``ok``; ``power_hours``: hours with its mean this week."""
        from homeassistant.helpers import entity_registry as er

        item = er.async_get(self.hass).async_get(entity) if entity else None
        if item is None:
            state = "missing"
        elif item.disabled_by is not None:
            state = "off"
        else:
            state = "ok" if hours else "no_statistics"
        return {"power_sensor": state, "power_entity": entity, "power_hours": hours}

    async def async_week(self, start: datetime, end: datetime, since: Mapping[str, datetime | None] | None = None) -> dict[str, Any]:
        """OPDRACHT-ac-meter-per-set §C: per set the efficiency from its report and from its meter,
        and the stand-by; ``together`` over the sets with a meter. From HA's hourly statistics.
        ``since`` (the planner's rolling window): per set from when its hours count, and the window's
        rules (:func:`meter_window`) instead of the week's."""
        wanted: dict[str, tuple[str | None, str | None, str | None, str | None]] = {}
        for key in self.coordinators:
            cfg = self.configs.get(key)
            energy = (cfg.energy_in_entity, cfg.energy_out_entity) if cfg is not None and cfg.has_energy else (None, None)
            wanted[key] = (*energy, self._set_entity(key, "state_of_charge"), self._set_entity(key, "power"))
        entities = {e for row in wanted.values() for e in row if e}
        rows = await self._hourly(entities, start, end) if entities else {}
        tz = dt_util.get_default_time_zone()
        sets: dict[str, dict[str, Any]] = {}
        for key, (e_in, e_out, soc, power) in wanted.items():
            starts = sorted({moment for e in (e_in, e_out, soc, power) if e for moment in rows.get(e, {})})

            def value(entity: str | None, moment: datetime, field: str) -> float | None:
                row = rows.get(entity or "", {}).get(moment)
                raw = row.get(field) if row else None
                return None if raw is None else float(raw)

            hours = [
                MeterHour(
                    start=moment,
                    meter_in=value(e_in, moment, "change"),
                    meter_out=value(e_out, moment, "change"),
                    soc=value(soc, moment, "mean"),
                    set_w=value(power, moment, "mean"),
                )
                for moment in starts
            ]
            coordinator = self.coordinators[key]
            capacity = coordinator.snapshot().capacity_kwh or None
            if since is None:
                week = meter_week(hours, capacity, lambda m: m.astimezone(tz).date())
            else:
                begin = since.get(key)
                counted = [h for h in hours if begin is None or h.start >= begin]
                week = meter_window(counted, capacity, lambda m: m.astimezone(tz).date())
            sets[key] = {
                "id": key,
                "number": coordinator.number,
                "name": coordinator.name_own,
                "meter": key in self.configs,
                **week,
                **self._power_sensor(power, sum(1 for h in hours if h.set_w is not None)),
            }
        metered = [s for s in sets.values() if s["meter"]]
        return {
            "sets": sets,
            "together": meter_together(metered),
            "together_days": max((s["efficiency_meter_days"] or 0 for s in metered), default=0) or None,
            "meter_sets": len(metered),
        }

    def diagnostics(self) -> dict[str, Any]:
        """Per set number (B18: no entity names)."""
        out: dict[str, Any] = {}
        for key, cfg in self.configs.items():
            coordinator = self.coordinators.get(key)
            watch = self.watches.get(key)
            out[str(coordinator.number if coordinator is not None else key)] = {
                **cfg.diagnostics(),
                "meter_check": {
                    "mismatch_for_s": None if watch is None or watch.since is None else round(time.monotonic() - watch.since),
                    "last": self.last_mismatch.get(key),
                },
            }
        return out
