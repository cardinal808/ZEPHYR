"""Planner: the inputs of a plan (battery, solar, load, prices) per quarter.

Part of ``PlanRunner`` (planner_runner.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

import dataclasses
import time
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .const import CONF_PLANNER_RTE, CONF_SOLAR_CAUTION, SOLAR_CAUTION
from .core.energy_counters import LEARN_CYCLES, band_etas, effective_eta
from .core.forecast_plan import (
    DEFAULT_LOAD_KWH_PER_HOUR,
    QUARTER,
    BatteryInput,
    grid_limits_for,
    solar_per_quarter,
)
from .core.load_profile import WEEKEND, WORKDAY
from .core.price_window import PriceSlot
from .core.set_meter import ETA_MAX
from .core.solar_history import careful
from .core.tariff_table import billed_market
from .core.totals import planner_limits
from .core.vacation import base_load

if TYPE_CHECKING:
    pass

from .planner_const import MIN_VACATION_COUNT, day_type
from .planner_runner_base import PlanRunnerBase


class InputsMixin(PlanRunnerBase):
    def _battery(self) -> BatteryInput | None:
        totals = self.runtime.totals()
        control = self.runtime.control
        if totals.capacity_kwh is None or totals.soc is None or control is None or totals.sets_online == 0:
            return None
        settings = control.engine.settings
        charge_kw, deliver_kw = control.power_limits_kw()
        peak = control.engine.peak
        limits = grid_limits_for(
            settings.main_fuse,
            settings.fuse_margin,
            control.three_phases,
            settings.max_grid_import,
            peak_kw=peak.target_kw() if peak.enabled else None,
        )
        energy = self.runtime.energy
        counters = list(energy.counters.sets.values()) if energy is not None else []
        # Audit 3.7: the usable charge with the sets' own limits, as the planner uses them
        # (without the calibration's 100 %).
        usable = self.runtime.usable_kwh(settings.min_soc, settings.max_soc)
        # OPDRACHT-rendement-nieuwe-set §3.4: learned in full from 3 full cycles, mixed with the
        # default before (a few hours of a new set do not decide the plan).
        full_kwh = LEARN_CYCLES * usable
        eta_in, eta_out = effective_eta(counters, "in", full_kwh), effective_eta(counters, "out", full_kwh)
        self_use_w = self.runtime.costs.self_use_w()[0] if self.runtime.costs is not None else 0.0
        bands_in, bands_out = band_etas(counters, "in", full_kwh), band_etas(counters, "out", full_kwh)
        # OPDRACHT-planner-rendement-celverlies: the learned η is AC ↔ DC as the set reports it;
        # the SOC shows what falls outside it (losses in the cells). A factor per direction, 1.0
        # until there are enough days. A set's meter history (below) measures at the socket and
        # replaces it for that set.
        reported = (eta_in, eta_out)
        correction = self.runtime.costs.soc_efficiency if self.runtime.costs is not None else {}
        f_in, f_out = float(correction.get("in", 1.0)), float(correction.get("out", 1.0))
        if f_in != 1.0 or f_out != 1.0:
            eta_in, eta_out = eta_in * f_in, eta_out * f_out
            bands_in = tuple((lo, hi, round(e * f_in, 4)) for lo, hi, e in bands_in)
            bands_out = tuple((lo, hi, round(e * f_out, 4)) for lo, hi, e in bands_out)
        # OPDRACHT-ac-meter-per-set §B: the efficiency from a set meter's history, once the user chose it.
        meters = self.runtime.set_meters
        if meters is not None:
            # The split of a meter's round trip follows the set's reports, not the SOC correction: that
            # has one direction only until both have days (OPDRACHT-planner-rendement-splitsing §1).
            # One rule (OPDRACHT rendement 21-12): the round trip filled in, else per set the meter,
            # its own power over the SoC, or a careful default; the bands keep their shape.
            manual = self.runtime.options.get(CONF_PLANNER_RTE)
            use = meters.planner_efficiency(eta_in, eta_out, self_use_w, reported, float(manual) / 100 if manual else None)
            f_in, f_out = use["eta_in"] / eta_in, use["eta_out"] / eta_out
            bands_in = tuple((lo, hi, round(min(e * f_in, ETA_MAX), 4)) for lo, hi, e in bands_in)
            bands_out = tuple((lo, hi, round(min(e * f_out, ETA_MAX), 4)) for lo, hi, e in bands_out)
            eta_in, eta_out, self_use_w = use["eta_in"], use["eta_out"], use["drain_w"]
        # Without a meter that counts, the set's reports: never above ETA_MAX either (they gave 98.5 %
        # delivering, while the sets' meters measured a round trip of ~81 %).
        eta_in, eta_out = min(eta_in, ETA_MAX), min(eta_out, ETA_MAX)
        bands_in = tuple((lo, hi, min(e, ETA_MAX)) for lo, hi, e in bands_in)
        bands_out = tuple((lo, hi, min(e, ETA_MAX)) for lo, hi, e in bands_out)
        general_max = 100.0 if self.calibration.active(dt_util.utcnow()) or self.force_charge else settings.max_soc
        soc, min_soc, max_soc = totals.soc, settings.min_soc, general_max
        # OPDRACHT-soc-grenzen-per-set §2: sets with their own limits make one equivalent battery.
        own = planner_limits((c.snapshot() for c in self.runtime.coordinators.values()), time.monotonic(), settings.min_soc, general_max)
        if own is not None:
            min_soc, max_soc, soc = own
        curve, deliver = self._curves(control, settings.min_soc, general_max, eta_in, eta_out)
        return BatteryInput(
            capacity_kwh=totals.capacity_kwh,
            soc=soc,
            min_soc=min_soc,
            max_soc=max_soc,
            charge_kw=charge_kw,
            deliver_kw=deliver_kw,
            buffer=self.buffer,
            grid_limits=limits,
            drain_kw=self_use_w / 1000,
            eta_in=eta_in,
            eta_out=eta_out,
            eta_in_bands=bands_in,
            eta_out_bands=bands_out,
            sets=max(totals.sets_online, 1),
            # OPDRACHT-capaciteitstarief §4: a new monthly peak costs, and a reserve for peaks.
            peak_kw=peak.target_kw() if peak.enabled else None,
            peak_eur_per_kw=control.peak_tariff()["eur_per_kw_month"] if peak.enabled else 0.0,
            peak_reserve_kwh=control.peak_reserve_kwh(usable, max(totals.sets_online, 1))[0],
            charge_curve=curve,
            deliver_curve=deliver,
        )

    def _curves(
        self, control: Any, general_min: float, general_max: float, eta_in: float, eta_out: float
    ) -> tuple[tuple[tuple[float, float], ...], tuple[tuple[float, float], ...]]:
        """27-12: the sets' charge and deliver curves (``core.charge_curve``): each set at its own
        maximum within its own limits; full sets out and the last part slower when charging, empty
        sets out when delivering."""
        from .core.charge_curve import CurveSet, charge_curve, deliver_curve

        charge, deliver = control.charge_kw_per_set(), control.deliver_kw_per_set()
        sets = []
        for key, coordinator in self.runtime.coordinators.items():
            snap = coordinator.snapshot()
            if snap.report is None or not snap.online or not snap.enabled or key not in charge:
                continue
            low = max(general_min, snap.own_min_soc or 0.0)
            high = max(min(general_max, snap.own_max_soc if snap.own_max_soc is not None else 100.0), low)
            sets.append(CurveSet(snap.capacity_kwh, snap.report.soc, low, high, charge[key], deliver.get(key, 0.0)))
        return charge_curve(sets, eta_in), deliver_curve(sets, eta_out)

    def _solar(self) -> tuple[Callable[[datetime], float], str]:
        solar = self.runtime.solar
        # With *Correct the solar forecast* on: ZEPHYR's correction of it (``core.solar_correction``);
        # then PU6: a careful forecast, part of the way down to the lower bound, when chosen.
        alpha = SOLAR_CAUTION.get(str(self.runtime.options.get(CONF_SOLAR_CAUTION) or "off"), 0.0)
        forecast = solar_per_quarter(careful(solar.planner_periods(), alpha) if solar is not None else [])
        if forecast:
            return lambda t: forecast.get(t, 0.0), "forecast"
        if solar is not None and solar.energy_entities:
            yesterday: dict[date, dict[int, float]] = {}

            def from_yesterday(t: datetime) -> float:
                local = dt_util.as_local(t)
                day = local.date() - timedelta(days=1)
                if day not in yesterday:
                    yesterday[day] = solar.history.production_per_hour(day.isoformat())
                return yesterday[day].get(local.hour, 0.0) * QUARTER.total_seconds() / 3600

            return from_yesterday, "yesterday"
        return lambda t: 0.0, "none"

    def _on_vacation(self, moment: datetime) -> bool:
        vacation = self.runtime.vacation
        return vacation is not None and vacation.active_at(moment)

    def _vacation_load(self, local: datetime) -> float:
        """kWh per hour while away (B42): the learned vacation use, else the standby use of the normal profile."""
        kind, hour = day_type(local, self.workdays), local.hour
        if self.vacation_profile.counts[kind][hour] >= MIN_VACATION_COUNT:
            return self.vacation_profile.values[kind][hour]
        night = [self.profile.expected(k, h) for k in (WORKDAY, WEEKEND) for h in range(6)] if self.profile.mean_count else []
        return base_load(night, DEFAULT_LOAD_KWH_PER_HOUR)

    def _load(self, start: datetime, ahead: float) -> float:
        hours = QUARTER.total_seconds() / 3600
        if self._on_vacation(start):
            return self._vacation_load(dt_util.as_local(start)) * hours
        if self.profile.mean_count == 0:
            return DEFAULT_LOAD_KWH_PER_HOUR * hours
        local = dt_util.as_local(start)
        kind = day_type(local, self.workdays)
        house = self.profile.forecast(kind, local.hour, ahead, local.date().isoformat()) * hours
        part = self._temperature_part(local)[0]
        if part >= 0:
            return house + part
        # OPDRACHT-temperatuurcorrectie-wh-als-kwh: less use never below the profile's standby hour.
        floor = min(min(self.profile.expected(kind, h) for h in range(24)) * hours, house)
        return max(house + part, floor, 0.0)

    def _excluded(self, start: datetime, ahead: float) -> float:
        """Expected use of the excluded load (B41) in this quarter."""
        if self._on_vacation(start):
            return 0.0  # B42: the air conditioner is off while away
        local = dt_util.as_local(start)
        kind, q = day_type(local, self.workdays), QUARTER.total_seconds() / 3600
        rare = self.rare_profile.forecast(kind, local.hour, ahead) * q if self.rare_profile.mean_count else 0.0
        if self.excluded_profile.mean_count == 0:
            return rare
        base = self.excluded_profile.forecast(kind, local.hour, ahead) * q
        return max(base + self._temperature_part(local)[1], 0.0) + rare

    def _temperature_part(self, local: datetime) -> tuple[float, float]:
        """OPDRACHT-verbruikers-temperatuur step 2: kWh to add in this quarter for the outdoor
        temperature, (house part, excluded part). The correction of the day is split by the share
        of the consumers' use that the excluded profile holds (the rest is in the house profile)."""
        use = self.runtime.temperature_use
        if use is None or not use.enabled:
            return 0.0, 0.0
        corr = use.corrections(local.date().isoformat())
        if corr is None:
            return 0.0, 0.0
        q = QUARTER.total_seconds() / 3600
        quarter = corr["hours"][local.hour] * q
        free = corr.get("house_hours", [0.0] * 24)[local.hour] * q  # may run from the battery: all in the house
        share = 0.0
        if self.excluded_profile.mean_count and corr["baseline_kwh"] > 0:
            kind = day_type(local, self.workdays)
            excluded_day = sum(self.excluded_profile.expected(kind, h) for h in range(24))
            share = min(max(excluded_day / corr["baseline_kwh"], 0.0), 1.0)
        house_part, excluded_part = quarter * (1 - share) + free, quarter * share
        # The day's correction at most the profile's whole day (OPDRACHT-temperatuurcorrectie-wh-als-kwh).
        kind = day_type(local, self.workdays)
        limit = sum(self.profile.expected(kind, h) for h in range(24)) if self.profile.mean_count else 0.0
        delta = abs(float(corr.get("delta_kwh") or 0.0))
        if limit > 0 and delta > limit:
            scale = limit / delta
            house_part, excluded_part = house_part * scale, excluded_part * scale
        return house_part, excluded_part

    def _buy(self, start: datetime, market: float) -> float:
        tariffs = self.runtime.tariffs
        assert tariffs is not None
        rates = tariffs.tariffs_for(dt_util.as_local(start).date())
        return rates.buy(billed_market(start, market, rates.resolution_minutes, self._markets_by_start.get), start)

    def _sell(self, start: datetime, market: float, daylight: bool) -> float:
        tariffs = self.runtime.tariffs
        assert tariffs is not None
        rates = tariffs.tariffs_for(dt_util.as_local(start).date())
        return rates.sell(billed_market(start, market, rates.resolution_minutes, self._markets_by_start.get), start, daylight)[0]

    def _with_battery_sell(self, slots: list[Any]) -> list[Any]:
        """Core 0.14: with a solar bonus that does not count for battery export, the planner prices
        battery export without it (``sell_battery``), so it never discharges into the bonus window
        for the bonus (the supplier's conditions forbid it)."""
        tariffs = self.runtime.tariffs
        if tariffs is None:
            return slots
        out = []
        for slot in slots:
            rates = tariffs.tariffs_for(dt_util.as_local(slot.start).date())
            if not rates.solar_bonus:
                out.append(slot)
                continue
            billed = billed_market(slot.start, slot.market, rates.resolution_minutes, self._markets_by_start.get)
            daylight = self._daylight(slot.start + timedelta(minutes=7, seconds=30))
            running = rates.bonus(billed, daylight, slot.start) > 0
            # OPDRACHT-horizon-overmorgen-en-bonus-kleur: the bonus % of a quarter in the window.
            pct = round(rates.solar_bonus, 2) if running else None
            if rates.bonus_battery:
                out.append(dataclasses.replace(slot, bonus_pct=pct))
                continue
            # OPDRACHT-zonnebonus-geen-accu-export-in-tijdvak: while the bonus runs, no export from
            # the battery at all (at night charged, in the window exported looks like misuse).
            out.append(
                dataclasses.replace(
                    slot, sell_battery=rates.sell_battery(billed, slot.start, daylight), no_battery_export=running, bonus_pct=pct
                )
            )
        return self._with_bonus_cap(out)

    def _with_bonus_cap(self, slots: list[Any]) -> list[Any]:
        """Core 0.14: a solar bonus over the first N kWh of export per year. Counting the expected
        solar export (solar above the house, quarter by quarter) on top of what is used, the
        quarters after the cap get the export price without the bonus. Only with a known count
        (the contract start filled in); a new counting year starts again from what it counted."""
        provider = self.runtime.tariffs
        if provider is None:
            return slots
        out: list[Any] = []
        year: date | None = None
        counted = 0.0
        for slot in slots:
            day = dt_util.as_local(slot.start).date()
            rates = provider.tariffs_for(day)
            if rates.bonus_kwh_year is None or rates.bonus_used_kwh is None or not rates.solar_bonus:
                out.append(slot)
                continue
            start = provider.bonus_count_from(rates, day)
            if start != year:
                year, counted = start, float(rates.bonus_used_kwh)
            if counted >= rates.bonus_kwh_year:
                billed = billed_market(slot.start, slot.market, rates.resolution_minutes, self._markets_by_start.get)
                daylight = self._daylight(slot.start + timedelta(minutes=7, seconds=30))
                bonus = rates.bonus(billed, daylight, slot.start)
                if bonus:
                    battery = slot.sell_battery if slot.sell_battery is not None else slot.sell
                    slot = dataclasses.replace(
                        slot, sell=slot.sell - bonus, sell_battery=min(battery, slot.sell - bonus), no_battery_export=False, bonus_pct=None
                    )
            counted += max(slot.solar_kwh - slot.load_kwh, 0.0)
            out.append(slot)
        return out

    def _remember_markets(self, pairs: Iterable[tuple[datetime, float]]) -> None:
        """Quarter prices by start, so an hourly supplier's quarter gets the hour's average (P4)."""
        self._markets_by_start = {start: price for start, price in pairs}

    def _daylight(self, moment: datetime) -> bool:
        return is_up(self.hass, moment)

    def _note_known(self, source: list[PriceSlot], now: datetime) -> None:
        for day in {dt_util.as_local(s.start).date() for s in source}:
            self.known_at.setdefault(day, now)
        for day in sorted(self.known_at)[:-3]:
            del self.known_at[day]
