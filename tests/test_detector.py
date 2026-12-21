import inspect
from datetime import datetime, timedelta

import pytest

from well_event.detector import (
    BASELINE,
    CHOKE,
    RECENT,
    SIGNAL,
    BaselineClimb,
    ScalingDetector,
)
from well_event.quality import Reading

T0 = datetime(2016, 7, 4, 18, 0, 0)
MPA = 1_000_000.0
STEP = 0.5


def good(value: float) -> Reading:
    return Reading(value, "good", "ok")


def make(threshold: float | None = 0.03, scatter_factor: float = 0.0) -> ScalingDetector:
    return ScalingDetector(
        threshold,
        well_id="WELL-00021",
        dataset_file="WELL-00021_x.parquet",
        scatter_factor=scatter_factor,
    )


def step(detector, hours, pressure_mpa, choke=None, more=None):
    sensors = {SIGNAL: good(pressure_mpa * MPA)}
    if choke is not None:
        sensors[CHOKE] = choke if isinstance(choke, Reading) else good(float(choke))
    if more:
        sensors.update(more)
    return detector.update(T0 + timedelta(hours=hours), sensors)


def fill(feature, hours, pressure_mpa, step_hours=STEP):
    stamp = 0.0
    last = None
    while stamp <= hours + 1e-9:
        last = feature.update(T0 + timedelta(hours=stamp), pressure_mpa * MPA)
        stamp += step_hours
    return last


def fill_detector(detector, hours, pressure_mpa, choke=None):
    stamp = 0.0
    last = None
    while stamp <= hours + 1e-9:
        last = step(detector, stamp, pressure_mpa, choke=choke)
        stamp += STEP
    return last


def ready_hours() -> float:
    return BASELINE.total_seconds() / 3600 + RECENT.total_seconds() / 3600


def test_no_climb_until_baseline_and_recent_windows_exist():
    feature = BaselineClimb()
    assert fill(feature, ready_hours() - STEP, 2.13) is None
    climb = feature.update(T0 + timedelta(hours=ready_hours()), 2.13 * MPA)
    assert climb is not None
    assert climb.mpa == pytest.approx(0.0)
    assert climb.then_pa == pytest.approx(2.13 * MPA)
    assert climb.now_pa == pytest.approx(2.13 * MPA)


def test_climb_is_recent_median_minus_this_wells_baseline():
    feature = BaselineClimb()
    fill(feature, BASELINE.total_seconds() / 3600, 2.13)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    last = None
    while stamp <= ready_hours() + 1e-9:
        last = feature.update(T0 + timedelta(hours=stamp), 2.19 * MPA)
        stamp += STEP
    assert last is not None
    assert last.mpa == pytest.approx(0.06)
    assert last.then_pa == pytest.approx(2.13 * MPA)
    assert last.now_pa == pytest.approx(2.19 * MPA)


def test_a_slow_climb_of_six_hundredths_is_visible():
    detector = make(0.03)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    first = None
    while stamp <= ready_hours() + 3:
        observation = step(detector, stamp, 2.19)
        if observation.new_order:
            first = observation
            break
        stamp += STEP
    assert first is not None
    assert first.order is not None
    assert first.order.rise_mpa == pytest.approx(0.06)
    assert first.order.pressure_then_mpa == pytest.approx(2.13)
    assert first.order.pressure_now_mpa == pytest.approx(2.19)


def test_hourly_swing_with_a_flat_median_does_not_look_like_a_climb():
    feature = BaselineClimb()
    last = None
    stamp = 0.0
    while stamp <= ready_hours() + 1e-9:
        pressure = 2.20 if int(stamp * 2) % 2 == 0 else 2.06
        last = feature.update(T0 + timedelta(hours=stamp), pressure * MPA)
        stamp += STEP
    assert last is not None
    assert abs(last.mpa) < 0.02


def test_bad_current_value_gives_no_climb():
    feature = BaselineClimb()
    fill(feature, ready_hours(), 2.13)
    assert feature.update(T0 + timedelta(hours=ready_hours() + STEP), None) is None
    later = feature.update(T0 + timedelta(hours=ready_hours() + 2 * STEP), 2.13 * MPA)
    assert later is not None
    assert later.mpa == pytest.approx(0.0)


def test_closed_choke_does_not_raise_an_order():
    detector = make(0.03)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13, choke=0)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    observation = None
    while stamp <= ready_hours() + 3:
        observation = step(detector, stamp, 2.30, choke=0)
        stamp += STEP
    assert observation is not None
    assert observation.order is None
    assert observation.producing is False


def test_restart_back_to_the_old_pressure_does_not_ticket():
    detector = make(0.03)
    fill_detector(detector, ready_hours(), 2.13, choke=80)
    step(detector, ready_hours() + STEP, -0.08, choke=0)
    stamp = ready_hours() + 2 * STEP
    observation = None
    # Restart dips, then returns to the pressure from before the shutdown.
    while stamp <= ready_hours() + 2:
        observation = step(detector, stamp, 1.40, choke=80)
        stamp += STEP
    while stamp <= ready_hours() + ready_hours() + 4:
        observation = step(detector, stamp, 2.14, choke=80)
        stamp += STEP
    assert observation is not None
    assert observation.order is None


def test_a_shutdown_starts_a_new_baseline_and_does_not_ticket_the_restart():
    detector = make(0.03)
    fill_detector(detector, ready_hours(), 2.13, choke=80)
    # Shut in: choke closed and pressure collapsed.
    step(detector, ready_hours() + STEP, -0.08, choke=0)
    # Restart jumps well above the old baseline. That is not scaling.
    stamp = ready_hours() + 2 * STEP
    observation = None
    while stamp <= ready_hours() + ready_hours() + 2:
        observation = step(detector, stamp, 3.40, choke=80)
        stamp += STEP
    assert observation is not None
    assert observation.order is None


def test_collapsed_pressure_does_not_raise_an_order():
    detector = make(0.03)
    fill_detector(detector, ready_hours(), 2.13, choke=80)
    observation = step(detector, ready_hours() + STEP, -0.08, choke=0)
    assert observation.order is None
    assert observation.producing is False


def test_missing_choke_does_not_block_a_producing_climb():
    detector = make(0.03)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    observation = None
    while stamp <= ready_hours() + 3:
        observation = step(detector, stamp, 2.19, choke=Reading(None, "bad", "missing"))
        if observation.new_order:
            break
        stamp += STEP
    assert observation is not None
    assert observation.new_order is True
    assert observation.order.choke_opening_checked is False


def test_choke_moved_more_than_five_points_suppresses_the_order():
    detector = make(0.03)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13, choke=40)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    suppressed = None
    while stamp <= ready_hours() + 2:
        suppressed = step(detector, stamp, 2.19, choke=48)
        stamp += STEP
    assert suppressed is not None
    assert suppressed.rise_mpa == pytest.approx(0.06)
    assert suppressed.suppressed is True
    assert suppressed.order is None


def test_one_order_only():
    detector = make(0.03)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    first = None
    while stamp <= ready_hours() + 3:
        observation = step(detector, stamp, 2.19)
        if observation.new_order:
            first = observation
            break
        stamp += STEP
    assert first is not None
    later = step(detector, stamp + 2, 2.25)
    assert later.new_order is False
    assert later.order is first.order


def test_scatter_raises_the_threshold_on_a_noisy_well():
    detector = make(0.03, scatter_factor=4.0)
    stamp = 0.0
    while stamp <= BASELINE.total_seconds() / 3600 + 1e-9:
        pressure = 2.20 if int(stamp * 2) % 2 == 0 else 2.06
        step(detector, stamp, pressure, choke=70)
        stamp += STEP
    observation = None
    while stamp <= ready_hours() + 3:
        observation = step(detector, stamp, 2.19, choke=70)
        stamp += STEP
    assert observation is not None
    assert observation.order is None
    assert observation.threshold_mpa is not None
    assert observation.threshold_mpa > 0.03


def test_order_lists_good_and_bad_sensors_at_that_second():
    detector = make(0.03)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    observation = None
    while stamp <= ready_hours() + 3:
        observation = step(
            detector,
            stamp,
            2.19,
            more={
                "P-PDG": Reading(-1.18e42, "bad", "impossible"),
                "T-TPT": good(118.0),
                "MYSTERY": Reading(1.0, "uncertain", "unknown_tag"),
            },
        )
        if observation.new_order:
            break
        stamp += STEP
    order = observation.order
    assert order is not None
    assert "P-MON-CKP" in order.good_sensors
    assert order.bad_sensors["P-PDG"] == "impossible"
    assert order.uncertain_sensors == ("MYSTERY",)
    assert order.well_id == "WELL-00021"
    assert "baseline" in order.evidence


def test_the_detector_has_no_way_to_receive_a_label():
    params = list(inspect.signature(ScalingDetector.update).parameters)
    assert params == ["self", "timestamp", "sensors"]


def test_without_a_threshold_the_detector_only_measures():
    detector = make(None)
    fill_detector(detector, BASELINE.total_seconds() / 3600, 2.13)
    stamp = BASELINE.total_seconds() / 3600 + STEP
    observation = None
    while stamp <= ready_hours() + 1e-9:
        observation = step(detector, stamp, 2.19)
        stamp += STEP
    assert observation.rise_mpa == pytest.approx(0.06)
    assert observation.order is None
