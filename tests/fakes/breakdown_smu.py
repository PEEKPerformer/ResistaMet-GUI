"""A scripted Keithley 2450 (SCPI2400 mode) for the breakdown tests."""


class FakeBreakdownSMU:
    """Answers *IDN?, *LANG?, :SYST:ERR? and :READ? from a script of readings."""

    def __init__(self, readings=(), language='SCPI2400',
                 idn='KEITHLEY INSTRUMENTS,MODEL 2450,123,1.0'):
        self.commands = []
        self.readings = iter(readings)
        self.language = language
        self.idn = idn

    def write(self, command):
        self.commands.append(command)

    def query(self, command):
        if command == '*IDN?':
            return self.idn
        if command == '*LANG?':
            return self.language
        if command == ':SYST:ERR?':
            return '0,"No error"'
        if command == ':READ?':
            return next(self.readings)
        raise AssertionError(command)
