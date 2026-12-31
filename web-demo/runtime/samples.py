"""What lies on the bench. Each sample is a model, and says what it is made of.

``kind`` tells the page which drawing and which screen of the app go with it.
Lengths are in millimetres from the middle of the sample, strain in percent.
"""
import math
import time


class Sample:
    name = ''
    noise = 3e-4        # of a reading, one standard deviation
    #: Of the noise. Set where recorded words speak of the scatter; else each visit has its own.
    seed = None

    def resistance(self) -> float:
        """What the voltmeter's leads see, in ohms."""
        raise NotImplementedError

    def hear(self, event) -> None:
        """What the program has just said it is doing."""

    def seen(self) -> dict:
        """What a reading was taken of, for the page to draw it against."""
        return {}


class Resistor(Sample):
    """A plain 10 ohm part. The leads of the bench are half an ohm: read it with
    two wires and they are in the number, with four and they are not."""

    name = 'resistor'
    noise = 1e-4

    def resistance(self):
        return 10.0


class Foam(Sample):
    """The silicone-graphene foam, pressed.

    Ferland and Adamson, ChemRxiv 2026, 10.26434/chemrxiv-2026-vsz4h. The curve is a
    fit to the ten cycles of Fig. S6B (rms 0.007 in dR/R0): the first factor stands for
    pores that close, the second for junctions that slip apart. It has its minimum of
    -0.43 at 9.6 % (paper: -0.43 +- 0.01 at 9.3 +- 1.0 %). Above 15 % it is a little
    too shallow. The fall from press to press is that of Fig. 2C, which was measured on
    another foam of the same kind.

    Chosen, not measured: the resistance at rest (Fig. S6B gives ratios only), the
    twentieth part of the strain that follows a second late, and the noise.
    """

    name = 'foam'
    AT_REST = 15.0
    LATE, LATE_BY_S = 0.05, 1.0
    PER_DECADE = 0.053
    FULL_PRESS = 20.0

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self.strain = self._late = 0.0
        self._at = clock()
        self.presses = 0
        self._deep = False

    def press(self, strain):
        self._catch_up()
        self.strain = min(self.FULL_PRESS, max(0.0, float(strain)))
        if self.strain > 2.0:
            self._deep = True
        elif self._deep and self.strain < 0.5:
            self._deep = False
            self.presses += 1

    def _catch_up(self):
        now = self._clock()
        self._late += (self.strain - self._late) * -math.expm1((self._at - now) / self.LATE_BY_S)
        self._at = now

    @staticmethod
    def ratio(strain):
        """R/R0 of the ten cycles in Fig. S6B."""
        return math.exp(-strain / 11.3) * (1 + (strain / 13.3) ** 3.4)

    def resistance(self):
        self._catch_up()
        felt = (1 - self.LATE) * self.strain + self.LATE * self._late
        worn_in = 1 - self.PER_DECADE * math.log10(1 + self.presses)
        return self.AT_REST * self.ratio(felt) * worn_in

    def seen(self):
        return {'strain': round(self.strain, 2), 'presses': self.presses}


class Film(Sample):
    """A conducting film on glass, 25 mm square, under a four-point probe.

    935 ohm per square is a PEDOT-graphene film of 1070 S/cm and 10 nm: McDermott et
    al., Synthetic Metals 2025, 10.1016/j.synthmet.2025.117866, which gives the
    thickness as at most 10 nm. The place where it is thinner is made up. Its edges
    insulate, so near one the same film reads higher; that part is potential theory:
    image sources across the four edges, with the row of images along x summed in
    closed form.
    """

    name = 'film'
    SIDE = 25.0
    SHEET = 935.0
    THIN_AT, THIN_WIDTH, THIN_BY = (5.5, 4.5), 4.5, 0.40

    def __init__(self):
        self.x = self.y = self.angle = 0.0
        self.spacing = 1.0

    def hear(self, event):
        if event.type == 'run_started':
            settings = event.payload.get('settings') or {}
            spot = settings.get('spot') or {}
            measurement = settings.get('measurement') or {}
            self.x, self.y = spot.get('x_mm') or 0.0, spot.get('y_mm') or 0.0
            angle = spot.get('angle_deg')
            self.angle = float(measurement.get('fpp_array_angle_deg') or 0.0) if angle is None else angle
            self.spacing = float(measurement.get('fpp_spacing_cm') or 0.1) * 10

    def sheet(self, x, y):
        """Ohms per square at a place. It changes over several probe spacings, so
        the four tips are taken to stand on one value."""
        distance = math.hypot(x - self.THIN_AT[0], y - self.THIN_AT[1]) / self.THIN_WIDTH
        return self.SHEET * (1 + self.THIN_BY * math.exp(-distance ** 2 / 2))

    def _potential(self, at, source):
        """At ``at`` for one unit of current into ``source``, up to a constant that
        falls out when the current is taken out again elsewhere."""
        side, total = self.SIDE, 0.0
        x, y = at[0] + side / 2, at[1] + side / 2
        for image_x in (source[0] + side / 2, -source[0] - side / 2):
            for image_y in (source[1] + side / 2, -source[1] - side / 2):
                for row in range(-6, 7):
                    up = math.pi * abs(y - image_y - 2 * row * side) / side
                    along = math.pi * (x - image_x) / side
                    # ln(2 (cosh up - cos along)) / 2, without the overflow
                    total -= up / 2 + math.log1p(math.exp(-2 * up) - 2 * math.exp(-up) * math.cos(along)) / 2
        return total

    def on_the_film(self):
        reach = 1.5 * self.spacing
        dx, dy = math.cos(math.radians(self.angle)) * reach, math.sin(math.radians(self.angle)) * reach
        return all(abs(at) < self.SIDE / 2 for at in (self.x + dx, self.x - dx, self.y + dy, self.y - dy))

    def resistance(self):
        if not self.on_the_film():
            return math.inf
        along = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        first, second, third, fourth = (
            (self.x + along[0] * at * self.spacing, self.y + along[1] * at * self.spacing)
            for at in (-1.5, -0.5, 0.5, 1.5))
        volts = (self._potential(second, first) - self._potential(third, first)
                 - self._potential(second, fourth) + self._potential(third, fourth))
        return self.sheet(self.x, self.y) * volts / (2 * math.pi)

    def seen(self):
        return {'x': self.x, 'y': self.y, 'angle': self.angle, 'spacing': self.spacing}


class Chip(Film):
    """A piece of ITO on glass, 10 mm square, and even.

    86 ohm per square and 150 nm are of the test in which the agent's words were
    recorded. The size is why it is here: the same film reads 7.6 % higher on so small a
    piece than on a large one.
    """

    name = 'chip'
    noise = 5e-5
    seed = 1
    SIDE = 10.0
    SHEET = 86.0
    THIN_BY = 0.0


class Oxide(Sample):
    """An oxide between two metal pads, far from anybody. 5 GOhm, as in the test in which
    the agent's words were recorded; nothing is ever measured on it."""

    name = 'oxide'

    def resistance(self):
        return 5e9


class Square(Sample):
    """The same film, even, with a contact at each corner, for van der Pauw.

    The two resistances of a sample are tied to its sheet resistance by van der Pauw's
    equation, whatever its shape. Their ratio, 1.25, is chosen: contacts are never quite
    at the corners.
    """

    name = 'square'
    RATIO = 1.25

    def __init__(self):
        low, high = 0.0, Film.SHEET
        while high - low > 1e-9:        # exp(-pi Ra / Rs) + exp(-pi Rb / Rs) = 1
            middle = (low + high) / 2
            left = sum(math.exp(-math.pi * ohms / Film.SHEET) for ohms in (middle, middle * self.RATIO))
            low, high = (middle, high) if left > 1 else (low, middle)
        self._ohms = low, low * self.RATIO
        self.wiring = 0

    def hear(self, event):
        if event.type == 'prompt' and event.payload.get('kind') == 'vdp_geometry':
            self.wiring = event.payload['detail']['index']

    def resistance(self):
        # Wirings 1 and 3 have current and voltage exchanged, as have 2 and 4: equal
        # by reciprocity.
        return self._ohms[self.wiring % 2]

    def seen(self):
        return {'wiring': self.wiring}


class BadContact(Sample):
    """A 500 ohm sample behind a contact that conducts badly at low voltage.

    The barrier is I = I0 sinh(V/V0), the simplest curve that is the same both ways and
    straightens out when it is pushed. All three numbers are made up.
    """

    name = 'contact'
    OHMS, I0, V0 = 500.0, 50e-6, 0.10

    def volts(self, amps):
        return amps * self.OHMS + self.V0 * math.asinh(amps / self.I0)

    def resistance(self):       # at no current
        return self.OHMS + self.V0 / self.I0


ALL = {kind.name: kind for kind in (Foam, Resistor, Film, Square, BadContact, Chip, Oxide)}
