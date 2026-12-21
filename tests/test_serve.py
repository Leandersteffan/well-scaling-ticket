import json
import threading
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from well_event.detector import SIGNAL
from well_event.quality import Reading
from well_event.replay import Sample, iter_samples
from well_event.serve import LiveState, display_value, main, make_server, page_html, run_replay

T0 = datetime(2018, 6, 18, 10, 30, 0)
PAYLOAD_KEYS = {
    "well",
    "file",
    "speed",
    "threshold_mpa",
    "window_hours",
    "done",
    "error",
    "t",
    "sensors",
    "signal",
    "rise_mpa",
    "choke",
    "order",
    "order_html",
    "order_index",
    "trend",
    "trend_next",
}


def sample(seconds: float, pressure_pa: float) -> Sample:
    return Sample(
        timestamp=T0 + timedelta(seconds=seconds),
        well_id="WELL-00006",
        sensors={
            SIGNAL: Reading(pressure_pa, "good", "ok"),
            "P-PDG": Reading(-1.18e42, "bad", "impossible"),
            "T-PDG": Reading(float("-inf"), "bad", "impossible"),
            "ABER-CKP": Reading(None, "bad", "missing"),
            "ESTADO-DHSV": Reading(1.0, "good", "ok"),
        },
        class_label=107,
        state_label=1,
    )


def live(threshold: float = 0.5) -> LiveState:
    return LiveState(threshold, well_id="WELL-00006", dataset_file="WELL-00006_20180618103000.parquet", speed=600)


def test_page_is_one_self_contained_html_file():
    page = page_html()
    assert page.lstrip().lower().startswith("<!doctype html>")
    assert "P-MON-CKP" in page
    assert "<script src" not in page
    assert "<link" not in page
    assert "state?since=" in page
    assert "CC BY 4.0" in page


def test_one_payload_marks_bad_gauges_and_carries_no_label():
    state = live()
    state.advance(sample(0, 9_980_000.0))
    payload = state.snapshot()
    json.dumps(payload, allow_nan=False)
    assert set(payload) == PAYLOAD_KEYS
    rows = {row["name"]: row for row in payload["sensors"]}
    assert rows["P-PDG"]["quality"] == "bad"
    assert rows["P-PDG"]["reason"] == "impossible"
    assert rows["T-PDG"]["raw"] is None
    assert rows["ABER-CKP"]["reason"] == "missing"
    assert rows["ESTADO-DHSV"]["value"] == "open"
    assert payload["signal"]["mpa"] == pytest.approx(9.98)
    assert payload["signal"]["quality"] == "good"
    assert payload["t"] == "2018-06-18 10:30:00"
    assert payload["rise_mpa"] is None
    assert payload["order"] is None
    assert payload["order_html"] is None
    assert payload["choke"]["checked"] is False


def test_payload_before_any_sample_is_valid():
    payload = live().snapshot()
    json.dumps(payload, allow_nan=False)
    assert payload["t"] is None
    assert payload["sensors"] == []


def test_payload_carries_the_order_card_once_the_rule_fires():
    state = live(0.03)
    for hour in range(0, 5):
        state.advance(sample(hour * 3600, 10_000_000.0))
    for hour in range(5, 11):
        state.advance(sample(hour * 3600, 10_700_000.0))
    payload = state.snapshot()
    assert payload["rise_mpa"] == pytest.approx(0.7)
    assert payload["order"]["failure_mode"] == "Scaling in PCK"
    assert payload["order"]["choke_opening_checked"] is False
    assert payload["order_html"].count("<article") == 1
    assert payload["order_index"] is not None


def test_trend_is_sent_incrementally():
    state = live()
    state.advance(sample(0, 10_000_000.0))
    state.advance(sample(30, 10_001_000.0))
    state.advance(sample(60, 10_002_000.0))
    first = state.snapshot(0)
    assert len(first["trend"]) == 2
    assert first["trend"][0] == ["2018-06-18 10:30:00", 10.0]
    assert first["trend_next"] == 2
    assert state.snapshot(first["trend_next"])["trend"] == []


def test_http_serves_the_page_and_one_payload_without_a_replay():
    state = live()
    state.advance(sample(0, 9_980_000.0))
    server = make_server(state, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        with opener.open(base + "/", timeout=5) as response:
            content_type = response.headers["Content-Type"]
            html = response.read().decode("utf-8")
        with opener.open(base + "/state?since=0", timeout=5) as response:
            payload = json.loads(response.read())
    finally:
        server.shutdown()
        server.server_close()
    assert "text/html" in content_type
    assert "P-MON-CKP" in html
    assert payload["well"] == "WELL-00006"
    assert payload["t"] == "2018-06-18 10:30:00"


def test_replay_plays_to_the_end_and_marks_done():
    state = live()
    run_replay(state, [sample(0, 10_000_000.0), sample(1, 10_001_000.0)], speed=1e9)
    payload = state.snapshot()
    assert payload["done"] is True
    assert payload["t"] == "2018-06-18 10:30:01"


def test_replay_failure_is_shown_not_hidden():
    def broken():
        yield sample(0, 10_000_000.0)
        raise ValueError("file ended badly")

    state = live()
    run_replay(state, broken(), speed=1e9)
    payload = state.snapshot()
    assert payload["done"] is True
    assert "file ended badly" in payload["error"]


def test_display_values():
    assert display_value("P-MON-CKP", Reading(9_980_000.0, "good", "ok")) == ("9.980", "MPa")
    assert display_value("P-PDG", Reading(-1.18e42, "bad", "impossible")) == ("-1.18e+42", "raw")
    assert display_value("ABER-CKP", Reading(None, "bad", "missing")) == ("—", "")
    assert display_value("ESTADO-DHSV", Reading(0.0, "good", "ok")) == ("closed", "")
    assert display_value("T-TPT", Reading(118.24, "good", "ok")) == ("118.2", "°C")
    assert display_value("ABER-CKP", Reading(42.0, "good", "ok")) == ("42.0", "%")


def test_serve_rejects_zero_speed():
    with pytest.raises(SystemExit):
        main(["anything.parquet", "--speed", "0"])


def test_serve_refuses_to_start_without_a_frozen_rule(tmp_path: Path):
    data = tmp_path / "WELL-00006_x.parquet"
    data.write_bytes(b"")
    with pytest.raises(SystemExit):
        main([str(data), "--rule", str(tmp_path / "missing.json")])


def test_demo_payload_shows_dead_downhole_gauges_as_bad():
    path = Path(__file__).resolve().parents[1] / "data" / "WELL-00006_20180618103000.parquet"
    if not path.exists():
        pytest.skip("pinned demo file is not downloaded")
    state = LiveState(0.5, well_id="WELL-00006", dataset_file=path.name)
    state.advance(next(iter_samples(path)))
    rows = {row["name"]: row for row in state.snapshot()["sensors"]}
    assert rows["P-PDG"]["quality"] == "bad"
    assert rows["T-PDG"]["quality"] == "bad"
    assert rows["ABER-CKP"]["quality"] == "bad"
    assert rows["P-MON-CKP"]["quality"] == "good"
