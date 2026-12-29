"""Websocket: events, savings, plan against reality, the Power screen and the house picture.

Split off from websocket_api.py without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import async_response, require_admin, websocket_command
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_TARIFF_ADVANCE_MONTH,
)
from .core.device_table import pack_info
from .core.devices import FLOORS as DEVICE_FLOORS
from .prices import price_state

if TYPE_CHECKING:
    from . import ZephyrConfigEntry
from .ws_common import _entry


def events_view(entry: ZephyrConfigEntry) -> dict[str, Any]:
    """Recent events and today's write counters for the screen Diagnose (SPEC-ui §4.5)."""
    from .core.events import events_from_log

    runtime = entry.runtime_data
    control = runtime.control
    assert control is not None
    now = time.monotonic()
    counts = control.engine.counters(now)
    sets = []
    for key, coordinator in sorted(runtime.coordinators.items(), key=lambda kv: kv[1].number):
        c = counts.get(key, {})
        writer = control.writers.get(key)
        w = writer.stats.snapshot(now) if writer is not None else {}
        sets.append(
            {
                "number": coordinator.number,
                "ram_24h": c.get("ram_24h", 0),
                "flash_24h": c.get("flash_24h", 0),
                # OPDRACHT-ui-relais-kolommen: what ZEPHYR sent, and what the set did (acStatus, else packState).
                "relay_commanded_24h": c.get("relay_commanded_24h", 0),
                "set_switches_24h": c.get("set_switches_24h"),
                "set_source": c.get("set_source"),
                # What the set reports (acStatus, else packState), kept to watch.
                "status_switches_24h": c.get("status_switches_24h"),
                "status_source": c.get("status_source"),
                "full_idle_24h": c.get("relay_full_idle_24h"),
                "failed_24h": w.get("failed_24h", 0),
                "last_error": w.get("last_error"),
                # OPDRACHT-apparaten-relais-naar-paneel §2: day totals, oldest first, with relay_by_cause.
                "days": _days(c),
            }
        )
    # In shadow mode the engine counts what it would send; nothing reaches the set.
    return {
        "entry_id": entry.entry_id,
        "shadow": control.shadow,
        "events": _with_set_events(events_from_log(control.log), runtime),
        "sets": sets,
        "profile": _profile(runtime.planner),
        "energy": runtime.energy.diagnostics() if runtime.energy is not None else None,
        "peaks": [{"day": day, **values} for day, values in sorted(control.peak_days.items())],
    }


def _with_set_events(events: list[dict[str, Any]], runtime: Any) -> list[dict[str, Any]]:
    """The log's events plus each set's ``max_limit`` (a maximum changed by another system;
    OPDRACHT-setgrens-gebeurtenis-diagnose), newest first, at most ``MAX_EVENTS``."""
    from datetime import UTC

    from .core.events import MAX_EVENTS

    now_mono, now_wall = time.monotonic(), time.time()
    extra = []
    for coordinator in runtime.coordinators.values():
        for at, kind, details in list(coordinator.events):
            if kind != "max_limit" or at is None:
                continue
            wall = datetime.fromtimestamp(now_wall - (now_mono - at), UTC).isoformat(timespec="seconds")
            extra.append(
                {
                    "time": wall,
                    "kind": "max_limit",
                    "set": coordinator.number,
                    "charge": details.get("charge"),
                    "deliver": details.get("deliver"),
                }
            )
    if not extra:
        return events

    def moment(event: dict[str, Any]) -> float:
        try:
            return datetime.fromisoformat(str(event.get("time"))).timestamp()
        except ValueError:
            return 0.0

    return sorted([*events, *extra], key=moment, reverse=True)[:MAX_EVENTS]


def _days(counts: Mapping[str, Any]) -> list[Any]:
    """The counters' day totals, oldest first, the last 7."""
    days = counts.get("days")
    return list(days)[-7:] if isinstance(days, list) else []


def _profile(planner: Any) -> dict[str, Any] | None:
    """The learned use per hour the planner works with (house, and the air conditioner apart; B41)."""
    from .core.load_profile import MIN_COUNT, WEEKEND, WORKDAY

    if planner is None:
        return None
    house, airco = planner.profile, planner.excluded_profile

    def day(kind: str) -> dict[str, Any]:
        return {
            "house": [round(v, 3) for v in house.values[kind]],
            "airco": [round(v, 3) for v in airco.values[kind]] if planner.excluded_entity else [],
            "counts": list(house.counts[kind]),
            "min_count": MIN_COUNT[kind],
        }

    return {
        "source": planner.profile_source,
        "hours": house.mean_count,
        "mean": round(house.mean, 3),
        "workday": day(WORKDAY),
        "weekend": day(WEEKEND),
    }


@websocket_command({vol.Required("type"): "zephyr/events"})
@callback
def ws_events(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """The last 100 events from the decision log and the counters of the last 24 hours."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], events_view(entry))


SAVINGS_DAYS = 30


def _backfill_price(costs: Any) -> str:
    """Price for the backfill: the price sensor only if HA keeps statistics of it (state_class), otherwise EnergyZero."""
    from .core.backfill import PRICE_ENERGYZERO
    from .prices import is_all_in, supplier_ahead

    if is_all_in(costs.price_entity) or supplier_ahead(costs.price_entity) is not None:
        return PRICE_ENERGYZERO  # its statistics are all-in prices, not the market
    state = price_state(costs.hass, costs.price_entity)
    return costs.price_entity if state is not None and state.attributes.get("state_class") else PRICE_ENERGYZERO


def _day_quarters(day: Any, today: Any) -> int:
    """The quarters of a local day (92, 96 or 100 around a change of daylight saving time); today:
    those that have passed (closed)."""
    from datetime import datetime as _dt
    from datetime import time as _time
    from datetime import timedelta as _td

    tz = dt_util.get_default_time_zone()
    start = _dt.combine(day, _time(), tz)
    end = _dt.combine(day + _td(days=1), _time(), tz)
    if day == today:
        end = min(end, dt_util.now(tz))
    seconds = (end.astimezone(dt_util.UTC) - start.astimezone(dt_util.UTC)).total_seconds()
    return max(0, int(seconds // 900))


def _tax_relief_view(costs: Any) -> dict[str, Any]:
    """Core 0.22: whether the supplier corrects the double energy tax today, and how it settles."""
    rates = costs.tariffs.tariffs_for(dt_util.now().date())
    return {
        "on": rates.battery_tax_relief is True,
        "status": rates.battery_tax_relief_status,
        "settlement": rates.battery_tax_relief_settlement,
    }


def _compare_view(costs: Any) -> dict[str, Any]:
    """#886: whether a fixed contract to compare with is set (the panel shows it only then), its
    source and, for CBS, the month in use today (OPDRACHT-vergelijk-vast-contract-cbs-standaard)."""
    tariffs = costs.tariffs
    mark = tariffs.compare_mark
    on = mark is not None
    source = tariffs.compare_source if on else None
    cbs = tariffs.compare_cbs(dt_util.now().date()) if source == "cbs" else None
    return {
        "on": on,
        "complete": costs.price_check.get("compare") == mark,
        "source": source,
        "month": None if cbs is None else cbs["month"],
        "provisional": None if cbs is None else cbs["provisional"],
    }


def savings_view(entry: ZephyrConfigEntry) -> dict[str, Any]:
    """What the battery saved: today, this week, month and year, and the last 30 days (cost log, B38)."""
    from datetime import timedelta as _td

    from .core.costs import Summary, summarize

    costs = entry.runtime_data.costs
    assert costs is not None
    today = dt_util.now().date()
    tariffs = costs.tariffs.tariffs_for(today)
    week_start = today - _td(days=today.weekday())

    def period(summary: Summary) -> dict[str, Any]:
        d = summary.as_dict()
        keys = ("cost", "cost_no_battery", "savings_battery", "savings_solar_via_battery", "savings_trade", "charge_kwh", "discharge_kwh")
        gaps = d["missing_quarters"] + d["quarters_without_price"]
        return {
            **{k: d[k] for k in keys},
            "days": summary.days,
            "quarters": d["quarters"],
            "incomplete_quarters": gaps,  # only what could not be filled: the amounts are too low
            "missing_quarters": gaps,
            "estimated_quarters": d["estimated_quarters"],
            "price_interpolated_quarters": d["price_interpolated_quarters"],
            # OPDRACHT-besparing-zon: null without a solar counter or without any quarter with solar.
            **{
                k: d[k] if d["includes_solar"] else None
                for k in (
                    "cost_no_solar",
                    "savings_solar",
                    "savings_total",
                    "solar_direct_value",
                    "solar_export_value",
                    "solar_bonus_value",
                    "solar_kwh",
                    "solar_direct_kwh",
                    "export_kwh",
                    "self_consumption",
                )
            },
            "includes_solar": d["includes_solar"],
            # Priced quarters without a solar value; the solar savings are over the others.
            "solar_quarters_missing": d["solar_quarters_missing"] if d["includes_solar"] else 0,
            # #886: the fixed contract to compare with; null without one. The difference is incl.
            # fixed costs: positive = the real contract was cheaper.
            **{
                k: d[k]
                for k in ("cost_compare", "cost_compare_incl_fixed", "fixed_compare", "compare_difference", "compare_quarters_missing")
            },
            "fixed": d["fixed"],
            "cost_incl_fixed": d["cost_incl_fixed"],
            # Core 0.22: the double energy tax the supplier pays back afterwards (null without the correction).
            "tax_relief_expected": d.get("tax_relief_expected"),
            "tax_relief_kwh": d.get("tax_relief_kwh"),
        }

    days: list[dict[str, Any]] = []
    stored = costs.days
    since = min(stored) if stored else None
    for i in range(SAVINGS_DAYS - 1, -1, -1):
        day = today - _td(days=i)
        key = day.isoformat()
        if since is None or key < since:
            continue
        totals = stored.get(key)
        expected = _day_quarters(day, today)
        if totals is None:
            days.append({"day": key, "savings_battery": None, "incomplete": True, "estimated_quarters": 0, "missing_quarters": expected})
            continue
        day_summary = Summary(days=1, totals=dict(totals))
        saved = day_summary.savings_battery
        solar_saved = day_summary.savings_solar
        gaps = bool(totals.get("incomplete") or totals.get("no_price"))
        # Today is still running; an earlier day with fewer than 92 quarters (the shortest day) misses some.
        short = day != today and totals.get("quarters", 0) < 92
        days.append(
            {
                "day": key,
                "savings_battery": None if saved is None else round(saved, 2),
                "savings_solar": None if solar_saved is None else round(solar_saved, 2),
                "compare_difference": None if (diff := day_summary.compare_difference) is None else round(diff, 2),
                "incomplete": gaps or short,
                "estimated": bool(totals.get("estimated")),
                "hourly": totals.get("source") is not None,
                # OPDRACHT-verbruik-per-apparaat-terugrekenen-en-dagstippen B: how many, so the panel
                # marks a day only from an hour on. Missing: without data or price, plus what the day
                # is short of its own length (92/96/100); today only the quarters that have passed.
                "estimated_quarters": int(totals.get("estimated") or 0),
                "missing_quarters": int(totals.get("incomplete") or 0)
                + int(totals.get("no_price") or 0)
                + max(0, expected - int(totals.get("quarters") or 0)),
            }
        )
    # OPDRACHT-besparing-gisteren: yesterday is a closed day in the log; fewer than 92 quarters (the
    # shortest day) means incomplete, as for the day bars. None before the first full day.
    yesterday = today - _td(days=1)
    y_totals = stored.get(yesterday.isoformat())
    y_period: dict[str, Any] | None = None
    if y_totals is not None:
        y_period = period(summarize(stored, yesterday, yesterday, costs.tariffs.tariffs_for(yesterday)))
        y_period["short"] = y_totals.get("quarters", 0) < 92
    from .payback_view import payback_view

    return {
        # OPDRACHT-terugverdientijd-accu-experimenteel: null unless switched on with a purchase price.
        "payback": payback_view(entry),
        # OPDRACHT-teller-dag-corrigeren §3: days whose solar cannot be right (a counter jump).
        "suspect_solar_days": costs.suspect_solar_days(),
        "periods": {
            "today": period(costs.summary("today")),
            "yesterday": y_period,
            "week": period(summarize(stored, week_start, today, tariffs)),
            "month": period(costs.summary("month")),
            "year": period(costs.summary("year")),
        },
        "days": days,
        "since": since,
        # #886: whether a fixed contract to compare with is set (the panel shows it only then).
        "compare": _compare_view(costs),
        "tax_relief": _tax_relief_view(costs),
        # OPDRACHT-verbruik-per-apparaat-kosten: use and costs per consumer (absent: no rows yet).
        **({"consumers": consumers} if (consumers := costs.consumer_costs.view(today)) is not None else {}),
        "measured_since": costs.measured_since,
        # OPDRACHT-voorlopige-prijzen: EnergyZero did not answer, interpolated prices stay.
        "prices_final": costs.prices_final,
        "backfilled_days": sum(1 for v in stored.values() if v.get("source") is not None),
        "can_backfill": bool(costs.import_counters and costs.export_counters),
        # One counter: as before; more counters: the list (the dialog picks one, so it stays empty).
        "defaults": {
            "solar_entity": costs.solar_entities[0] if len(costs.solar_entities) == 1 else None,
            "solar_entities": costs.solar_entities,
            "price_entity": _backfill_price(costs),
        },
        "saldering_until": tariffs.saldering_until.isoformat() if tariffs.saldering_until > today else None,
        "bill": _bill(entry, costs, today),
    }


def _bill(entry: ZephyrConfigEntry, costs: Any, today: Any) -> dict[str, Any]:
    """Expected bill of the month and the year so far (OPDRACHT-energierekening)."""
    from .core.bill import bill

    now = dt_util.now()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    advance = entry.options.get(CONF_TARIFF_ADVANCE_MONTH)
    tariffs = costs.tariffs.tariffs_for(today)
    out = bill(
        costs.days,
        today,
        (now - midnight).total_seconds() / 86400,
        costs.summary("month"),
        costs.summary("year"),
        tariffs.fixed_month,
        float(advance) if advance else None,
        _capacity(entry, today),
        None if (other := tariffs.compare_tariffs()) is None else other.fixed_month,
    )
    # The bonus of a supplier with a yearly cap is settled on the annual bill (core 0.14).
    out["solar_bonus_annual"] = tariffs.bonus_kwh_year is not None
    return out


def _capacity(entry: ZephyrConfigEntry, today: Any) -> dict[str, Any] | None:
    """The capacity tariff on the bill: only with Belgian tariffs in Flanders, whether peak
    shaving is on or not (the meter's peak counts anyway)."""
    from .core.peak import capacity_costs

    control = entry.runtime_data.control
    if control is None or not control.peak_possible:
        return None
    view = control.engine.peak_view(time.time())
    if view["month"]["month"] is None:
        return None
    return capacity_costs(view, control.peak_tariff()["eur_per_kw_month"], today.year)


@websocket_command({vol.Required("type"): "zephyr/solar_forecast"})
@callback
def ws_solar_forecast(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Diagnose → solar forecast: the forecast against ZEPHYR's correction and the production."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.solar is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], entry.runtime_data.solar.correction_view())


@websocket_command({vol.Required("type"): "zephyr/savings"})
@callback
def ws_savings(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Screen Besparing (M6 part 2)."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.costs is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], savings_view(entry))


@websocket_command({vol.Required("type"): "zephyr/plan_check", vol.Optional("days", default=14): vol.All(int, vol.Range(min=1, max=400))})
@callback
def ws_plan_check(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Plan against reality per day: the day-ahead plan next to what was measured (B38)."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.costs is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], entry.runtime_data.costs.plan_check(msg["days"]))


def _battery_label(entry: ZephyrConfigEntry) -> str | None:
    """ "SolarFlow 2400 Pro + 3 × AB3000L" per set, for the house picture (no serial numbers)."""
    labels: list[str] = []
    for coordinator in sorted(entry.runtime_data.coordinators.values(), key=lambda c: c.number):
        data = coordinator.data
        report = data.report if data is not None else None
        counts: dict[str, int] = {}
        if report is None:
            labels.append(coordinator.model_name)
            continue
        for pack in report.packs:
            info = pack_info(report.product, pack.pack_type, pack.serial)
            if info is None or info.name.startswith("Built-in"):
                continue
            counts[info.name] = counts.get(info.name, 0) + 1
        packs = " + ".join(f"{n} × {name}" for name, n in counts.items())
        name = coordinator.model_name
        labels.append(f"{name} + {packs}" if packs else name)
    return " · ".join(labels) or None


def stroom_view(entry: ZephyrConfigEntry) -> dict[str, Any]:
    """Screen Stroom: energy per route and airco today (closed quarters), and the zero score."""
    from .core import stroom

    runtime = entry.runtime_data
    start = dt_util.as_utc(dt_util.start_of_local_day())
    records = list(runtime.costs.records_since(start).values()) if runtime.costs is not None else []
    control = runtime.control
    today = stroom.routes(records)
    from .stroom_devices import known_today_kwh

    # OPDRACHT-airco-gemeten-verbruik: measured use and excluded part per air conditioner. Quarters
    # from before 0.8.219 have no measured use (their ``aircos_kwh`` was the excluded part): they
    # add to the excluded part only, and today is marked incomplete. No estimate afterwards.
    used: dict[str, float] = {}
    aside: dict[str, float] = {}
    complete = True
    single = runtime.control.aircos[0].id if runtime.control is not None and len(runtime.control.aircos) == 1 else None
    for record in records:
        new_style = "aircos_excluded_kwh" in record
        if not new_style and record.get("excluded_kwh") is not None:
            complete = False
            if single is not None and not record.get("aircos_kwh"):
                aside[single] = aside.get(single, 0.0) + float(record["excluded_kwh"] or 0.0)
        for key, kwh in (record.get("aircos_kwh") or {}).items():
            target = used if new_style else aside
            target[key] = target.get(key, 0.0) + float(kwh or 0.0)
        for key, kwh in (record.get("aircos_excluded_kwh") or {}).items():
            aside[key] = aside.get(key, 0.0) + float(kwh or 0.0)
    devices = runtime.house.view(used if records else None, aside if records else None, complete) if runtime.house is not None else []
    known = known_today_kwh(devices)
    return {
        "today": today,
        "devices": devices,
        "rest_today_kwh": round(max(0.0, today["house_kwh"] - known), 3) if devices else None,
        "battery_label": _battery_label(entry),
        "picture": runtime.house.picture_view() if runtime.house is not None and runtime.house.picture["custom"] else None,
        "house_style": runtime.house.picture["style"] if runtime.house is not None else "default",
        # OPDRACHT-accutypes-opslaan: the kind of each set in its label (auto / on / off).
        "battery_types": runtime.house.picture["battery_types"] if runtime.house is not None else "auto",
        # OPDRACHT-sets-panelen-dak-opslaan: the sets' panels on the shed or on the roof.
        "sets_solar": runtime.house.picture["sets_solar"] if runtime.house is not None else "shed",
        # OPDRACHT-schuur-zonder-panelen-backend: an inverter is chosen as *shed* (configuration, not power).
        "shed_solar": control is not None and any(e in control.solar_shed_entities for e in control.solar_power_entities),
        "zero": control.zero.view() if control is not None else None,
        "regulation": control.regulation.view(time.monotonic()) if control is not None else None,
        "live": control is not None and not control.shadow,
        "airco_set": control is not None and control.excluded is not None,
        "shadow_today": _shadow_today(control),
    }


def _shadow_today(control: Any) -> dict[str, Any] | None:
    """OPDRACHT-tweeling-soc-profiel §2.2: *ZEPHYR tegen huidige regeling, vandaag* (shadow mode,
    a calculation): import and export of both, and how much more ZEPHYR's twin left in the battery."""
    if control is None or not control.shadow:
        return None
    summary = control.engine.twin_summary()
    days = (summary or {}).get("days") or []
    if not days:
        return None
    today = days[-1]

    def kwh(key: str) -> float | None:
        value = today.get(key)
        return None if value is None else round(float(value) / 1000, 3)

    return {
        "day": today.get("day"),
        "import_kwh_current": kwh("import_wh_measured"),
        "import_kwh_zephyr": kwh("import_wh_zephyr"),
        "export_kwh_current": kwh("export_wh_measured"),
        "export_kwh_zephyr": kwh("export_wh_zephyr"),
        "content_diff_kwh": today.get("content_diff_kwh"),
        # OPEN 2.13: grid cost of both, ZEPHYR's corrected for what it left in the battery.
        "cost_eur_current": today.get("cost_eur_measured"),
        "cost_eur_zephyr": today.get("cost_eur_zephyr_corrected", today.get("cost_eur_zephyr")),
        "saving_eur": today.get("saving_eur"),
        "content_value_eur_kwh": today.get("content_value_eur_kwh"),
        "calculated": True,
    }


@websocket_command(
    {
        vol.Required("type"): "zephyr/house/layout",
        vol.Required("floors"): {str: vol.In(DEVICE_FLOORS)},
        vol.Optional("hidden", default=list): [str],
    }
)
@require_admin
@async_response
async def ws_house_layout(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Floor per consumer in the house picture, and which consumers are hidden (Instellingen → Huis in beeld)."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.house is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    await entry.runtime_data.house.async_set_layout(msg["floors"], msg["hidden"])
    connection.send_result(msg["id"], {"ok": True})


_POINT = vol.All([vol.Coerce(float)], vol.Length(min=2, max=2))


@websocket_command(
    {
        vol.Required("type"): "zephyr/house/picture",
        vol.Required("custom"): bool,
        vol.Optional("style"): vol.In(["default", "alt", "old", "schema"]),
        vol.Optional("items", default=dict): {str: {vol.Optional("box"): _POINT, vol.Optional("point"): _POINT}},
        vol.Optional("hidden", default=list): [str],
        vol.Optional("battery_types"): vol.In(["auto", "on", "off"]),
        vol.Optional("sets_solar"): vol.In(["shed", "roof", "none"]),
    }
)
@require_admin
@async_response
async def ws_house_picture(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Own picture on or off, and where each item's box and spot go (Instellingen → Apparaten)."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.house is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    await entry.runtime_data.house.async_set_picture(
        msg["custom"], msg["items"], msg["hidden"], msg.get("style"), msg.get("battery_types"), msg.get("sets_solar")
    )
    connection.send_result(msg["id"], entry.runtime_data.house.picture_view())


@websocket_command(
    {
        vol.Required("type"): "zephyr/house/picture/upload",
        vol.Required("data"): str,
        vol.Required("width"): vol.All(int, vol.Range(min=1, max=10000)),
        vol.Required("height"): vol.All(int, vol.Range(min=1, max=10000)),
    }
)
@require_admin
@async_response
async def ws_house_picture_upload(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Upload an own picture (base64; the panel scales it down first). It stays in this Home Assistant."""
    import base64
    import binascii

    entry = _entry(hass)
    if entry is None or entry.runtime_data.house is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    try:
        data = base64.b64decode(msg["data"], validate=True)
        await entry.runtime_data.house.async_set_picture_image(data, msg["width"], msg["height"])
    except (binascii.Error, ValueError) as err:
        connection.send_error(msg["id"], "invalid_picture", str(err))
        return
    connection.send_result(msg["id"], entry.runtime_data.house.picture_view())


@websocket_command({vol.Required("type"): "zephyr/house/picture/delete"})
@require_admin
@async_response
async def ws_house_picture_delete(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Remove the own picture; the default house returns."""
    entry = _entry(hass)
    if entry is None or entry.runtime_data.house is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    await entry.runtime_data.house.async_clear_picture()
    connection.send_result(msg["id"], entry.runtime_data.house.picture_view())


@websocket_command({vol.Required("type"): "zephyr/stroom"})
@callback
def ws_stroom(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Energy per route and how well the meter stayed at zero, today (screen Stroom)."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    connection.send_result(msg["id"], stroom_view(entry))


@websocket_command(
    {
        vol.Required("type"): "zephyr/savings/backfill",
        vol.Optional("clear", default=False): bool,
        vol.Optional("first"): str,
        vol.Optional("charge_entity"): str,
        vol.Optional("discharge_entity"): str,
        vol.Optional("solar_entity"): vol.Any(None, str, [str]),
        vol.Optional("price_entity"): vol.Any(None, str),
        vol.Optional("soc_entity"): vol.Any(None, str),
    }
)
@require_admin
@async_response
async def ws_savings_backfill(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Work out the savings before the cost log from hourly statistics (or remove that again)."""
    from datetime import date as _date

    entry = _entry(hass)
    if entry is None or entry.runtime_data.costs is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    costs = entry.runtime_data.costs
    if msg["clear"]:
        connection.send_result(msg["id"], {"ok": True, "removed": await costs.async_clear_backfill()})
        return
    if not (costs.import_counters and costs.export_counters):
        connection.send_result(msg["id"], {"ok": False, "error": "no_counters"})
        return
    try:
        first = _date.fromisoformat(msg.get("first", ""))
    except ValueError:
        connection.send_result(msg["id"], {"ok": False, "error": "bad_date"})
        return
    entities = {k: msg.get(k) for k in ("charge_entity", "discharge_entity", "solar_entity", "price_entity", "soc_entity")}
    if not entities["charge_entity"] or not entities["discharge_entity"]:
        connection.send_result(msg["id"], {"ok": False, "error": "no_battery_counters"})
        return
    flat = [x for v in entities.values() for x in (v if isinstance(v, list) else [v])]
    missing = [e for e in flat if e and e != "energyzero" and hass.states.get(e) is None]
    if missing:
        connection.send_result(msg["id"], {"ok": False, "error": "entity_missing", "entities": missing})
        return
    capacity = entry.runtime_data.totals().capacity_kwh
    result = await costs.async_backfill(
        first,
        entities["charge_entity"],
        entities["discharge_entity"],
        [entities["solar_entity"]] if isinstance(entities["solar_entity"], str) else list(entities["solar_entity"] or []),
        entities["price_entity"],
        entities["soc_entity"],
        capacity,
    )
    # TOETS-besparing bevinding 11: counters of another Zendure integration (Gielz) are the set's
    # AC exchange, its own PV included: summer days then count that PV as battery.
    from .foreign import _is_zendure

    warnings = []
    if any(_is_zendure(hass, e) for e in (entities["charge_entity"], entities["discharge_entity"]) if e):
        warnings.append("pv_in_battery_counters")
    connection.send_result(
        msg["id"], {"ok": True, **result, "warnings": warnings, "capped_by_soc": bool(entities["soc_entity"] and capacity)}
    )


@websocket_command({vol.Required("type"): "zephyr/savings/confirm_day", vol.Required("date"): str})
@require_admin
@async_response
async def ws_savings_confirm_day(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """*Klopt, niet meer melden* for a suspect solar day (OPDRACHT-teller-dag-corrigeren, vervolg)."""
    from datetime import date as _date

    entry = _entry(hass)
    if entry is None or entry.runtime_data.costs is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    try:
        day = _date.fromisoformat(msg["date"])
    except ValueError:
        connection.send_result(msg["id"], {"ok": False, "error": "bad_date"})
        return
    try:
        result = await entry.runtime_data.costs.async_confirm_day(day)
    except ValueError as err:
        connection.send_result(msg["id"], {"ok": False, "error": str(err)})
        return
    connection.send_result(msg["id"], {"ok": True, **result})


@websocket_command(
    {
        vol.Required("type"): "zephyr/savings/repair_day",
        vol.Required("date"): str,
        vol.Optional("counters", default="solar"): vol.In(("solar", "grid", "all")),
        vol.Optional("mode", default="statistics"): vol.In(("statistics", "estimate")),
    }
)
@require_admin
@async_response
async def ws_savings_repair_day(hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]) -> None:
    """Rebuild one day of the cost log (OPDRACHT-teller-dag-corrigeren); the panel asks first."""
    from datetime import date as _date

    entry = _entry(hass)
    if entry is None or entry.runtime_data.costs is None:
        connection.send_error(msg["id"], "not_loaded", "ZEPHYR is not loaded")
        return
    try:
        day = _date.fromisoformat(msg["date"])
    except ValueError:
        connection.send_result(msg["id"], {"ok": False, "error": "bad_date"})
        return
    try:
        result = await entry.runtime_data.costs.async_repair_day(day, msg["counters"], msg["mode"])
    except ValueError as err:
        connection.send_result(msg["id"], {"ok": False, "error": str(err)})
        return
    connection.send_result(msg["id"], {"ok": True, **result})
