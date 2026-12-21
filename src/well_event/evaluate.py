"""Score the frozen rule on the locked exam files.

python -m well_event.evaluate --fetch

Never refits. Writes EVALUATION.md. The public README is rewritten only after
the upload bar is met.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from datetime import timedelta

from well_event.catalog import (
    EXAM_NORMAL_STREAMS,
    EXAM_SCALING,
    NORMAL_CODE,
    SCALING_CODE,
    locked_exam_names,
)
from well_event.detector import WINDOW
from well_event.study import (
    RULE_PATH,
    gather,
    load_rule,
    play_file,
    play_stream,
    render_evaluation,
)


def _fitted_names(rule: dict) -> set[str]:
    names: set[str] = set()
    for row in list(rule.get("training_scaling", [])) + list(rule.get("training_normal", [])):
        names.update(str(row.get("file", "")).split("+"))
    return names


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score the frozen scaling rule on the locked exam files.")
    parser.add_argument("--data", default="data", help="Folder with the Parquet files.")
    parser.add_argument("--fetch", action="store_true", help="Download missing exam files into --data first.")
    parser.add_argument("--rule", default=str(RULE_PATH), help="Frozen rule to score.")
    parser.add_argument("--report", default="EVALUATION.md", help="Where to write the report.")
    args = parser.parse_args(argv)

    try:
        rule = load_rule(Path(args.rule))
    except (FileNotFoundError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    leaked = _fitted_names(rule) & set(locked_exam_names())
    if leaked:
        parser.exit(1, "the frozen rule was fitted on a locked exam file; refusing to score\n")

    threshold = float(rule["threshold_mpa"])
    scatter = float(rule.get("scatter_factor", 0.0))
    window = timedelta(hours=float(rule.get("window_hours", WINDOW.total_seconds() / 3600)))

    data = Path(args.data)
    scaling, missing_scaling = gather(EXAM_SCALING, SCALING_CODE, data, args.fetch)
    for name in missing_scaling:
        print(f"missing {name}: not scored")

    scaling_runs = []
    for path in scaling:
        run = play_file(path, threshold, window, scatter_factor=scatter)
        scaling_runs.append(run)
        if run.samples_with_rise == 0:
            print(f"{run.name}: too short to fire")
        elif run.order is None:
            print(f"{run.name}: MISSED")
        else:
            print(f"{run.name}: order at {run.order.timestamp}")

    normal_runs = []
    missing_normal = []
    for stream in EXAM_NORMAL_STREAMS:
        paths, missing = gather(stream, NORMAL_CODE, data, args.fetch)
        missing_normal.extend(missing)
        if missing:
            print("missing stream files: " + ", ".join(missing))
            continue
        run = play_stream(paths, threshold, window, scatter_factor=scatter)
        normal_runs.append(run)
        print(
            f"{run.well_id} stream {run.hours:.1f} h: "
            + ("quiet" if run.order is None else f"FALSE ORDER at {run.order.timestamp}")
        )

    report = render_evaluation(rule, scaling_runs, normal_runs, missing_scaling, missing_normal)
    Path(args.report).write_text(report, encoding="utf-8", newline="\n")
    print(f"wrote {args.report}")


if __name__ == "__main__":
    main()
