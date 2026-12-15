import json
from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from well_event.replay import iter_samples, well_id_from_path


def _write(path: Path, rows: list[dict]) -> None:
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, path)


def test_well_id_comes_from_the_file_name():
    assert well_id_from_path(Path("WELL-00006_20180618103000.parquet")) == "WELL-00006"
    assert well_id_from_path(Path("SIMULATED_00072.parquet")) is None


def test_replay_follows_timestamp_order_even_if_the_file_is_shuffled(tmp_path: Path):
    start = datetime(2018, 6, 18, 10, 30, 0)
    path = tmp_path / "WELL-00006_20180618103000.parquet"
    _write(
        path,
        [
            {"timestamp": start + timedelta(seconds=2), "P-MON-CKP": 3.0, "class": 0, "state": 0},
            {"timestamp": start, "P-MON-CKP": 1.0, "class": None, "state": None},
            {"timestamp": start + timedelta(seconds=1), "P-MON-CKP": 2.0, "class": 0, "state": 0},
        ],
    )
    samples = list(iter_samples(path))
    assert [sample.sensors["P-MON-CKP"].value for sample in samples] == [1.0, 2.0, 3.0]
    assert samples[0].class_label is None
    assert samples[0].well_id == "WELL-00006"
    assert samples[1].timestamp - samples[0].timestamp == timedelta(seconds=1)


def test_json_line_names_the_bad_sensor(tmp_path: Path):
    path = tmp_path / "WELL-00006_x.parquet"
    _write(
        path,
        [{"timestamp": datetime(2018, 6, 18, 10, 30, 0), "P-PDG": -1.18e42, "ESTADO-DHSV": 0.0}],
    )
    sample = next(iter_samples(path))
    payload = json.loads(sample.to_json())
    assert payload["sensors"]["P-PDG"]["q"] == "bad"
    assert payload["sensors"]["P-PDG"]["reason"] == "impossible"
    assert payload["sensors"]["ESTADO-DHSV"]["q"] == "good"
    assert payload["well"] == "WELL-00006"


def test_missing_timestamp_is_rejected(tmp_path: Path):
    path = tmp_path / "WELL-00006_x.parquet"
    _write(path, [{"timestamp": None, "P-MON-CKP": 1.0}])
    try:
        next(iter_samples(path))
    except ValueError as error:
        assert "timestamp" in str(error)
    else:
        raise AssertionError("missing timestamp was accepted")


def test_non_finite_value_is_valid_json(tmp_path: Path):
    path = tmp_path / "WELL-00006_x.parquet"
    _write(path, [{"timestamp": datetime(2018, 6, 18, 10, 30, 0), "P-PDG": float("inf")}])
    payload = json.loads(next(iter_samples(path)).to_json())
    assert payload["sensors"]["P-PDG"]["v"] is None
    assert payload["sensors"]["P-PDG"]["reason"] == "impossible"


def test_demo_recording_matches_the_known_bad_gauges():
    import pytest

    path = Path(__file__).resolve().parents[1] / "data" / "WELL-00006_20180618103000.parquet"
    if not path.exists():
        pytest.skip("pinned demo file is not downloaded")
    frozen = {"P-TPT": 0, "T-TPT": 0, "P-MON-CKP": 0}
    saw_unlabeled = False
    saw_scaling_transient = False
    first = None
    for sample in iter_samples(path):
        if first is None:
            first = sample
        if sample.class_label is None:
            saw_unlabeled = True
        if sample.class_label == 107:
            saw_scaling_transient = True
        for name in frozen:
            if sample.sensors[name].reason == "frozen":
                frozen[name] += 1
        assert sample.sensors["P-PDG"].reason in {"impossible", "missing"}
        assert sample.sensors["ABER-CKGL"].reason == "missing"
    assert first is not None
    assert first.well_id == "WELL-00006"
    assert first.timestamp == datetime(2018, 6, 18, 10, 30, 0)
    assert first.sensors["P-PDG"].reason == "impossible"
    assert first.sensors["T-PDG"].reason == "impossible"
    assert first.sensors["ABER-CKP"].reason == "missing"
    assert first.sensors["P-MON-CKP"].quality == "good"
    assert first.sensors["ESTADO-DHSV"].quality == "good"
    assert saw_unlabeled
    assert saw_scaling_transient
    assert frozen == {"P-TPT": 0, "T-TPT": 0, "P-MON-CKP": 0}
