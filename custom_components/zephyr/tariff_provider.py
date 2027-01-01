"""Which tariffs the cost log, the planner and curtailing use (B28, P4).

* The central tariff table of ``energieprijzen-nl-be`` (format 2) with its vendored core
  (``core/vendor/energieprijzen_core``) for the all-in rules.
* Once a day ZEPHYR reads ``meta.json``. Only when its sha256 differs from the last good table
  does it fetch ``tariffs.json``, checks the sha256 and the structure, and keeps it as the last
  good table. Order: fetched → last good → the copy shipped with this version (``data/tariffs.json``).
* Supplier ``own``: only the user's margins (the core's ``custom``), tax and VAT from the table.
  With a supplier every margin field the user fills in wins over the table (P4 §6), excl. VAT.
* A margin the supplier does not publish (``markup_export``) raises a repair (P4 §7); so does a
  supplier without a published import margin (``markup_import``) until the user fills it in.
* Supplier ``fixed``: a fixed or variable contract (V18) with the user's amounts per kWh.
* A table that needs a newer core (``min_core``) raises a repair; ZEPHYR keeps the last good table.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import aiohttp
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    COMPARE_CBS,
    COMPARE_OFF,
    COMPARE_OWN,
    CONF_COMPARE_FIXED_FEED_IN,
    CONF_COMPARE_FIXED_FEED_IN_COST,
    CONF_COMPARE_FIXED_MONTH,
    CONF_COMPARE_FIXED_SOURCE,
    CONF_COMPARE_FIXED_SUPPLY,
    CONF_COMPARE_FIXED_SUPPLY_OFFPEAK,
    CONF_PLAN_ALLOW_EXPORT,
    CONF_TARIFF_BATTERY_TAX_RELIEF,
    CONF_TARIFF_CERTIFICATES,
    CONF_TARIFF_CONTRACT_START,
    CONF_TARIFF_COUNTRY,
    CONF_TARIFF_FACTOR,
    CONF_TARIFF_FACTOR_EXPORT,
    CONF_TARIFF_FIXED_FEED_IN,
    CONF_TARIFF_FIXED_FEED_IN_COST,
    CONF_TARIFF_FIXED_IMPORT,
    CONF_TARIFF_FIXED_MONTH,
    CONF_TARIFF_FIXED_PER_DAY,
    CONF_TARIFF_FIXED_SUPPLY,
    CONF_TARIFF_FIXED_SUPPLY_OFFPEAK,
    CONF_TARIFF_GRID_AREA,
    CONF_TARIFF_MARKUP_EXPORT,
    CONF_TARIFF_MARKUP_EXPORT_IN_SALDO,
    CONF_TARIFF_MARKUP_IMPORT,
    CONF_TARIFF_OFFPEAK_FROM,
    CONF_TARIFF_OFFPEAK_HOLIDAYS,
    CONF_TARIFF_OPTIONS,
    CONF_TARIFF_SOLAR_BONUS,
    CONF_TARIFF_SUPPLIER,
    CONF_TARIFF_WORKDAY_ENTITY,
    DOMAIN,
    LOGGER,
    TARIFF_FIXED,
    TARIFF_OWN,
)
from .core.costs import Tariffs
from .core.tariff_table import CUSTOM, TariffTable, parse_table
from .core.vendor.energieprijzen_core import __version__ as CORE_VERSION
from .core.vendor.energieprijzen_core.pricing import country_rates
from .core.vendor.energieprijzen_core.tariff_table import choose_table

BASE_URL: Final = "https://cardinal808.github.io/energieprijzen-nl-be/v2/"
"""The stable channel: never asks a newer core than the last stable ZEPHYR (VERZOEK-zephyr-twee-kanalen)."""
NEXT_URL: Final = BASE_URL + "next/"
"""The channel for betas: the newest core; a beta falls back on the stable one when it is not reachable."""
META_URL: Final = BASE_URL + "meta.json"
TABLE_URL: Final = BASE_URL + "tariffs.json"
CHANNEL_STABLE: Final = "stable"
CHANNEL_NEXT: Final = "next"
REPO: Final = "cardinal808/zephyr"
"""To find ZEPHYR's own update entity (HACS): its release URL names the repository."""


def is_prerelease(version: str) -> bool:
    """A beta or other pre-release version (``2026.12.3b1``, ``…rc1``, ``…dev0``)."""
    return re.search(r"\d(a|b|rc|dev)\d*$", version.strip().lower()) is not None


async def async_own_version(hass: HomeAssistant) -> str:
    """This ZEPHYR's version from its manifest ("" when unknown)."""
    try:
        from homeassistant.loader import async_get_integration

        return str((await async_get_integration(hass, DOMAIN)).version or "")
    except Exception:
        return ""


def channel_urls(channel: str) -> list[tuple[str, str, str]]:
    """The (channel, meta URL, table URL) to try, in order: a beta reads ``next`` and then stable."""
    stable = (CHANNEL_STABLE, META_URL, TABLE_URL)
    if channel == CHANNEL_NEXT:
        return [(CHANNEL_NEXT, NEXT_URL + "meta.json", NEXT_URL + "tariffs.json"), stable]
    return [stable]


FORMAT: Final = 2
SHIPPED = Path(__file__).parent / "data" / "tariffs.json"
CHECK_EVERY = timedelta(days=1)
WORKDAY_EVERY: Final = timedelta(hours=1)
WORKDAY_DAYS: Final = 9
"""Days asked of the Workday sensor: today and the 8 the plan can see."""
WORKDAY_KEEP_DAYS: Final = 400
FIRST_FETCH_DELAY = 60.0
"""s after startup before the first check (startup stays fast)."""
STORAGE_VERSION = 1
ISSUE_MISSING: Final = "tariff_value_missing"
# The repair names the missing values as the Tariffs settings do, not by their field name.
MISSING_LABELS: Final[dict[str, dict[str, str]]] = {
    "nl": {
        "markup_import": "inkoopvergoeding",
        "markup_export": "opslag teruglevering",
        "markup_export_in_saldo": "opslag teruglevering binnen saldering",
        "supply": "leveringstarief",
        "supply_offpeak": "leveringstarief daluren",
        "feed_in": "terugleververgoeding",
    },
    "en": {
        "markup_import": "import margin",
        "markup_export": "export margin",
        "markup_export_in_saldo": "export margin within net metering",
        "supply": "supply rate",
        "supply_offpeak": "off-peak supply rate",
        "feed_in": "feed-in rate",
    },
}


def missing_text(missing: tuple[str, ...], language: str) -> str:
    """The missing values in words, in Home Assistant's language (repairs follow it)."""
    labels = MISSING_LABELS["nl" if language.split("-")[0] == "nl" else "en"]
    return ", ".join(labels.get(m, m.replace("_", " ")) for m in missing)


ISSUE_COUNTRY: Final = "tariff_country_unsupported"
"""A contract ZEPHYR has no Belgian rules for yet (a fixed contract in Belgium)."""
ISSUE_GRID_AREA: Final = "tariff_grid_area_missing"
ISSUE_BE_VALUES: Final = "tariff_supplier_values_missing"
"""A Belgian supplier without amounts in the table yet (P5b-2): no prices until then."""
ISSUE_CERTIFICATES: Final = "tariff_certificates_missing"
"""Core 0.13: the supplier's certificates contribution is unknown: the import price is a bit low."""
ISSUE_FIXED_FEE: Final = "tariff_fixed_fee_missing"
"""Core 0.13: the supplier's fixed fee is unknown: the fixed costs per month only have data management."""
"""Core 0.12: Belgian prices need the grid area."""
ISSUE_CORE: Final = "tariff_table_needs_core"
ISSUE_CONTRACT_START: Final = "tariff_contract_start_missing"
"""Core 0.14: the solar bonus has a cap per delivery year, and the contract start is not filled in."""
BONUS_USED_TTL_S: Final = 900.0
ISSUE_BONUS_HOUSEHOLD: Final = "tariff_bonus_battery_household"
PER_CUSTOMER_FIELDS: Final = ("markup_import", "markup_export")
"""Core 0.25: the fields a table may mark ``per_customer``; one notice each."""


def issue_per_customer(field: str) -> str:
    return f"tariff_per_customer_{field}"


ISSUE_OPTION_GONE: Final = "tariff_option_unavailable"
"""Core 0.16: an option the user turned on that the supplier no longer offers: prices without it."""
"""Core 0.15: the supplier gives no solar bonus to a household with a home battery."""


def _cap_text(status: Mapping[str, Any]) -> str:
    """The yearly cap as the repair names it: kWh, or euros (core 0.15)."""
    if status.get("kwh_year") is not None:
        return f"{status['kwh_year']:.0f} kWh"
    return f"€ {status['eur_year']:.0f}"


FIXED_KEYS: Final = {
    "supply": CONF_TARIFF_FIXED_SUPPLY,
    "supply_offpeak": CONF_TARIFF_FIXED_SUPPLY_OFFPEAK,
    "feed_in": CONF_TARIFF_FIXED_FEED_IN,
    "feed_in_cost": CONF_TARIFF_FIXED_FEED_IN_COST,
}


def _amount(value: Any) -> float | None:
    return None if value is None or value == "" else float(value)


COMPARE_KEYS: Final = {
    "supply": CONF_COMPARE_FIXED_SUPPLY,
    "supply_offpeak": CONF_COMPARE_FIXED_SUPPLY_OFFPEAK,
    "feed_in": CONF_COMPARE_FIXED_FEED_IN,
    "feed_in_cost": CONF_COMPARE_FIXED_FEED_IN_COST,
}
"""#886: the fixed contract to compare with, in the same form as ``FIXED_KEYS``."""


def compare_source(options: Mapping[str, Any]) -> str:
    """The comparison's source: as chosen; without a choice ``own`` when a supply rate was filled in
    before the choice existed, else ``cbs`` (the default)."""
    chosen = options.get(CONF_COMPARE_FIXED_SOURCE)
    if chosen in (COMPARE_CBS, COMPARE_OWN, COMPARE_OFF):
        return str(chosen)
    return COMPARE_OWN if _amount(options.get(CONF_COMPARE_FIXED_SUPPLY)) is not None else COMPARE_CBS


def fixed_values(options: Mapping[str, Any], keys: Mapping[str, str] = FIXED_KEYS) -> dict[str, float | None]:
    """The amounts of a fixed contract as entered (incl. VAT, the feed-in as received); absent = None."""
    out: dict[str, float | None] = {}
    for name, key in keys.items():
        value = options.get(key)
        out[name] = None if value is None or value == "" else float(value)
    return out


NO_FEED_IN: Final = "zonder_teruglevering"
"""Core 0.16 option id for a connection without feed-in (ANWB from 2027; any supplier later)."""
FEED_IN_DAYS: Final = 30
FEED_IN_MIN_DAYS: Final = 14
FEED_IN_KWH: Final = 1.0


USER_KEYS: Final = {
    "markup_import": CONF_TARIFF_MARKUP_IMPORT,
    "markup_export": CONF_TARIFF_MARKUP_EXPORT,
    "markup_export_in_saldo": CONF_TARIFF_MARKUP_EXPORT_IN_SALDO,
    "certificates_kwh": CONF_TARIFF_CERTIFICATES,
    "factor": CONF_TARIFF_FACTOR,
    "factor_export": CONF_TARIFF_FACTOR_EXPORT,
    "fixed_per_day": CONF_TARIFF_FIXED_PER_DAY,
}


def user_values(options: Mapping[str, Any]) -> dict[str, float]:
    """The margins the user filled in (€/kWh excl. VAT); absent = the table's value."""
    out: dict[str, float] = {}
    for name, key in USER_KEYS.items():
        value = options.get(key)
        if value is not None and value != "":
            out[name] = float(value)
    if options.get(CONF_TARIFF_FIXED_IMPORT) and options.get(CONF_TARIFF_COUNTRY) == "BE":
        # A fixed price for use: no Belpex in it; the price per kWh is the import margin.
        out["factor"] = 0.0
        # The injection stays on Belpex: without a factor of its own the core would take the use
        # factor (0) and pay only the margin.
        out.setdefault("factor_export", 1.0)
    return out


def load_shipped() -> dict[str, Any] | None:
    """The table shipped with this version (blocking: call in the executor)."""
    try:
        data: dict[str, Any] = json.loads(SHIPPED.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        LOGGER.error("Shipped tariff table cannot be read: %s", err)
        return None
    return data


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


class TariffProvider:
    def __init__(self, hass: HomeAssistant, entry_id: str, options: Mapping[str, Any]) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.supplier: str = self._supplier(options)
        self.user = user_values(options)
        self._auto: tuple[str, ...] = ()
        self.export_days: Callable[[int], tuple[int, float]] = lambda _days: (0, 0.0)
        """(days measured, kWh exported) over the last days (the cost log), for ``feeds_in``."""
        self.fixed = fixed_values(options)
        self.offpeak_from = int(options.get(CONF_TARIFF_OFFPEAK_FROM) or 23)
        self.fixed_month = float(options.get(CONF_TARIFF_FIXED_MONTH) or 0.0)
        self.compare = fixed_values(options, COMPARE_KEYS)
        self.compare_month = _amount(options.get(CONF_COMPARE_FIXED_MONTH))
        self.compare_source = compare_source(options)
        relief = options.get(CONF_TARIFF_BATTERY_TAX_RELIEF)
        self.battery_tax_relief: bool | None = True if relief == "yes" else False if relief == "no" else None
        self.options: Mapping[str, Any] = dict(options)
        self.holidays: str = str(options.get(CONF_TARIFF_OFFPEAK_HOLIDAYS) or "off")
        self.workday_entity: str | None = options.get(CONF_TARIFF_WORKDAY_ENTITY) or None
        self._days_off: set[date] = set()
        """Days the Workday sensor called no workday (asked ahead; kept for the costs of past days)."""
        self.workday_error: str | None = None
        self.grid_area: str | None = options.get(CONF_TARIFF_GRID_AREA) or None
        self.ignored_own: list[str] = []
        self._warned: set[str] = set()
        """``supplier:field`` already told once that the own amount does not count (kept in the store)."""
        self._stored: dict[str, Any] = {}
        """Own margins kept in the options that do not count with the chosen supplier (the table has them)."""
        self.needs_core: str | None = None
        self.version: str = ""
        """This ZEPHYR's version (from its manifest), for the channel and the update check."""
        self.channel: str = CHANNEL_STABLE
        self.fetched_channel: str | None = None
        """The channel the table in use came from (a beta may fall back on stable)."""
        self._core_warned: date | None = None
        """Set when the downloaded table needs a newer core (``min_core``): a repair asks to update."""
        self.table: TariffTable | None = None
        self.table_listeners: list[Callable[[], None]] = []
        """Called when another table is taken in (OPDRACHT-vergelijk-vast-contract-cbs-standaard)."""
        self.origin: str | None = None
        """"downloaded", "last_good" or "bundled"."""
        self.rejected: tuple[str, ...] = ()
        self.last_good: dict[str, Any] | None = None
        self.last_good_sha: str | None = None
        self.meta: dict[str, Any] | None = None
        self.checked_at: datetime | None = None
        self.last_error: str | None = None
        self._shipped: dict[str, Any] | None = None
        self._cache: dict[date, Tariffs] = {}
        self.contract_start: date | None = _date(options.get(CONF_TARIFF_CONTRACT_START))
        self.export_since: Callable[[date], float] | None = None
        """Core 0.14: export (kWh) from the grid meter since a day, through today (set by the setup)."""
        self._used: tuple[date, float, float] | None = None
        """(count from, at, kWh): the export counted towards the bonus cap, cached for a quarter."""
        self.bonus_since: Callable[[date], float] | None = None
        """Core 0.15: the bonus received (€) since a day, through today (set by the setup)."""
        self._used_eur: tuple[date, float, float] | None = None
        # Own key for the format-2 table: the old store (format 1) would need a migration that HA
        # cannot do without code, and that stopped ZEPHYR from loading in 0.8.146 (0.8.148).
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.tariff_table_v2")
        self._old_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry_id}.tariff_table")

    def _supplier(self, options: Mapping[str, Any]) -> str:
        """The chosen supplier; none or own tariffs with a supplier's price sensor (Tibber …):
        that supplier (OPDRACHT-prijsbron-all-in-dubbel, new decision §4)."""
        chosen = options.get(CONF_TARIFF_SUPPLIER) or TARIFF_OWN
        self.from_sensor = False
        if chosen != TARIFF_OWN:
            return str(chosen)
        from .const import CONF_PRICE_ENTITY
        from .price_sources import table_supplier

        own = table_supplier(self.hass, options.get(CONF_PRICE_ENTITY))
        if own is None:
            return TARIFF_OWN
        self.from_sensor = True
        return own

    def supplier_options(self) -> tuple[str, ...]:
        """Core 0.16: the options the user turned on (an option the supplier does not offer is
        skipped by the core). Never chosen: the automatic ones (``auto_options``)."""
        raw = self.options.get(CONF_TARIFF_OPTIONS) if isinstance(self.options, Mapping) else None
        return tuple(str(o) for o in raw) if isinstance(raw, list) else self.auto_options()

    def auto_options(self) -> tuple[str, ...]:
        """VERZOEK-zephyr-optie-zonder-teruglevering (29-12): options on by themselves while the
        user never chose: ``zonder_teruglevering`` when the connection measurably feeds nothing in
        (by the option's id, for every supplier). The user's own choice always wins."""
        auto = (NO_FEED_IN,) if self.feeds_in() is False else ()
        if auto != self._auto:
            self._auto = auto
            self._cache.clear()
        return auto

    def feeds_in(self) -> bool | None:
        """Export allowed in the plan, or exported over ``FEED_IN_DAYS`` days: True; nothing
        exported with at least ``FEED_IN_MIN_DAYS`` days measured: False; else None (unknown)."""
        if isinstance(self.options, Mapping) and self.options.get(CONF_PLAN_ALLOW_EXPORT):
            return True
        days, kwh = self.export_days(FEED_IN_DAYS)
        if kwh >= FEED_IN_KWH:
            return True
        return False if days >= FEED_IN_MIN_DAYS else None

    def options_view(self) -> dict[str, Any]:
        """For the panel: what the chosen supplier offers today, what is turned on, which of those
        are on by themselves (``auto``), and the import margin that applies today with them."""
        today = dt_util.now().date()
        available = self.table.options(self.core_supplier, today) if self.table is not None else []
        on = [o for o in self.supplier_options() if any(a["id"] == o for a in available)]
        raw = self.options.get(CONF_TARIFF_OPTIONS) if isinstance(self.options, Mapping) else None
        tariffs = self.tariffs_for(today) if self.table is not None else None
        return {
            "available": available,
            "on": on,
            "auto": [] if isinstance(raw, list) else [o for o in on if o in self.auto_options()],
            "markup_import": None if tariffs is None or tariffs.source == "fallback" else round(tariffs.markup_import, 5),
        }

    @property
    def core_supplier(self) -> str:
        return CUSTOM if self.supplier == TARIFF_OWN else self.supplier

    def apply_options(self, options: Mapping[str, Any]) -> None:
        """Supplier or margins changed without a reload (UI-7)."""
        self.supplier = self._supplier(options)
        self.user = user_values(options)
        self.fixed = fixed_values(options)
        self.offpeak_from = int(options.get(CONF_TARIFF_OFFPEAK_FROM) or 23)
        self.fixed_month = float(options.get(CONF_TARIFF_FIXED_MONTH) or 0.0)
        self.compare = fixed_values(options, COMPARE_KEYS)
        self.compare_month = _amount(options.get(CONF_COMPARE_FIXED_MONTH))
        self.compare_source = compare_source(options)
        relief = options.get(CONF_TARIFF_BATTERY_TAX_RELIEF)
        self.battery_tax_relief = True if relief == "yes" else False if relief == "no" else None
        self.options = dict(options)
        holidays = str(options.get(CONF_TARIFF_OFFPEAK_HOLIDAYS) or "off")
        workday = options.get(CONF_TARIFF_WORKDAY_ENTITY) or None
        if (holidays, workday) != (self.holidays, self.workday_entity):
            self.holidays, self.workday_entity = holidays, workday
            self._days_off.clear()
            self.hass.async_create_background_task(self.async_refresh_days_off(), "zephyr: ask the workday sensor")
        self.grid_area = options.get(CONF_TARIFF_GRID_AREA) or None
        self.contract_start = _date(options.get(CONF_TARIFF_CONTRACT_START))
        self._used = None
        self._used_eur = None
        self._cache.clear()
        self._update_issue()

    def _choose(self, downloaded: dict[str, Any] | None) -> str:
        if self._shipped is None:
            raise RuntimeError("no shipped tariff table")
        choice = choose_table(downloaded, self.last_good, self._shipped, schema=False)
        self.table, self.origin, self.rejected = parse_table(choice.table), choice.origin, choice.rejected
        if downloaded is not None:
            self.needs_core = choice.needs_core
            self._update_core_issue()
        for reason in choice.rejected:
            LOGGER.info("Tariff table not used: %s", reason)
        self._cache.clear()
        for listener in list(self.table_listeners):
            listener()  # e.g. a new CBS month: the comparison again
        return choice.origin

    async def async_start(self) -> Callable[[], None]:
        self._shipped = await self.hass.async_add_executor_job(load_shipped)
        self.version = await async_own_version(self.hass)
        self.channel = CHANNEL_NEXT if is_prerelease(self.version) else CHANNEL_STABLE
        await self._old_store.async_remove()  # the format-1 table of before P4
        try:
            stored = await self._store.async_load() or {}
        except Exception as err:  # a broken store must never block the start
            LOGGER.warning("Stored tariff table ignored: %s", err)
            stored = {}
        if stored.get("table") is not None and stored.get("channel", CHANNEL_STABLE) != CHANNEL_STABLE and self.channel == CHANNEL_STABLE:
            # Back from a beta to a stable release: no table of the next channel (it may ask a newer core).
            LOGGER.info("Tariff table of the beta channel not used by a stable release")
            stored = {k: v for k, v in stored.items() if k not in ("table", "sha256", "meta", "channel")}
        self._stored = dict(stored)
        self._warned = {str(x) for x in stored.get("warned_own") or []}
        self.last_good = stored.get("table")
        self.last_good_sha = stored.get("sha256")
        self.meta = stored.get("meta")
        self.fetched_channel = stored.get("channel", CHANNEL_STABLE) if self.last_good is not None else None
        if self._shipped is not None:
            self._choose(None)
        self._update_issue()
        unsubs: list[Callable[[], None]] = [
            async_track_time_interval(self.hass, self._on_day, CHECK_EVERY),
            async_call_later(self.hass, FIRST_FETCH_DELAY, self._on_day),
            async_track_time_interval(self.hass, self._on_hour, WORKDAY_EVERY),
        ]
        await self.async_refresh_days_off()

        def stop() -> None:
            for unsub in unsubs:
                unsub()

        return stop

    def offpeak_days(self, day: date) -> tuple[str, ...]:
        """Days (ISO) off-peak all day besides the weekend, around ``day`` (fixed contract)."""
        if self.holidays == "holidays_nl":
            from .core.holidays import nl_holidays

            days = nl_holidays(day.year) | nl_holidays(day.year + 1)
        elif self.holidays == "workday":
            days = frozenset(self._days_off)
        else:
            return ()
        return tuple(sorted(d.isoformat() for d in days))

    @callback
    def _on_hour(self, _now: datetime) -> None:
        self.hass.async_create_background_task(self.async_refresh_days_off(), "zephyr: ask the workday sensor")

    async def async_refresh_days_off(self) -> None:
        """Ask the Workday sensor (action ``workday.check_date``) about today and the days ahead the
        plan sees; days it calls no workday count as off-peak all day."""
        if self.holidays != "workday" or not self.workday_entity or self.supplier != TARIFF_FIXED:
            return
        today = dt_util.now().date()
        found: set[date] = set()
        try:
            for ahead in range(WORKDAY_DAYS):
                day = today + timedelta(days=ahead)
                response = await self.hass.services.async_call(
                    "workday",
                    "check_date",
                    {"entity_id": self.workday_entity, "check_date": day.isoformat()},
                    blocking=True,
                    return_response=True,
                )
                answer = (response or {}).get(self.workday_entity) if isinstance(response, Mapping) else None
                if isinstance(answer, Mapping) and answer.get("workday") is False:
                    found.add(day)
        except Exception as err:  # the Workday integration gone or not loaded: keep what was known
            if self.workday_error != str(err):
                LOGGER.warning("Workday sensor %s could not be asked: %s", self.workday_entity, err)
            self.workday_error = str(err)
            return
        self.workday_error = None
        known = {d for d in self._days_off if d < today} | found
        if known != self._days_off:
            self._days_off = {d for d in known if d >= today - timedelta(days=WORKDAY_KEEP_DAYS)}
            self._cache.clear()

    @callback
    def _on_day(self, _now: datetime) -> None:
        self._update_issue()
        self._update_core_issue()  # an update offered since (HACS checks on its own schedule)
        self.hass.async_create_background_task(self.async_fetch(), "zephyr: check tariff table")

    async def async_fetch(self) -> bool:
        """Read meta.json; fetch the table only when it changed. False when that fails (reason in the diagnostics)."""
        session = async_get_clientsession(self.hass)
        self.checked_at = dt_util.utcnow()
        errors: list[str] = []
        for channel, meta_url, table_url in channel_urls(self.channel):
            try:
                async with session.get(meta_url, timeout=aiohttp.ClientTimeout(total=20)) as response:
                    response.raise_for_status()
                    meta = json.loads(await response.text())
                if meta.get("format") != FORMAT:
                    raise ValueError(f"format {meta.get('format')!r}, expected {FORMAT}")
                sha = str(meta.get("sha256") or "")
                if sha and sha == self.last_good_sha:
                    self.meta, self.last_error = meta, None
                    if self.origin != "last_good" and self.last_good is not None:
                        self._choose(None)
                    return True
                async with session.get(table_url, timeout=aiohttp.ClientTimeout(total=20)) as response:
                    response.raise_for_status()
                    body = await response.read()
                if hashlib.sha256(body).hexdigest() != sha:
                    raise ValueError("sha256 of tariffs.json differs from meta.json")
                data = json.loads(body)
                break
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                errors.append(f"{channel}: {type(err).__name__}: {err}")
        else:
            self.last_error = "; ".join(errors)
            LOGGER.info("Tariff table not fetched: %s", self.last_error)
            return False
        if self._choose(data) != "downloaded":
            self.last_error = self.rejected[0] if self.rejected else "not used"
            return False
        self.last_good, self.last_good_sha, self.meta, self.last_error = data, sha, meta, None
        self.fetched_channel = channel
        self._stored = {
            "table": data,
            "sha256": sha,
            "meta": meta,
            "channel": channel,
            "fetched_at": dt_util.utcnow().isoformat(),
            "warned_own": sorted(self._warned),
        }
        await self._store.async_save(self._stored)
        self._update_issue()
        return True

    def tariffs_for(self, day: date) -> Tariffs:
        """The tariffs that apply on ``day``: the chosen supplier (or own margins) with the user's values."""
        cached = self._cache.get(day)
        if cached is not None:
            return self._with_bonus_used(cached, day)
        tariffs: Tariffs | None = None
        if self.table is not None and self.supplier == TARIFF_FIXED and self.country() == "BE":
            # A fixed contract with Belgian rules is not in the core yet: no prices, a note.
            tariffs = Tariffs(fixed_month=self.fixed_month, source="fallback", missing=("country",), country="BE")
        elif self.table is not None and self.supplier == TARIFF_FIXED:
            tariffs = self.table.fixed_tariffs(day, self.fixed, self.offpeak_from, self.fixed_month, self.offpeak_days(day))
            if tariffs is None:
                tariffs = Tariffs(fixed_month=self.fixed_month, source="fallback", missing=("supply",))
        elif self.table is not None:
            user = self._user_for(day)
            belgium = self.country() == "BE"
            if self.supplier == TARIFF_OWN:
                user.setdefault("markup_import", 0.0)
                user.setdefault("markup_export", 0.0)
                if belgium:
                    user.setdefault("factor", 1.0)
            tariffs = self.table.tariffs(
                self.core_supplier,
                day,
                user,
                self.fixed_month,
                self.grid_area,
                "BE" if belgium else None,
                self.supplier_options(),
                battery_tax_relief=self.battery_tax_relief,
            )
            if tariffs is None and (belgium or self.table.supplier_country(self.core_supplier) == "BE"):
                # Core 0.12: Belgian rules need the grid area, the factor and the import margin.
                field = self.table.be_missing(self.core_supplier, day, user, self.grid_area) or "grid_area"
                if field == "contract:dynamic":
                    field = "country"  # core 0.17: a variable contract only; no Belgian rules for it yet
                if field in ("factor", "markup_import") and self.supplier != TARIFF_OWN:
                    field = "supplier_values"  # the table has no amounts for this supplier yet (P5b-2)
                tariffs = Tariffs(fixed_month=self.fixed_month, source="fallback", missing=(field,), country="BE")
            elif tariffs is None:
                # The supplier publishes no import margin and the user has not filled it in (core 0.10:
                # 14 suppliers). OPDRACHT-ui-opslag-niet-gepubliceerd §4: keep the supplier's rules (a
                # solar bonus, billing per hour) with the margin at 0 until it is filled in, and ask for it.
                retry = self.table.tariffs(
                    self.core_supplier, day, {**user, "markup_import": 0.0}, self.fixed_month, self.grid_area, None, self.supplier_options()
                )
                if retry is not None:
                    tariffs = replace(retry, missing=tuple(dict.fromkeys((*retry.missing, "markup_import"))))
                else:
                    tariffs = Tariffs(fixed_month=self.fixed_month, source="fallback", missing=("markup_import",))
        if tariffs is None:
            tariffs = Tariffs(fixed_month=self.fixed_month, source="fallback")
        tariffs = self._with_compare(tariffs, day)
        if len(self._cache) > 40:
            self._cache.clear()
        own_bonus = self.options.get(CONF_TARIFF_SOLAR_BONUS) if isinstance(self.options, Mapping) else None
        if own_bonus not in (None, "") and tariffs.solar_bonus > 0 and self.supplier not in (TARIFF_OWN, TARIFF_FIXED):
            # The bill's percentage instead of the table's (Frank: "about 15 %"); only where the
            # supplier has a bonus: it does not invent one.
            tariffs = replace(tariffs, solar_bonus=float(own_bonus))
        self._cache[day] = tariffs
        return self._with_bonus_used(tariffs, day)

    def _compare_amounts(self, day: date) -> tuple[dict[str, float | None], float | None] | None:
        """The fixed contract to compare with on ``day``: its amounts as on a tariff sheet (incl.
        VAT) and its fixed costs per month (None = the own). CBS: the month's average supply rate,
        no off-peak rate, no feed-in and no export costs; the own fixed costs (ZEPHYR does not know
        the supply part of them)."""
        if self.table is None or self.compare_source == COMPARE_OFF:
            return None
        if self.compare_source == COMPARE_OWN:
            return (self.compare, self.compare_month) if self.compare.get("supply") is not None else None
        cbs = self.table.cbs_for(day)
        if cbs is None:
            return None
        vat, _tax, _sal, _meta = country_rates(self.table.data, day)
        return {"supply": cbs["supply"] * (1 + vat), "supply_offpeak": None, "feed_in": 0.0, "feed_in_cost": 0.0}, None

    def _with_compare(self, tariffs: Tariffs, day: date) -> Tariffs:
        """#886: the fixed contract to compare with, unless the own contract is fixed itself or
        Belgian (Dutch rules: the day's VAT, energy tax and net metering)."""
        if self.supplier == TARIFF_FIXED or tariffs.country == "BE" or self.table is None:
            return tariffs
        found = self._compare_amounts(day)
        if found is None:
            return tariffs
        amounts, fixed_month = found
        other = self.table.fixed_tariffs(day, amounts, self.offpeak_from, self.fixed_month, self.offpeak_days(day))
        if other is None or other.fixed is None:
            return tariffs
        return replace(tariffs, compare=other.fixed, compare_fixed_month=fixed_month)

    def tax_relief_view(self, day: date) -> dict[str, Any] | None:
        """Core 0.22: what the table says of the double energy tax for the chosen supplier on
        ``day``, without the user's choice: {auto, status, requires, settlement}."""
        if self.table is None or self.supplier in (TARIFF_FIXED, TARIFF_OWN) or self.country() == "BE":
            return None
        rates = self.table.tariffs(self.core_supplier, day, self._user_for(day), self.fixed_month, options=self.supplier_options())
        if rates is None:
            return None
        return {
            "auto": rates.battery_tax_relief,
            "status": rates.battery_tax_relief_status,
            "requires": list(rates.battery_tax_relief_requires),
            "settlement": rates.battery_tax_relief_settlement,
        }

    def compare_cbs(self, day: date) -> dict[str, Any] | None:
        """For the settings view: the CBS month in use on ``day`` (supply €/kWh and fixed supply
        charge per month, both excl. VAT) or None."""
        return None if self.table is None else self.table.cbs_for(day)

    @property
    def compare_mark(self) -> str | None:
        """What the comparison depends on (to fill the stored quarters again when it changes); for
        CBS also its months, so a provisional month that becomes final is worked out again."""
        if self.supplier == TARIFF_FIXED or self.compare_source == COMPARE_OFF:
            return None
        if self.compare_source == COMPARE_OWN:
            if self.compare.get("supply") is None:
                return None
            return repr((COMPARE_OWN, sorted(self.compare.items()), self.compare_month, self.offpeak_from, self.holidays))
        months = self.table.cbs_months() if self.table is not None else {}
        return repr((COMPARE_CBS, sorted((k, sorted(v.items())) for k, v in months.items()))) if months else None

    def bonus_count_from(self, tariffs: Tariffs, day: date) -> date | None:
        """Core 0.14: the first day whose export counts towards the bonus cap on ``day``; None
        without a cap, or when the cap counts per delivery year and the contract start is unknown."""
        from .core.vendor.energieprijzen_core.pricing import bonus_count_from

        if tariffs.bonus_kwh_year is None and tariffs.bonus_eur_year is None:
            return None
        if tariffs.bonus_year == "delivery_year" and self.contract_start is None:
            return None
        # Duck-typed: the core reads the caps, ``bonus_year`` and ``bonus_from`` only.
        return bonus_count_from(tariffs, day, self.contract_start)  # type: ignore[arg-type]

    def _with_bonus_used(self, tariffs: Tariffs, day: date) -> Tariffs:
        """Today and later: the export (core 0.14) and the bonus in euros (core 0.15) counted so far
        towards the yearly bonus cap. Past days keep the bonus as it was (the cap applies from the
        moment it is reached). Always with the contract start (a cap in euros pro rata)."""
        tariffs = replace(tariffs, contract_start=self.contract_start)
        if day < dt_util.now().date() or not tariffs.bonus_battery_household:
            return tariffs  # (no bonus at all with the battery: nothing to count)
        start = self.bonus_count_from(tariffs, day)
        if start is None:
            return tariffs
        now = dt_util.utcnow().timestamp()
        if tariffs.bonus_kwh_year is not None and self.export_since is not None:
            if self._used is None or self._used[0] != start or now - self._used[1] > BONUS_USED_TTL_S:
                self._used = (start, now, float(self.export_since(start)))
            tariffs = replace(tariffs, bonus_used_kwh=round(self._used[2], 3))
        if tariffs.bonus_eur_year is not None and self.bonus_since is not None:
            if self._used_eur is None or self._used_eur[0] != start or now - self._used_eur[1] > BONUS_USED_TTL_S:
                self._used_eur = (start, now, float(self.bonus_since(start)))
            tariffs = replace(tariffs, bonus_used_eur=round(self._used_eur[2], 4))
        return tariffs

    def bonus_status(self) -> dict[str, Any] | None:
        """Core 0.14, for the panel and the diagnostics: the yearly bonus cap and what is used of it.
        None when the supplier's bonus (today or in the next 31 days) has no cap."""
        today = dt_util.now().date()
        for day in (today, today + timedelta(days=31)):
            tariffs = self.tariffs_for(day)
            if tariffs.bonus_kwh_year is None and tariffs.bonus_eur_year is None:
                continue
            start = self.bonus_count_from(tariffs, day)
            excluded = not tariffs.bonus_battery_household
            return {
                "kwh_year": tariffs.bonus_kwh_year,
                # Core 0.15: a cap in euros, and no bonus at all for a household with a home battery.
                "eur_year": tariffs.bonus_eur_year,
                "used_eur": tariffs.bonus_used_eur,
                "household_battery_excluded": excluded,
                "year": tariffs.bonus_year,
                "from": None if tariffs.bonus_from is None else tariffs.bonus_from.isoformat(),
                "counted_from": None if start is None else start.isoformat(),
                "used_kwh": tariffs.bonus_used_kwh,
                "contract_start_needed": tariffs.bonus_year == "delivery_year" and not excluded,
                "contract_start": None if self.contract_start is None else self.contract_start.isoformat(),
                "battery": tariffs.bonus_battery,
                "hours": None if tariffs.bonus_hours is None else [list(h) for h in tariffs.bonus_hours],
            }
        return None

    def auto_fixed_month(self, day: date) -> float | None:
        """What *Vast per maand* is when left empty: in Belgium the supplier's fee + data management
        incl. VAT (core 0.12); None in the Netherlands (no amount then)."""
        if self.table is None or self.country() != "BE" or self.supplier == TARIFF_FIXED:
            return None
        user = self._user_for(day)
        if self.supplier == TARIFF_OWN:
            user.setdefault("markup_import", 0.0)
            user.setdefault("markup_export", 0.0)
            user.setdefault("factor", 1.0)
        tariffs = self.table.tariffs(self.core_supplier, day, user, 0.0, self.grid_area, "BE")
        return None if tariffs is None else round(tariffs.fixed_month, 2)

    def country(self) -> str:
        """The tariff country (stored, else of the supplier, else HA's; NL or BE)."""
        from .websocket_api import tariff_country

        return tariff_country(self.hass, self.options, self.table)

    def _user_for(self, day: date) -> dict[str, float]:
        """The own margins that count on ``day`` (OPDRACHT-eigen-tarieven-apart, 0.8.211).

        Own tariffs: all of them. A supplier from the table: only for a field the table has no
        value for (e.g. a feed-in fee not published yet); a field the table knows always uses the
        table, so an own amount kept from before cannot silently stay in force after a switch.
        The own amounts stay in the options either way."""
        if self.supplier == TARIFF_OWN or self.table is None:
            return dict(self.user)
        info = self.table.field_info(self.supplier, day)
        # Core 0.19: an indication from comparison sites is replaced by an own amount, like a missing one.
        # Core 0.25: so is an amount that differs per customer (the table has the one for new customers).
        kept = {
            name: value
            for name, value in self.user.items()
            if (info.get(name) or {}).get("value") is None
            or (info.get(name) or {}).get("indicative")
            or (info.get(name) or {}).get("per_customer")
        }
        ignored = sorted(set(self.user) - set(kept))
        self.ignored_own = ignored
        new = [name for name in ignored if f"{self.supplier}:{name}" not in self._warned]
        if new:
            # Once per supplier and field, also over restarts (the diagnostics keep showing it).
            LOGGER.warning(
                "Own amounts for %s no longer count with supplier %s (the table has them); choose own tariffs to use them",
                ", ".join(new),
                self.supplier,
            )
            self._warned.update(f"{self.supplier}:{name}" for name in new)
            self.hass.async_create_task(self._save_warned(), "zephyr: remember the own-tariff notice")
        return kept

    async def _save_warned(self) -> None:
        self._stored = {**self._stored, "warned_own": sorted(self._warned)}
        await self._store.async_save(self._stored)

    def field_info(self, day: date) -> dict[str, Any]:
        """Per margin: the table's value with source and check date (panel, P4 §6)."""
        if self.table is None or self.supplier in (TARIFF_OWN, TARIFF_FIXED):
            return {}
        return self.table.field_info(self.supplier, day)

    @callback
    def _update_option_issue(self) -> None:
        """VERZOEK-zephyr-kern-0.16-opties §3: a chosen option the supplier no longer offers."""
        chosen = [o for o in self.supplier_options() if o not in self.auto_options()]  # on by itself: no notice
        offered = {o["id"] for o in self.options_view()["available"]} if self.table is not None else set(chosen)
        gone = [o for o in chosen if o not in offered]
        if not gone or self.supplier in (TARIFF_OWN, TARIFF_FIXED):
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_OPTION_GONE)
            return
        name = (self.table.data["suppliers"].get(self.core_supplier) or {}).get("name") if self.table is not None else None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_OPTION_GONE,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_OPTION_GONE,
            translation_placeholders={"supplier": str(name or self.supplier), "options": ", ".join(gone)},
        )

    def _update_issue(self) -> None:
        """P4 §7: a repair while the supplier does not publish a margin and the user has not filled it in."""
        self._update_option_issue()
        missing = self.tariffs_for(dt_util.now().date()).missing if self.table is not None else ()
        blocking: dict[tuple[str, ...], str] = {
            ("country",): ISSUE_COUNTRY,
            ("grid_area",): ISSUE_GRID_AREA,
            ("supplier_values",): ISSUE_BE_VALUES,
        }
        chosen = blocking.get(tuple(missing)) if self.table is not None else None
        for issue in blocking.values():
            if issue != chosen:
                ir.async_delete_issue(self.hass, DOMAIN, issue)
        if chosen is not None and self.table is not None:
            for issue in (ISSUE_MISSING, ISSUE_CERTIFICATES, ISSUE_FIXED_FEE):
                ir.async_delete_issue(self.hass, DOMAIN, issue)
            name = self.table.data["suppliers"].get(self.supplier, {}).get("name") or self.supplier
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                chosen,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=chosen,
                translation_placeholders={"supplier": str(name)},
            )
            return
        if self.supplier == TARIFF_FIXED:
            name = "Vast of variabel contract"
        elif self.table is not None:
            name = str(self.table.data["suppliers"].get(self.supplier, {}).get("name") or self.supplier)
        else:
            name = self.supplier
        # Core 0.13 (BE): the certificates counted as 0, and no fixed fee in the costs per month.
        own = self.supplier == TARIFF_OWN
        for issue, needed in (
            (ISSUE_CERTIFICATES, "certificates_kwh" in missing and not own),
            (ISSUE_FIXED_FEE, "fixed_per_day" in missing and not own and not self.fixed_month),
        ):
            if needed:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=issue,
                    translation_placeholders={"supplier": name},
                )
            else:
                ir.async_delete_issue(self.hass, DOMAIN, issue)
        missing = tuple(m for m in missing if m not in ("certificates_kwh", "fixed_per_day"))
        if missing and not own:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_MISSING,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_MISSING,
                translation_placeholders={"supplier": name, "fields": missing_text(missing, str(self.hass.config.language or "en"))},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_MISSING)
        self._update_contract_start_issue(name)

    def _update_contract_start_issue(self, name: str) -> None:
        """Core 0.14: the bonus counts over a delivery year, and the contract start is not known."""
        status = self.bonus_status() if self.table is not None else None
        if status is not None and status["contract_start_needed"] and self.contract_start is None:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_CONTRACT_START,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_CONTRACT_START,
                translation_placeholders={"supplier": name, "kwh": _cap_text(status)},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_CONTRACT_START)
        # Core 0.15: the supplier gives no bonus at all to a household with a home battery.
        today = self.tariffs_for(dt_util.now().date()) if self.table is not None else None
        if today is not None and today.solar_bonus > 0 and not today.bonus_battery_household:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_BONUS_HOUSEHOLD,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_BONUS_HOUSEHOLD,
                translation_placeholders={"supplier": name},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_BONUS_HOUSEHOLD)
        self._update_per_customer_issues(name, today)

    def _update_per_customer_issues(self, name: str, today: Tariffs | None) -> None:
        """VERZOEK-zephyr-kern-0.25 §2: the supplier charges each customer its own amount and ZEPHYR
        uses the one for new customers. A soft notice per field until the user fills it in (then the
        core leaves it out of ``per_customer``); ZEPHYR calculates on with the table's amount."""
        marked = set(today.per_customer) if today is not None else set()
        comma = str(self.hass.config.language or "en").startswith("nl")
        for field in PER_CUSTOMER_FIELDS:
            issue = issue_per_customer(field)
            value = getattr(today, field, None) if today is not None else None
            if field not in marked or value is None:
                ir.async_delete_issue(self.hass, DOMAIN, issue)
                continue
            amount = f"{float(value):.5f}"
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=issue,
                translation_placeholders={"supplier": name, "amount": amount.replace(".", ",") if comma else amount},
            )

    def newer_release(self) -> str | None:
        """VERZOEK-zephyr-twee-kanalen 3: a newer ZEPHYR that the update entity (HACS) offers, or
        None. HACS offers betas only to those who turned them on."""
        from awesomeversion import AwesomeVersion

        for state in self.hass.states.async_all("update"):
            url = str(state.attributes.get("release_url") or "").lower()
            if REPO not in url:
                continue
            latest = state.attributes.get("latest_version")
            installed = state.attributes.get("installed_version") or self.version
            try:
                if latest and installed and AwesomeVersion(str(latest)) > AwesomeVersion(str(installed)):
                    return str(latest)
            except Exception:
                continue
        return None

    @callback
    def _update_core_issue(self) -> None:
        """A table that needs a newer core: ZEPHYR keeps calculating with the last good table. The
        notice "update ZEPHYR" only when there is a newer release to update to; else a warning in
        the log, once a day (VERZOEK-zephyr-twee-kanalen 3)."""
        if self.needs_core and self.newer_release() is None:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_CORE)
            today = dt_util.now().date()
            if self._core_warned != today:
                self._core_warned = today
                LOGGER.warning(
                    "The tariff table asks core %s (this ZEPHYR has %s) and no newer ZEPHYR is offered yet; "
                    "calculating with the last table that fits",
                    self.needs_core,
                    CORE_VERSION,
                )
            return
        if self.needs_core:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_CORE,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_CORE,
                translation_placeholders={"needs_core": self.needs_core},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_CORE)

    def diagnostics(self) -> dict[str, Any]:
        table = self.table
        today = dt_util.now().date()
        in_use = self.tariffs_for(today)
        return {
            "supplier": self.supplier,
            "user_values": sorted(self.user),
            "own_not_counted": self.ignored_own,
            "in_use": in_use.as_dict(),
            # Core 0.14: the yearly solar bonus cap (no contract start date itself: B18).
            "bonus": None
            if (b := self.bonus_status()) is None
            else {k: v for k, v in b.items() if k != "contract_start"} | {"contract_start_set": self.contract_start is not None},
            "table": None if table is None else {"updated": table.updated.isoformat(), "origin": self.origin},
            "core_version": CORE_VERSION,
            "needs_core": self.needs_core,
            # VERZOEK-zephyr-twee-kanalen: which channel this version reads and where the table came from.
            "channel": self.channel,
            "fetched_channel": self.fetched_channel,
            "newer_release": self.newer_release() if self.needs_core else None,
            "fixed": None if self.supplier != TARIFF_FIXED else {k: v is not None for k, v in self.fixed.items()},
            "options": list(in_use.options),
            "meta": self.meta,
            "rejected": list(self.rejected),
            "checked_at": None if self.checked_at is None else self.checked_at.isoformat(),
            "last_error": self.last_error,
        }
