from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from well_event.replay import iter_stream

START = datetime(2017, 2, 1, 1, 0, 0)


def write_hours(path: Path, start: datetime, hours: float, pressure: float) -> Path:
    rows = []
    steps = int(hours * 6)
    for index in range(steps + 1):
        rows.append(
            {
                "timestamp": start + timedelta(minutes=10 * index),
                "P-MON-CKP": pressure,
                "class": 0,
            }
        )
    pq.write_table(pa.Table.from_pylist(rows), path)
    return path


def test_overlapping_files_are_played_once_in_time_order(tmp_path: Path):
    first = write_hours(tmp_path / "WELL-00001_a.parquet", START, 6, 5_000_000.0)
    second = write_hours(tmp_path / "WELL-00001_b.parquet", START + timedelta(hours=5), 6, 5_100_000.0)
    stamps = [sample.timestamp for sample in iter_stream([first, second])]
    assert stamps == sorted(stamps)
    assert len(stamps) == len(set(stamps))
    assert stamps[0] == START
    assert stamps[-1] == START + timedelta(hours=11)
    overlap = START + timedelta(hours=5, minutes=30)
    assert stamps.count(overlap) == 1


def test_a_gap_does_not_invent_samples(tmp_path: Path):
    first = write_hours(tmp_path / "WELL-00001_a.parquet", START, 2, 5_000_000.0)
    second = write_hours(tmp_path / "WELL-00001_b.parquet", START + timedelta(hours=5), 2, 5_000_000.0)
    stamps = [sample.timestamp for sample in iter_stream([first, second])]
    assert START + timedelta(hours=3) not in stamps
    assert stamps[-1] == START + timedelta(hours=7)


def test_stream_refuses_two_wells(tmp_path: Path):
    first = write_hours(tmp_path / "WELL-00001_a.parquet", START, 1, 5_000_000.0)
    second = write_hours(tmp_path / "WELL-00006_b.parquet", START + timedelta(hours=2), 1, 5_000_000.0)
    try:
        list(iter_stream([first, second]))
    except ValueError as error:
        assert "one well" in str(error)
    else:
        raise AssertionError("mixed wells must be refused")
