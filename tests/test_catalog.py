from pathlib import Path

from well_event.catalog import (
    DEVELOPMENT_NORMAL,
    DEVELOPMENT_NORMAL_STREAMS,
    DEVELOPMENT_SCALING,
    EXAM_NORMAL_STREAMS,
    EXAM_SCALING,
    RESERVE_NORMAL_STREAMS,
    RESERVE_SCALING,
    development_names,
    locked_exam_names,
)

DATA = Path(__file__).resolve().parents[1] / "data"


def test_locked_exam_wells_are_the_unseen_scaling_wells():
    wells = {name.split("_", 1)[0] for name in EXAM_SCALING}
    assert wells == {"WELL-00022", "WELL-00023"}
    assert len(EXAM_SCALING) == 12


def test_development_and_locked_files_do_not_overlap():
    assert development_names().isdisjoint(locked_exam_names())


def test_already_scored_scaling_files_are_development_only():
    opened = {
        "WELL-00001_20170226130146.parquet",
        "WELL-00021_20180611011218.parquet",
        "WELL-00006_20180618103000.parquet",
        "WELL-00019_20170307235203.parquet",
    }
    assert opened <= development_names()
    assert opened.isdisjoint(locked_exam_names())


def test_locked_normal_streams_are_named_before_download():
    assert len(EXAM_NORMAL_STREAMS) >= 2
    for stream in EXAM_NORMAL_STREAMS:
        assert len(stream) >= 6
        wells = {name.split("_", 1)[0] for name in stream}
        assert len(wells) == 1


def test_reserve_exam_is_still_locked():
    assert "WELL-00006_20180620152903.parquet" in RESERVE_SCALING
    assert "WELL-00021_20190403013307.parquet" in RESERVE_SCALING
    assert RESERVE_NORMAL_STREAMS
    assert set(RESERVE_SCALING).isdisjoint(development_names())


def test_development_scaling_includes_the_2016_well():
    assert sum(name.startswith("WELL-00024_") for name in DEVELOPMENT_SCALING) == 19
    assert "WELL-00019_20170307235203.parquet" in DEVELOPMENT_NORMAL
    assert DEVELOPMENT_NORMAL_STREAMS
