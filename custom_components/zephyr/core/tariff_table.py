"""The central tariff table (format 2) as ZEPHYR uses it (P4, B28).

The table and the all-in rules come from ``energieprijzen-nl-be``; ZEPHYR vendors its core
(``core/vendor/energieprijzen_core``) and only turns the resolved rates of one day into
:class:`~.costs.Tariffs`. Every supplier field can be overridden by the user (``user``,
€/kWh excl. VAT); without an override the table value applies. No blocking on unverified
values (B28 as a block is dropped).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final

from .costs import FixedAmounts, Tariffs
from .vendor.energieprijzen_core.contract import to_excl_vat
from .vendor.energieprijzen_core.pricing import available_options, country_rates, resolve_rates
from .vendor.energieprijzen_core.tariff_table import TableInvalid, ValueMissing, WrongCountry, active_period, validation_errors

CUSTOM: Final = "custom"
"""Supplier id for own values only (any id not in the table works the same)."""
USER_FIELDS: Final = (
    "markup_import",
    "markup_export",
    "markup_export_in_saldo",
    "factor",
    "factor_export",
    "certificates_kwh",
    "fixed_per_day",
)
"""Fields the user may override, €/kWh excl. VAT."""

TableError = TableInvalid


def basic_check(data: Any) -> list[str]:
    """Structure checks without ``jsonschema`` (the full schema runs in energieprijzen-nl-be's CI)."""
    return validation_errors(data, schema=False)


POPULAR: Final = frozenset(
    {
        *("frank_energie", "tibber", "zonneplan", "anwb_energie", "energyzero", "vattenfall", "eneco", "essent"),
        *("engie_be", "luminus", "eneco_be", "totalenergies", "mega_be", "frank_energie_be"),
    }
)
SUPPORTED_COUNTRIES: Final = frozenset({"NL", "BE"})
"""Countries ZEPHYR has the all-in rules for (BE since core 0.12, P5b-1)."""
"""The best-known suppliers, first in the panel's list unless the table says otherwise (``popular``)."""


@dataclass(frozen=True, slots=True)
class TariffTable:
    data: dict[str, Any]

    @property
    def updated(self) -> date:
        return date.fromisoformat(str(self.data.get("updated", "2000-01-01")))

    def choices(self) -> list[tuple[str, str]]:
        """(id, name) of the NL suppliers, by name."""
        out = [(sid, str(s.get("name") or sid)) for sid, s in self.data["suppliers"].items() if s.get("country", "NL") == "NL"]
        return sorted(out, key=lambda c: c[1].lower())

    def supplier_choices(self) -> list[dict[str, Any]]:
        """OPDRACHT-tarieven-land-netgebied: every supplier with its country, by name."""
        out = []
        for sid, s in self.data["suppliers"].items():
            contracts = s.get("contracts") or {}
            kind = next((k for k in ("dynamic", "fixed", "variable") if k in contracts), None)
            item: dict[str, Any] = {"value": sid, "label": str(s.get("name") or sid), "country": s.get("country", "NL")}
            item["popular"] = bool(s.get("popular", sid in POPULAR))
            if kind is not None:
                item["kind"] = kind
            out.append(item)
        return sorted(out, key=lambda c: c["label"].lower())

    def supplier_country(self, supplier: str) -> str | None:
        s = self.data["suppliers"].get(supplier)
        return None if s is None else str(s.get("country", "NL"))

    def grid_areas(self) -> dict[str, list[dict[str, str]]]:
        """Belgian grid areas per region (``countries.BE.regions.*.grid_areas``)."""
        regions = (self.data.get("countries", {}).get("BE") or {}).get("regions") or {}
        out: dict[str, list[dict[str, str]]] = {}
        for region, data in regions.items():
            areas = (data or {}).get("grid_areas") or {}
            out[region] = sorted(
                ({"value": key, "label": str(a.get("name") or key), "operator": str(a.get("operator") or "")} for key, a in areas.items()),
                key=lambda a: a["label"].lower(),
            )
        return out

    def grid_area_region(self, area: str) -> str | None:
        for region, areas in self.grid_areas().items():
            if any(a["value"] == area for a in areas):
                return region
        return None

    def capacity_tariff(self, area: str, day: date) -> dict[str, Any] | None:
        """The capacity tariff of ``area`` on ``day``: €/kW per year and the minimum kW; None without one."""
        region = self.grid_area_region(area)
        if region is None:
            return None
        data = self.data["countries"]["BE"]["regions"][region]["grid_areas"][area]
        period = active_period(data.get("capacity_tariff") or [], day)
        if period is None:
            return None
        rate, minimum = period["eur_per_kw_year"], period["min_kw"]
        return {
            "eur_per_kw_year": float(rate["value"]),
            "incl_vat": bool(rate.get("source_incl_vat", False)),
            "min_kw": float(minimum["value"]),
            "from": period["from"],
            "basis": period.get("basis"),
            "area": str(data.get("name") or area),
            "source": rate.get("source"),
        }

    def unsupported(self, supplier: str) -> bool:
        """A supplier of a country without rules yet (Belgium until P5b): no prices, a note instead."""
        country = self.supplier_country(supplier)
        return country is not None and country not in SUPPORTED_COUNTRIES

    def has(self, supplier: str) -> bool:
        return supplier in self.data["suppliers"]

    def delivery_year_suppliers(self) -> list[str]:
        """Core 0.14: the suppliers with a solar bonus capped per delivery year (a contract start is needed)."""
        out = []
        for key, s in self.data["suppliers"].items():
            periods = ((s.get("contracts") or {}).get("dynamic") or {}).get("periods") or []
            if any(p.get("solar_bonus_year") == "delivery_year" for p in periods):
                out.append(key)
        return sorted(out)

    def saldering_until(self) -> date:
        value = self.data["countries"]["NL"].get("saldering_until")
        return date.fromisoformat(value) if value else date.max

    def tariffs(
        self,
        supplier: str,
        day: date,
        user: Mapping[str, float] | None = None,
        fixed_month: float = 0.0,
        grid_area: str | None = None,
        country: str | None = None,
        options: Sequence[str] = (),
        battery_tax_relief: bool | None = None,
    ) -> Tariffs | None:
        """Rates of ``supplier`` on ``day`` with the user's overrides; None when the import
        margin is unknown and not entered (only possible for ``custom`` without a value).
        A Belgian supplier needs ``grid_area`` (core 0.12): None without it. ``options``: the
        supplier options the user turned on (core 0.16, e.g. ``slim_terugleveren``)."""
        values = {k: float(v) for k, v in (user or {}).items() if k in USER_FIELDS and v is not None}
        s = self.data["suppliers"].get(supplier)
        if (s is not None and s.get("country") == "BE") or (s is None and country == "BE"):
            return self._be_tariffs(supplier, day, values, fixed_month, grid_area)
        values = {k: v for k, v in values.items() if k not in ("factor", "factor_export", "certificates_kwh")}
        on = day
        periods = _dynamic_periods(s)
        if periods and active_period(periods, day) is None:
            # Before the supplier's first period in the table (e.g. older quarters): its earliest values.
            on = min(date.fromisoformat(p["from"]) for p in periods)
        try:
            user_values: dict[str, Any] = dict(values)
            if battery_tax_relief is not None:
                user_values["battery_tax_relief"] = battery_tax_relief  # core 0.22: the user's yes/no wins
            rates = resolve_rates(self.data, supplier, on, user_values, options=tuple(options))
        except (ValueMissing, WrongCountry):
            # WrongCountry (core 0.11): a Belgian supplier is never computed with the NL rules.
            return None
        name = self.data["suppliers"].get(supplier, {}).get("name") or supplier
        return Tariffs(
            energy_tax=rates.energy_tax,
            vat=round(rates.vat_rate * 100, 6),
            markup_import=rates.markup_import,
            markup_export=rates.markup_export,
            markup_export_in_saldo=rates.markup_export_in_saldo,
            solar_bonus=round(rates.solar_bonus * 100, 6),
            solar_bonus_max=rates.solar_bonus_max,
            bonus_base=rates.bonus_base,
            bonus_window=rates.bonus_window,
            export_vat=rates.export_vat,
            fixed_month=fixed_month,
            saldering_until=self.saldering_until(),  # by quarter start, not by ``on``
            resolution_minutes=rates.resolution_minutes,
            source=f"{name} (table {self.updated.isoformat()})",
            missing=rates.missing,
            bonus_hours=rates.bonus_hours,
            bonus_kwh_year=rates.bonus_kwh_year,
            bonus_year=rates.bonus_year,
            bonus_from=rates.bonus_from,
            bonus_battery=rates.bonus_battery,
            bonus_eur_year=rates.bonus_eur_year,
            bonus_battery_household=rates.bonus_battery_household,
            bonus_vat=rates.bonus_vat,
            options=tuple(rates.options),
            export_min=rates.export_min,
            export_min_supply_ratio=getattr(rates, "export_min_supply_ratio", None),
            export_min_supply_skip_negative=bool(getattr(rates, "export_min_supply_skip_negative", False)),
            bonus_markup=bool(getattr(rates, "bonus_markup", False)),
            export_month_floor=getattr(rates, "export_month_floor", None),
            export_month_supply_ratio=getattr(rates, "export_month_supply_ratio", None),
            battery_tax_relief=getattr(rates, "battery_tax_relief", None),
            battery_tax_relief_status=getattr(rates, "battery_tax_relief_status", None),
            battery_tax_relief_requires=tuple(getattr(rates, "battery_tax_relief_requires", ()) or ()),
            battery_tax_relief_settlement=getattr(rates, "battery_tax_relief_settlement", None),
            estimated=tuple(rates.estimated),
            estimated_open=tuple(getattr(rates, "estimated_open", ()) or ()),
            per_customer=tuple(getattr(rates, "per_customer", ()) or ()),
            export_vat_known=rates.export_vat_known,
        )

    def options(self, supplier: str, day: date) -> list[dict[str, Any]]:
        """The options the supplier offers on ``day`` (core 0.16): id, label, description, source.
        Before the supplier's first period: those of its earliest one (as ``tariffs``)."""
        periods = _dynamic_periods(self.data["suppliers"].get(supplier))
        if not periods:
            return []  # core 0.17: a supplier with a variable contract only
        if active_period(periods, day) is None:
            day = min(date.fromisoformat(p["from"]) for p in periods)
        return [
            {k: o.get(k) for k in ("id", "label", "description", "source", "checked")} for o in available_options(self.data, supplier, day)
        ]

    def _be_tariffs(self, supplier: str, day: date, values: dict[str, float], fixed_month: float, grid_area: str | None) -> Tariffs | None:
        """Core 0.12 (P5b-1): Belgian rules in a Flemish grid area. No net metering; the fixed
        costs per month are the user's, else the supplier's fee + data management, incl. VAT."""
        s = self.data["suppliers"].get(supplier) or {}
        periods = (s.get("contracts") or {}).get("dynamic", {}).get("periods") or []
        on = day if not periods or active_period(periods, day) is not None else min(date.fromisoformat(p["from"]) for p in periods)
        try:
            rates = resolve_rates(self.data, supplier, on, values, country="BE", grid_area=grid_area)
        except ValueMissing:
            return None
        if not fixed_month:
            per_year = (rates.fixed_per_day or 0.0) * 365 + rates.data_management_per_year
            fixed_month = round(per_year / 12 * (1 + rates.vat_rate), 4)
        name = s.get("name") or supplier
        return Tariffs(
            energy_tax=0.0,
            vat=round(rates.vat_rate * 100, 6),
            markup_import=rates.markup_import,
            markup_export=rates.markup_export,
            markup_export_in_saldo=None,
            solar_bonus=0.0,
            fixed_month=fixed_month,
            saldering_until=date.min,  # no net metering in Belgium (digital meter)
            resolution_minutes=rates.resolution_minutes,
            source=f"{name} (table {self.updated.isoformat()})",
            missing=rates.missing,
            country="BE",
            factor=rates.factor,
            factor_export=rates.factor_export,
            network=rates.network,
            levies=rates.levies,
            certificates_kwh=rates.certificates,
            grid_area=rates.grid_area,
            export_min=rates.export_min,
            estimated=tuple(rates.estimated),
            estimated_open=tuple(getattr(rates, "estimated_open", ()) or ()),
            per_customer=tuple(getattr(rates, "per_customer", ()) or ()),
        )

    def be_missing(self, supplier: str, day: date, user: Mapping[str, float] | None, grid_area: str | None) -> str | None:
        """Why a Belgian supplier gives no prices: the field the core misses (``grid_area``, ``factor``, …)."""
        values = {k: float(v) for k, v in (user or {}).items() if k in USER_FIELDS and v is not None}
        try:
            resolve_rates(self.data, supplier, day, values, country="BE", grid_area=grid_area)
        except ValueMissing as err:
            return str(getattr(err, "field", None) or err)
        return None

    def cbs_months(self) -> dict[str, dict[str, Any]]:
        """OPDRACHT-vergelijk-vast-contract-cbs-standaard: the CBS average for consumers per month
        (``reference.nl_cbs.months``: ``YYYY-MM`` → supply €/kWh excl. energy tax and VAT, fixed
        supply charge €/year excl. VAT, provisional). Empty when the table has none."""
        ref = self.data.get("reference")
        months = ref.get("nl_cbs", {}).get("months") if isinstance(ref, dict) and isinstance(ref.get("nl_cbs"), dict) else None
        if not isinstance(months, dict):
            return {}
        return {
            str(k): v
            for k, v in sorted(months.items())
            if isinstance(v, dict) and isinstance(v.get("supply"), int | float) and len(str(k)) == 7
        }

    def cbs_for(self, day: date) -> dict[str, Any] | None:
        """The CBS month for ``day``: its own month, else the last month before it (provisional then,
        like the newest CBS month). None without one."""
        months = self.cbs_months()
        key = day.strftime("%Y-%m")
        earlier = [k for k in months if k <= key]
        if not earlier:
            return None
        month = earlier[-1]
        row = months[month]
        fixed_year = row.get("fixed_year")
        return {
            "month": month,
            "supply": float(row["supply"]),
            "fixed_month": None if not isinstance(fixed_year, int | float) else round(float(fixed_year) / 12, 4),
            "provisional": bool(row.get("provisional")) or month != key,
        }

    def fixed_tariffs(
        self,
        day: date,
        amounts_incl_vat: Mapping[str, float | None],
        offpeak_from: int = 23,
        fixed_month: float = 0.0,
        offpeak_days: tuple[str, ...] = (),
    ) -> Tariffs | None:
        """A fixed or variable contract (V18): the user's amounts per kWh as on the tariff sheet,
        **incl. VAT** (supply, off-peak, export costs; converted with the day's VAT) and the feed-in as
        received. Energy tax, VAT and net metering from the table. None without a supply rate."""
        supply = amounts_incl_vat.get("supply")
        if supply is None:
            return None
        vat, energy_tax, _saldering, _meta = country_rates(self.data, day)

        def excl(value: float | None) -> float | None:
            return None if value is None else to_excl_vat(float(value), source_incl_vat=True, vat_rate=vat)

        feed_in = amounts_incl_vat.get("feed_in")
        amounts = FixedAmounts(
            supply=float(excl(supply) or 0.0),
            supply_offpeak=excl(amounts_incl_vat.get("supply_offpeak")),
            feed_in=None if feed_in is None else float(feed_in),
            feed_in_cost=float(excl(amounts_incl_vat.get("feed_in_cost")) or 0.0),
        )
        return Tariffs(
            energy_tax=energy_tax,
            vat=round(vat * 100, 6),
            markup_import=0.0,
            markup_export=None,
            fixed_month=fixed_month,
            saldering_until=self.saldering_until(),
            source=f"fixed contract (table {self.updated.isoformat()})",
            missing=("feed_in",) if feed_in is None else (),
            fixed=amounts,
            offpeak_from=offpeak_from,
            offpeak_days=offpeak_days,
            # Core 0.23: the legal 50 % holds for a fixed contract too (feed-in at least half the
            # quarter's supply rate; the export costs come off afterwards).
            export_min_supply_ratio=_fixed_ratio(self.data, day),
        )

    def field_info(self, supplier: str, day: date) -> dict[str, Any]:
        """Per user field the table value as entered, whether incl. VAT, source and check date
        (for the panel: the default with where it comes from). None values: not published."""
        periods = _dynamic_periods(self.data["suppliers"].get(supplier))
        period = active_period(periods, day) if periods else None
        out: dict[str, Any] = {}
        for name in USER_FIELDS:
            tv = (period or {}).get(name)
            out[name] = (
                None
                if tv is None
                else {
                    "value": tv.get("value"),
                    "incl_vat": bool(tv.get("source_incl_vat")),
                    "source": tv.get("source"),
                    "checked": tv.get("checked"),
                    "verified": bool(tv.get("verified")),
                    # Core 0.19: an amount from comparison sites, not published by the supplier.
                    "indicative": bool(tv.get("indicative")),
                    "indicative_sources": list(tv.get("indicative_sources") or []),
                    # Core 0.20: do the sites agree (a fixed indication) or not (a proposal), and
                    # what each site says (source, value in the field's unit and VAT base, date).
                    "indicative_agree": tv.get("indicative_agree") if tv.get("indicative") else None,
                    "indicative_values": [dict(v) for v in tv.get("indicative_values") or []],
                    # Core 0.25: the amount differs per customer; the value is for new customers.
                    "per_customer": bool(tv.get("per_customer")),
                }
            )
        return out


def _dynamic_periods(supplier: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """The periods of a supplier's dynamic contract; [] without one (core 0.17: variable only)."""
    return list((((supplier or {}).get("contracts") or {}).get("dynamic") or {}).get("periods") or [])


def parse_table(data: Any) -> TariffTable:
    errors = basic_check(data)
    if errors:
        raise TableInvalid(errors[0])
    return TariffTable(data)


QUARTER: Final = timedelta(minutes=15)


def billed_market(start: datetime, market: float, resolution_minutes: int, lookup: Callable[[datetime], float | None]) -> float:
    """The market price the supplier bills for the quarter at ``start``: the quarter's own
    price, or for an hourly supplier the average of the hour's quarters that are known."""
    if resolution_minutes != 60:
        return market
    hour = start.replace(minute=0, second=0, microsecond=0)
    prices = [market if hour + i * QUARTER == start else lookup(hour + i * QUARTER) for i in range(4)]
    known = [p for p in prices if p is not None]
    return sum(known) / len(known) if known else market


def _fixed_ratio(table: Mapping[str, Any], day: date) -> float | None:
    """Core 0.23: the legal floor for a fixed or variable contract on ``day`` (None outside 2027–2029)."""
    from .vendor.energieprijzen_core.fixed import FixedContract, fixed_rates

    return fixed_rates(dict(table), day, FixedContract(0.0, None, 0.0, 0.0)).export_min_supply_ratio
