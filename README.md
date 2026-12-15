# well-event-to-work-order

Real oil-well recordings, played back as a live stream. Bad sensors are marked as the seconds arrive. The next versions catch one named failure and write a work order.

This is the part of industrial monitoring that has to exist before any clever detector: you cannot trust a gauge that is dead, frozen, or simply not there. The public proof uses Petrobras 3W, a dataset of real offshore wells with those problems left in on purpose.

Author: Leander Steffan.

## Why this is worth building

A maintenance team does not want a model score. They want to know which sensor is lying, which pattern just showed up, and what to go and check. The recordings here are real wells, labelled by people who operate them. One failure in this first line of work is scaling in the production choke: mineral deposits that restrict the valve and cut production. The dataset also contains slugging, hydrates, a safety valve closing on its own, and several other events. Version 0.1 does not detect those yet. It makes the stream honest, which is the piece every later detector will stand on.

The demo file is well `WELL-00006`, from 18 June 2018, about 37 hours at one sample per second. In that file the downhole pressure is a sentinel value near `-1e42` pascals for the whole recording, the downhole temperature is the same kind of sentinel, and the production-choke opening is missing entirely. The upstream choke pressure is a real, moving signal. A screen that hides that difference is not a monitoring tool.

## What version 0.1 does

- Plays a 3W Parquet file forward in timestamp order, including a file whose rows were stored out of order.
- Grades each sensor as `good`, `bad`, or `uncertain` using only the samples already seen.
- Treats a valve that stays shut, a choke opening that stays put, and a flow that stays at zero as normal.
- Marks a pressure or temperature that has not changed for 4 hours as frozen. On this demo well the historian repeats a live temperature for up to about 3 hours, so a shorter cutoff would call a working gauge dead. A missing sample does not reset that clock.
- Marks sentinels, a pressure of exactly 0 Pa, and a missing sample as bad immediately.
- Prints one JSON object per second.

Fetching the pinned demo and printing the first five seconds:

```bash
pip install -e .
python -m well_event
```

The file is checked against a SHA-256 before it is used. It is not part of this repository. The well data is CC BY 4.0, from [Petrobras 3W](https://github.com/petrobras/3W) version 2.0.0. The paper is [3W Dataset 2.0.0](https://www.nature.com/articles/s41597-026-07225-z).

Replay a file you already have:

```bash
python -m well_event data/WELL-00006_20180618103000.parquet --limit 5
```

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The tests cover the quality rules and the time order with small files. If `data/WELL-00006_20180618103000.parquet` is present, one more test checks the known dead gauges on that recording.

## What comes next

1. A detector for scaling in the production choke, tuned on earlier wells and scored on later wells it has not been shown. The exam wells are played second by second.
2. A work order that names the evidence, the sensors it trusted, and the sensors it could not use. The choke opening on the demo well is one of those gaps.
3. A plain industrial page: the stream, the sensor states, and the order.
4. After that release, a second failure mode, then a way for the rule to update from time that has already passed when the process drifts. The hours still ahead stay unseen.

## License

The code is Apache-2.0. The well recordings stay under CC BY 4.0 and belong to their authors at Petrobras.
