# well-event-to-work-order

This plays an old recording of a real oil well, one second at a time, as if it were happening now. It marks gauges that are dead or missing. When minerals are clogging the outlet valve, it writes one maintenance ticket and shows the evidence.

Author: Leander Steffan.

## The short version

An oil well sends oil and gas up through a narrow outlet valve. Minerals can slowly grow inside that valve and choke the flow. The pressure just before the valve then climbs over hours. A person watching one noisy gauge can miss that climb. This program watches the recording and writes a ticket when the climb is real.

There is no machine-learning model. There is one readable rule. Each well is compared with its own earlier hours, because some wells swing a lot and others stay quiet. The rule was chosen on recordings that had already been opened. It was then frozen and played once on later wells that had not been used to choose it.

On those later problem recordings, the frozen rule wrote a ticket on **11 of 12** files, and on both unseen wells. One file was missed: the climb stayed under that well's own noise. On two later normal stretches of 41 hours each, it wrote **no false ticket**.

The public recordings come from Petrobras. The experts' later labels are used only afterwards, to score the rule. The live rule never sees those labels.

## What you see on the page

The page is one well being replayed faster than real time. The demo well is `WELL-00006`, from 18 June 2018. At the default speed the whole day-and-a-half takes about 4 minutes.

- The big clock is the time inside the recording, not the time on your laptop.
- The list on the left is every gauge. Green means the number looks usable. Red means it is missing, or the number is nonsense. On this well the gauges at the bottom of the well (`P-PDG` and `T-PDG`) are dead. They show huge fake numbers and a red "impossible".
- The chart is the pressure just before the outlet valve, in MPa. The climb stays blank until 8 hours of usable history have been played, because the rule first learns this well's own earlier pressure, then watches the next hours.
- The box labelled "Work order" is the maintenance ticket. On this demo well the frozen rule writes a ticket at 19:30 on 18 June 2018, 6 hours 29 minutes after the experts' mark. The valve opening is missing, so the ticket says that check could not be done.
- A line under the chart says whether the valve opening could be read. If a person moves the valve, the pressure can climb for that reason, and no ticket is written.

The page does not guess what will happen later. It only talks about seconds it has already played.

## Why this exists

A maintenance planner does not want a model score. They want to know what is failing, what the evidence is, and which gauges were lying when the call was made. Mineral clogging of the outlet valve is a good first case. The deposits narrow the valve over hours, the pressure upstream of it climbs, and production drops. On a real well some of the gauges are also dead, and the screen has to say so instead of drawing them as if they were fine.

The recordings are [Petrobras 3W](https://github.com/petrobras/3W): real wells, labelled by the people who run them, with dead and missing sensors left in.

## What version 1.0 does

- Plays a 3W Parquet file forward in time order and grades every sensor `good`, `bad` or `uncertain` from past seconds only.
- Watches one signal, the pressure just before the outlet valve, `P-MON-CKP`, and only counts seconds where that gauge is good.
- Learns a 4 hour baseline from this well's own earlier producing hours, then compares the next 4 hours with that baseline. A ticket needs the climb to stay up for 1 hour.
- The floor is **0.025 MPa**. A noisy well raises its own threshold to half of its baseline scatter when that is higher.
- No ticket if the sensors show the well is shut in: a closed valve, or a pressure that has collapsed toward zero. A restart that only returns to the old pressure is not treated as a new clog.
- If the valve opening `ABER-CKP` is good and moved by more than 5 percentage points, the climb is explained by an operator and no ticket is written. If `ABER-CKP` is missing or bad, nothing is suppressed and the ticket says the valve opening could not be checked.
- One open work order per well. Later climbs do not create more.
- The work order holds the well, the problem, the time, the climb and the threshold, the earlier pressure and the pressure now, the sensors that were good and bad at that second, whether the valve opening was checked, and the dataset file. It is available as JSON and as one HTML card.
- The detector has no argument for the class label or the state label. Labels are read only afterwards, to score it.

## Run the page

```bash
pip install -e .
python -m well_event                      # fetches the pinned demo file into data/ (SHA-256 checked)
python -m well_event.serve data/WELL-00006_20180618103000.parquet
```

Then open <http://127.0.0.1:8000/>. The page is one HTML file served by the Python standard library. There is no frontend build and no other service. The default speed is 600x, so the 37 hours of `WELL-00006` take about 4 minutes. Use `--speed` to change it.

The frozen rule is read from `src/well_event/rule.json`. If that file is missing, the server says so and stops. It does not guess a threshold.

## Earlier recordings choose the rule, later recordings test it

| Role | Files | Used for |
|---|---|---|
| Development, problem | 19 recordings of `WELL-00024` from 2016, plus the already opened files `WELL-00001` 2017-02-26, `WELL-00021` 2018-06-11 and `WELL-00006` 2018-06-18 | Choose the windows and the floor. These files are not the published score. |
| Development, normal | `WELL-00019` 2017-03-07, plus February 2017 stretches of `WELL-00001` and `WELL-00006` played as long streams | Check that a shutdown, a restart, and ordinary running do not write a ticket. |
| Exam, problem | 8 recordings of `WELL-00022` and 4 of `WELL-00023`, all from 2018 | Opened only after the rule was frozen. Was a ticket written? |
| Exam, normal | August 2017 streams of `WELL-00001` and `WELL-00006`, 41 hours each | Opened only after the freeze. Was a false ticket written? |

Normal recordings are about 6 hours long and overlap the next file by about 1 hour. They are joined into one stream. Overlapping seconds are played once. A gap does not let the rule see the future.

```bash
python -m well_event.fit --fetch        # fits on the development files and writes src/well_event/rule.json
python -m well_event.evaluate --fetch   # scores the frozen rule and writes EVALUATION.md
```

`fit` refuses to overwrite an existing rule unless you pass `--force`, so the number cannot drift after the exam files have been looked at. `evaluate` never refits. Downloads go to `data/`, which is gitignored. A file that fails to download is skipped and named in the output.

## What the evaluation found

The block below is the locked exam result. The rule was frozen before those files were opened, and it was not changed after. See [EVALUATION.md](EVALUATION.md) for the full tables.

<!-- results:start -->
- Frozen floor: **0.025 MPa** climb of P-MON-CKP above this well's own earlier baseline. A noisy well can raise its own threshold above that floor. Development normal streams stayed quiet.
- Exam problem files: tickets on 11 of 12 that could be played. Both unseen wells received at least one ticket. Every ticket came after the experts' mark.
  - `WELL-00022`: tickets on 7 of 8 files.
  - `WELL-00023`: tickets on 4 of 4 files.
  - Missed: `WELL-00022_20180919003240.parquet`. The largest climb while labelled was 0.051 MPa. This well's own scatter raised its threshold to 0.063 MPa, so the climb never stayed above the number used on that well.
- Exam normal streams: 0 false tickets on 2 streams of 41 hours each, from `WELL-00001` and `WELL-00006` in August 2017.
- Full tables: [EVALUATION.md](EVALUATION.md).
<!-- results:end -->

## Found after the evaluation

After version 1 was published, the frozen rule was also played on 101 normal recordings that were already on disk but in no published table. The rule was not changed.

- **One false ticket.** `WELL-00001`, 19 February 2017 at 17:14:42. The pressure climbed 0.031 MPa against a threshold of 0.025 MPa, on a stretch the experts marked as normal. It was the only one in about 122 hours in which the rule could have fired.
- **A blind spot.** `WELL-00002` does not record `P-MON-CKP`, the one gauge this rule reads. No ticket can ever be written there, and the page does not say so.

One event is too few for a rate, but a rule that writes a false ticket every few days per well is not ready for a field with thousands of wells.

## Not in this version

- A second failure mode. Only mineral clogging of the outlet valve is detected.
- Updating the rule from new data after it is frozen. The floor is fitted once on the development wells and stays fixed.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The tests need no network and no data files. They use small synthetic recordings for the quality rules, the climb, the shut-in check, the valve cross-check, the one-ticket limit, the fit, the report, and the page. If `data/WELL-00006_20180618103000.parquet` is present, two more tests check the known dead gauges on that recording.

## Data, paper and license

The well recordings are from [Petrobras 3W](https://github.com/petrobras/3W) version 2.0.0, licensed CC BY 4.0, and belong to their authors at Petrobras. They are not part of this repository. Paper: [3W Dataset 2.0.0](https://www.nature.com/articles/s41597-026-07225-z).

The code is Apache-2.0.

## Words on this page

You do not need an oil background to read the sections above. These are the words they use.

- **Well.** A hole that brings oil and gas up from underground. Each recording is one stretch of time from one well. The name looks like `WELL-00006`.
- **Sensor, gauge.** An instrument on the well. It reports a number about once a second: a pressure, a temperature, how open a valve is, or whether a valve is open or shut.
- **Production choke.** The outlet valve that restricts the flow coming out of the well. Closing it a bit raises the pressure behind it. Minerals can clog it and do the same thing slowly.
- **Scaling.** Minerals depositing inside that valve and narrowing it. That is the one problem this version looks for. The dataset has other problems. They are not detected here.
- **P-MON-CKP.** The pressure gauge just before the flow reaches that valve. This is the only number the rule watches. On the demo well it sits around 10 to 11 MPa.
- **MPa.** A unit of pressure. 0.1 MPa is about the pressure of the air around you. 1 MPa is about ten times that. A climb of 0.025 MPa is a small, steady rise, not a sudden jump.
- **ABER-CKP.** How open that valve is, in percent. If a person opens or closes it by more than 5 points, a pressure change is treated as their doing, and no ticket is written. On the demo well this sensor is missing, so that check cannot be done.
- **P-PDG and T-PDG.** Pressure and temperature at the bottom of the well. On the demo they are dead. The recording stores absurd placeholder numbers instead of real measurements. The page marks those as bad.
- **Good, bad, uncertain.** Good means the number is usable. Bad means it is missing or impossible. Uncertain means this program does not know the sensor. A bad reading is not used as evidence.
- **Work order.** A maintenance ticket: which well, what we think is wrong, when, how big the pressure climb was, and which sensors were lying at that second. One ticket per well.
- **Label (class 7 or 107).** The mark the well's own experts put on the recording afterwards. 107 means the mineral problem was developing. 7 means it was fully there. The live rule never sees this mark. We only use it afterwards, to ask whether the ticket came, and how late.
- **Development files.** Recordings already opened while the rule was being built. They may improve the rule. They are not the published score.
- **Exam files.** Later recordings kept closed until the rule was frozen. This is the test.
- **False ticket.** A ticket written on a stretch the experts marked as normal.
- **Frozen.** The rule is saved and not quietly changed after the test. Fitting again on purpose takes an extra flag.
- **Baseline.** This well's own earlier pressure, taken from 4 hours of usable history while the well is still flowing.
- **Climb.** The later 4 hour pressure minus that baseline. The ticket needs that climb to stay above this well's threshold for 1 hour.
