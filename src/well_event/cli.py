"""Print the replay as one JSON object per second."""

from __future__ import annotations

import argparse
from pathlib import Path

from well_event.fetch import ensure_demo
from well_event.replay import iter_samples


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Replay a 3W well file and grade each sensor.")
    parser.add_argument("path", nargs="?", help="Parquet file. Omit to fetch the pinned demo into ./data.")
    parser.add_argument("--limit", type=int, default=5, help="How many seconds to print. Use 0 for the whole file.")
    args = parser.parse_args(argv)
    if args.limit < 0:
        parser.error("--limit must be 0 or greater")
    path = Path(args.path) if args.path else ensure_demo(Path("data"))
    printed = 0
    for sample in iter_samples(path):
        print(sample.to_json())
        printed += 1
        if args.limit and printed >= args.limit:
            break


if __name__ == "__main__":
    main()
