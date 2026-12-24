"""The blend of the price forecasts (``core.forecast_blend``)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from zephyr_core.forecast_blend import blend_run, source_skill, weights_for

T0 = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)


def _day(moment: datetime) -> date:
    return moment.date()


def _run(day: date, values: list[float], band: float = 0.0) -> dict:
    start = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(days=1)
    return {
        "day": day.isoformat(),
        "slots": [[(start + timedelta(minutes=15 * i)).isoformat(), v, v - band, v + band] for i, v in enumerate(values)],
    }


def test_without_history_the_blend_is_the_plain_mean_of_the_sources_that_forecast() -> None:
    day = date(2026, 12, 10)
    runs = {"a": _run(day, [0.30, 0.30, 0.30]), "b": _run(day, [0.20, 0.20])}
    out = blend_run(day.isoformat(), "x", runs, {}, _day, 2)
    assert out is not None and out["sources"] == ["a", "b"]
    assert [s[1] for s in out["slots"]] == [pytest.approx(0.25), pytest.approx(0.25)]  # the third: one source only
    assert out["weights"]["1"] == {"a": 0.5, "b": 0.5}
    assert blend_run(day.isoformat(), "x", {"a": runs["a"]}, {}, _day, 2) is None


def test_the_offset_and_the_weight_follow_the_past_errors() -> None:
    """a is always 0.10 too high, b is unbiased but noisy (±0.03). After ten days a's offset is taken
    off and the blend is closer to the real price than either source."""
    real = 0.20
    history = {"a": [], "b": []}
    for back in range(10, 0, -1):
        day = date(2026, 12, 20) - timedelta(days=back)
        history["a"].append(_run(day, [real + 0.10] * 96))
        history["b"].append(_run(day, [real + (0.03 if i % 2 else -0.03) for i in range(96)]))
    skills = {n: source_skill(r, lambda m: real, _day, "2026-12-20") for n, r in history.items()}
    assert skills["a"][1] == (pytest.approx(0.10), pytest.approx(0.10), 960)
    assert skills["b"][1][0] == pytest.approx(0.03) and skills["b"][1][1] == pytest.approx(0.0)
    weights = weights_for(skills, 1)
    assert weights["a"][1] == pytest.approx(0.10 * 960 / 1160)  # most of the offset, shrunk a little
    today = date(2026, 12, 20)
    runs = {"a": _run(today, [real + 0.10] * 96), "b": _run(today, [real + (0.03 if i % 2 else -0.03) for i in range(96)])}
    out = blend_run(today.isoformat(), "x", runs, skills, _day, 2)
    assert out is not None
    blend_error = sum(abs(s[1] - real) for s in out["slots"]) / 96
    assert blend_error < 0.03  # better than b (0.03) and far better than a (0.10)


def test_only_earlier_days_count() -> None:
    day = date(2026, 12, 10)
    runs = [_run(day, [0.50] * 4)]
    assert source_skill(runs, lambda m: 0.20, _day, day.isoformat()) == {}
    assert source_skill(runs, lambda m: 0.20, _day, "2026-12-11")[1][2] == 4


def test_a_source_that_repeats_another_does_not_count_twice() -> None:
    """gratiz: DynTarNL already uses EpexPredictor. Here c makes exactly b's errors, a its own of the
    same size. Weighted per source, b's view gets 2/3; from the covariance a and b's view get
    half each, and a quarter where only a and c forecast still gets a fair blend."""
    from zephyr_core.forecast_blend import covariance_weights, source_errors

    real = 0.20
    noise_a = [0.03 if (i * 7) % 3 else -0.03 for i in range(96)]
    noise_b = [0.03 if i % 2 else -0.03 for i in range(96)]
    history: dict[str, list[dict]] = {"a": [], "b": [], "c": []}
    for back in range(10, 0, -1):
        day = date(2026, 12, 20) - timedelta(days=back)
        history["a"].append(_run(day, [real + n for n in noise_a]))
        history["b"].append(_run(day, [real + n for n in noise_b]))
        history["c"].append(_run(day, [real + n for n in noise_b]))
    errors = source_errors(history, lambda m: real, _day, "2026-12-20")
    assert len(errors[1]) == 960 and set(next(iter(errors[1].values()))) == {"a", "b", "c"}
    cov = covariance_weights(["a", "b", "c"], errors[1], {})
    assert cov is not None and cov["a"] == pytest.approx(0.5, abs=0.05)
    assert cov["b"] + cov["c"] == pytest.approx(0.5, abs=0.05)
    skills = {n: source_skill(r, lambda m: real, _day, "2026-12-20") for n, r in history.items()}
    assert weights_for(skills, 1)["a"][0] == pytest.approx(1 / 3, abs=0.01)  # per source: counted twice
    assert weights_for(skills, 1, errors)["a"][0] == pytest.approx(0.5, abs=0.05)


def test_the_covariance_drops_a_source_that_only_adds_noise() -> None:
    """A source whose errors are b's, only larger, adds nothing: (almost) no weight, never negative."""
    from zephyr_core.forecast_blend import covariance_weights

    errors = {f"q{i}": {"b": e, "c": e * 1.5} for i, e in enumerate([0.03, -0.03, 0.02, -0.01] * 1000)}
    cov = covariance_weights(["b", "c"], errors, {})
    assert cov is not None and cov["c"] < 0.05 and cov["b"] > 0.95 and min(cov.values()) >= 0
