"""Tag roles for the Petrobras 3W well recordings.

Pressures and temperatures are measurements. A long exact repeat on those is a
dead or compressed-flat sensor. Valve states and choke openings are allowed to
sit still, because an operator or a shutdown can hold them. A flow of zero can
be a real 'nothing is being injected' state.
"""

from __future__ import annotations

LABELS = frozenset({"class", "state", "timestamp"})

# 4 hours. On the demo well the historian repeats a live temperature for up to
# about 3 hours, in steps of about 10 minutes. A shorter cutoff marks that
# working gauge as dead. 4 hours is past those holds, and still flags a gauge
# that does not move for the rest of a day.
FREEZE_SECONDS = 4 * 60 * 60

# Absolute values at or beyond this are sentinels (the demo well uses about
# -1e42 for a dead downhole pressure), not pascals or degrees.
SENTINEL_ABS = 1e12

# Gauge pressure below -1 MPa is not a live well reading in this dataset.
PRESSURE_MIN_PA = -1e6
PRESSURE_MAX_PA = 1e8

TEMPERATURE_MIN_C = -20.0
TEMPERATURE_MAX_C = 250.0

VALVE_STATES = frozenset({0.0, 0.5, 1.0})


def kind_of(name: str) -> str:
    if name in LABELS:
        return "label"
    if name.startswith("ESTADO-"):
        return "valve"
    if name.startswith("ABER-"):
        return "opening"
    if name.startswith("P-") or name.startswith("PT-"):
        return "pressure"
    if name.startswith("T-"):
        return "temperature"
    if name.startswith("Q"):
        return "flow"
    return "unknown"
