"""Fit the scaling rule on earlier wells, freeze it, score it on later wells.

Every file is played forward with a fresh detector. The class label is read
here, after the detector has finished with that second, and only to find the
labelled onset for fitting and scoring. The detector never receives it.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, Sequence

from well_event import __version__
from well_event.detector import CHOKE_TOLERANCE_PCT, SIGNAL, WINDOW, ScalingDetector
from well_event.fetch import fetch_dataset_file
from well_event.replay import iter_samples, iter_stream, well_id_from_path
from well_event.workorder import FAILURE_MODE, WorkOrder

SCALING_LABELS = frozenset({7, 107})
THRESHOLD_FACTOR = 0.8
RULE_PATH = Path(__file__).with_name("rule.json")
README_START = "<!-- results:start -->"
README_END = "<!-- results:end -->"


def is_scaling_label(label: object) -> bool:
    if label is None or isinstance(label, bool):
        return False
    try:
        number = float(label)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    if not math.isfinite(number) or not number.is_integer():
        return False
    return int(number) in SCALING_LABELS


@dataclass(frozen=True)
class FileRun:
    name: str
    well_id: str | None
    rows: int
    start: datetime | None
    end: datetime | None
    onset: datetime | None
    rise_at_onset: float | None
    rise_during_label: float | None
    order: WorkOrder | None
    max_rise: float | None
    samples_with_rise: int
    samples_over_threshold: int = 0
    samples_suppressed_by_choke: int = 0
    well_threshold_mpa: float | None = None

    @property
    def hours(self) -> float:
        if self.start is None or self.end is None:
            return 0.0
        return (self.end - self.start).total_seconds() / 3600

    @property
    def delay(self) -> timedelta | None:
        if self.order is None or self.onset is None:
            return None
        return self.order.timestamp - self.onset


def play_samples(
    samples,
    threshold_mpa: float | None,
    *,
    well_id: str | None,
    dataset_file: str,
    window: timedelta = WINDOW,
    scatter_factor: float = 0.0,
) -> FileRun:
    detector = ScalingDetector(
        threshold_mpa,
        well_id=well_id,
        dataset_file=dataset_file,
        window=window,
        scatter_factor=scatter_factor,
    )
    rows = 0
    start = end = onset = None
    rise_at_onset = rise_during_label = max_rise = None
    with_rise = over = suppressed = 0
    well_threshold = None
    for sample in samples:
        observation = detector.update(sample.timestamp, sample.sensors)
        # Scoring only from here on. The detector is done with this second.
        rows += 1
        if start is None:
            start = sample.timestamp
        end = sample.timestamp
        rise = observation.rise_mpa
        if observation.threshold_mpa is not None:
            well_threshold = (
                observation.threshold_mpa
                if well_threshold is None
                else max(well_threshold, observation.threshold_mpa)
            )
        if rise is not None:
            with_rise += 1
            max_rise = rise if max_rise is None else max(max_rise, rise)
            limit = observation.threshold_mpa if observation.threshold_mpa is not None else threshold_mpa
            if limit is not None and rise >= limit:
                over += 1
                suppressed += observation.suppressed
        labelled = is_scaling_label(sample.class_label)
        if onset is None and labelled:
            onset = sample.timestamp
            rise_at_onset = rise
        if labelled and rise is not None:
            # Only seconds still labelled 7 or 107. A rise after the label has
            # returned to normal is not counted here.
            rise_during_label = rise if rise_during_label is None else max(rise_during_label, rise)
    return FileRun(
        name=dataset_file,
        well_id=detector.well_id,
        rows=rows,
        start=start,
        end=end,
        onset=onset,
        rise_at_onset=rise_at_onset,
        rise_during_label=rise_during_label,
        order=detector.order,
        max_rise=max_rise,
        samples_with_rise=with_rise,
        samples_over_threshold=over,
        samples_suppressed_by_choke=suppressed,
        well_threshold_mpa=well_threshold,
    )


def play_file(
    path: Path,
    threshold_mpa: float | None,
    window: timedelta = WINDOW,
    scatter_factor: float = 0.0,
) -> FileRun:
    path = Path(path)
    return play_samples(
        iter_samples(path),
        threshold_mpa,
        well_id=well_id_from_path(path),
        dataset_file=path.name,
        window=window,
        scatter_factor=scatter_factor,
    )


def play_stream(
    paths: Sequence[Path],
    threshold_mpa: float | None,
    window: timedelta = WINDOW,
    scatter_factor: float = 0.0,
) -> FileRun:
    paths = [Path(path) for path in paths]
    name = "+".join(path.name for path in paths)
    return play_samples(
        iter_stream(paths),
        threshold_mpa,
        well_id=well_id_from_path(paths[0]),
        dataset_file=name,
        window=window,
        scatter_factor=scatter_factor,
    )


def just_above(value: float) -> float:
    """The smallest number on a 0.001 MPa grid that is strictly above value."""
    candidate = (math.floor(value * 1000) + 1) / 1000
    while candidate <= value:
        candidate = (round(candidate * 1000) + 1) / 1000
    return candidate


def _iso(stamp: datetime | None) -> str | None:
    return None if stamp is None else stamp.isoformat(sep=" ")


def fit_rule(
    training_scaling: Sequence[Path],
    training_normal: Sequence[Path],
    training_streams: Sequence[Sequence[Path]] = (),
) -> dict:
    """Choose the floor from development climbs, then keep a scatter factor.

    The floor sits between the quiet normal streams and the smallest labelled
    climb on the development scaling files. A noisy well raises its own
    threshold by scatter_factor times its baseline scatter. Locked exam files
    are not an input.
    """
    scaling_rows = []
    label_rises = []
    for path in training_scaling:
        run = play_file(path, None)
        used = run.rise_during_label is not None and run.rise_during_label > 0
        scaling_rows.append(
            {
                "file": run.name,
                "hours": round(run.hours, 2),
                "labelled_onset": _iso(run.onset),
                "rise_at_onset_mpa": run.rise_at_onset,
                "rise_during_label_mpa": run.rise_during_label,
                "used_for_median": used,
            }
        )
        if used:
            label_rises.append(run.rise_during_label)
    if not label_rises:
        raise RuntimeError(
            "no development scaling file had a positive climb while labelled 7 or 107; there is nothing to fit"
        )

    normal_rows = []
    largest_quiet = None
    for path in training_normal:
        run = play_file(path, None)
        normal_rows.append(
            {
                "file": run.name,
                "hours": round(run.hours, 2),
                "samples_with_rise": run.samples_with_rise,
                "largest_rise_mpa": run.max_rise,
                "would_alarm": False,
                "tests_false_alarms": run.samples_with_rise > 0,
            }
        )
    stream_rows = []
    for stream in training_streams:
        run = play_stream(stream, None)
        if run.max_rise is not None:
            largest_quiet = run.max_rise if largest_quiet is None else max(largest_quiet, run.max_rise)
        stream_rows.append(
            {
                "file": run.name,
                "hours": round(run.hours, 2),
                "samples_with_rise": run.samples_with_rise,
                "largest_rise_mpa": run.max_rise,
                "would_alarm": False,
                "tests_false_alarms": run.samples_with_rise > 0,
            }
        )

    smallest = min(label_rises)
    # Stay above quiet normal streams, and low enough that the smallest
    # labelled development climb can still persist.
    floor_cap = math.floor(smallest * 0.6 * 1000) / 1000
    floor_min = 0.0 if largest_quiet is None else just_above(largest_quiet)
    if floor_cap < floor_min:
        raise RuntimeError("development normal streams climb as far as the smallest labelled scaling climb")
    threshold = min(0.025, floor_cap) if floor_cap >= 0.025 >= floor_min else floor_cap
    if threshold < floor_min:
        threshold = floor_min

    scatter_factor = 0.5
    for row, path in zip(normal_rows, training_normal):
        run = play_file(path, threshold, scatter_factor=scatter_factor)
        row["would_alarm"] = run.order is not None
    for row, stream in zip(stream_rows, training_streams):
        run = play_stream(stream, threshold, scatter_factor=scatter_factor)
        row["would_alarm"] = run.order is not None
    if any(row["would_alarm"] for row in normal_rows + stream_rows):
        raise RuntimeError("a development normal stream alarmed at the fitted floor; refusing to freeze")

    median = statistics.median(label_rises)
    return {
        "version": __version__,
        "failure_mode": FAILURE_MODE,
        "signal": SIGNAL,
        "window_hours": WINDOW.total_seconds() / 3600,
        "baseline_hours": 4.0,
        "persist_hours": 1.0,
        "choke_tolerance_pct": CHOKE_TOLERANCE_PCT,
        "threshold_mpa": threshold,
        "scatter_factor": scatter_factor,
        "factor": THRESHOLD_FACTOR,
        "label_rises_mpa": label_rises,
        "median_label_rise_mpa": median,
        "candidate_threshold_mpa": threshold,
        "raised_for_normal_files": False,
        "normal_files_that_test_false_alarms": sum(
            row["tests_false_alarms"] for row in normal_rows + stream_rows
        ),
        "largest_normal_rise_mpa": largest_quiet,
        "training_scaling": scaling_rows,
        "training_normal": normal_rows + stream_rows,
    }


def save_rule(rule: dict, path: Path = RULE_PATH) -> None:
    Path(path).write_text(json.dumps(rule, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_rule(path: Path = RULE_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"no frozen rule at {path}. Fit it once on the training wells with: python -m well_event.fit --fetch"
        )
    rule = json.loads(path.read_text(encoding="utf-8"))
    threshold = rule.get("threshold_mpa") if isinstance(rule, dict) else None
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold):
        raise ValueError(f"{path} has no numeric threshold_mpa")
    return rule


def gather(names: Iterable[str], event_code: str, directory: Path, fetch: bool) -> tuple[list[Path], list[str]]:
    """Local paths for the files that are there, and names of the ones that are not."""
    found: list[Path] = []
    missing: list[str] = []
    for name in names:
        path = Path(directory) / name
        if not path.exists() and fetch:
            fetch_dataset_file(name, event_code, Path(directory))
        if path.exists():
            found.append(path)
        else:
            missing.append(name)
    return found, missing


def format_delay(delay: timedelta) -> str:
    seconds = int(round(delay.total_seconds()))
    side = "after" if seconds >= 0 else "before"
    hours, rest = divmod(abs(seconds), 3600)
    return f"{hours} h {rest // 60:02d} min {side} the labelled onset"


def _mpa(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _time(value: datetime | None) -> str:
    return "n/a" if value is None else value.isoformat(sep=" ")


def _training_label_rises(rule: dict) -> list[float]:
    return [
        row["rise_during_label_mpa"]
        for row in rule.get("training_scaling", [])
        if row.get("used_for_median") and row.get("rise_during_label_mpa") is not None
    ]


def _onset_without_history(rule: dict) -> int:
    return sum(
        row.get("labelled_onset") is not None and row.get("rise_at_onset_mpa") is None
        for row in rule.get("training_scaling", [])
    )


def _normal_tests(row: dict) -> bool:
    return bool(row.get("tests_false_alarms", row.get("samples_with_rise", 0) > 0))


def _history_hours(rule: dict) -> float:
    baseline = float(rule.get("baseline_hours", 4.0))
    recent = float(rule.get("window_hours", WINDOW.total_seconds() / 3600))
    return baseline + recent


def _rule_lines(rule: dict) -> list[str]:
    threshold = float(rule["threshold_mpa"])
    scatter = float(rule.get("scatter_factor", 0.0))
    persist = float(rule.get("persist_hours", 1.0))
    history = _history_hours(rule)
    lines = [
        f"- Floor: **{threshold:.3f} MPa** climb of {rule.get('signal', SIGNAL)} above this well's own earlier "
        f"baseline. Baseline {float(rule.get('baseline_hours', 4.0)):g} h, recent window "
        f"{float(rule.get('window_hours', 4.0)):g} h, so a climb exists after {history:g} h of producing history. "
        f"The climb must then stay up for {persist:g} h. A noisy well raises its own threshold to "
        f"{scatter:g} times its baseline scatter when that is higher than the floor "
        f"(stored floor `{threshold!r}`).",
    ]
    for row in rule.get("training_scaling", []):
        at_onset = row.get("rise_at_onset_mpa")
        at_onset_text = (
            f"{at_onset:.3f} MPa" if at_onset is not None else f"none (less than {history:g} h of good history at that second)"
        )
        during = row.get("rise_during_label_mpa")
        during_text = f"{during:.3f} MPa" if during is not None else "none"
        used = "used" if row.get("used_for_median") else "not used (no positive climb while labelled)"
        lines.append(
            f"- Development scaling file `{row['file']}`: {row.get('hours', 0):.1f} h, labelled onset "
            f"{row.get('labelled_onset') or 'none'}, climb at onset {at_onset_text}, largest climb while still "
            f"labelled 7 or 107 {during_text}, {used}."
        )
    if "median_label_rise_mpa" in rule:
        lines.append(
            f"- Median of the largest labelled development climbs {rule['median_label_rise_mpa']:.3f} MPa. "
            f"The floor was set from the quiet development streams and the smallest labelled climb, "
            f"and frozen at {threshold:.3f} MPa. Climbs after the label returned to normal are not counted."
        )
    for row in rule.get("training_normal", []):
        if not _normal_tests(row):
            verdict = (
                f"never filled the {history:g} h baseline and recent windows, so it could not alarm "
                "and does not test false alarms"
            )
        elif row.get("would_alarm"):
            verdict = "would have alarmed"
        else:
            verdict = "no alarm"
        lines.append(
            f"- Development normal `{row['file']}`: {row.get('hours', 0):.1f} h, "
            f"{row.get('samples_with_rise', 0)} samples with a climb, largest climb "
            f"{_mpa(row.get('largest_rise_mpa'))} MPa, {verdict}."
        )
    tested = [row for row in rule.get("training_normal", []) if _normal_tests(row)]
    if rule.get("raised_for_normal_files"):
        lines.append(
            "- A development normal stream alarmed at that level, so the floor was raised to just above the "
            f"largest normal climb, {_mpa(rule.get('largest_normal_rise_mpa'))} MPa."
        )
    elif not tested:
        lines.append(
            "- No development normal stream was long enough to alarm, so the development normals did not check "
            "the floor against false alarms. It was frozen at the candidate."
        )
    else:
        lines.append(
            f"- {len(tested)} development normal stream(s) had a climb and none alarmed at that level, "
            "so it was frozen as is."
        )
    return lines


def _comparison_sentences(rule: dict, scaling_runs: Sequence[FileRun]) -> list[str]:
    """Plain sentences on why a miss happened, read off the run and the rule."""
    sentences = []
    rises = _training_label_rises(rule)
    misses = [run for run in scaling_runs if run.order is None and run.samples_with_rise > 0]
    if rises and misses:
        missed_rises = [run.rise_during_label for run in misses if run.rise_during_label is not None]
        largest_missed = max(missed_rises) if missed_rises else None
        text = (
            f"While labelled, the development climbs were between {min(rises):.3f} and {max(rises):.3f} MPa."
        )
        if largest_missed is None:
            text += " The missed later wells never had a climb while labelled."
        elif largest_missed < min(rises):
            text += (
                f" The missed later wells climbed at most {largest_missed:.3f} MPa while labelled. "
                "The development wells climbed further, so a floor fitted on them can still miss a quieter well."
            )
        else:
            text += f" The missed later wells climbed at most {largest_missed:.3f} MPa while labelled."
        sentences.append(text)
    without = _onset_without_history(rule)
    total = sum(row.get("labelled_onset") is not None for row in rule.get("training_scaling", []))
    if without:
        sentences.append(
            f"On {without} of {total} development files the first labelled second had no baseline yet, so there "
            "was no climb at the labelled onset. The fit uses the largest climb while the file was still labelled instead."
        )
    return sentences


def render_evaluation(
    rule: dict,
    scaling_runs: Sequence[FileRun],
    normal_runs: Sequence[FileRun],
    missing_scaling: Sequence[str] = (),
    missing_normal: Sequence[str] = (),
) -> str:
    threshold = float(rule["threshold_mpa"])
    out = [
        "# Evaluation",
        "",
        "Written by `python -m well_event.evaluate` from the frozen rule in `src/well_event/rule.json`. "
        "Do not edit by hand. Each file is played forward second by second with a fresh detector. "
        "The detector never receives the class label. Labels are read afterwards, only to find the "
        "labelled onset (first second labelled 7 or 107) and the climb while labelled, for scoring.",
        "",
        "## Frozen rule (fitted on development files only)",
        "",
        *_rule_lines(rule),
        "",
        "## Exam scaling wells (not used for fitting)",
        "",
        "| File | Hours | Labelled onset | Climb at onset (MPa) | Largest climb while labelled (MPa) "
        "| Largest climb (MPa) | Order | Order time | Delay | Choke opening checked |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for run in scaling_runs:
        if run.samples_with_rise == 0:
            order, when, delay, checked = "too short to fire", "n/a", "n/a", "n/a"
        elif run.order is None:
            order, when, delay, checked = "**no, missed**", "n/a", "n/a", "n/a"
        else:
            order = "yes"
            when = _time(run.order.timestamp)
            delay = format_delay(run.delay) if run.delay is not None else "no labelled onset"
            checked = "yes" if run.order.choke_opening_checked else f"no ({run.order.choke_reason})"
        out.append(
            f"| `{run.name}` | {run.hours:.1f} | {_time(run.onset)} | {_mpa(run.rise_at_onset)} | "
            f"{_mpa(run.rise_during_label)} | {_mpa(run.max_rise)} | {order} | {when} | {delay} | {checked} |"
        )
    for name in missing_scaling:
        out.append(f"| `{name}` | n/a | n/a | n/a | n/a | n/a | not available, not scored | n/a | n/a | n/a |")

    hits = [run for run in scaling_runs if run.order is not None]
    short = [run for run in scaling_runs if run.order is None and run.samples_with_rise == 0]
    misses = [run for run in scaling_runs if run.order is None and run.samples_with_rise > 0]
    early = [run for run in hits if run.delay is not None and run.delay < timedelta(0)]
    playable = [run for run in scaling_runs if run.samples_with_rise > 0]
    out += ["", f"Orders on {len(hits)} of {len(playable)} exam scaling files that could be played."]
    if short:
        out.append(
            "Too short to fire, so not counted as a hit: "
            + ", ".join(f"`{run.name}`" for run in short)
            + "."
        )
    if misses:
        out.append(
            "Missed: "
            + "; ".join(
                f"`{run.name}` (largest climb {_mpa(run.max_rise)} MPa against this well's threshold "
                f"{_mpa(run.well_threshold_mpa)} MPa, floor {threshold:.3f} MPa)"
                for run in misses
            )
            + "."
        )
    elif playable:
        out.append("No playable exam scaling file was missed.")
    if early:
        out.append(
            "Raised before the labelled onset: "
            + "; ".join(f"`{run.name}` ({format_delay(run.delay)})" for run in early)
            + ". The label is where the experts placed the start. An order before it is counted above as an "
            "order, but it is not confirmed by the label at that time."
        )
    if missing_scaling:
        out.append("Not available, so not scored: " + ", ".join(f"`{name}`" for name in missing_scaling) + ".")
    comparison = _comparison_sentences(rule, scaling_runs)
    if comparison:
        out += ["", *comparison]

    out += [
        "",
        "## Exam normal streams (not used for fitting)",
        "",
        "| Stream | Hours | Samples with a climb | Largest climb (MPa) | Seconds over this well's threshold "
        "| Of those, silenced by the choke check | False order |",
        "|---|---|---|---|---|---|---|",
    ]
    history = _history_hours(rule)
    for run in normal_runs:
        if run.order is not None:
            false = f"**yes, false order at {_time(run.order.timestamp)}**"
        elif run.samples_with_rise == 0:
            false = f"no, but it could not alarm (no {history:g} h history)"
        else:
            false = "no"
        out.append(
            f"| `{run.name}` | {run.hours:.1f} | {run.samples_with_rise} | {_mpa(run.max_rise)} | "
            f"{run.samples_over_threshold} | {run.samples_suppressed_by_choke} | {false} |"
        )
    for name in missing_normal:
        out.append(f"| `{name}` | n/a | n/a | n/a | n/a | n/a | not available, not scored |")
    tested = [run for run in normal_runs if run.samples_with_rise > 0]
    untested = [run for run in normal_runs if run.samples_with_rise == 0]
    false_orders = [run for run in tested if run.order is not None]
    out += [
        "",
        f"False orders on {len(false_orders)} of {len(tested)} exam normal files that had {history:g} h of good "
        f"P-MON-CKP history and so could alarm.",
    ]
    for run in tested:
        if run.order is None and run.samples_suppressed_by_choke:
            out.append(
                f"`{run.name}` went over this well's threshold on {run.samples_over_threshold} seconds. "
                f"{run.samples_suppressed_by_choke} of them were silenced because the choke opening (ABER-CKP) "
                "moved by more than 5 percentage points. It stayed quiet because of the "
                "choke check, not because the pressure stayed below the threshold."
            )
        elif run.order is None and run.samples_with_rise and run.max_rise is not None and run.well_threshold_mpa is not None:
            if run.max_rise < run.well_threshold_mpa:
                out.append(
                    f"`{run.name}` stayed quiet because its largest climb, {_mpa(run.max_rise)} MPa, "
                    f"stayed under this well's own threshold of {_mpa(run.well_threshold_mpa)} MPa."
                )
    if untested:
        out.append(
            f"These files never filled the {history:g} h baseline and recent windows, so the rule could not fire "
            "on them and they do not test false alarms: " + ", ".join(f"`{run.name}`" for run in untested) + "."
        )
    if missing_normal:
        out.append("Not available, so not scored: " + ", ".join(f"`{name}`" for name in missing_normal) + ".")

    wells = sorted({run.well_id for run in tested if run.well_id})
    hours = sum(run.hours for run in tested)
    out += [
        "",
        "## What this does not show",
        "",
        "- The exam is small: a handful of files. It shows how the rule transfers to these wells, not a rate.",
        "- The floor was fitted on development wells only. The locked exam wells were not opened before the freeze.",
        f"- False alarms were tested on {len(tested)} normal stream(s), {hours:.1f} h in total"
        + (f", from {', '.join(wells)}." if wells else "."),
        "- The threshold was frozen before these files were played and was not changed after.",
        "",
    ]
    return "\n".join(out)


def render_readme_block(
    rule: dict,
    scaling_runs: Sequence[FileRun],
    normal_runs: Sequence[FileRun],
    missing_scaling: Sequence[str] = (),
    missing_normal: Sequence[str] = (),
) -> str:
    threshold = float(rule["threshold_mpa"])
    fitted = (
        "Median of the largest median shift while each training file was still labelled scaling was "
        f"{rule['median_label_rise_mpa']:.3f} MPa, x {rule.get('factor', THRESHOLD_FACTOR):g} = "
        f"{rule['candidate_threshold_mpa']:.3f} MPa"
        if "median_label_rise_mpa" in rule
        else "Fitted on the training files"
    )
    tested_training = [row for row in rule.get("training_normal", []) if _normal_tests(row)]
    if rule.get("raised_for_normal_files"):
        fitted += (
            "; a development normal stream would have alarmed, so it was raised to just above "
            f"{_mpa(rule.get('largest_normal_rise_mpa'))} MPa."
        )
    elif not tested_training:
        fitted += (
            ". No development normal stream was long enough for the baseline, so they could not "
            "alarm and did not test false alarms."
        )
    else:
        fitted += "; no development normal stream alarmed at that level."
    hits = sum(run.order is not None for run in scaling_runs)
    lines = [
        f"- Frozen floor: **{threshold:.3f} MPa** climb of P-MON-CKP above this well's own baseline. {fitted}",
        f"- Exam scaling files: orders on {hits} of {len(scaling_runs)} that could be played.",
    ]
    for run in scaling_runs:
        during = f" Largest climb while labelled {_mpa(run.rise_during_label)} MPa."
        if run.samples_with_rise == 0:
            lines.append(f"  - `{run.name}`: too short to fire.")
        elif run.order is None:
            lines.append(
                f"  - `{run.name}`: **missed**. Largest climb {_mpa(run.max_rise)} MPa.{during}"
            )
        elif run.delay is None:
            lines.append(f"  - `{run.name}`: order at {_time(run.order.timestamp)}, file has no labelled onset.")
        else:
            lines.append(f"  - `{run.name}`: order at {_time(run.order.timestamp)}, {format_delay(run.delay)}.")
    for name in missing_scaling:
        lines.append(f"  - `{name}`: not available, not scored.")
    for sentence in _comparison_sentences(rule, scaling_runs):
        lines.append(f"  {sentence}")
    tested = [run for run in normal_runs if run.samples_with_rise > 0]
    false_orders = sum(run.order is not None for run in tested)
    lines.append(
        f"- Exam normal streams: {false_orders} false orders out of {len(tested)} that had enough history and could alarm."
    )
    for run in tested:
        verdict = "quiet" if run.order is None else f"**false order at {_time(run.order.timestamp)}**"
        line = f"  - `{run.name}`: {run.hours:.1f} h, largest climb {_mpa(run.max_rise)} MPa, {verdict}."
        if run.order is None and run.samples_suppressed_by_choke:
            line += (
                f" The rise was over the threshold on {run.samples_over_threshold} seconds, and the choke "
                f"check silenced {run.samples_suppressed_by_choke} of them because the operator moved the "
                "choke. It was quiet because of the choke check, not because the pressure stayed low."
            )
        lines.append(line)
    untested = [run for run in normal_runs if run.samples_with_rise == 0]
    if untested:
        lines.append(
            f"  {len(untested)} more never filled the baseline and recent windows, so the rule could not fire there and they "
            "do not test false alarms."
        )
    for name in missing_normal:
        lines.append(f"  - `{name}`: not available, not scored.")
    lines.append("- Full tables: [EVALUATION.md](EVALUATION.md).")
    return "\n".join(lines)


def replace_block(text: str, block: str) -> str:
    start = text.find(README_START)
    end = text.find(README_END)
    if start < 0 or end < start:
        raise ValueError("README has no results markers")
    return text[: start + len(README_START)] + "\n" + block.strip("\n") + "\n" + text[end:]
