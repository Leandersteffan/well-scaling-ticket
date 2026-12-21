"""Fit the scaling threshold on the 2016 training files and freeze it.

python -m well_event.fit --fetch

Refuses to overwrite an existing frozen rule unless --force is given, so the
number cannot drift quietly after the exam files have been looked at.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from well_event.catalog import (
    DEVELOPMENT_NORMAL,
    DEVELOPMENT_NORMAL_STREAMS,
    DEVELOPMENT_SCALING,
    NORMAL_CODE,
    SCALING_CODE,
    locked_exam_names,
)
from well_event.study import RULE_PATH, fit_rule, gather, save_rule


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Fit the scaling rule on the training wells and freeze it.")
    parser.add_argument("--data", default="data", help="Folder with the Parquet files.")
    parser.add_argument("--fetch", action="store_true", help="Download missing training files into --data first.")
    parser.add_argument("--out", default=str(RULE_PATH), help="Where to write the frozen rule.")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing frozen rule.")
    args = parser.parse_args(argv)

    out = Path(args.out)
    if out.exists() and not args.force:
        parser.exit(1, f"{out} already holds a frozen rule. Refusing to refit; pass --force to fit again.\n")

    data = Path(args.data)
    locked = locked_exam_names()
    scaling, missing_scaling = gather(DEVELOPMENT_SCALING, SCALING_CODE, data, args.fetch)
    normal, missing_normal = gather(DEVELOPMENT_NORMAL, NORMAL_CODE, data, args.fetch)
    streams = []
    missing_streams = []
    for stream in DEVELOPMENT_NORMAL_STREAMS:
        paths, missing = gather(stream, NORMAL_CODE, data, args.fetch)
        missing_streams.extend(missing)
        if len(paths) == len(stream):
            streams.append(paths)
    for name in missing_scaling + missing_normal + missing_streams:
        print(f"missing {name}: not used for fitting")
    if any(path.name in locked for path in scaling + normal):
        parser.exit(1, "a locked exam file was passed to fitting; refusing\n")
    if not scaling:
        parser.exit(1, "no development scaling file is available; nothing to fit\n")

    rule = fit_rule(scaling, normal, streams)
    rule["missing_training_files"] = missing_scaling + missing_normal
    save_rule(rule, out)

    for row in rule["training_scaling"]:
        at_onset = row["rise_at_onset_mpa"]
        during = row["rise_during_label_mpa"]
        print(
            f"{row['file']}: onset {row['labelled_onset']}, rise at onset "
            + ("none (no 6 h history yet)" if at_onset is None else f"{at_onset:.4f} MPa")
            + ", largest rise during label "
            + ("none" if during is None else f"{during:.4f} MPa")
            + ("" if row["used_for_median"] else ", not used")
        )
    print(f"median {rule['median_label_rise_mpa']:.4f} MPa x {rule['factor']:g} = {rule['candidate_threshold_mpa']:.4f} MPa")
    for row in rule["training_normal"]:
        largest = row["largest_rise_mpa"]
        if not row["tests_false_alarms"]:
            verdict = "never had 6 h of history, could not alarm, does not test false alarms"
        else:
            verdict = "would alarm" if row["would_alarm"] else "quiet"
        print(
            f"{row['file']}: {row['hours']:.1f} h, largest rise "
            + ("none" if largest is None else f"{largest:.4f} MPa")
            + f", {verdict}"
        )
    print(
        f"frozen floor {rule['threshold_mpa']:.4f} MPa, scatter factor {rule['scatter_factor']:g}, written to {out}"
    )


if __name__ == "__main__":
    main()
