"""OPDRACHT-mix-pv-in-ac-poort (d, b): a way out for a Mix's AC-coupled solar."""

from __future__ import annotations

from zephyr_core.ac_pv_outlet import BACKOFF_S, OUTLET_W, OutletState, adjust

STOP = {"inputLimit": 0, "outputLimit": 0, "smartMode": 1}
STANDBY = {"inputLimit": 0, "outputLimit": 0, "smartMode": 0}


def _adjust(props: dict[str, int], state: OutletState, now: float, **kw: object) -> dict[str, int] | None:
    args: dict[str, object] = {"ac_mode": 2, "soc": 40.0, "ceil_soc": 100.0, "sun_expected_kw": 0.5, "curtail_now": False}
    args.update(kw)
    return adjust(props, state=state, now=now, **args)  # type: ignore[arg-type]


def test_a_stopped_mix_charges_a_little_while_sun_is_expected() -> None:
    state = OutletState()
    assert _adjust(STOP, state, 0) == {"acMode": 1, "inputLimit": OUTLET_W, "outputLimit": 0, "smartMode": 1}
    assert _adjust(STANDBY, state, 1, ac_mode=1) == {"inputLimit": OUTLET_W, "outputLimit": 0, "smartMode": 1}
    assert _adjust(STOP, OutletState(), 0, sun_expected_kw=0.05) is None  # no sun expected: as the engine says
    charging = {"inputLimit": 600, "outputLimit": 0, "smartMode": 1}
    assert _adjust(charging, state, 2) is None  # the engine charges already


def test_the_outlet_closes_when_it_charged_from_the_grid() -> None:
    state = OutletState()
    _adjust(STOP, state, 0)
    for t in range(0, 130, 10):
        state.observe(t, 20.0)  # no AC solar: the 150 W came from the grid
    assert state.since is None and state.backoff_until == 120 + BACKOFF_S
    assert _adjust(STOP, state, 200) is None  # waits
    assert _adjust(STOP, state, 120 + BACKOFF_S + 1) is not None  # and tries again


def test_the_outlet_stays_while_the_sun_comes_through() -> None:
    state = OutletState()
    _adjust(STOP, state, 0)
    for t in range(0, 300, 10):
        state.observe(t, 400.0)
    assert state.since == 0 and state.backoff_until == 0


def test_full_the_ac_solar_passes_through() -> None:
    state = OutletState()
    for t in range(0, 60, 10):
        state.observe(t, 560.0)
    low = {"inputLimit": 0, "outputLimit": 200, "smartMode": 1}
    assert _adjust(low, state, 60, soc=99.5) == {"outputLimit": 560, "inputLimit": 0, "smartMode": 1}
    assert _adjust(STOP, state, 60, soc=99.5, ac_mode=1) == {"acMode": 2, "outputLimit": 560, "inputLimit": 0, "smartMode": 1}
    assert _adjust(low, state, 60, soc=99.5, curtail_now=True) is None  # negative price, curtailing: no
    high = {"inputLimit": 0, "outputLimit": 900, "smartMode": 1}
    assert _adjust(high, state, 60, soc=99.5) is None  # delivers more already


def test_near_the_minimum_it_is_lifted_first() -> None:
    """Below its minimum the Mix lets no AC solar in: charge 300 W up to minimum + 2 %, no back-off."""
    state = OutletState()
    lift = _adjust(STOP, state, 0, soc=9.0, floor_soc=10.0)
    assert lift == {"acMode": 1, "inputLimit": 300, "outputLimit": 0, "smartMode": 1}
    for t in range(0, 300, 10):
        state.observe(t, 0.0)
    assert state.backoff_until == 0  # no back-off while lifting
    assert _adjust({"inputLimit": 300, "outputLimit": 0, "smartMode": 1}, state, 300, soc=11.0, floor_soc=10.0, ac_mode=1) is None
    assert _adjust(STOP, state, 310, soc=12.0, floor_soc=10.0)["inputLimit"] == OUTLET_W  # above: the outlet
    assert _adjust(STOP, OutletState(), 0, soc=9.0, floor_soc=10.0, sun_expected_kw=0.0) is None  # no sun: as now


def test_offgrid_inverter_only_passes_when_full() -> None:
    """28-12: a 2400 AC+ takes the solar of its off-grid socket in by itself; only with a full
    battery it had nowhere to go. ``pass_only``: no outlet or lift, but the full rule."""
    state = OutletState()
    stop = {"acMode": 1, "inputLimit": 0, "outputLimit": 0, "smartMode": 1}
    assert (
        adjust(
            dict(stop),
            state=state,
            now=0,
            ac_mode=1,
            soc=50,
            ceil_soc=100,
            floor_soc=10,
            sun_expected_kw=2,
            curtail_now=False,
            pass_only=True,
        )
        is None
    )
    assert (
        adjust(
            dict(stop),
            state=state,
            now=0,
            ac_mode=1,
            soc=11,
            ceil_soc=100,
            floor_soc=10,
            sun_expected_kw=2,
            curtail_now=False,
            pass_only=True,
        )
        is None
    )
    # Full, the inverter held back (no sun seen): a 150 W way out to get it going.
    out = adjust(dict(stop), state=state, now=0, ac_mode=1, soc=100, ceil_soc=100, sun_expected_kw=2, curtail_now=False, pass_only=True)
    assert out == {"acMode": 2, "outputLimit": 150, "inputLimit": 0, "smartMode": 1}
    # Then it follows what the inverter gives.
    state.observe(10, 820)
    out = adjust(dict(stop), state=state, now=20, ac_mode=2, soc=100, ceil_soc=100, sun_expected_kw=2, curtail_now=False, pass_only=True)
    assert out == {"outputLimit": 820, "inputLimit": 0, "smartMode": 1}
    assert state.fed_in
    # Not at a negative price with curtailing on, and not without sun expected.
    assert (
        adjust(
            dict(stop), state=OutletState(), now=0, ac_mode=1, soc=100, ceil_soc=100, sun_expected_kw=2, curtail_now=True, pass_only=True
        )
        is None
    )
    assert (
        adjust(
            dict(stop), state=OutletState(), now=0, ac_mode=1, soc=100, ceil_soc=100, sun_expected_kw=0, curtail_now=False, pass_only=True
        )
        is None
    )
