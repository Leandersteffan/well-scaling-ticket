"""Public files used by this project, and which side of the split each is on.

All recordings are Petrobras 3W 2.0.0. Data license: CC BY 4.0.

Files already opened in earlier attempts may be used to develop the rule.
The locked exam files are not downloaded and not opened until the rule is frozen.
"""

from __future__ import annotations

DATASET_URL = "https://raw.githubusercontent.com/petrobras/3W/main/dataset"
SCALING_CODE = "7"
NORMAL_CODE = "0"

DEMO_FILE = {
    "name": "WELL-00006_20180618103000.parquet",
    "event_code": SCALING_CODE,
    "url": f"{DATASET_URL}/{SCALING_CODE}/WELL-00006_20180618103000.parquet",
    "sha256": "79a799357b75c0cee2b716e2771a6393be5054afc9771b6813b36314c4a5c1a3",
    "rows": 131769,
    "source": "https://github.com/petrobras/3W",
    "paper": "https://www.nature.com/articles/s41597-026-07225-z",
}

# Already opened. These may be used to choose the rule. They are not the published score.
DEVELOPMENT_SCALING = (
    "WELL-00024_20160704180000.parquet",
    "WELL-00024_20160708024918.parquet",
    "WELL-00024_20160712123044.parquet",
    "WELL-00024_20160720230624.parquet",
    "WELL-00024_20160722105543.parquet",
    "WELL-00024_20160729172014.parquet",
    "WELL-00024_20160802001614.parquet",
    "WELL-00024_20160810123500.parquet",
    "WELL-00024_20160825100303.parquet",
    "WELL-00024_20160828150330.parquet",
    "WELL-00024_20160830190958.parquet",
    "WELL-00024_20160906211412.parquet",
    "WELL-00024_20160909220000.parquet",
    "WELL-00024_20160911063934.parquet",
    "WELL-00024_20160920153331.parquet",
    "WELL-00024_20160923141645.parquet",
    "WELL-00024_20160926072123.parquet",
    "WELL-00024_20161001112049.parquet",
    "WELL-00024_20161026065657.parquet",
    "WELL-00001_20170226130146.parquet",
    "WELL-00021_20180611011218.parquet",
    "WELL-00006_20180618103000.parquet",
)

# Already opened long normal file. It includes a shutdown, so the producing gate
# has to keep that stretch from becoming a scaling ticket.
DEVELOPMENT_NORMAL = ("WELL-00019_20170307235203.parquet",)

# February 2017 normal files already on disk. Each file is about 6 hours and
# overlaps the next by about 1 hour. Played as one stream they can test false alarms.
DEVELOPMENT_NORMAL_STREAMS = (
    (
        "WELL-00001_20170201010207.parquet",
        "WELL-00001_20170201060114.parquet",
        "WELL-00001_20170201110124.parquet",
        "WELL-00001_20170201160311.parquet",
        "WELL-00001_20170201210228.parquet",
        "WELL-00001_20170202020343.parquet",
        "WELL-00001_20170202070239.parquet",
    ),
    (
        "WELL-00006_20170221230000.parquet",
        "WELL-00006_20170222040000.parquet",
        "WELL-00006_20170222090000.parquet",
        "WELL-00006_20170222140000.parquet",
        "WELL-00006_20170222190000.parquet",
        "WELL-00006_20170223000000.parquet",
        "WELL-00006_20170223050000.parquet",
        "WELL-00006_20170223100000.parquet",
    ),
)

# Locked until the rule is frozen. Wells WELL-00022 and WELL-00023 have not been scored.
EXAM_SCALING = (
    "WELL-00022_20180802233838.parquet",
    "WELL-00022_20180912025800.parquet",
    "WELL-00022_20180919003240.parquet",
    "WELL-00022_20180925003447.parquet",
    "WELL-00022_20181007080700.parquet",
    "WELL-00022_20181020133850.parquet",
    "WELL-00022_20181026005827.parquet",
    "WELL-00022_20181101193049.parquet",
    "WELL-00023_20180826212652.parquet",
    "WELL-00023_20181014121654.parquet",
    "WELL-00023_20181019115124.parquet",
    "WELL-00023_20181030045054.parquet",
)

# Locked normal streams, chosen by filename only. Not downloaded before the freeze.
EXAM_NORMAL_STREAMS = (
    (
        "WELL-00001_20170823040000.parquet",
        "WELL-00001_20170823092146.parquet",
        "WELL-00001_20170823140000.parquet",
        "WELL-00001_20170823190000.parquet",
        "WELL-00001_20170824000000.parquet",
        "WELL-00001_20170824050000.parquet",
        "WELL-00001_20170824100000.parquet",
        "WELL-00001_20170824150000.parquet",
    ),
    (
        "WELL-00006_20170815050000.parquet",
        "WELL-00006_20170815100000.parquet",
        "WELL-00006_20170815150000.parquet",
        "WELL-00006_20170815200000.parquet",
        "WELL-00006_20170816010000.parquet",
        "WELL-00006_20170816060000.parquet",
        "WELL-00006_20170816110000.parquet",
        "WELL-00006_20170816160000.parquet",
    ),
)

# Used only if the first locked exam fails. Still unopened.
RESERVE_SCALING = (
    "WELL-00006_20180620152903.parquet",
    "WELL-00021_20190403013307.parquet",
)

RESERVE_NORMAL_STREAMS = (
    (
        "WELL-00005_20170812100000.parquet",
        "WELL-00005_20170812130000.parquet",
        "WELL-00005_20170812160000.parquet",
        "WELL-00005_20170812190000.parquet",
        "WELL-00005_20170812220000.parquet",
        "WELL-00005_20170813010000.parquet",
        "WELL-00005_20170813040000.parquet",
        "WELL-00005_20170813070000.parquet",
        "WELL-00005_20170813100000.parquet",
    ),
    (
        "WELL-00003_20170812010116.parquet",
        "WELL-00003_20170812060038.parquet",
        "WELL-00003_20170812110000.parquet",
        "WELL-00003_20170812160025.parquet",
        "WELL-00003_20170812210116.parquet",
        "WELL-00003_20170813020000.parquet",
        "WELL-00003_20170813070105.parquet",
    ),
)

# Names kept so older call sites can be updated in one place.
TRAINING_SCALING = DEVELOPMENT_SCALING
TRAINING_NORMAL = DEVELOPMENT_NORMAL
EXAM_NORMAL = tuple(name for stream in EXAM_NORMAL_STREAMS for name in stream)


def locked_exam_names() -> frozenset[str]:
    names = set(EXAM_SCALING) | set(EXAM_NORMAL) | set(RESERVE_SCALING)
    for stream in RESERVE_NORMAL_STREAMS:
        names.update(stream)
    return frozenset(names)


def development_names() -> frozenset[str]:
    names = set(DEVELOPMENT_SCALING) | set(DEVELOPMENT_NORMAL)
    for stream in DEVELOPMENT_NORMAL_STREAMS:
        names.update(stream)
    return frozenset(names)
