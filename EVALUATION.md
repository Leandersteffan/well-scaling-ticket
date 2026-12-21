# Evaluation

Written by `python -m well_event.evaluate` from the frozen rule in `src/well_event/rule.json`. Do not edit by hand. Each file is played forward second by second with a fresh detector. The detector never receives the class label. Labels are read afterwards, only to find the labelled onset (first second labelled 7 or 107) and the climb while labelled, for scoring.

## Frozen rule (fitted on development files only)

- Floor: **0.025 MPa** climb of P-MON-CKP above this well's own earlier baseline. Baseline 4 h, recent window 4 h, so a climb exists after 8 h of producing history. The climb must then stay up for 1 h. A noisy well raises its own threshold to 0.5 times its baseline scatter when that is higher than the floor (stored floor `0.025`).
- Development scaling file `WELL-00024_20160704180000.parquet`: 43.0 h, labelled onset 2016-07-04 20:01:30, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.790 MPa, used.
- Development scaling file `WELL-00024_20160708024918.parquet`: 57.7 h, labelled onset 2016-07-08 04:57:23, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.615 MPa, used.
- Development scaling file `WELL-00024_20160712123044.parquet`: 110.6 h, labelled onset 2016-07-12 20:38:47, climb at onset 0.038 MPa, largest climb while still labelled 7 or 107 1.274 MPa, used.
- Development scaling file `WELL-00024_20160720230624.parquet`: 33.4 h, labelled onset 2016-07-21 11:44:18, climb at onset 0.194 MPa, largest climb while still labelled 7 or 107 0.663 MPa, used.
- Development scaling file `WELL-00024_20160722105543.parquet`: 54.1 h, labelled onset 2016-07-22 20:56:59, climb at onset 0.065 MPa, largest climb while still labelled 7 or 107 0.719 MPa, used.
- Development scaling file `WELL-00024_20160729172014.parquet`: 38.3 h, labelled onset 2016-07-29 23:01:27, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.476 MPa, used.
- Development scaling file `WELL-00024_20160802001614.parquet`: 81.2 h, labelled onset 2016-08-02 03:09:57, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 1.472 MPa, used.
- Development scaling file `WELL-00024_20160810123500.parquet`: 28.9 h, labelled onset 2016-08-10 14:35:34, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.443 MPa, used.
- Development scaling file `WELL-00024_20160825100303.parquet`: 22.9 h, labelled onset 2016-08-25 21:02:59, climb at onset 0.167 MPa, largest climb while still labelled 7 or 107 0.444 MPa, used.
- Development scaling file `WELL-00024_20160828150330.parquet`: 17.9 h, labelled onset 2016-08-28 18:01:31, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.346 MPa, used.
- Development scaling file `WELL-00024_20160830190958.parquet`: 27.3 h, labelled onset 2016-08-30 22:04:05, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.618 MPa, used.
- Development scaling file `WELL-00024_20160906211412.parquet`: 34.8 h, labelled onset 2016-09-07 00:00:50, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.403 MPa, used.
- Development scaling file `WELL-00024_20160909220000.parquet`: 33.0 h, labelled onset 2016-09-10 17:59:22, climb at onset -0.179 MPa, largest climb while still labelled 7 or 107 0.239 MPa, used.
- Development scaling file `WELL-00024_20160911063934.parquet`: 13.3 h, labelled onset 2016-09-11 08:10:55, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.184 MPa, used.
- Development scaling file `WELL-00024_20160920153331.parquet`: 6.9 h, labelled onset 2016-09-20 18:20:35, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 none, not used (no positive climb while labelled).
- Development scaling file `WELL-00024_20160923141645.parquet`: 15.6 h, labelled onset 2016-09-23 16:59:36, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.156 MPa, used.
- Development scaling file `WELL-00024_20160926072123.parquet`: 52.6 h, labelled onset 2016-09-26 10:46:50, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.745 MPa, used.
- Development scaling file `WELL-00024_20161001112049.parquet`: 51.6 h, labelled onset 2016-10-01 17:31:12, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.684 MPa, used.
- Development scaling file `WELL-00024_20161026065657.parquet`: 49.2 h, labelled onset 2016-10-26 14:17:09, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.285 MPa, used.
- Development scaling file `WELL-00001_20170226130146.parquet`: 21.3 h, labelled onset 2017-02-26 23:24:16, climb at onset 0.028 MPa, largest climb while still labelled 7 or 107 0.309 MPa, used.
- Development scaling file `WELL-00021_20180611011218.parquet`: 12.9 h, labelled onset 2018-06-11 07:04:06, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.043 MPa, used.
- Development scaling file `WELL-00006_20180618103000.parquet`: 36.6 h, labelled onset 2018-06-18 13:00:01, climb at onset none (less than 8 h of good history at that second), largest climb while still labelled 7 or 107 0.750 MPa, used.
- Median of the largest labelled development climbs 0.476 MPa. The floor was set from the quiet development streams and the smallest labelled climb, and frozen at 0.025 MPa. Climbs after the label returned to normal are not counted.
- Development normal `WELL-00019_20170307235203.parquet`: 39.8 h, 32493 samples with a climb, largest climb 0.339 MPa, no alarm.
- Development normal `WELL-00001_20170201010207.parquet+WELL-00001_20170201060114.parquet+WELL-00001_20170201110124.parquet+WELL-00001_20170201160311.parquet+WELL-00001_20170201210228.parquet+WELL-00001_20170202020343.parquet+WELL-00001_20170202070239.parquet`: 36.0 h, 100674 samples with a climb, largest climb 0.005 MPa, no alarm.
- Development normal `WELL-00006_20170221230000.parquet+WELL-00006_20170222040000.parquet+WELL-00006_20170222090000.parquet+WELL-00006_20170222140000.parquet+WELL-00006_20170222190000.parquet+WELL-00006_20170223000000.parquet+WELL-00006_20170223050000.parquet+WELL-00006_20170223100000.parquet`: 41.0 h, 118736 samples with a climb, largest climb 0.006 MPa, no alarm.
- 3 development normal stream(s) had a climb and none alarmed at that level, so it was frozen as is.

## Exam scaling wells (not used for fitting)

| File | Hours | Labelled onset | Climb at onset (MPa) | Largest climb while labelled (MPa) | Largest climb (MPa) | Order | Order time | Delay | Choke opening checked |
|---|---|---|---|---|---|---|---|---|---|
| `WELL-00022_20180802233838.parquet` | 84.4 | 2018-08-03 23:35:24 | 0.021 | 0.135 | 0.135 | yes | 2018-08-04 09:19:38 | 9 h 44 min after the labelled onset | yes |
| `WELL-00022_20180912025800.parquet` | 156.0 | 2018-09-12 11:03:28 | 0.011 | 0.221 | 0.221 | yes | 2018-09-13 08:29:00 | 21 h 25 min after the labelled onset | yes |
| `WELL-00022_20180919003240.parquet` | 80.5 | 2018-09-19 11:30:37 | -0.010 | 0.051 | 0.051 | **no, missed** | n/a | n/a | n/a |
| `WELL-00022_20180925003447.parquet` | 213.4 | 2018-09-25 15:12:34 | 0.004 | 0.240 | 0.240 | yes | 2018-09-26 13:33:47 | 22 h 21 min after the labelled onset | yes |
| `WELL-00022_20181007080700.parquet` | 109.9 | 2018-10-08 06:39:01 | -0.004 | 0.196 | 0.196 | yes | 2018-10-10 02:26:00 | 43 h 46 min after the labelled onset | yes |
| `WELL-00022_20181020133850.parquet` | 49.8 | 2018-10-21 00:06:37 | 0.012 | 0.121 | 0.121 | yes | 2018-10-21 08:30:50 | 8 h 24 min after the labelled onset | yes |
| `WELL-00022_20181026005827.parquet` | 135.5 | 2018-10-27 06:14:30 | -0.004 | 0.080 | 0.080 | yes | 2018-10-28 21:22:27 | 39 h 07 min after the labelled onset | yes |
| `WELL-00022_20181101193049.parquet` | 32.5 | 2018-11-02 03:06:18 | n/a | 0.074 | 0.074 | yes | 2018-11-02 08:57:49 | 5 h 51 min after the labelled onset | yes |
| `WELL-00023_20180826212652.parquet` | 155.6 | 2018-08-27 07:11:00 | 0.000 | 0.169 | 0.169 | yes | 2018-08-28 08:19:52 | 25 h 08 min after the labelled onset | no (missing) |
| `WELL-00023_20181014121654.parquet` | 79.7 | 2018-10-15 07:26:20 | -0.001 | 0.064 | 0.064 | yes | 2018-10-16 01:02:54 | 17 h 36 min after the labelled onset | no (missing) |
| `WELL-00023_20181019115124.parquet` | 135.1 | 2018-10-20 06:56:44 | -0.001 | 0.139 | 0.139 | yes | 2018-10-21 12:42:24 | 29 h 45 min after the labelled onset | no (missing) |
| `WELL-00023_20181030045054.parquet` | 63.1 | 2018-10-30 11:56:44 | n/a | 0.079 | 0.079 | yes | 2018-10-31 14:18:49 | 26 h 22 min after the labelled onset | no (missing) |

Orders on 11 of 12 exam scaling files that could be played.
Missed: `WELL-00022_20180919003240.parquet` (largest climb 0.051 MPa against this well's threshold 0.063 MPa, floor 0.025 MPa).

While labelled, the development climbs were between 0.043 and 1.472 MPa. The missed later wells climbed at most 0.051 MPa while labelled.
On 16 of 22 development files the first labelled second had no baseline yet, so there was no climb at the labelled onset. The fit uses the largest climb while the file was still labelled instead.

## Exam normal streams (not used for fitting)

| Stream | Hours | Samples with a climb | Largest climb (MPa) | Seconds over this well's threshold | Of those, silenced by the choke check | False order |
|---|---|---|---|---|---|---|
| `WELL-00001_20170823040000.parquet+WELL-00001_20170823092146.parquet+WELL-00001_20170823140000.parquet+WELL-00001_20170823190000.parquet+WELL-00001_20170824000000.parquet+WELL-00001_20170824050000.parquet+WELL-00001_20170824100000.parquet+WELL-00001_20170824150000.parquet` | 41.0 | 118600 | 0.063 | 0 | 0 | no |
| `WELL-00006_20170815050000.parquet+WELL-00006_20170815100000.parquet+WELL-00006_20170815150000.parquet+WELL-00006_20170815200000.parquet+WELL-00006_20170816010000.parquet+WELL-00006_20170816060000.parquet+WELL-00006_20170816110000.parquet+WELL-00006_20170816160000.parquet` | 41.0 | 118736 | 0.009 | 0 | 0 | no |

False orders on 0 of 2 exam normal files that had 8 h of good P-MON-CKP history and so could alarm.
`WELL-00001_20170823040000.parquet+WELL-00001_20170823092146.parquet+WELL-00001_20170823140000.parquet+WELL-00001_20170823190000.parquet+WELL-00001_20170824000000.parquet+WELL-00001_20170824050000.parquet+WELL-00001_20170824100000.parquet+WELL-00001_20170824150000.parquet` stayed quiet because its largest climb, 0.063 MPa, stayed under this well's own threshold of 0.064 MPa.
`WELL-00006_20170815050000.parquet+WELL-00006_20170815100000.parquet+WELL-00006_20170815150000.parquet+WELL-00006_20170815200000.parquet+WELL-00006_20170816010000.parquet+WELL-00006_20170816060000.parquet+WELL-00006_20170816110000.parquet+WELL-00006_20170816160000.parquet` stayed quiet because its largest climb, 0.009 MPa, stayed under this well's own threshold of 0.025 MPa.

## What this does not show

- The exam is small: a handful of files. It shows how the rule transfers to these wells, not a rate.
- The floor was fitted on development wells only. The locked exam wells were not opened before the freeze.
- False alarms were tested on 2 normal stream(s), 82.0 h in total, from WELL-00001, WELL-00006.
- The threshold was frozen before these files were played and was not changed after.
