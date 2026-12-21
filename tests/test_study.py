import urllib.error
from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import well_event
from well_event.catalog import (
    DEVELOPMENT_NORMAL,
    DEVELOPMENT_SCALING,
    EXAM_NORMAL,
    EXAM_SCALING,
    TRAINING_NORMAL,
    TRAINING_SCALING,
    development_names,
    locked_exam_names,
)
from well_event.fetch import dataset_url, fetch_dataset_file
from well_event.study import (
    RULE_PATH,
    fit_rule,
    format_delay,
    is_scaling_label,
    just_above,
    load_rule,
    play_file,
    render_evaluation,
    render_readme_block,
    replace_block,
    save_rule,
)

START = datetime(2016, 7, 4, 0, 0, 0)


def write_ramp(path: Path, step_pa: float, onset_index: int | None = None, rows: int = 84, labels: bool = True) -> Path:
    """One sample every 10 minutes, P-MON-CKP rising by step_pa each sample.

    Each window is 3 hours, 18 steps, so once both windows exist the median
    shift is 18 * step_pa.
    """
    out = []
    for index in range(rows):
        row = {
            "timestamp": START + timedelta(minutes=10 * index),
            "P-MON-CKP": 10_000_000.0 + index * step_pa,
        }
        if labels:
            row["class"] = 107 if onset_index is not None and index >= onset_index else 0
        out.append(row)
    pq.write_table(pa.Table.from_pylist(out), path)
    return path


def write_series(path: Path, steps_pa: list[float], labels: list[int]) -> Path:
    """One sample every 10 minutes. P-MON-CKP moves by steps_pa[i] into sample i."""
    out = []
    value = 10_000_000.0
    for index, (step, label) in enumerate(zip(steps_pa, labels)):
        value += step
        out.append({"timestamp": START + timedelta(minutes=10 * index), "P-MON-CKP": value, "class": label})
    pq.write_table(pa.Table.from_pylist(out), path)
    return path


def test_version_is_one():
    assert well_event.__version__ == "1.0.0"


def test_scaling_labels_are_seven_and_one_hundred_seven():
    assert is_scaling_label(7)
    assert is_scaling_label(107.0)
    assert not is_scaling_label(0)
    assert not is_scaling_label(None)
    assert not is_scaling_label(float("nan"))
    assert not is_scaling_label(7.5)


def test_onset_rise_is_read_at_the_first_labelled_sample(tmp_path: Path):
    path = write_ramp(tmp_path / "WELL-00024_20160704000000.parquet", 25_000.0, onset_index=42)
    run = play_file(path, None)
    assert run.well_id == "WELL-00024"
    assert run.onset == START + timedelta(minutes=420)
    assert run.rise_at_onset is None
    assert run.order is None
    assert run.max_rise == pytest.approx(1.5)
    assert run.rows == 84
    assert run.hours == pytest.approx(13.833333, rel=1e-3)


def test_onset_before_six_hours_of_history_has_no_rise(tmp_path: Path):
    path = write_ramp(tmp_path / "WELL-00024_a.parquet", 25_000.0, onset_index=10)
    run = play_file(path, None)
    assert run.onset == START + timedelta(minutes=100)
    assert run.rise_at_onset is None
    # Still labelled once the window fills, so the rise during the label exists.
    assert run.rise_during_label == pytest.approx(1.5)


def test_rise_during_label_stops_when_the_label_returns_to_normal(tmp_path: Path):
    # Labelled 107 from sample 5 to sample 44, normal after. Slow climb while
    # labelled, steep climb after the label ends.
    steps = [10_000.0 if index <= 70 else 50_000.0 for index in range(84)]
    labels = [107 if 5 <= index <= 70 else 0 for index in range(84)]
    run = play_file(write_series(tmp_path / "WELL-00024_a.parquet", steps, labels), None)
    assert run.rise_at_onset is None
    assert run.rise_during_label == pytest.approx(0.47)
    assert run.max_rise is not None and run.max_rise > run.rise_during_label
    rule = fit_rule([tmp_path / "WELL-00024_a.parquet"], [])
    assert rule["label_rises_mpa"] == pytest.approx([0.47])


def test_label_that_ends_before_six_hours_of_history_has_no_rise_during_label(tmp_path: Path):
    labels = [107 if 2 <= index <= 20 else 0 for index in range(84)]
    path = write_series(tmp_path / "WELL-00024_b.parquet", [25_000.0] * 84, labels)
    run = play_file(path, None)
    assert run.rise_at_onset is None
    assert run.rise_during_label is None
    assert run.max_rise == pytest.approx(1.5)


def test_labels_do_not_change_when_the_order_is_raised(tmp_path: Path):
    labelled = write_ramp(tmp_path / "WELL-00024_a.parquet", 25_000.0, onset_index=42)
    unlabelled = write_ramp(tmp_path / "WELL-00024_b.parquet", 25_000.0, labels=False)
    run_a = play_file(labelled, 0.025)
    run_b = play_file(unlabelled, 0.025)
    assert run_a.order is not None and run_b.order is not None
    assert run_a.order.timestamp == run_b.order.timestamp
    assert run_b.onset is None
    assert run_b.delay is None
    assert run_a.delay is not None


def test_delay_is_written_with_its_side_of_the_onset():
    assert format_delay(timedelta(minutes=-60)) == "1 h 00 min before the labelled onset"
    assert format_delay(timedelta(hours=2, minutes=5)) == "2 h 05 min after the labelled onset"


def test_just_above_is_strictly_greater_on_a_thousandth_grid():
    assert just_above(0.25) == pytest.approx(0.251)
    assert just_above(0.2504) == pytest.approx(0.251)
    assert just_above(0.251) == pytest.approx(0.252)
    for value in (0.1, 0.2, 0.3, 0.7, 0.72, 1.0, 0.0, -0.05):
        assert just_above(value) > value


def _training(tmp_path: Path) -> list[Path]:
    return [
        write_ramp(tmp_path / "WELL-00024_20160704000000.parquet", 25_000.0, onset_index=42),
        write_ramp(tmp_path / "WELL-00024_20160828000000.parquet", 15_000.0, onset_index=42),
        # Onset before 6 h of history, larger rise later while still labelled.
        write_ramp(tmp_path / "WELL-00024_20160911000000.parquet", 30_000.0, onset_index=10),
    ]


def test_fit_takes_eighty_percent_of_the_median_rise_during_the_label(tmp_path: Path):
    quiet = write_ramp(tmp_path / "WELL-00002_quiet.parquet", 100.0)
    rule = fit_rule(_training(tmp_path), [quiet])
    assert rule["label_rises_mpa"] == pytest.approx([1.5, 0.9, 1.8])
    assert rule["median_label_rise_mpa"] == pytest.approx(1.5)
    assert rule["threshold_mpa"] == pytest.approx(0.025)
    assert rule["scatter_factor"] == pytest.approx(0.5)
    assert rule["raised_for_normal_files"] is False
    early = rule["training_scaling"][2]
    assert early["rise_at_onset_mpa"] is None
    assert early["rise_during_label_mpa"] == pytest.approx(1.8)
    assert early["used_for_median"] is True
    assert rule["training_normal"][0]["would_alarm"] is False
    assert rule["training_normal"][0]["would_alarm"] is False
    assert rule["failure_mode"] == "Scaling in PCK"
    assert rule["signal"] == "P-MON-CKP"


def test_fit_raises_the_threshold_above_a_normal_file_that_would_alarm(tmp_path: Path):
    quiet = write_ramp(tmp_path / "WELL-00002_quiet.parquet", 0.0)
    loud = write_ramp(tmp_path / "WELL-00002_loud.parquet", 22_000.0)
    with pytest.raises(RuntimeError, match="development normal"):
        fit_rule(_training(tmp_path), [quiet, loud])


def test_short_normal_files_are_not_counted_as_testing_false_alarms(tmp_path: Path):
    short = write_ramp(tmp_path / "WELL-00002_short.parquet", 50_000.0, rows=18)
    rule = fit_rule(_training(tmp_path), [short])
    row = rule["training_normal"][0]
    assert row["samples_with_rise"] == 0
    assert row["tests_false_alarms"] is False
    assert rule["normal_files_that_test_false_alarms"] == 0
    report = render_evaluation(rule, [], [])
    assert "does not test false alarms" in report
    assert "did not check the floor against false alarms" in report
    assert "no alarm" not in report
    assert "did not test false alarms" in render_readme_block(rule, [], [])


def test_fit_fails_when_no_training_file_has_a_positive_rise_during_its_label(tmp_path: Path):
    too_short = write_ramp(tmp_path / "WELL-00024_a.parquet", 25_000.0, onset_index=5, rows=30)
    labels = [107 if 2 <= index <= 20 else 0 for index in range(49)]
    ends_early = write_series(tmp_path / "WELL-00024_b.parquet", [25_000.0] * 49, labels)
    falling = write_ramp(tmp_path / "WELL-00024_c.parquet", -10_000.0, onset_index=5)
    flat = write_ramp(tmp_path / "WELL-00024_d.parquet", 0.0, onset_index=5)
    with pytest.raises(RuntimeError, match="positive climb"):
        fit_rule([too_short, ends_early, falling, flat], [])


def test_files_without_a_positive_rise_during_the_label_are_left_out_of_the_median(tmp_path: Path):
    too_short = write_ramp(tmp_path / "WELL-00024_a.parquet", 25_000.0, onset_index=5, rows=30)
    falling = write_ramp(tmp_path / "WELL-00024_c.parquet", -10_000.0, onset_index=5)
    good = write_ramp(tmp_path / "WELL-00024_e.parquet", 25_000.0, onset_index=5)
    rule = fit_rule([too_short, falling, good], [])
    assert rule["label_rises_mpa"] == pytest.approx([1.5])
    assert [row["used_for_median"] for row in rule["training_scaling"]] == [False, False, True]
    assert rule["training_scaling"][0]["rise_during_label_mpa"] is None
    assert rule["training_scaling"][1]["rise_during_label_mpa"] < 0


def test_rule_round_trip(tmp_path: Path):
    path = tmp_path / "rule.json"
    save_rule({"threshold_mpa": 0.123, "signal": "P-MON-CKP"}, path)
    assert load_rule(path)["threshold_mpa"] == 0.123


def test_missing_rule_says_how_to_fit_it(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="well_event.fit"):
        load_rule(tmp_path / "rule.json")


def test_rule_without_a_number_is_rejected(tmp_path: Path):
    path = tmp_path / "rule.json"
    path.write_text('{"threshold_mpa": "high"}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_rule(path)


def _assert_fitted_on_training_only(rule: dict) -> None:
    used = set()
    for row in list(rule["training_scaling"]) + list(rule["training_normal"]):
        used.update(row["file"].split("+"))
    assert used <= development_names()
    assert used.isdisjoint(locked_exam_names())


def test_shipped_rule_if_present_was_fitted_on_training_files_only():
    if not RULE_PATH.exists():
        pytest.skip("no frozen rule in this checkout yet")
    _assert_fitted_on_training_only(load_rule(RULE_PATH))


@pytest.mark.parametrize("exam_file", [*EXAM_SCALING, *EXAM_NORMAL])
def test_a_rule_fitted_on_any_exam_file_is_rejected(exam_file: str):
    rule = {
        "training_scaling": [{"file": name} for name in TRAINING_SCALING],
        "training_normal": [{"file": name} for name in TRAINING_NORMAL] + [{"file": exam_file}],
    }
    with pytest.raises(AssertionError):
        _assert_fitted_on_training_only(rule)


def test_new_exam_normal_is_exam_only():
    assert "WELL-00019_20170307235203.parquet" in DEVELOPMENT_NORMAL
    assert "WELL-00019_20170307235203.parquet" not in locked_exam_names()
    assert development_names().isdisjoint(locked_exam_names())


def test_evaluation_report_names_misses_short_files_and_missing_files(tmp_path: Path):
    quiet = write_ramp(tmp_path / "WELL-00002_quiet.parquet", 100.0)
    rule = fit_rule(_training(tmp_path), [quiet])
    hit = play_file(write_ramp(tmp_path / "WELL-00001_hit.parquet", 25_000.0, onset_index=42), rule["threshold_mpa"])
    miss = play_file(write_ramp(tmp_path / "WELL-00021_miss.parquet", 100.0, onset_index=42), rule["threshold_mpa"])
    normal = play_file(write_ramp(tmp_path / "WELL-00002_n.parquet", 100.0), rule["threshold_mpa"])
    short = play_file(write_ramp(tmp_path / "WELL-00002_s.parquet", 5_000.0, rows=10), rule["threshold_mpa"])
    report = render_evaluation(rule, [hit, miss], [normal, short], ["WELL-00006_gone.parquet"], [])
    assert "0.025" in report
    assert "WELL-00021_miss.parquet" in report
    assert "no, missed" in report
    assert "Orders on 1 of 2" in report
    assert "WELL-00001_hit.parquet" in report
    assert "WELL-00006_gone.parquet" in report
    assert "not available" in report
    assert "False orders on 0 of 1" in report
    assert "never filled the" in report

    block = render_readme_block(rule, [hit, miss], [normal, short], ["WELL-00006_gone.parquet"], [])
    assert "0.025" in block
    assert "**missed**" in block
    assert "EVALUATION.md" in block


def test_readme_block_is_replaced_between_markers():
    text = "intro\n<!-- results:start -->\nold\n<!-- results:end -->\noutro"
    assert replace_block(text, "new") == "intro\n<!-- results:start -->\nnew\n<!-- results:end -->\noutro"


def test_replace_block_without_markers_fails():
    with pytest.raises(ValueError):
        replace_block("no markers here", "new")


def _stamp(name: str) -> str:
    return name.split("_", 1)[1].split(".", 1)[0]


def test_training_files_are_earlier_than_exam_files():
    assert set(DEVELOPMENT_SCALING).isdisjoint(EXAM_SCALING)
    assert set(EXAM_SCALING).isdisjoint(DEVELOPMENT_NORMAL)
    assert all(name.startswith("WELL-00022_") or name.startswith("WELL-00023_") for name in EXAM_SCALING)
    assert "WELL-00006_20180618103000.parquet" in DEVELOPMENT_SCALING
    assert "WELL-00006_20180618103000.parquet" not in EXAM_SCALING


def test_dataset_url_uses_the_event_folder():
    assert dataset_url("WELL-00002_x.parquet", "0") == (
        "https://raw.githubusercontent.com/petrobras/3W/main/dataset/0/WELL-00002_x.parquet"
    )


def test_failed_download_is_skipped_and_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    def fail(url: str, destination: Path) -> None:
        Path(destination).write_bytes(b"half")
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("well_event.fetch.urllib.request.urlretrieve", fail)
    assert fetch_dataset_file("WELL-00002_x.parquet", "0", tmp_path) is None
    assert list(tmp_path.iterdir()) == []
    assert "skipped WELL-00002_x.parquet" in capsys.readouterr().out


def test_existing_file_is_not_downloaded_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    (tmp_path / "WELL-00002_x.parquet").write_bytes(b"already here")

    def refuse(url: str, destination: Path) -> None:
        raise AssertionError("should not download")

    monkeypatch.setattr("well_event.fetch.urllib.request.urlretrieve", refuse)
    assert fetch_dataset_file("WELL-00002_x.parquet", "0", tmp_path) == tmp_path / "WELL-00002_x.parquet"


def test_download_goes_to_the_named_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    seen = []

    def fake(url: str, destination: Path) -> None:
        seen.append(url)
        Path(destination).write_bytes(b"parquet bytes")

    monkeypatch.setattr("well_event.fetch.urllib.request.urlretrieve", fake)
    path = fetch_dataset_file("WELL-00024_y.parquet", "7", tmp_path)
    assert path == tmp_path / "WELL-00024_y.parquet"
    assert path.read_bytes() == b"parquet bytes"
    assert seen == ["https://raw.githubusercontent.com/petrobras/3W/main/dataset/7/WELL-00024_y.parquet"]


def test_normal_file_kept_quiet_by_the_choke_check_says_so(tmp_path: Path):
    rows = []
    for index in range(84):
        rows.append(
            {
                "timestamp": START + timedelta(minutes=10 * index),
                "P-MON-CKP": 10_000_000.0 + index * 50_000.0,
                "ABER-CKP": 40.0 + index * 0.5,
                "class": 0,
            }
        )
    path = tmp_path / "WELL-00019_choke.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    run = play_file(path, 0.025)
    assert run.order is None
    assert run.samples_over_threshold > 0
    assert run.samples_suppressed_by_choke == run.samples_over_threshold
    rule = {"threshold_mpa": 0.025, "training_scaling": [], "training_normal": []}
    report = render_evaluation(rule, [], [run])
    assert "False orders on 0 of 1" in report
    assert "because of the choke check" in report
    assert "because of the choke check" in render_readme_block(rule, [], [run])
