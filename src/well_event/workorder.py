"""The work order a planner receives: one failure, the evidence, the gaps.

It is built from what the detector saw at the second the rule fired, so every
field can be traced back to the replayed recording.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import datetime

FAILURE_MODE = "Scaling in PCK"


def _round(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


@dataclass(frozen=True)
class WorkOrder:
    well_id: str | None
    timestamp: datetime
    rise_mpa: float
    threshold_mpa: float
    window_hours: float
    pressure_then_mpa: float
    pressure_now_mpa: float
    reference_time: datetime
    good_sensors: tuple[str, ...]
    bad_sensors: dict[str, str]
    uncertain_sensors: tuple[str, ...]
    choke_opening_checked: bool
    choke_move_pct: float | None
    choke_reason: str
    dataset_file: str
    failure_mode: str = FAILURE_MODE

    @property
    def choke_note(self) -> str:
        if self.choke_opening_checked:
            move = self.choke_move_pct if self.choke_move_pct is not None else 0.0
            span = 2 * self.window_hours
            return (
                f"Choke opening ABER-CKP was checked: it moved {move:.1f} percentage points across the same "
                f"{span:g} h, so the pressure shift is not explained by someone moving the choke."
            )
        return (
            f"Choke opening ABER-CKP could not be checked ({self.choke_reason}). "
            "The rise was not cross-checked against a change in choke position."
        )

    @property
    def evidence(self) -> str:
        return (
            f"The median of P-MON-CKP over the last {self.window_hours:g} h is {self.rise_mpa:.3f} MPa "
            f"above this well's own earlier baseline, "
            f"from {self.pressure_then_mpa:.3f} MPa to {self.pressure_now_mpa:.3f} MPa. "
            f"The baseline ended at {self.reference_time.isoformat(sep=' ')}."
        )

    def to_dict(self) -> dict:
        return {
            "well_id": self.well_id,
            "failure_mode": self.failure_mode,
            "timestamp": self.timestamp.isoformat(sep=" "),
            "rise_mpa": _round(self.rise_mpa),
            "threshold_mpa": self.threshold_mpa,
            "window_hours": self.window_hours,
            "evidence": {
                "signal": "P-MON-CKP",
                "reference_time": self.reference_time.isoformat(sep=" "),
                "pressure_then_mpa": _round(self.pressure_then_mpa),
                "pressure_now_mpa": _round(self.pressure_now_mpa),
                "summary": self.evidence,
            },
            "good_sensors": list(self.good_sensors),
            "bad_sensors": dict(self.bad_sensors),
            "uncertain_sensors": list(self.uncertain_sensors),
            "choke_opening_checked": self.choke_opening_checked,
            "choke_move_pct": _round(self.choke_move_pct, 2),
            "choke_note": self.choke_note,
            "dataset_file": self.dataset_file,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def to_html(self) -> str:
        bad = ", ".join(f"{name} ({reason})" for name, reason in self.bad_sensors.items()) or "none"
        rows = [
            ("Well", self.well_id or "unknown"),
            ("Failure mode", self.failure_mode),
            ("Raised at", self.timestamp.isoformat(sep=" ")),
            ("Evidence", self.evidence),
            ("Rise", f"{self.rise_mpa:.3f} MPa"),
            ("Threshold", f"{self.threshold_mpa:.3f} MPa (frozen rule)"),
            ("Choke opening", self.choke_note),
            ("Sensors good", ", ".join(self.good_sensors) or "none"),
            ("Sensors bad", bad),
        ]
        if self.uncertain_sensors:
            rows.append(("Sensors uncertain", ", ".join(self.uncertain_sensors)))
        rows.append(("Dataset file", self.dataset_file))
        body = "".join(f"<dt>{html.escape(label)}</dt><dd>{html.escape(value)}</dd>" for label, value in rows)
        return (
            f'<article class="work-order" data-well="{html.escape(self.well_id or "")}">'
            f"<header><h3>Work order: {html.escape(self.failure_mode)}</h3>"
            '<span class="wo-status">OPEN</span></header>'
            f"<dl>{body}</dl></article>"
        )
