"""The auxiliary sensor a run logs beside its own readings.

The drivers are in ``sensors.py``; this is one run's use of one of them.
"""
import pyvisa

from ..connection import ConnectFailed
from ..constants import AUX_READY_TIMEOUT_S
from ..sensors import aux_column_names, format_fault, make_sensor, reading_to_columns
from .status import ChannelReading, SensorReadout


def aux_connection_message(exc: BaseException, address: str) -> str:
    """Why the auxiliary sensor did not open, in the sensor's own terms.

    ``connection.diagnose`` is written for the SMU: it says to look at the
    Keithley's front panel, which does not help with a thermocouple board on
    a serial port.
    """
    if isinstance(exc, ConnectFailed):
        exc = exc.__cause__ or exc
    where = address or 'the configured port'
    text = str(exc)
    lowered = text.lower()
    code = getattr(exc, 'error_code', None)
    status = pyvisa.constants.StatusCode
    if code == status.error_resource_busy:
        return f"{where} is open in another program."
    if code == status.error_timeout or 'timeout' in lowered:
        return f"no data from {where} in time. Check that the sensor is streaming."
    if (code == status.error_resource_not_found or 'not found' in lowered
            or 'rsrc_nfound' in lowered):
        return f"nothing found at {where}. Check the USB cable and the port in Settings."
    return f"could not open {where}: {text}"


class AuxLog:
    """The auxiliary sensor a run logs beside its own readings.

    Any continuous mode can have one, and the instrument's readings set the
    pace: a row holds whatever the sensor said last.
    """

    def __init__(self, events):
        self._events = events
        self._sensor = None
        self._last_fault = None     # a fault is reported when it changes, not per row
        #: The ``aux_<key>`` columns and ``aux_fault``, in row order.
        self.columns = []
        self.units = []

    def open(self, driver, address) -> None:
        """Connect and wait for the first reading. Raises what the sensor raises.

        ``wait_ready`` blocks (this is the run's own thread) until the
        sensor's reader has its channel description and one cached reading.
        """
        self._events.log('aux_connecting',
            f"Connecting to auxiliary sensor ({driver}) at {address}..."
        )
        self._sensor = make_sensor(driver, address).open()
        if hasattr(self._sensor, 'wait_ready'):
            self._sensor.wait_ready(AUX_READY_TIMEOUT_S)
        channels = self._sensor.channels()
        self.columns = aux_column_names(self._sensor)
        self.units = [ch.unit for ch in channels] + ['']
        self._events.emit('aux_connected', {
            'driver': driver,
            'address': address,
            'channels': [{'key': ch.key, 'label': ch.label, 'unit': ch.unit}
                          for ch in channels],
        })
        self._events.log('aux_ready',
            "Auxiliary sensor ready: "
            + ", ".join(f"{ch.label} ({ch.unit})" for ch in channels)
        )

    def latest(self):
        """The sensor's last reading, by column. Never waits, never raises.

        ``read_latest`` is a cache read; the driver's own thread does the
        waiting, so the sampling never stalls on the sensor. A value that came
        with a fault is kept, and ``aux_fault`` says so beside it. A cache that
        is stale or empty is NaN and ``read_error``, and the run goes on.
        """
        try:
            values = reading_to_columns(self._sensor.read_latest())
        except Exception:
            values = {name: float('nan') for name in self.columns}
            values['aux_fault'] = 'read_error'
        fault = values.get('aux_fault', '0')
        if fault != self._last_fault:
            if fault != '0':
                self._events.warn('aux_fault', f"Warning: Auxiliary sensor: {fault}")
            self._last_fault = fault
        return values

    def close(self) -> None:
        """Close the port. Safe on a sensor that never opened."""
        if self._sensor is not None:
            try:
                self._sensor.close()
            finally:
                self._sensor = None


def read_once(driver: str, address: str) -> SensorReadout:
    """Open the sensor, take its first reading and close it again."""
    sensor = make_sensor(driver, address)
    try:
        sensor.open()
        if hasattr(sensor, 'wait_ready'):
            sensor.wait_ready(AUX_READY_TIMEOUT_S)
        reading, channels = sensor.read_latest(), sensor.channels()
    finally:
        sensor.close()
    return SensorReadout(
        driver=driver, address=address, read_at=reading.timestamp,
        fault='' if reading.ok else format_fault(reading.flags),
        channels=[ChannelReading(key=channel.key, label=channel.label, unit=channel.unit,
                                 value=reading.values.get(channel.key))
                  for channel in channels])
