"""Forecast scores in Home Assistant (VOORSTEL-plan-tegen-werkelijkheid-planner D).

Per local day of the last ``DAYS``: the error of each price forecast (``core.forecast_scores``),
of the solar forecast and of the use against the day-ahead plan, from what ZEPHYR keeps anyway.
For the diagnostics (``scores``) and the sensors of yesterday (``yesterday``), each worked out
once a day.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.util import dt as dt_util

from .core.forecast_scores import DAYS, load_day, price_day, solar_day, summary

if TYPE_CHECKING:
    from . import ZephyrRuntime

PRICE_SOURCES: Final = ("jeroen", "dyntarnl", "epex", "blend", "blend_jd")
"""The price forecasts scored (as the runs are named), each with a sensor."""


def scores_of(runtime: ZephyrRuntime) -> ForecastScores:
    """The runtime's one ``ForecastScores`` (made on first use)."""
    if runtime.forecast_scores is None:
        runtime.forecast_scores = ForecastScores(runtime)
    return runtime.forecast_scores  # type: ignore[no-any-return]


class ForecastScores:
    """The scores per day, worked out once a day (the day before today, and the history once)."""

    def __init__(self, runtime: ZephyrRuntime) -> None:
        self.runtime = runtime
        self._days: dict[str, dict[str, Any]] = {}
        self._for: date | None = None

    def _day(self, day: date) -> dict[str, Any]:
        runtime = self.runtime
        tz = dt_util.get_default_time_zone()
        out: dict[str, Any] = {"date": day.isoformat()}
        planner = runtime.planner
        source = getattr(planner, "price_forecast", None) if planner is not None else None
        actual = getattr(source, "actual", None)
        if source is not None and actual is not None:
            price = price_day(source._all_runs(), actual, day, tz)
            if price:
                out["price"] = price
        if runtime.costs is not None and (total := runtime.costs.days.get(day.isoformat())) is not None:
            load = load_day(total)
            if load is not None:
                out["load"] = load
        return out

    def _refresh(self) -> None:
        today = dt_util.now().date()
        if self._for == today:
            return
        self._for = today
        solar = {}
        if self.runtime.solar is not None:
            try:
                solar = {p.day.isoformat(): p for p in self.runtime.solar.day_pairs(DAYS)}
            except Exception:  # the solar record is a nice-to-have
                solar = {}
        days: dict[str, dict[str, Any]] = {}
        for back in range(1, DAYS + 1):
            day = today - timedelta(days=back)
            item = self._day(day)
            pairs = solar.get(day.isoformat())
            if pairs is not None and (scored := solar_day(pairs.forecast, pairs.real)) is not None:
                item["solar"] = scored
            if len(item) > 1:
                days[day.isoformat()] = item
        self._days = days

    def scores(self) -> dict[str, Any]:
        """For the diagnostics: the days and the means over the last 30 and 90 days."""
        self._refresh()
        days = [self._days[k] for k in sorted(self._days)]
        recent = [d for d in days if d["date"] >= (dt_util.now().date() - timedelta(days=30)).isoformat()]
        return {"days": days, "last_30": summary(recent), "last_90": summary(days)}

    def yesterday(self) -> dict[str, Any] | None:
        self._refresh()
        return self._days.get((dt_util.now().date() - timedelta(days=1)).isoformat())
