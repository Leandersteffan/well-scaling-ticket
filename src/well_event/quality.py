"""Online sensor quality for one well stream.

Each new sample is judged from the samples already seen. A flat pressure
becomes bad only once it has stayed identical for the freeze window, which is
how an operator would notice it on a live screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from well_event.tags import (
    FREEZE_SECONDS,
    PRESSURE_MAX_PA,
    PRESSURE_MIN_PA,
    SENTINEL_ABS,
    TEMPERATURE_MAX_C,
    TEMPERATURE_MIN_C,
    VALVE_STATES,
    kind_of,
)


@dataclass(frozen=True)
class Reading:
    value: float | None
    quality: str
    reason: str


def _missing(value: float | None) -> Reading:
    return Reading(value, "bad", "missing")


def _bad(value: float | None, reason: str) -> Reading:
    return Reading(value, "bad", reason)


def _good(value: float) -> Reading:
    return Reading(value, "good", "ok")


def _impossible_magnitude(value: float) -> bool:
    return value != value or abs(value) >= SENTINEL_ABS


class QualityTracker:
    def __init__(self, freeze_seconds: int = FREEZE_SECONDS) -> None:
        if freeze_seconds < 1:
            raise ValueError("freeze_seconds must be at least 1")
        self.freeze_seconds = freeze_seconds
        self._run: dict[str, tuple[float, datetime]] = {}

    def update(self, timestamp: datetime, values: dict[str, float | None]) -> dict[str, Reading]:
        judged: dict[str, Reading] = {}
        for name, value in values.items():
            kind = kind_of(name)
            if kind == "label":
                continue
            judged[name] = self._one(name, kind, value, timestamp)
        return judged

    def _one(self, name: str, kind: str, value: float | None, timestamp: datetime) -> Reading:
        if value is None or (isinstance(value, float) and value != value):
            return _missing(value)

        if kind == "unknown":
            return Reading(value, "uncertain", "unknown_tag")

        if kind == "valve":
            if float(value) in VALVE_STATES:
                return _good(float(value))
            return _bad(float(value), "impossible")

        if kind == "opening":
            if _impossible_magnitude(value) or value < 0 or value > 100:
                return _bad(float(value), "impossible")
            return _good(float(value))

        if kind == "pressure":
            if _impossible_magnitude(value) or value < PRESSURE_MIN_PA or value > PRESSURE_MAX_PA or value == 0:
                self._run.pop(name, None)
                return _bad(float(value), "impossible")
            return self._freeze_or_good(name, float(value), timestamp)

        if kind == "temperature":
            if _impossible_magnitude(value) or value < TEMPERATURE_MIN_C or value > TEMPERATURE_MAX_C:
                self._run.pop(name, None)
                return _bad(float(value), "impossible")
            return self._freeze_or_good(name, float(value), timestamp)

        if kind == "flow":
            if _impossible_magnitude(value):
                return _bad(float(value), "impossible")
            return _good(float(value))

        return Reading(float(value), "uncertain", "unknown_tag")

    def _freeze_or_good(self, name: str, value: float, timestamp: datetime) -> Reading:
        started = self._run.get(name)
        if started is None or started[0] != value:
            self._run[name] = (value, timestamp)
            return _good(value)
        if timestamp - started[1] >= timedelta(seconds=self.freeze_seconds):
            return _bad(value, "frozen")
        return _good(value)
