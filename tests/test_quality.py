from datetime import datetime, timedelta

from well_event.quality import QualityTracker
from well_event.tags import FREEZE_SECONDS


T0 = datetime(2018, 6, 18, 10, 30, 0)


def reasons(tracker: QualityTracker, name: str, values: list[float | None], start: datetime = T0) -> list[str]:
    out = []
    for index, value in enumerate(values):
        reading = tracker.update(start + timedelta(seconds=index), {name: value})[name]
        out.append(reading.reason)
    return out


def test_missing_sample_is_bad_and_does_not_reset_a_flat_run():
    tracker = QualityTracker(freeze_seconds=10)
    assert tracker.update(T0, {"P-TPT": 20_000_000.0})["P-TPT"].reason == "ok"
    assert tracker.update(T0 + timedelta(seconds=1), {"P-TPT": None})["P-TPT"].reason == "missing"
    later = tracker.update(T0 + timedelta(seconds=10), {"P-TPT": 20_000_000.0})["P-TPT"]
    assert later.reason == "frozen"


def test_nan_is_missing():
    tracker = QualityTracker(freeze_seconds=10)
    reading = tracker.update(T0, {"P-MON-CKP": float("nan")})["P-MON-CKP"]
    assert reading.quality == "bad"
    assert reading.reason == "missing"


def test_sentinel_pressure_is_impossible():
    tracker = QualityTracker(freeze_seconds=3)
    reading = tracker.update(T0, {"P-PDG": -1.180116e42})["P-PDG"]
    assert reading.quality == "bad"
    assert reading.reason == "impossible"


def test_zero_pressure_is_impossible():
    tracker = QualityTracker(freeze_seconds=3)
    reading = tracker.update(T0, {"P-PDG": 0.0})["P-PDG"]
    assert reading.reason == "impossible"


def test_live_pressure_stays_good_while_it_moves():
    tracker = QualityTracker(freeze_seconds=3)
    got = reasons(tracker, "P-MON-CKP", [9_980_000.0, 9_981_000.0, 9_982_000.0])
    assert got == ["ok", "ok", "ok"]


def test_pressure_becomes_frozen_when_the_elapsed_time_reaches_the_window():
    tracker = QualityTracker(freeze_seconds=3)
    assert tracker.update(T0, {"P-TPT": 20_000_000.0})["P-TPT"].reason == "ok"
    assert tracker.update(T0 + timedelta(seconds=2), {"P-TPT": 20_000_000.0})["P-TPT"].reason == "ok"
    assert tracker.update(T0 + timedelta(seconds=3), {"P-TPT": 20_000_000.0})["P-TPT"].reason == "frozen"


def test_historian_hold_under_four_hours_stays_good():
    tracker = QualityTracker()
    assert FREEZE_SECONDS == 4 * 60 * 60
    assert tracker.update(T0, {"T-TPT": 118.2})["T-TPT"].reason == "ok"
    three_hours = tracker.update(T0 + timedelta(hours=3), {"T-TPT": 118.2})["T-TPT"]
    four_hours = tracker.update(T0 + timedelta(hours=4), {"T-TPT": 118.2})["T-TPT"]
    assert three_hours.reason == "ok"
    assert four_hours.reason == "frozen"


def test_freeze_resets_when_the_pressure_moves_again():
    tracker = QualityTracker(freeze_seconds=2)
    assert tracker.update(T0, {"P-TPT": 20_000_000.0})["P-TPT"].reason == "ok"
    assert tracker.update(T0 + timedelta(seconds=2), {"P-TPT": 20_000_000.0})["P-TPT"].reason == "frozen"
    assert tracker.update(T0 + timedelta(seconds=3), {"P-TPT": 20_100_000.0})["P-TPT"].reason == "ok"


def test_valve_held_shut_stays_good():
    tracker = QualityTracker(freeze_seconds=2)
    got = reasons(tracker, "ESTADO-DHSV", [0.0, 0.0, 0.0])
    assert got == ["ok", "ok", "ok"]


def test_choke_opening_held_steady_stays_good():
    tracker = QualityTracker(freeze_seconds=2)
    got = reasons(tracker, "ABER-CKP", [40.0, 40.0, 40.0])
    assert got == ["ok", "ok", "ok"]


def test_zero_flow_stays_good():
    tracker = QualityTracker(freeze_seconds=2)
    got = reasons(tracker, "QGL", [0.0, 0.0, 0.0])
    assert got == ["ok", "ok", "ok"]


def test_dead_downhole_temperature_is_impossible():
    tracker = QualityTracker(freeze_seconds=3)
    reading = tracker.update(T0, {"T-PDG": -1.711613e38})["T-PDG"]
    assert reading.reason == "impossible"


def test_unknown_tag_is_uncertain():
    tracker = QualityTracker()
    reading = tracker.update(T0, {"MYSTERY": 1.0})["MYSTERY"]
    assert reading.quality == "uncertain"
