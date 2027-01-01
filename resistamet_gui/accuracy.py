"""Per-range accuracy specs for the Keithley 2400 SourceMeter family.

Sourced from the *Series 2400 SourceMeter SMU Instruments Datasheet*
(Tektronix doc 1KW-2798-3, April 2021), Voltage / Current / Resistance
Accuracy tables (pp. 5-7) for 1-year, 23°C ±5°C, Speed = Normal (1 PLC).
That datasheet covers the 2400, 2401, 2410, 2420 and 2440; the 2425, 2430
and 2450 rows come from their own spec sheets, cited where they are
defined.

The general accuracy formula from the datasheet is::

    accuracy = ±(% of reading × reading + offset)

For resistance, we propagate the V and I uncertainties in quadrature
rather than reading off the canned R table — this gives the right answer
across the full V/I/R space and removes the "which row of the R table"
ambiguity. The R table is provided too, for users who want to compare.

Pure module: no Qt, no pyvisa. Safe to import from anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import math


# ---------------------------------------------------------------------------
# Core types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AccuracySpec:
    """One row of an accuracy table: ±(pct_reading × reading + offset).

    ``pct_reading`` is stored as a fraction (0.012% → 0.00012). ``offset``
    is in the function's base unit (V, A, or Ω).
    """
    range_max: float          # range full-scale, in base units (e.g. 2.0 for the 2V range)
    pct_reading: float        # fraction of reading (e.g. 0.00012 for 0.012%)
    offset: float             # in base units

    def uncertainty(self, reading: float) -> float:
        """Combined accuracy for a single reading on this range."""
        return abs(self.pct_reading * reading) + self.offset


# ---------------------------------------------------------------------------
# Voltage measure accuracy — 2400/2401 family
# Source: datasheet p. 5, "Measurement Accuracy (1 Year)" column.
# ---------------------------------------------------------------------------

_V_MEAS_2400 = (
    AccuracySpec(range_max=0.2,   pct_reading=0.00012, offset=300e-6),   # 200 mV
    AccuracySpec(range_max=2.0,   pct_reading=0.00012, offset=300e-6),   # 2 V
    AccuracySpec(range_max=20.0,  pct_reading=0.00015, offset=1.5e-3),   # 20 V
    AccuracySpec(range_max=200.0, pct_reading=0.00015, offset=10e-3),    # 200 V
)

# 2410 adds a 1000 V range. The 200 mV and 2 V rows match the 2400; the
# 20 V row does not (1 mV offset, against the 2400's 1.5 mV).
_V_MEAS_2410 = _V_MEAS_2400[:2] + (
    AccuracySpec(range_max=20.0,   pct_reading=0.00015, offset=1e-3),    # 20 V
    AccuracySpec(range_max=1000.0, pct_reading=0.00015, offset=50e-3),   # 1000 V
)

# 2420 tops out at 60 V (no 200 V); accuracy on 60 V is 0.015% + 3 mV.
# Its 20 V row carries the 1 mV offset too.
_V_MEAS_2420 = _V_MEAS_2400[:2] + (
    AccuracySpec(range_max=20.0, pct_reading=0.00015, offset=1e-3),      # 20 V
    AccuracySpec(range_max=60.0, pct_reading=0.00015, offset=3e-3),      # 60 V
)

# 2440 tops out at 40 V; 10 V range replaces 20 V.
_V_MEAS_2440 = (
    AccuracySpec(range_max=0.2,  pct_reading=0.00012, offset=300e-6),    # 200 mV
    AccuracySpec(range_max=2.0,  pct_reading=0.00012, offset=300e-6),    # 2 V
    AccuracySpec(range_max=10.0, pct_reading=0.00015, offset=750e-6),    # 10 V
    AccuracySpec(range_max=40.0, pct_reading=0.00015, offset=3e-3),      # 40 V
)


# ---------------------------------------------------------------------------
# Current measure accuracy — 2400/2401 family
# Source: datasheet p. 6, "Measurement Accuracy (1 Year)" column.
# ---------------------------------------------------------------------------

_I_MEAS_2400 = (
    AccuracySpec(range_max=1e-6,   pct_reading=0.00029, offset=300e-12),  # 1 µA
    AccuracySpec(range_max=10e-6,  pct_reading=0.00027, offset=700e-12),  # 10 µA
    AccuracySpec(range_max=100e-6, pct_reading=0.00025, offset=6e-9),     # 100 µA
    AccuracySpec(range_max=1e-3,   pct_reading=0.00027, offset=60e-9),    # 1 mA
    AccuracySpec(range_max=10e-3,  pct_reading=0.00035, offset=600e-9),   # 10 mA
    AccuracySpec(range_max=100e-3, pct_reading=0.00055, offset=6e-6),     # 100 mA
    AccuracySpec(range_max=1.0,    pct_reading=0.0022,  offset=570e-6),   # 1 A
)

# 2410 adds a 20 mA range; otherwise inherits.
_I_MEAS_2410 = _I_MEAS_2400[:4] + (
    AccuracySpec(range_max=20e-3,  pct_reading=0.00035, offset=1.2e-6),   # 20 mA
) + _I_MEAS_2400[5:]

# 2420 starts at 10 µA (no 1 µA), adds a 3 A range. The 10 µA to 100 mA
# rows are the 2400's; the 1 A row is NOT (0.066 %, against the 2400's
# 0.22 %), so the slice stops before it.
_I_MEAS_2420 = _I_MEAS_2400[1:6] + (
    AccuracySpec(range_max=1.0,    pct_reading=0.00066, offset=570e-6),   # 1 A
    AccuracySpec(range_max=3.0,    pct_reading=0.00052, offset=1.71e-3),  # 3 A
)

# 2440 starts at 10 µA, tops at 5 A. Its 1 A row is its own too (0.060 %).
_I_MEAS_2440 = _I_MEAS_2400[1:6] + (
    AccuracySpec(range_max=1.0,    pct_reading=0.00060, offset=570e-6),   # 1 A
    AccuracySpec(range_max=5.0,    pct_reading=0.0010,  offset=3.42e-3),  # 5 A
)


# ---------------------------------------------------------------------------
# Voltage SOURCE accuracy — 2400/2401 family
# Source: datasheet p. 5, "Source Accuracy (1 Year)" column. Same range
# structure as the measure table; only the spec numbers differ.
# ---------------------------------------------------------------------------

_V_SRC_2400 = (
    AccuracySpec(range_max=0.2,   pct_reading=0.0002, offset=600e-6),    # 200 mV
    AccuracySpec(range_max=2.0,   pct_reading=0.0002, offset=600e-6),    # 2 V
    AccuracySpec(range_max=20.0,  pct_reading=0.0002, offset=2.4e-3),    # 20 V
    AccuracySpec(range_max=200.0, pct_reading=0.0002, offset=24e-3),     # 200 V
)
_V_SRC_2410 = _V_SRC_2400[:3] + (
    AccuracySpec(range_max=1000.0, pct_reading=0.0002, offset=100e-3),
)
_V_SRC_2420 = _V_SRC_2400[:3] + (
    AccuracySpec(range_max=60.0, pct_reading=0.0002, offset=7.2e-3),
)
_V_SRC_2440 = (
    AccuracySpec(range_max=0.2,  pct_reading=0.0002, offset=600e-6),
    AccuracySpec(range_max=2.0,  pct_reading=0.0002, offset=600e-6),
    AccuracySpec(range_max=10.0, pct_reading=0.0002, offset=1.2e-3),
    AccuracySpec(range_max=40.0, pct_reading=0.0002, offset=4.8e-3),
)


# ---------------------------------------------------------------------------
# Current SOURCE accuracy — 2400/2401 family
# Source: datasheet p. 6, "Source Accuracy (1 Year)" column.
# ---------------------------------------------------------------------------

_I_SRC_2400 = (
    AccuracySpec(range_max=1e-6,   pct_reading=0.00035, offset=600e-12),  # 1 µA
    AccuracySpec(range_max=10e-6,  pct_reading=0.00033, offset=2e-9),     # 10 µA
    AccuracySpec(range_max=100e-6, pct_reading=0.00031, offset=20e-9),    # 100 µA
    AccuracySpec(range_max=1e-3,   pct_reading=0.00034, offset=200e-9),   # 1 mA
    AccuracySpec(range_max=10e-3,  pct_reading=0.00045, offset=2e-6),     # 10 mA
    AccuracySpec(range_max=100e-3, pct_reading=0.00066, offset=20e-6),    # 100 mA
    AccuracySpec(range_max=1.0,    pct_reading=0.0027,  offset=900e-6),   # 1 A
)
_I_SRC_2410 = _I_SRC_2400[:4] + (
    AccuracySpec(range_max=20e-3,  pct_reading=0.00045, offset=4e-6),     # 20 mA
) + _I_SRC_2400[5:]
# 2420 and 2440: the 10 µA to 100 mA rows are the 2400's, the 1 A row is
# their own (0.067 %, against the 2400's 0.27 %), so the slice stops
# before the 2400's 1 A row.
_I_SRC_2420 = _I_SRC_2400[1:6] + (
    AccuracySpec(range_max=1.0,    pct_reading=0.00067, offset=900e-6),   # 1 A
    AccuracySpec(range_max=3.0,    pct_reading=0.00059, offset=2.7e-3),   # 3 A
)
_I_SRC_2440 = _I_SRC_2400[1:6] + (
    AccuracySpec(range_max=1.0,    pct_reading=0.00067, offset=900e-6),   # 1 A
    AccuracySpec(range_max=5.0,    pct_reading=0.0010,  offset=5.4e-3),   # 5 A
)


# ---------------------------------------------------------------------------
# 2425. Not in the datasheet above. Source: "2425 and 2425-C SourceMeter
# Specifications", SPEC-2425 Rev. C (Keithley, 3/20/03): Voltage and
# Current Programming Accuracy (p. 1), Voltage and Current Measurement
# Accuracy (p. 2), 1 year, 23°C ±5°C. The ranges up to 20 V are the
# 2420's, then 100 V; the 10 µA to 100 mA rows are the 2400's. The 1 A
# measurement row is the 2440's figure (0.060 %), not the 2420's, and the
# 3 A source offset is 2.8 mA, not the 2420's 2.7 mA.
# ---------------------------------------------------------------------------

_V_MEAS_2425 = _V_MEAS_2420[:3] + (
    AccuracySpec(range_max=100.0, pct_reading=0.00015, offset=5e-3),     # 100 V
)
_V_SRC_2425 = _V_SRC_2420[:3] + (
    AccuracySpec(range_max=100.0, pct_reading=0.0002, offset=12e-3),     # 100 V
)
_I_MEAS_2425 = _I_MEAS_2400[1:6] + (
    AccuracySpec(range_max=1.0,    pct_reading=0.00060, offset=570e-6),   # 1 A
    AccuracySpec(range_max=3.0,    pct_reading=0.00052, offset=1.71e-3),  # 3 A
)
_I_SRC_2425 = _I_SRC_2400[1:6] + (
    AccuracySpec(range_max=1.0,    pct_reading=0.00067, offset=900e-6),   # 1 A
    AccuracySpec(range_max=3.0,    pct_reading=0.00059, offset=2.8e-3),   # 3 A
)


# ---------------------------------------------------------------------------
# 2430. Not in the datasheet above. Source: "2430 and 2430-C SourceMeter
# Specifications", SPEC-2430 Rev. C (Keithley, 3/20/03), the same tables
# as the 2425's sheet, whose rows it repeats, plus a 10 A range that works
# in pulse mode only (p. 1 note 3, p. 2 note 6). ResistaMet sources DC, so
# a 2430 reading never sits on it; the row is kept so the tables are the
# sheet's and a value above 3.15 A is not given the 3 A row.
# ---------------------------------------------------------------------------

_V_MEAS_2430 = _V_MEAS_2425
_V_SRC_2430 = _V_SRC_2425
_I_MEAS_2430 = _I_MEAS_2425 + (
    AccuracySpec(range_max=10.0,   pct_reading=0.00082, offset=1.71e-3),  # 10 A, pulse only
)
_I_SRC_2430 = _I_SRC_2425 + (
    AccuracySpec(range_max=10.0,   pct_reading=0.00089, offset=5.9e-3),   # 10 A, pulse only
)


# ---------------------------------------------------------------------------
# Enhanced resistance accuracy — 2400/2401 family
# Source: datasheet p. 7, "Enhanced Accuracy" column. Active when
# source-readback is ON *and* offset-compensated ohms is ON. The 2400's
# ohms function gives this column when :SENS:RES:OCOM ON is set and the
# FORM:ELEM response carries V and I alongside R (the latter is implicit
# in our setup; we always request VOLT,CURR,RES,STAT for resistance mode).
#
# On the 2 Ω range and below it the Enhanced column reads "Source I_ACC +
# Meas. V_ACC", as it does above 200 MΩ — i.e. you compute it from V and
# I uncertainties yourself. We omit those rows from the table and let the
# call site fall through to the V/I propagation path for ultra-low-R
# measurements.
# ---------------------------------------------------------------------------

_R_ENH_2400 = (
    AccuracySpec(range_max=20.0,    pct_reading=0.0007, offset=0.001),    # 20 Ω
    AccuracySpec(range_max=200.0,   pct_reading=0.0005, offset=0.01),     # 200 Ω
    AccuracySpec(range_max=2.0e3,   pct_reading=0.0005, offset=0.1),      # 2 kΩ
    AccuracySpec(range_max=20.0e3,  pct_reading=0.0004, offset=1.0),      # 20 kΩ
    AccuracySpec(range_max=200.0e3, pct_reading=0.0005, offset=10.0),     # 200 kΩ
    AccuracySpec(range_max=2.0e6,   pct_reading=0.0005, offset=100.0),    # 2 MΩ
    AccuracySpec(range_max=20.0e6,  pct_reading=0.0005, offset=500.0),    # 20 MΩ
    AccuracySpec(range_max=200.0e6, pct_reading=0.0035, offset=5.0e3),    # 200 MΩ
)


# ---------------------------------------------------------------------------
# 2450. Not in the datasheet above. Source: "Model 2450 SourceMeter SMU
# Instrument Specifications", SPEC-2450 Rev. C (August 2020): Voltage and
# Current Specifications (p. 2, source and measure, 1 year, 23°C ±5°C) and
# Resistance Measurement Accuracy (p. 3, Enhanced column: source readback
# enabled, offset compensation on). All at 1 PLC. The 10 nA and 100 nA
# ranges are rear-panel triaxial only.
# ---------------------------------------------------------------------------

_V_MEAS_2450 = (
    AccuracySpec(range_max=0.02,  pct_reading=0.0010,  offset=150e-6),   # 20 mV
    AccuracySpec(range_max=0.2,   pct_reading=0.00012, offset=200e-6),   # 200 mV
    AccuracySpec(range_max=2.0,   pct_reading=0.00012, offset=300e-6),   # 2 V
    AccuracySpec(range_max=20.0,  pct_reading=0.00015, offset=1e-3),     # 20 V
    AccuracySpec(range_max=200.0, pct_reading=0.00015, offset=10e-3),    # 200 V
)
_V_SRC_2450 = (
    AccuracySpec(range_max=0.02,  pct_reading=0.0010,  offset=200e-6),   # 20 mV
    AccuracySpec(range_max=0.2,   pct_reading=0.00015, offset=200e-6),   # 200 mV
    AccuracySpec(range_max=2.0,   pct_reading=0.0002,  offset=300e-6),   # 2 V
    AccuracySpec(range_max=20.0,  pct_reading=0.00015, offset=2.4e-3),   # 20 V
    AccuracySpec(range_max=200.0, pct_reading=0.00015, offset=24e-3),    # 200 V
)
_I_MEAS_2450 = (
    AccuracySpec(range_max=10e-9,  pct_reading=0.0010,  offset=50e-12),   # 10 nA
    AccuracySpec(range_max=100e-9, pct_reading=0.00060, offset=100e-12),  # 100 nA
    AccuracySpec(range_max=1e-6,   pct_reading=0.00025, offset=300e-12),  # 1 µA
    AccuracySpec(range_max=10e-6,  pct_reading=0.00025, offset=700e-12),  # 10 µA
    AccuracySpec(range_max=100e-6, pct_reading=0.0002,  offset=6e-9),     # 100 µA
    AccuracySpec(range_max=1e-3,   pct_reading=0.0002,  offset=60e-9),    # 1 mA
    AccuracySpec(range_max=10e-3,  pct_reading=0.0002,  offset=600e-9),   # 10 mA
    AccuracySpec(range_max=100e-3, pct_reading=0.00025, offset=6e-6),     # 100 mA
    AccuracySpec(range_max=1.0,    pct_reading=0.0003,  offset=500e-6),   # 1 A
)
_I_SRC_2450 = (
    AccuracySpec(range_max=10e-9,  pct_reading=0.0010,  offset=100e-12),  # 10 nA
    AccuracySpec(range_max=100e-9, pct_reading=0.00060, offset=150e-12),  # 100 nA
    AccuracySpec(range_max=1e-6,   pct_reading=0.00025, offset=400e-12),  # 1 µA
    AccuracySpec(range_max=10e-6,  pct_reading=0.00025, offset=1.5e-9),   # 10 µA
    AccuracySpec(range_max=100e-6, pct_reading=0.0002,  offset=15e-9),    # 100 µA
    AccuracySpec(range_max=1e-3,   pct_reading=0.0002,  offset=150e-9),   # 1 mA
    AccuracySpec(range_max=10e-3,  pct_reading=0.0002,  offset=1.5e-6),   # 10 mA
    AccuracySpec(range_max=100e-3, pct_reading=0.00025, offset=15e-6),    # 100 mA
    AccuracySpec(range_max=1.0,    pct_reading=0.00067, offset=900e-6),   # 1 A
)
# Below 2 Ω and above 200 MΩ the Enhanced column reads "Meas I_ACC + Meas
# V_ACC", which the V/I propagation path computes.
_R_ENH_2450 = (
    AccuracySpec(range_max=20.0,    pct_reading=0.00073, offset=0.001),   # 20 Ω
    AccuracySpec(range_max=200.0,   pct_reading=0.00053, offset=0.01),    # 200 Ω
    AccuracySpec(range_max=2.0e3,   pct_reading=0.00045, offset=0.1),     # 2 kΩ
    AccuracySpec(range_max=20.0e3,  pct_reading=0.00043, offset=1.0),     # 20 kΩ
    AccuracySpec(range_max=200.0e3, pct_reading=0.00046, offset=10.0),    # 200 kΩ
    AccuracySpec(range_max=2.0e6,   pct_reading=0.00049, offset=100.0),   # 2 MΩ
    AccuracySpec(range_max=20.0e6,  pct_reading=0.00052, offset=500.0),   # 20 MΩ
    AccuracySpec(range_max=200.0e6, pct_reading=0.00349, offset=5.0e3),   # 200 MΩ
)


# ---------------------------------------------------------------------------
# Per-model lookup. Mirrors instrument._MODELS so callers can pass the
# model string straight from IDN parsing.
# ---------------------------------------------------------------------------

_V_MEASURE: dict[str, Sequence[AccuracySpec]] = {
    "2400": _V_MEAS_2400,
    "2401": _V_MEAS_2400[:3],   # no 200 V range
    "2410": _V_MEAS_2410,
    "2420": _V_MEAS_2420,
    "2425": _V_MEAS_2425,
    "2430": _V_MEAS_2430,
    "2440": _V_MEAS_2440,
    "2450": _V_MEAS_2450,
}

_I_MEASURE: dict[str, Sequence[AccuracySpec]] = {
    "2400": _I_MEAS_2400,
    "2401": _I_MEAS_2400,
    "2410": _I_MEAS_2410,
    "2420": _I_MEAS_2420,
    "2425": _I_MEAS_2425,
    "2430": _I_MEAS_2430,
    "2440": _I_MEAS_2440,
    "2450": _I_MEAS_2450,
}

_V_SOURCE: dict[str, Sequence[AccuracySpec]] = {
    "2400": _V_SRC_2400,
    "2401": _V_SRC_2400[:3],
    "2410": _V_SRC_2410,
    "2420": _V_SRC_2420,
    "2425": _V_SRC_2425,
    "2430": _V_SRC_2430,
    "2440": _V_SRC_2440,
    "2450": _V_SRC_2450,
}

_I_SOURCE: dict[str, Sequence[AccuracySpec]] = {
    "2400": _I_SRC_2400,
    "2401": _I_SRC_2400,
    "2410": _I_SRC_2410,
    "2420": _I_SRC_2420,
    "2425": _I_SRC_2425,
    "2430": _I_SRC_2430,
    "2440": _I_SRC_2440,
    "2450": _I_SRC_2450,
}

# Datasheet footnote: "Also available on 2410, 2420, and 2440 with
# similar accuracy enhancement." We use the 2400/2401 numbers for those
# three — the datasheet doesn't print a model-specific Enhanced column for
# them, so reusing the canonical table is the most defensible choice. If a
# model needs its own numbers later, add an entry here.
#
# The 2425 and 2430 sheets print a Normal ohms column only, and the
# footnote above does not name them, so they have no Enhanced rows: an
# enhanced reading on either gets V/I propagation, as a reading without
# offset compensation does.
_R_ENHANCED: dict[str, Sequence[AccuracySpec]] = {
    "2400": _R_ENH_2400,
    "2401": _R_ENH_2400,
    "2410": _R_ENH_2400,
    "2420": _R_ENH_2400,
    "2425": (),
    "2430": (),
    "2440": _R_ENH_2400,
    "2450": _R_ENH_2450,
}

# Default fallback when the model isn't in the tables yet — use the base
# 2400 numbers, which are the most conservative for the family.
_DEFAULT_MODEL = "2400"

# Datasheet Speed footnote (p. 5 note 2, p. 6 note 5, p. 7 note 1) —
# modifiers added to the offset term, expressed as a fraction of range.
# The ranges the footnote names get the bigger modifier: 200 mV, and the
# current ranges in _SPECIAL_CURRENT_RANGES below.
_NPLC_OFFSET_PCT_RANGE_MEDIUM = {     # 0.1 PLC (Speed = Medium)
    "default": 0.00005,   # 0.005%
    "special": 0.0005,    # 0.05%
}
_NPLC_OFFSET_PCT_RANGE_FAST = {       # 0.01 PLC (Speed = Fast)
    "default": 0.0005,    # 0.05%
    "special": 0.005,     # 0.5%
}

# Current ranges the Speed footnote names, per model. The datasheet's
# footnote reads "except 200 mV, 1 A, 10 A ranges" for all five of its
# models, none of which has a 10 A range. It does not name the 2420's 3 A
# or the 2440's 5 A range, so those take the smaller modifier, as printed
# (the older per-model sheets, SPEC-2420 Rev. D and 2440 Rev. C, name
# them). SPEC-2425 Rev. C (p. 2 note 1) names "200mV, 1A, 3A", and
# SPEC-2430 Rev. C (p. 2 note 1) "200mV, 1A, 3A, 10A". SPEC-2450 Rev. C
# states its accuracies at 1 PLC and prints no modifier for a shorter
# integration; the 2450 is given the datasheet's rule rather than none,
# and its 20 mV range, below the 200 mV the rule names, takes the larger
# modifier too. Both only ever widen a 2450 uncertainty.
_SPECIAL_CURRENT_RANGES: dict[str, tuple[float, ...]] = {
    "2400": (1.0, 10.0),
    "2401": (1.0, 10.0),
    "2410": (1.0, 10.0),
    "2420": (1.0, 10.0),
    "2425": (1.0, 3.0),
    "2430": (1.0, 3.0, 10.0),
    "2440": (1.0, 10.0),
    "2450": (1.0, 10.0),            # borrowed; see above
}

# SPEC-2430 Rev. C (p. 2 note 1) ends its 0.01 PLC sentence "add 0.5%; 3A,
# 10A ranges add 15mA": on those two ranges the Fast adder is a fixed
# 15 mA in place of the percentage (0.5 % of 3 A is 15 mA anyway; of 10 A
# it would be 50 mA). In amperes, by range full scale.
_FAST_CURRENT_ADDER: dict[str, dict[float, float]] = {
    "2430": {3.0: 15e-3, 10.0: 15e-3},
}

# NOTE on NPLC extrapolation: the datasheet documents accuracy modifiers
# only at the three nominal Speed settings (NPLC = 0.01, 0.1, 1.0). It says
# nothing about in-between values like NPLC=0.3 or NPLC=0.06. We extrapolate
# by step function — anything NPLC ≥ 0.5 is Normal (no modifier), 0.05 ≤
# NPLC < 0.5 is Medium, NPLC < 0.05 is Fast. This errs on the side of the
# better-documented spec (a user running NPLC=0.4 gets the Medium modifier
# rather than us pretending Normal applies). Anyone needing rigor below
# 1 PLC should pin NPLC to one of the canonical Speed values.


# Voltage ranges that take the bigger modifier: 200 mV everywhere, and the
# 2450's 20 mV (borrowed; see above).
_SPECIAL_VOLTAGE_RANGES: dict[str, tuple[float, ...]] = {
    "2450": (0.02, 0.2),
}


def _is_special_range(spec: AccuracySpec, kind: str, model: str = _DEFAULT_MODEL) -> bool:
    """Return True for ranges that take the bigger NPLC modifier."""
    if kind == "voltage":
        special = _SPECIAL_VOLTAGE_RANGES.get(model, (0.2,))
        return any(math.isclose(spec.range_max, r) for r in special)
    if kind == "current":
        special = _SPECIAL_CURRENT_RANGES.get(model, _SPECIAL_CURRENT_RANGES[_DEFAULT_MODEL])
        return any(math.isclose(spec.range_max, r) for r in special)
    return False


def _nplc_modifier(nplc: float, spec: AccuracySpec, kind: str, model: str = _DEFAULT_MODEL) -> float:
    """Extra offset (in base units) from running below 1 PLC.

    Datasheet wording (p. 5, note 2): "For 0.1 PLC, add 0.005% of range to
    offset specifications, except 200 mV, 1 A, 10 A ranges, add 0.05%.
    For 0.01 PLC, add 0.05% of range to offset, except 200 mV, 1 A, 10 A
    ranges, add 0.5%."  We interpolate as a step function: anything
    NPLC < 0.05 uses the Fast modifier; anything 0.05 ≤ NPLC < 0.5 uses
    Medium; 0.5 and above is Normal.
    """
    if nplc >= 0.5:
        return 0.0
    if nplc >= 0.05:
        bucket = _NPLC_OFFSET_PCT_RANGE_MEDIUM
    else:
        bucket = _NPLC_OFFSET_PCT_RANGE_FAST
    if kind == "current" and bucket is _NPLC_OFFSET_PCT_RANGE_FAST:
        for full_scale, adder in _FAST_CURRENT_ADDER.get(model, {}).items():
            if math.isclose(spec.range_max, full_scale):
                return adder
    key = "special" if _is_special_range(spec, kind, model) else "default"
    return bucket[key] * spec.range_max


# ---------------------------------------------------------------------------
# Range inference — Keithley's 105% overrange rule
# ---------------------------------------------------------------------------


def _pick_range(value: float, specs: Sequence[AccuracySpec], overrange: float = 1.05) -> AccuracySpec:
    """Return the active range for ``value`` given the model's range list.

    Mirrors the Keithley's auto-range logic: the active range is the
    smallest range whose max ≥ |value| / overrange. The list must be
    sorted ascending by ``range_max`` (which our tables already are).
    """
    target = abs(value) / overrange
    for spec in specs:
        if spec.range_max >= target:
            return spec
    # Overrange — clamp to the highest range. Real behavior: the 2400
    # would be in compliance / report overflow.
    return specs[-1]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _measure_range(value: float, specs: Sequence[AccuracySpec],
                   fixed_range: float | None) -> AccuracySpec:
    """The range a reading was taken on.

    In auto range that is inferred from the reading. With ``fixed_range``
    (the value the range command was sent, auto range off) it is the lowest
    range that holds that value, whatever the reading: 1 mV read on the 20 V
    range carries the 20 V range's offset, five times the 200 mV range's.
    """
    if fixed_range is not None and math.isfinite(fixed_range) and fixed_range > 0:
        return _pick_range(fixed_range, specs, overrange=1.0)
    return _pick_range(value, specs)


def range_holding(quantity: str, value: float, model: str = _DEFAULT_MODEL) -> float | None:
    """Full scale of the lowest range of ``model`` that holds ``value``, which
    is the one the instrument takes when it is sent the value.

    ``quantity``: 'source V', 'source A', 'measure V', 'measure A' or
    'measure ohm'. None below 2 ohm, where the table of ohms ranges ends.
    """
    tables = {'source V': _V_SOURCE, 'source A': _I_SOURCE, 'measure V': _V_MEASURE,
              'measure A': _I_MEASURE, 'measure ohm': _R_ENHANCED}[quantity]
    if quantity == 'measure ohm' and value <= 2.0:
        return None
    return _pick_range(value, tables.get(model, tables[_DEFAULT_MODEL]), overrange=1.0).range_max


def ranges_of(quantity: str, model: str) -> tuple[float, ...]:
    """Full scale of each range of ``model``, the lowest first. ``quantity``: 'V' or 'A'."""
    return tuple(spec.range_max for spec in {'V': _V_MEASURE, 'A': _I_MEASURE}[quantity][model])


def limit_on(quantity: str, value: float, full_scale: float, model: str) -> float:
    """How far off ``value`` may be by the datasheet, on the range ``full_scale``, at 1 PLC.

    ``quantity``: 'source V', 'source A', 'measure V' or 'measure A'. The range is
    given and never inferred: it is the one that is being judged.
    """
    table = {'source V': _V_SOURCE, 'source A': _I_SOURCE, 'measure V': _V_MEASURE,
             'measure A': _I_MEASURE}[quantity][model]
    return next(s for s in table if math.isclose(s.range_max, full_scale)).uncertainty(value)


def voltage_uncertainty(voltage: float, model: str = _DEFAULT_MODEL, nplc: float = 1.0,
                        fixed_range: float | None = None, reversed_current: bool = False) -> float:
    """±σ_V for one voltage measurement (one-sigma equivalent, base unit V).

    Range is inferred from |voltage| via the 105% overrange rule, unless
    ``fixed_range`` says which range the instrument was pinned to (see
    ``_measure_range``). ``model`` is the four-digit string from IDN
    ("2400", "2410", ...). NPLC modifies the offset term per the datasheet's
    Speed table.

    ``reversed_current``: ``voltage`` is half the difference of two readings,
    with the current one way and the other. What the range's zero is off by is
    in both and cancels, so the offset is left out, as Keithley does for
    compensated ohms (2400 user's manual, p. 4-10: percent of reading and the
    noise). The noise is the scatter of such pairs, which is the caller's to
    add. What a short integration adds stays: it is noise for the most part.
    """
    if not math.isfinite(voltage):
        return float("nan")
    specs = _V_MEASURE.get(model, _V_MEASURE[_DEFAULT_MODEL])
    spec = _measure_range(voltage, specs, fixed_range)
    if reversed_current:
        return abs(spec.pct_reading * voltage) + _nplc_modifier(nplc, spec, "voltage", model)
    return spec.uncertainty(voltage) + _nplc_modifier(nplc, spec, "voltage", model)


def current_uncertainty(current: float, model: str = _DEFAULT_MODEL, nplc: float = 1.0,
                        fixed_range: float | None = None) -> float:
    """±σ_I for one current measurement (base unit A). See voltage_uncertainty."""
    if not math.isfinite(current):
        return float("nan")
    specs = _I_MEASURE.get(model, _I_MEASURE[_DEFAULT_MODEL])
    spec = _measure_range(current, specs, fixed_range)
    return spec.uncertainty(current) + _nplc_modifier(nplc, spec, "current", model)


def resistance_uncertainty(
    voltage: float,
    current: float,
    model: str = _DEFAULT_MODEL,
    nplc: float = 1.0,
    enhanced: bool = False,
    current_sourced: bool = False,
) -> float:
    """±σ_R from V and I via RSS propagation of σ_V and σ_I.

    ``current_sourced``: ``current`` is the level that was set and not a
    measured one, so its accuracy is the source's (the manual's example with
    source readback off, p. 4-9; "Source I Mode, Manual Ohms: Total
    uncertainty = I source accuracy + V measure accuracy", datasheet p. 8).

    When ``enhanced=True``, the result comes from the datasheet's
    Enhanced R-accuracy column (active hardware-side when source-readback
    is ON and offset-compensated ohms is ON; see the 2400 user manual
    §3-10). Falls through to V/I propagation when ``enhanced=False``
    (which is roughly equivalent to the Normal column but slightly more
    conservative — see the divergence note below).

    Enhanced lookup picks the R-range via the same 105%-overrange rule
    used for V and I (range inference from |R|), and adds the same NPLC
    modifier as a V or I reading on a non-special range. Out of the table
    (below 2 Ω or above 200 MΩ) it falls back to V/I propagation so the
    function never silently returns garbage for ultra-low or ultra-high
    resistances.

    σ_R = R × √((σ_V/V)² + (σ_I/I)²), where R = V/I. The V and I
    uncertainties come from the per-range accuracy tables. Returns NaN
    when V or I aren't usable (NaN, infinite, zero current). A reading of
    exactly 0 V is usable: R is 0 and σ_R is σ_V/|I|, the limit of the
    expression above.

    NOTE on RSS vs linear sum: Keithley's user manual (Section 4, Ohms
    accuracy calculations) sums the relative V and I uncertainties
    *linearly* — e.g. the worked example arrives at "60.01% + 0.085% =
    60.09%" for 100 mΩ @ 5 mA. That's the conservative worst-case bound,
    appropriate for spec-sheet language. We instead combine in
    quadrature, which is the standard treatment for *uncorrelated* error
    sources under the law of propagation of uncertainty (GUM,
    JCGM 100:2008 §5.1.2, Equation 10). For the product/quotient form
    Y = c · X₁^p1 · X₂^p2 ... that R = V/I matches, the GUM gives the
    relative-variance simplification directly in §5.1.6, Equation 12:

        (σ_R/R)² = (σ_V/V)² + (σ_I/I)²    (powers p_V = +1, p_I = −1)

    Treating V and I uncertainties as uncorrelated is appropriate here:
    they come from different signal paths and ranges inside the Keithley,
    and the datasheet specifies them as independent quantities. If a
    future analysis needs to model shared error sources (e.g. common
    temperature drift), §5.2 covers the correlated-input case.

    In the V-dominated or I-dominated regimes the linear-sum and RSS
    methods agree to within ~0.1%; in the balanced regime RSS gives
    ~0.71× the linear-sum answer.
    """
    if not (math.isfinite(voltage) and math.isfinite(current)) or current == 0.0:
        return float("nan")
    r = voltage / current
    if enhanced:
        specs = _R_ENHANCED.get(model, _R_ENHANCED[_DEFAULT_MODEL])
        # Only use the Enhanced table when |R| falls inside its covered
        # range. The 2400's 0.2 Ω and 2 Ω hardware ranges are intentionally
        # omitted (datasheet says "Source I_acc + Meas V_acc" for those —
        # i.e. compute from V and I, which is exactly the propagation path
        # below). Above 200 MΩ × 1.05 we also fall back. The boundary
        # below comes from the omitted 2 Ω range — anything that would
        # land on a hardware range we don't tabulate gets V/I propagation.
        OMITTED_R_RANGE_MAX = 2.0   # the 2 Ω range; everything below uses V/I
        if specs and OMITTED_R_RANGE_MAX < abs(r) <= specs[-1].range_max * 1.05:
            spec = _pick_range(r, specs)
            # The Speed footnote is note 1 of the resistance table (p. 7)
            # too; no ohms range is one it names, so the smaller adder.
            return spec.uncertainty(r) + _nplc_modifier(nplc, spec, "resistance", model)
    sigma_v = voltage_uncertainty(voltage, model, nplc)
    sigma_i = (current_source_uncertainty(current, model) if current_sourced
               else current_uncertainty(current, model, nplc))
    # The same expression with |R| taken inside the root:
    #   |R| * sqrt((σ_V/V)² + (σ_I/I)²) = sqrt(σ_V² + (R σ_I)²) / |I|
    # which is GUM Eq. 10 for R = V/I before it is divided through by R². In
    # this form V = 0 gives σ_V/|I| instead of 0 × inf = NaN, and a
    # vanishing V cannot overflow: (σ_V/V) ** 2 raised OverflowError for
    # |V| below 2.2e-158 (at 1 PLC). math.hypot returns inf where `**` raises.
    return math.hypot(sigma_v, abs(r) * sigma_i) / abs(current)


def voltage_source_uncertainty(
    voltage: float, model: str = _DEFAULT_MODEL, nplc: float = 1.0,
) -> float:
    """±σ_V on the *sourced* output voltage (base unit V).

    For source_v mode, V_set on the front panel differs from the actual
    output by the source-accuracy spec. When you derive R = V_set / I_meas
    downstream, this is the uncertainty contribution on the V side.

    Note: source accuracy is technically not modified by NPLC (NPLC is a
    measurement parameter). The argument is accepted for call-site
    symmetry and currently ignored; we may add other modifiers (e.g.
    Compliance Accuracy from datasheet p. 5) here later.
    """
    del nplc  # unused; see note above
    if not math.isfinite(voltage):
        return float("nan")
    specs = _V_SOURCE.get(model, _V_SOURCE[_DEFAULT_MODEL])
    spec = _pick_range(voltage, specs)
    return spec.uncertainty(voltage)


def current_source_uncertainty(
    current: float, model: str = _DEFAULT_MODEL, nplc: float = 1.0,
) -> float:
    """±σ_I on the *sourced* output current (base unit A). See
    voltage_source_uncertainty for caveats."""
    del nplc
    if not math.isfinite(current):
        return float("nan")
    specs = _I_SOURCE.get(model, _I_SOURCE[_DEFAULT_MODEL])
    spec = _pick_range(current, specs)
    return spec.uncertainty(current)


def known_models() -> tuple[str, ...]:
    """Models with explicit V and I accuracy tables in this module."""
    return tuple(sorted(
        set(_V_MEASURE) & set(_I_MEASURE) & set(_V_SOURCE) & set(_I_SOURCE)
    ))
