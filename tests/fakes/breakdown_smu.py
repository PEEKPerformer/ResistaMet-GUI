"""A scripted Keithley 2450 (SCPI2400 mode) for the breakdown tests."""


class FakeBreakdownSMU:
    """Answers *IDN?, *LANG?, :SYST:ERR? and reads from a script of readings.

    With language='SCPI' it answers the native 2450 read and limit-trip queries.
    """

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
        if command == ':READ?' and self.language == 'SCPI2400':
            return next(self.readings)
        if command == ':READ? "defbuffer1", SOUR, READ' and self.language == 'SCPI':
            # Scripted as "V,I,STAT" like SCPI2400; the native reply has no STAT.
            voltage, current, status = next(self.readings).split(',')
            self._tripped = '1' if int(float(status)) & 8 else '0'
            return f'{voltage},{current}'
        if command == ':SOUR:VOLT:ILIM:TRIP?' and self.language == 'SCPI':
            return self._tripped
        raise AssertionError(command)
