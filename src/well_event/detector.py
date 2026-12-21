"""Online rule for scaling in the production choke (PCK).

The rule is handed one second at a time: a timestamp and the graded sensors.
It has no argument for the class label or the state label, and it only
remembers seconds that have already been played.

Each well is compared with its own earlier producing hours. Scale building up
inside the production choke narrows it, so the pressure upstream of the choke
(P-MON-CKP) climbs over hours. A well that is shut in, or whose choke is
closed, is not asked for a scaling ticket. An operator moving the choke does
the same thing on purpose, which is why a moving choke opening (ABER-CKP)
silences the alert when that sensor can be trusted.
"""

from __future__ import annotations

import statistics
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Mapping

from well_event.quality import Reading
from well_event.workorder import WorkOrder

SIGNAL = "P-MON-CKP"
CHOKE = "ABER-CKP"
BASELINE = timedelta(hours=4)
RECENT = timedelta(hours=4)
WINDOW = RECENT
PERSIST = timedelta(hours=1)
CHOKE_TOLERANCE_PCT = 5.0
CHOKE_SHUT_PCT = 5.0
PRODUCING_MIN_PA = 300_000.0
PA_PER_MPA = 1_000_000.0
RECOMPUTE_SECONDS = 60


@dataclass(frozen=True)
class Rise:
    mpa: float
    then_time: datetime
    then_pa: float
    now_pa: float
    scatter_mpa: float


def _median(values: list[float]) -> float:
    return float(statistics.median(values))


def _mad(values: list[float], median: float) -> float:
    return float(statistics.median([abs(value - median) for value in values]))


class BaselineClimb:
    """Recent median minus this well's own earlier median.

    Only producing samples enter the baseline or the recent window. There is
    no climb until both windows have been filled with already played seconds.
    The baseline is frozen once its hours have passed. Later seconds do not
    rewrite it.
    """

    def __init__(self, baseline: timedelta = BASELINE, recent: timedelta = RECENT) -> None:
        self.baseline = baseline
        self.recent = recent
        self._start: datetime | None = None
        self._baseline: list[float] = []
        self._baseline_median: float | None = None
        self._scatter_pa: float | None = None
        self._baseline_end: datetime | None = None
        self._recent: deque[tuple[datetime, float]] = deque()
        self._cache: Rise | None = None
        self._cache_time: datetime | None = None

    @property
    def scatter_mpa(self) -> float | None:
        if self._scatter_pa is None:
            return None
        return self._scatter_pa / PA_PER_MPA

    @property
    def baseline_median_pa(self) -> float | None:
        return self._baseline_median

    def update(self, timestamp: datetime, value_pa: float | None, producing: bool = True) -> Rise | None:
        if value_pa is None:
            self._cache = None
            self._cache_time = None
            return None
        if not producing:
            # A shutdown ends this operating stretch. The next producing hours
            # start a new baseline, so a restart is not compared with the well
            # as it was before it was shut in. A missing sample does not do this.
            self._start = None
            self._baseline.clear()
            self._baseline_median = None
            self._scatter_pa = None
            self._baseline_end = None
            self._recent.clear()
            self._cache = None
            self._cache_time = None
            return None
        if self._start is None:
            self._start = timestamp
        if self._baseline_median is None:
            if timestamp - self._start < self.baseline:
                self._baseline.append(value_pa)
                return None
            if not self._baseline:
                self._baseline.append(value_pa)
            median = _median(self._baseline)
            self._baseline_median = median
            self._scatter_pa = _mad(self._baseline, median)
            self._baseline_end = self._start + self.baseline
            self._baseline.clear()
        self._recent.append((timestamp, value_pa))
        cutoff = timestamp - self.recent
        while self._recent and self._recent[0][0] <= cutoff:
            self._recent.popleft()
        if self._start is None or timestamp - self._start < self.baseline + self.recent:
            return None
        if not self._recent or self._baseline_median is None or self._baseline_end is None:
            return None
        if (
            self._cache is not None
            and self._cache_time is not None
            and (timestamp - self._cache_time).total_seconds() < RECOMPUTE_SECONDS
        ):
            return self._cache
        now_pa = _median([value for _, value in self._recent])
        scatter = 0.0 if self._scatter_pa is None else self._scatter_pa / PA_PER_MPA
        climb = Rise(
            (now_pa - self._baseline_median) / PA_PER_MPA,
            self._baseline_end,
            self._baseline_median,
            now_pa,
            scatter,
        )
        self._cache = climb
        self._cache_time = timestamp
        return climb


class WindowSpread:
    """Largest minus smallest good value seen in the last span."""

    def __init__(self, span: timedelta) -> None:
        self.span = span
        self._high: deque[tuple[datetime, float]] = deque()
        self._low: deque[tuple[datetime, float]] = deque()

    def update(self, timestamp: datetime, value: float | None) -> None:
        if value is not None:
            while self._high and self._high[-1][1] <= value:
                self._high.pop()
            self._high.append((timestamp, value))
            while self._low and self._low[-1][1] >= value:
                self._low.pop()
            self._low.append((timestamp, value))
        cutoff = timestamp - self.span
        while self._high and self._high[0][0] < cutoff:
            self._high.popleft()
        while self._low and self._low[0][0] < cutoff:
            self._low.popleft()

    def spread(self) -> float | None:
        if not self._high or not self._low:
            return None
        return self._high[0][1] - self._low[0][1]


@dataclass(frozen=True)
class Observation:
    timestamp: datetime
    rise: Rise | None
    choke_checked: bool
    choke_move_pct: float | None
    suppressed: bool
    order: WorkOrder | None
    new_order: bool
    producing: bool = True
    threshold_mpa: float | None = None

    @property
    def rise_mpa(self) -> float | None:
        return None if self.rise is None else self.rise.mpa


def _good_value(reading: Reading | None) -> float | None:
    if reading is None or reading.quality != "good" or reading.value is None:
        return None
    return float(reading.value)


def is_producing(pressure_pa: float | None, choke_pct: float | None) -> bool:
    """True when the sensors show a well that is still flowing through the choke.

    A missing choke opening does not by itself mean the well is shut. A closed
    choke, or a pressure that has collapsed toward zero, does.
    """
    if pressure_pa is None or pressure_pa < PRODUCING_MIN_PA:
        return False
    if choke_pct is not None and choke_pct <= CHOKE_SHUT_PCT:
        return False
    return True


class ScalingDetector:
    """One detector per well stream. It opens at most one work order.

    threshold_mpa is the floor. The threshold actually used on a well is the
    larger of that floor and scatter_factor times the well's own baseline
    scatter. With threshold_mpa set to None the detector only measures.
    """

    def __init__(
        self,
        threshold_mpa: float | None,
        *,
        well_id: str | None,
        dataset_file: str,
        window: timedelta = RECENT,
        choke_tolerance_pct: float = CHOKE_TOLERANCE_PCT,
        scatter_factor: float = 0.0,
        baseline: timedelta = BASELINE,
        persist: timedelta = PERSIST,
    ) -> None:
        self.floor_mpa = threshold_mpa
        self.threshold_mpa = threshold_mpa
        self.well_id = well_id
        self.dataset_file = dataset_file
        self.window = window
        self.baseline = baseline
        self.persist = persist
        self.choke_tolerance_pct = choke_tolerance_pct
        self.scatter_factor = scatter_factor
        self._rise = BaselineClimb(baseline, window)
        self._choke = WindowSpread(baseline + window)
        self._above_since: datetime | None = None
        self._before_shutdown_pa: float | None = None
        self._producing_seen: list[float] = []
        self.order: WorkOrder | None = None

    def well_threshold(self, scatter_mpa: float | None) -> float | None:
        if self.floor_mpa is None:
            return None
        scatter = 0.0 if scatter_mpa is None else scatter_mpa
        return max(self.floor_mpa, self.scatter_factor * scatter)

    def update(self, timestamp: datetime, sensors: Mapping[str, Reading]) -> Observation:
        pressure = _good_value(sensors.get(SIGNAL))
        choke = sensors.get(CHOKE)
        choke_value = _good_value(choke)
        # A missing or bad pressure is not a shutdown. Only a readable closed
        # choke or a readable collapsed pressure ends the producing stretch.
        producing = True if pressure is None else is_producing(pressure, choke_value)
        if pressure is not None and producing:
            self._producing_seen.append(pressure)
            if len(self._producing_seen) > 3600:
                self._producing_seen = self._producing_seen[-3600:]
        if pressure is not None and not producing and self._before_shutdown_pa is None:
            if self._rise.baseline_median_pa is not None:
                self._before_shutdown_pa = self._rise.baseline_median_pa
            elif self._producing_seen:
                self._before_shutdown_pa = float(statistics.median(self._producing_seen))
        rise = self._rise.update(timestamp, pressure, producing)

        self._choke.update(timestamp, choke_value)
        checked = choke_value is not None
        move = self._choke.spread() if checked else None

        threshold = self.well_threshold(None if rise is None else rise.scatter_mpa)
        reached = rise is not None and threshold is not None and rise.mpa >= threshold
        if (
            reached
            and rise is not None
            and threshold is not None
            and self._before_shutdown_pa is not None
            and (rise.now_pa - self._before_shutdown_pa) / PA_PER_MPA < threshold
        ):
            # Restart recovered to the pressure this well had before it was shut
            # in. That is not a new climb.
            reached = False
        suppressed = reached and checked and move is not None and move > self.choke_tolerance_pct
        if reached and not suppressed and producing:
            if self._above_since is None:
                self._above_since = timestamp
        else:
            self._above_since = None
        persisted = (
            self._above_since is not None and timestamp - self._above_since >= self.persist
        )
        new_order = False
        if persisted and self.order is None and rise is not None and threshold is not None:
            self.order = self._build_order(timestamp, rise, threshold, sensors, choke, checked, move)
            new_order = True
        return Observation(
            timestamp,
            rise,
            checked,
            move,
            suppressed,
            self.order,
            new_order,
            producing,
            threshold,
        )

    def _build_order(
        self,
        timestamp: datetime,
        rise: Rise,
        threshold: float,
        sensors: Mapping[str, Reading],
        choke: Reading | None,
        checked: bool,
        move: float | None,
    ) -> WorkOrder:
        names = sorted(sensors)
        if checked:
            choke_reason = "ok"
        elif choke is None:
            choke_reason = "not recorded"
        else:
            choke_reason = choke.reason
        return WorkOrder(
            well_id=self.well_id,
            timestamp=timestamp,
            rise_mpa=rise.mpa,
            threshold_mpa=threshold,
            window_hours=self.window.total_seconds() / 3600,
            pressure_then_mpa=rise.then_pa / PA_PER_MPA,
            pressure_now_mpa=rise.now_pa / PA_PER_MPA,
            reference_time=rise.then_time,
            good_sensors=tuple(name for name in names if sensors[name].quality == "good"),
            bad_sensors={name: sensors[name].reason for name in names if sensors[name].quality == "bad"},
            uncertain_sensors=tuple(name for name in names if sensors[name].quality not in {"good", "bad"}),
            choke_opening_checked=checked,
            choke_move_pct=move,
            choke_reason=choke_reason,
            dataset_file=self.dataset_file,
        )
