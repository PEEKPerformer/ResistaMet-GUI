"""The instrument on the bench: the simulated Keithley of the package, with a sample in
its clips, a lamp that shows its own state, and a cable that can be pulled out.

It stands behind the program as a real one would. The program reaches it only by the
commands it sends, and is told nothing else.
"""
import math
import time

import pyvisa
from pyvisa.constants import StatusCode

from resistamet_gui import simulator
from resistamet_gui._simulator import FakeKeithley, FakeResourceManager

import samples

ADDRESS = 'GPIB0::24::INSTR'
#: Of both leads and their clips together. A 2-wire reading has it in it.
LEADS_OHM = 0.5
#: One reading at 1 power line cycle, with the instrument's own overhead.
READING_S = 0.02


class Keithley(FakeKeithley):

    def __init__(self, bench, **options):
        super().__init__(dut_resistance_callable=lambda: bench.sample.resistance(), **options)
        self.bench = bench
        # Another sequence at each visit: two runs that scatter alike look made up.
        self._noise_rng.seed()
        self.reading_duration_s = READING_S
        self.wait = time.sleep

    def write(self, cmd):
        try:
            return super().write(cmd)
        finally:
            self.bench.sent(cmd, None)

    def query(self, cmd):
        try:
            answer = super().query(cmd)
        except BaseException:
            self.bench.sent(cmd, None)
            raise
        self.bench.sent(cmd, answer)
        return answer

    def _apply_noise(self, value):
        self._noise_rsd = self.bench.sample.noise
        return super()._apply_noise(value)

    def _compute_read(self):
        self.bench.reading()
        return super()._compute_read()

    def _at_the_terminals(self, level, sensed, unsensed):
        sample = self.bench.sample
        if isinstance(sample, samples.BadContact):
            sensed = self._chord(sample, level, sensed - sample.resistance())
        return super()._at_the_terminals(level, sensed, unsensed)

    def _chord(self, sample, level, leads):
        """The resistor that draws what the bent curve draws at this level, so that
        the limits go on as they are written for a resistor."""
        def volts(amps):
            return sample.volts(amps) + amps * leads

        def amps(wanted):
            low, high = 0.0, abs(wanted) / (sample.OHMS + leads)
            for _ in range(60):
                middle = (low + high) / 2
                low, high = (middle, high) if volts(middle) < abs(wanted) else (low, middle)
            return high

        if not level:
            return sample.resistance() + leads
        if self.state['sour_func'] == 'VOLT':
            flowing = min(amps(level), self._limit('curr')[0])
        else:
            flowing = min(abs(level), amps(self._limit('volt')[0]))
        return volts(flowing) / flowing


class Bus(FakeResourceManager):
    """One instrument, the same at each connection, and nobody there without a cable."""

    def __init__(self, bench, keithley):
        super().__init__(gpib_address=ADDRESS, idn=simulator.PRACTICE_IDN)
        self._bench = bench
        self.keep_instrument = True
        self.opened.append(keithley)

    def list_resources(self):
        return (ADDRESS,) if self._bench.plugged else ()

    def open_resource(self, resource_name, **options):
        if resource_name == ADDRESS and not self._bench.plugged:
            raise pyvisa.errors.VisaIOError(StatusCode.error_resource_not_found)
        return super().open_resource(resource_name, **options)


class Bench:
    """``say`` takes what the page should hear, as keyword arguments."""

    def __init__(self, say):
        self._say = say
        self.sample = samples.Foam()
        self.plugged = True
        self.keithley = Keithley(self, idn=simulator.PRACTICE_IDN,
                                 lead_resistance_ohms=LEADS_OHM)
        self._bus = Bus(self, self.keithley)
        self._lamp = None
        self._under_way = {}
        simulator.enable_simulation()       # the program says that it is simulated
        pyvisa.ResourceManager = lambda *_args, **_options: self._bus
        self._look()

    # --- the hand -----------------------------------------------------------

    def do(self, what, value):
        getattr(self, f'_do_{what}')(value)
        self._look()

    def _do_sample(self, name):
        self.sample = samples.ALL[name]()
        if self.sample.seed is not None:
            self.keithley._noise_rng.seed(self.sample.seed)

    def _do_press(self, strain):
        if isinstance(self.sample, samples.Foam):
            self.sample.press(strain)

    def _do_cable(self, plugged):
        self.plugged = bool(plugged)
        if self.plugged:
            self.keithley.restore_link()
        else:
            self.keithley.drop_link()

    def _do_output_key(self, _value):
        """The OUTPUT key on the front panel."""
        self.keithley.state['outp'] = not self.keithley.state['outp']

    # --- what there is to see -----------------------------------------------

    def _look(self):
        lamp = bool(self.keithley.state['outp'])
        if lamp != self._lamp:
            self._lamp = lamp
            self._say(lamp=lamp)

    def sent(self, command, answer):
        self._say(sent=command.strip(), answer=None if answer is None else answer.strip()[:200],
                  heard=self.plugged)
        self._look()

    def reading(self):
        """A reading begins: what is under the leads now is what it is of."""
        self._under_way = self.sample.seen()

    def hear(self, event):
        """What the program tells its window, a moment later than the window."""
        self.sample.hear(event)
        if event.type == 'sample':
            values = {name: value for name, value in event.payload['values'].items()
                      if isinstance(value, (int, float)) and math.isfinite(value)}
            self._say(sample=self.sample.name, values=values, of=self._under_way)
        elif event.type in ('run_started', 'prompt', 'statistics', 'sweep_result', 'spot_complete',
                            'vdp_result', 'run_ended'):
            self._say(event=event.type, sample=self.sample.name, of=self.sample.seen(),
                      payload=event.model_dump(mode='json')['payload'])
