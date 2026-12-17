"""Planner: the cost log and learning the load profile (quarter closed, recorder, history).

Part of ``PlanRunner`` (planner_runner.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
)
from .core.aircos import learned_sparse, meter_groups
from .core.load_profile import HourEnergy, blocked_share, profile_from_history
from .core.plan_check import record_fields

if TYPE_CHECKING:
    pass

from . import planner_const
from .planner_const import HOUSE_HOURS_DAYS, LEARN_FROM_DAYS, MIN_FILL_HOURS, day_type, house_kwh
from .planner_runner_base import PlanRunnerBase


class LearningMixin(PlanRunnerBase):
    def quarter_closed(self, start: datetime, record: Mapping[str, Any], solar_known: bool) -> dict[str, Any]:
        """Learn from a closed cost quarter; return the plan fields for its record (B38)."""
        appliances = self.runtime.appliances
        energy = appliances.take_energy() if appliances is not None else 0.0
        # A water heater planned as kWh per day comes into the plan by its request: not in the house too.
        boilers = self.runtime.boilers
        energy += boilers.take_energy() if boilers is not None else 0.0
        # IDEE-evcc-plan-in-zephyr Z8: a charge point whose charging comes in by requests (fixed
        # blocks of EVCC) is not learned in the excluded profile, so it is not in the plan twice.
        linked = self._linked_consumers()
        double = appliances.take_double_energy(skip=linked) if appliances is not None else 0.0
        by_id = record.get("aircos_excluded_kwh") or {}
        double += sum(float(by_id.get(key) or 0.0) for key in linked)
        self._learn_quarter(start, record, solar_known, energy, double, self._rare_part(by_id, linked | self._double_ids()))
        self._save(30)
        key = dt_util.as_utc(start).isoformat()
        fields = record_fields(self.ahead.get(dt_util.as_local(start).date().isoformat(), {}).get(key))
        planned = self.by_quarter.get(key)
        if planned is not None:
            fields.update({"plan_action": planned[0], "plan_start_action": planned[0], "plan_cost": planned[1]})
            if key in self.changed_by:
                fields["plan_changed_why"] = self.changed_by[key]  # why the last plan that changed it ran
            if len(planned) > 2 and planned[2] is not None:
                fields["plan_soc"] = planned[2]  # what the plan valid at the start expected at the end
        return fields

    def _linked_consumers(self) -> set[str]:
        """Consumers not learned in the excluded profile: linked to requests (Z8), and the ones set
        to irregular (OPDRACHT-onregelmatige-verbruiker-niet-voorspellen; default a charge point)."""
        flexible = self.runtime.flexible
        linked = flexible.linked_consumers(dt_util.utcnow()) if flexible is not None else set()
        return linked | self.irregular_ids()

    def _rare_part(self, by_id: Mapping[str, Any], linked: set[str]) -> float:
        """The excluded use of the meters without an air conditioner or heat pump (and not linked):
        the sparse profile's part. A shared meter gives its members the same value: count it once."""
        total = 0.0
        for group in meter_groups(self.aircos):
            if learned_sparse(group.members) and not any(a.id in linked for a in group.members):
                total += float(by_id.get(group.members[0].id) or 0.0)
        return total

    def _keep_house_hour(self, start: datetime, kwh: float) -> None:
        """The house use of a complete hour, kept ``HOUSE_HOURS_DAYS`` days (the line against the
        outdoor temperature; IDEE-huis-op-buitentemperatuur-zonder-meter)."""
        key = dt_util.as_utc(start).replace(minute=0, second=0, microsecond=0).isoformat()
        self.house_hours[key] = round(max(kwh, 0.0), 4)
        if len(self.house_hours) > HOUSE_HOURS_DAYS * 24 + 48:
            for old in sorted(self.house_hours)[: len(self.house_hours) - HOUSE_HOURS_DAYS * 24]:
                del self.house_hours[old]

    def _double_ids(self) -> set[str]:
        """Large consumers that are also a planned appliance: their runs are in ``double_kwh``."""
        appliances = self.runtime.appliances
        if appliances is None:
            return set()
        return {c.id for c in appliances.doubles().values() if c.not_from_battery}

    def irregular_ids(self) -> set[str]:
        from .core.aircos import is_irregular

        return {a.id for a in self.aircos if is_irregular(a)}

    def _plugs(self) -> list[str]:
        appliances = self.runtime.appliances
        return appliances.plug_entities if appliances is not None else []

    def _learn_quarter(
        self,
        start: datetime,
        record: Mapping[str, Any],
        solar_known: bool,
        appliance_kwh: float = 0.0,
        double_kwh: float = 0.0,
        rare_kwh: float = 0.0,
    ) -> None:
        local = dt_util.as_local(start)
        hour_start = local.replace(minute=0, second=0, microsecond=0).isoformat()
        if self.hour.get("start") != hour_start:
            self.hour = {"start": hour_start, "kwh": 0.0, "quarters": 0, "excluded_kwh": 0.0, "vacation": False}
        vacation = self.runtime.vacation
        if record.get("vacation") or (vacation is not None and vacation.was(start)):
            self.hour["vacation"] = True
        kwh = house_kwh(record, solar_known) if record.get("complete") else None
        if kwh is not None:
            excluded = float(record.get("excluded_kwh") or 0.0)
            # B41: the house without the excluded load; that load is learned apart.
            # B36: without the appliances on plugs too; their planned runs come on top.
            self.hour["kwh"] += max(kwh - excluded - appliance_kwh, 0.0)
            self.hour["excluded_kwh"] = self.hour.get("excluded_kwh", 0.0) + excluded
            # An appliance that is also an excluded large consumer: its runs are planned on top.
            self.hour["double_kwh"] = self.hour.get("double_kwh", 0.0) + min(double_kwh, excluded)
            self.hour["rare_kwh"] = self.hour.get("rare_kwh", 0.0) + min(rare_kwh, excluded)
            self.hour["appliance_kwh"] = self.hour.get("appliance_kwh", 0.0) + min(appliance_kwh, max(kwh - excluded, 0.0))
            self.hour["quarters"] += 1
        if local.minute == 45:
            if self.hour["quarters"] == 4 and self.hour.get("vacation"):
                # B42: away hours go into the vacation profile only (house and air conditioner together).
                total = self.hour["kwh"] + self.hour.get("excluded_kwh", 0.0) + self.hour.get("appliance_kwh", 0.0)
                self.vacation_profile.learn(day_type(local, self.workdays), local.hour, total)
            elif self.hour["quarters"] == 4:
                self.profile.learn(day_type(local, self.workdays), local.hour, self.hour["kwh"], local.date().isoformat())
                self._keep_house_hour(local, self.hour["kwh"])
                self._check_profile()
                if self.excluded_entity:
                    aside = max(self.hour.get("excluded_kwh", 0.0) - self.hour.get("double_kwh", 0.0), 0.0)
                    rare = min(self.hour.get("rare_kwh", 0.0), aside)
                    kind = day_type(local, self.workdays)
                    self.excluded_profile.learn(kind, local.hour, aside - rare)
                    self.rare_profile.learn(kind, local.hour, rare)
            self.hour = {}

    def _battery_entity(self) -> str:
        registry = er.async_get(self.hass)
        found = registry.async_get_entity_id("sensor", DOMAIN, f"{self.entry_id}_power")
        return found or "sensor.zephyr_power"

    async def _check_days(self, days: list[date]) -> None:
        """Ask the Workday integration (action ``workday.check_date``) about days not known yet."""
        if not self.workday_entity:
            return
        for day in days:
            if day in self.workdays:
                continue
            try:
                response = await self.hass.services.async_call(
                    "workday",
                    "check_date",
                    {"entity_id": self.workday_entity, "check_date": day},
                    blocking=True,
                    return_response=True,
                )
            except Exception as err:  # Workday missing or not loaded: the weekday rule stays
                LOGGER.debug("Workday check for %s failed: %s", day, err)
                return
            answer = (response or {}).get(self.workday_entity)
            if isinstance(answer, Mapping) and "workday" in answer:
                self.workdays[day] = bool(answer["workday"])
        for old in [d for d in self.workdays if d < dt_util.now().date() - timedelta(days=LEARN_FROM_DAYS + 2)]:
            del self.workdays[old]

    async def _learn_from_recorder(self) -> int:
        """First fill from the recorder's hourly statistics (§2.3): house = import − export + solar − battery.

        Uses the cost log's DSMR counters, the solar counter and the mean of ZEPHYR's battery
        power. Only complete hours (every counter and the battery known) count. Returns the
        number of hours learned; the profile is replaced only from ``MIN_FILL_HOURS`` on.
        """
        costs = self.runtime.costs
        if costs is None or not costs.import_counters:
            self._fill_reason = "no_counters"
            return 0
        if "recorder" not in self.hass.config.components:
            self._fill_reason = "no_recorder"
            return 0
        battery = self._battery_entity()
        solar = costs.solar_entities
        excluded = self.excluded_entity
        appliances = self.runtime.appliances
        # §4: not waiting for the plugs' history; the background fill runs once more after it.
        self._fill_waits_for_plugs = appliances is not None and appliances.history_pending
        runs = appliances.run_energy_per_hour() if appliances is not None else {}
        doubles = appliances.double_energy_per_hour(skip=self._linked_consumers()) if appliances is not None else {}
        ids = [
            *costs.import_counters,
            *costs.export_counters,
            battery,
            *solar,
            *dict.fromkeys(a.energy_entity for a in self.aircos),
        ]
        end = dt_util.now().replace(minute=0, second=0, microsecond=0)
        start = end - timedelta(days=LEARN_FROM_DAYS)
        stats = await planner_const.hourly_statistics(self.hass, start, end, ids)  # looked up here: tests replace it
        await self._check_days([start.date() + timedelta(days=d) for d in range(LEARN_FROM_DAYS + 1)])
        modes: dict[str, list[tuple[datetime, str | None]] | None] = {}
        for airco in self.aircos:
            modes[airco.id] = (
                await planner_const.climate_history(self.hass, start, end, airco.climate_entity) if airco.climate_entity else None
            )

        def by_hour(entity: str, field: str) -> dict[float, float]:
            out: dict[float, float] = {}
            for row in stats.get(entity, []):
                value = row.get(field)
                begin = row.get("start")
                if value is None or begin is None:
                    continue
                key = begin.timestamp() if isinstance(begin, datetime) else float(begin)
                out[key] = float(value)
            return out

        imports = [by_hour(e, "change") for e in costs.import_counters]
        exports = [by_hour(e, "change") for e in costs.export_counters]
        solar_parts = [by_hour(e, "change") for e in solar]
        battery_rows = by_hour(battery, "mean")
        if not battery_rows:
            # §5: without the battery's history no hour is complete; say so instead of nothing.
            self._fill_reason = "no_battery_history"
            LOGGER.debug("Recorder has no hourly statistics of the battery power: no consumption profile from it")
            return 0
        groups = meter_groups(self.aircos)
        linked = self._linked_consumers()
        aside_ids = linked | self._double_ids()  # not in the sparse part: already aside
        excluded_rows = {g.key: by_hour(g.energy_entity, "change") for g in groups}
        hours: list[HourEnergy] = []
        # OPDRACHT-profiel-uitschieter §2.2: the hour after a gap in a meter counter holds all that was
        # used during the gap (one hour of 16 kWh): skipped, like the gap itself.
        first = min(min(rows) for rows in imports + exports if rows) if any(imports + exports) else None
        for key, mean_w in battery_rows.items():
            parts = [rows.get(key) for rows in imports + exports]
            suns = [rows.get(key) for rows in solar_parts]
            sun = None if any(s is None for s in suns) else sum(s for s in suns if s is not None)
            if any(p is None for p in parts) or sun is None:
                continue
            if first is not None and key > first and any(rows and key - 3600 not in rows for rows in imports + exports):
                self._gap_hours_skipped += 1
                continue
            begin = dt_util.utc_from_timestamp(key)
            vacation = self.runtime.vacation
            if vacation is not None and vacation.was(begin):
                continue  # B42: not into the normal profile
            aside = 0.0
            linked_kwh = 0.0
            rare_kwh = 0.0
            used_all = [(g, excluded_rows[g.key].get(key)) for g in groups]
            if any(used is None for _, used in used_all):
                continue  # the house without the excluded loads is unknown for this hour
            for group, used in used_all:
                # A shared meter runs excluded while any of its climates does (at most the whole hour).
                histories = [modes.get(a.id) for a in group.members]
                if any(h is None for h in histories):
                    share = 1.0
                else:
                    end_h = begin + timedelta(hours=1)
                    # OPDRACHT-airco-standen: each member with its own modes.
                    share = min(
                        1.0,
                        sum(
                            blocked_share(h, begin, end_h, a.excluded_modes)
                            for a, h in zip(group.members, histories, strict=True)
                            if h is not None
                        ),
                    )
                part = max(used or 0.0, 0.0) * share
                aside += part
                if any(a.id in linked for a in group.members):
                    linked_kwh += part  # Z8: its charging comes in by requests
                elif learned_sparse(group.members) and not any(a.id in aside_ids for a in group.members):
                    rare_kwh += part
            n = len(imports)
            hours.append(
                HourEnergy(
                    start=dt_util.as_local(begin),
                    import_kwh=sum(p for p in parts[:n] if p is not None),
                    export_kwh=sum(p for p in parts[n:] if p is not None),
                    solar_kwh=sun,
                    battery_kwh=mean_w / 1000,
                    excluded_kwh=aside,
                    # B36: the plugs' use in real runs (known from the recorder's raw history);
                    # pulses of something else on a plug (a boiling-water tap) stay in the house.
                    appliance_kwh=runs.get(begin, 0.0),
                    double_kwh=min(doubles.get(begin, 0.0) + linked_kwh, aside),
                    rare_kwh=rare_kwh,
                )
            )
        if len(hours) < MIN_FILL_HOURS:
            self._fill_reason = "too_few_hours"
            LOGGER.debug("Recorder gave %s complete hours for the consumption profile: too few", len(hours))
            return len(hours)
        self.profile = profile_from_history(hours, workdays=self.workdays)
        for hour in hours:
            self._keep_house_hour(hour.start, hour.house_kwh)
        if excluded:
            self.excluded_profile = profile_from_history(hours, excluded=True, workdays=self.workdays)
            self.rare_profile = profile_from_history(hours, workdays=self.workdays, rare=True)
        self.hour = {}
        self.profile_source = f"recorder ({len(hours)} h)"
        LOGGER.debug("Consumption profile filled from %s recorder hours", len(hours))
        self._save(10)
        return len(hours)

    async def _learn_from_history(self) -> None:
        costs = self.runtime.costs
        if costs is None:
            return
        today = dt_util.now().date()
        records = await costs.async_records(today - timedelta(days=LEARN_FROM_DAYS), today)
        solar_known = bool(costs.solar_entities)
        for record in records:
            self._learn_quarter(datetime.fromisoformat(record["start"]), record, solar_known)
        if records:
            self.profile_source = "cost log"
            LOGGER.debug("Consumption profile filled from %s cost quarters", len(records))
            self._save(10)
