"""What the steps of a continuous run hand to one another.

Small frozen records, so that what a step needs from the ones before it can
be read off its arguments.
"""
from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..instrument import ModelSpec
from ..timing import TimingSettings
from .run_results import RunResults


@dataclass(frozen=True)
class RunPlan:
    """The settings the run itself acts on.

    Read in one go before the connect, so that a missing setting ends the run
    with no instrument opened.
    """

    #: From one reading's request to the next one's.
    sample_interval_s: float
    nplc: float
    settling_time_s: float
    auto_save_interval_s: float

    @classmethod
    def from_settings(cls, settings) -> 'RunPlan':
        measurement, file_settings = settings['measurement'], settings['file']
        rate = measurement['sampling_rate']
        return cls(
            sample_interval_s=1.0 / rate if rate > 0 else 0.1,
            nplc=measurement['nplc'],
            settling_time_s=measurement['settling_time'],
            auto_save_interval_s=file_settings['auto_save_interval'],
        )


@dataclass(frozen=True)
class Instrument:
    """What answered at the address."""

    idn: str
    #: The model's limits; None for one outside the known table. Information
    #: only: the instrument enforces its own ranges.
    spec: Optional[ModelSpec]
    #: The day it was last calibrated, by its own memory; None when it has none.
    last_calibrated: Optional[str] = None

    @property
    def model(self) -> str:
        """The model number the accuracy tables are looked up by. "2400" when
        it is not known, the most conservative of them."""
        return self.spec.model if self.spec else "2400"


@dataclass(frozen=True)
class Setup:
    """What the configure step left the instrument set up to do."""

    #: What this mode's configure step decided (``configure.py``).
    state: Any
    #: The source level, as the file name carries it.
    source_label: str
    #: How long a reading and a sweep leg take at these settings.
    timing: TimingSettings
    #: Readings to throw away before the first row. After the current finder
    #: the first ones follow a change of source level and range.
    discard_readings: int = 0


@dataclass(frozen=True)
class Acquisition:
    """A run that is ready to measure: configured, and its file open."""

    keithley: Any
    control: Any
    events: Any
    exporter: Any
    #: Given every row that reaches the file, and every sweep leg.
    results: RunResults
    mode: str
    #: The ``measurement`` settings in force, with the current finder's choice.
    measurement: Dict[str, Any]
    #: What this mode's configure step decided (``configure.py``).
    state: Any
    #: Gives every row its flag (``state_check.py``).
    state_check: Any
    #: Asks for the settings back (``read_back.py``).
    settings_check: Any
    #: "2400", "2420", ...: which accuracy table applies.
    model: str
    #: When the file starts to count its elapsed seconds, on steady_clock().
    started_at: float
