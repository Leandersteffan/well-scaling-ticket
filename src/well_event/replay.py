"""Play a 3W Parquet file forward, one real second at a time."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pyarrow.parquet as pq

from well_event.quality import QualityTracker, Reading
from well_event.tags import LABELS, kind_of


@dataclass(frozen=True)
class Sample:
    timestamp: datetime
    well_id: str | None
    sensors: dict[str, Reading]
    class_label: int | None
    state_label: int | None

    def to_json(self) -> str:
        payload = {
            "t": self.timestamp.isoformat(sep=" "),
            "well": self.well_id,
            "class": self.class_label,
            "state": self.state_label,
            "sensors": {
                name: {
                    "v": None if isinstance(reading.value, float) and not math.isfinite(reading.value) else reading.value,
                    "q": reading.quality,
                    "reason": reading.reason,
                }
                for name, reading in self.sensors.items()
            },
        }
        return json.dumps(payload, separators=(",", ":"))


def well_id_from_path(path: Path) -> str | None:
    stem = path.name.split("_", 1)[0]
    if stem.startswith("WELL-"):
        return stem
    return None


def iter_stream(paths, tracker: QualityTracker | None = None):
    """Play several files of one well as a single forward stream.

    Overlapping seconds are played once. A gap is left as a gap. The quality
    tracker carries across the join, and no later file is read before the
    earlier seconds have been yielded.
    """
    paths = [Path(path) for path in paths]
    if not paths:
        return
    well_ids = {well_id_from_path(path) for path in paths}
    if len(well_ids) != 1 or None in well_ids:
        raise ValueError("a stream must contain files from one well")
    judge = tracker if tracker is not None else QualityTracker()
    last: datetime | None = None
    for path in paths:
        for sample in iter_samples(path, judge):
            if last is not None and sample.timestamp <= last:
                continue
            last = sample.timestamp
            yield sample


def iter_samples(path: Path, tracker: QualityTracker | None = None):
    table = pq.read_table(path)
    names = list(table.column_names)
    if "timestamp" not in names:
        raise ValueError(f"{path} has no timestamp column")

    timestamps = table.column("timestamp").to_pylist()
    if any(stamp is None for stamp in timestamps):
        raise ValueError(f"{path} has a missing timestamp")
    order = sorted(range(table.num_rows), key=timestamps.__getitem__)
    well_id = well_id_from_path(path)
    judge = tracker if tracker is not None else QualityTracker()
    sensor_names = [name for name in names if name not in LABELS and kind_of(name) != "label"]
    columns = {name: table.column(name).to_pylist() for name in sensor_names}
    class_col = table.column("class").to_pylist() if "class" in names else None
    state_col = table.column("state").to_pylist() if "state" in names else None

    for index in order:
        stamp = timestamps[index]
        values = {name: columns[name][index] for name in sensor_names}
        yield Sample(
            timestamp=stamp,
            well_id=well_id,
            sensors=judge.update(stamp, values),
            class_label=None if class_col is None else class_col[index],
            state_label=None if state_col is None else state_col[index],
        )
