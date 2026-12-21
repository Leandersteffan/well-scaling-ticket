import json
from datetime import datetime

from well_event.workorder import FAILURE_MODE, WorkOrder


def order(checked: bool = False, dataset_file: str = "WELL-00006_20180618103000.parquet") -> WorkOrder:
    return WorkOrder(
        well_id="WELL-00006",
        timestamp=datetime(2018, 6, 19, 3, 0, 0),
        rise_mpa=0.4321,
        threshold_mpa=0.3,
        window_hours=6.0,
        pressure_then_mpa=9.9,
        pressure_now_mpa=10.3321,
        reference_time=datetime(2018, 6, 18, 21, 0, 0),
        good_sensors=("P-MON-CKP", "T-TPT"),
        bad_sensors={"ABER-CKP": "missing", "P-PDG": "impossible"},
        uncertain_sensors=(),
        choke_opening_checked=checked,
        choke_move_pct=1.5 if checked else None,
        choke_reason="ok" if checked else "missing",
        dataset_file=dataset_file,
    )


def test_failure_mode_is_scaling_in_the_production_choke():
    assert FAILURE_MODE == "Scaling in PCK"
    assert order().failure_mode == "Scaling in PCK"


def test_json_has_every_field_a_planner_needs():
    payload = json.loads(order().to_json())
    for key in (
        "well_id",
        "failure_mode",
        "timestamp",
        "rise_mpa",
        "threshold_mpa",
        "good_sensors",
        "bad_sensors",
        "choke_opening_checked",
        "choke_note",
        "dataset_file",
    ):
        assert key in payload
    assert payload["well_id"] == "WELL-00006"
    assert payload["timestamp"] == "2018-06-19 03:00:00"
    assert payload["rise_mpa"] == 0.4321
    assert payload["threshold_mpa"] == 0.3
    assert payload["good_sensors"] == ["P-MON-CKP", "T-TPT"]
    assert payload["bad_sensors"] == {"ABER-CKP": "missing", "P-PDG": "impossible"}
    assert payload["choke_opening_checked"] is False
    assert payload == order().to_dict()


def test_unchecked_choke_is_stated_plainly():
    note = order(checked=False).choke_note
    assert "could not be checked" in note
    assert "missing" in note


def test_checked_choke_reports_the_move():
    note = order(checked=True).choke_note
    assert "checked" in note
    assert "1.5" in note


def test_html_is_one_card_with_the_evidence():
    card = order().to_html()
    assert card.count("<article") == 1
    assert "Scaling in PCK" in card
    assert "WELL-00006" in card
    assert "P-PDG" in card
    assert "could not be checked" in card
    assert "0.432" in card


def test_html_escapes_text():
    card = order(dataset_file="<script>.parquet").to_html()
    assert "<script>" not in card
    assert "&lt;script&gt;.parquet" in card
