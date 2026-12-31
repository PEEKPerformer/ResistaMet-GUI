"""An NI GPIB-USB adapter under ResistaMet's own driver, put through what goes wrong in a lab.

    python scripts/bench_adapter.py GPIB0::24::INSTR [--only talk,kills] [--minutes 5]

The instrument's output stays off throughout: it is asked for its name and its
settings, and a source value is set and read back. On a Mac and on Linux it runs as
it is. On Windows the adapter has to be on WinUSB (``resistamet-api --adapter-driver``);
``driver`` and ``unplug`` need a terminal run as administrator and are left out otherwise.

  talk     600 questions of all kinds; how long one takes
  srq      a service request is seen, and waiting for one that does not come ends in time
  second   another program that has the adapter is named, and is not disturbed
  kills    programs ended in the middle of a transfer; the next one works without a hand
           on the cable
  unplug   (Windows) the hub takes the port off in the middle of a question, four times
  driver   (Windows) no driver, WinUSB, back to the other driver, and WinUSB again; and
           no change under a program that has the adapter open
  soak     ``--minutes`` of traffic without a pause, every answer checked
"""
import argparse
import ctypes
import json
import platform
import random
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resistamet_gui import visa_backend  # noqa: E402
from resistamet_gui.gpib_usb import windows  # noqa: E402

WINDOWS = sys.platform == 'win32'
PARTS = ('talk', 'srq', 'second', 'kills', 'unplug', 'driver', 'soak')
results = []


def check(name, ok, said=''):
    results.append((name, bool(ok), said))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + said if said else ''}", flush=True)


class Session:
    """The instrument at the address, through the app's own driver."""

    def __init__(self, address, timeout_ms=5000):
        self._address, self._timeout_ms = address, timeout_ms

    def __enter__(self):
        self.rm = visa_backend.resource_manager('@py')
        try:
            self.device = self.rm.open_resource(self._address, timeout=self._timeout_ms)
        except Exception:
            self.rm.close()
            raise
        return self.device

    def __exit__(self, *_exc):
        for thing in (self.device, self.rm):
            try:
                thing.close()
            except Exception as error:
                print(f"      closing: {type(error).__name__}")


def answers(address):
    """Whether a new connection works, and what it took; the output is asked for each time."""
    began = time.monotonic()
    try:
        with Session(address) as device:
            device.write('*CLS')
            name, output = device.query('*IDN?').strip(), device.query(':OUTP?').strip()
            error = device.query(':SYST:ERR?').strip()
        ok = 'KEITHLEY' in name and output == '0' and error.startswith('0')
        return ok, f"{time.monotonic() - began:.1f} s" + ('' if ok else f" ({name[-20:]}, output {output}, {error})")
    except Exception as error:
        return False, f"{type(error).__name__} after {time.monotonic() - began:.1f} s"


def traffic(device, seconds=None, count=None, seed=3):
    """Questions of all kinds, each answer checked: how many, how many wrong, seconds each."""
    rng, wrong, took = random.Random(seed), 0, []
    name = device.query('*IDN?')
    long_question = ';'.join(['*IDN?'] * 3 + ['*OPC?'] * 9)
    long_answer = ';'.join([name.strip()] * 3 + ['1'] * 9)
    end = None if seconds is None else time.monotonic() + seconds
    while (end is None or time.monotonic() < end) and (count is None or len(took) < count):
        kind, began = rng.random(), time.perf_counter()
        if kind < 0.5:
            ok = device.query('*OPC?').strip() == '1'
        elif kind < 0.75:
            ok = device.query('*IDN?') == name
        elif kind < 0.9:
            ok = device.query(long_question).strip() == long_answer
        elif kind < 0.97:
            volts = rng.choice((1e-3, 2e-3, 5e-3))
            device.write(f':SOUR:VOLT:LEV {volts:g}')
            ok = abs(float(device.query(':SOUR:VOLT:LEV?')) - volts) < 1e-9
        else:
            ok = device.read_stb() is not None
        took.append(time.perf_counter() - began)
        wrong += not ok
    device.write(':SOUR:VOLT:LEV 0')
    return len(took), wrong, took


def talk(address, _args):
    with Session(address) as device:
        n, wrong, took = traffic(device, count=600)
    check('600 questions', not wrong, f"{wrong} wrong, median {1e3 * statistics.median(took):.1f} ms, "
                                      f"longest {1e3 * max(took):.0f} ms")


def srq(address, _args):
    with Session(address) as device:
        # The driver's own controller behind the pyvisa resource.
        controller = device.visalib.sessions[device.session]._controller()
        device.write('*CLS;*ESE 1;*SRE 32')
        began = time.monotonic()
        try:
            controller.wait_srq(1.0)
            check('no service request', False, 'one came')
        except Exception as error:
            waited = time.monotonic() - began
            check('waiting in vain ends in time', 0.9 < waited < 1.4, f"{waited:.2f} s of 1, {type(error).__name__}")
        device.write('*OPC')
        # Some adapters bring the status byte along, others leave it to be asked for (wait_srq).
        pushed = controller.wait_srq(3.0)
        status = device.read_stb() if pushed is None else pushed
        check('a service request is seen', status & 0x40, f"status byte {status}{', asked for' if pushed is None else ''}")
        device.write('*CLS;*ESE 0;*SRE 0')


def child(address, kind, timeout_ms, delay_s):
    """Another program on the adapter, ended by the system after ``delay_s``; None leaves it running."""
    process = subprocess.Popen([sys.executable, __file__, address, '--child', kind, '--timeout', str(timeout_ms)],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    process.stdout.readline()
    if delay_s is not None:
        time.sleep(delay_s)
        process.kill()
        process.wait()
    return process


def as_child(address, kind, timeout_ms):
    with Session(address, timeout_ms) as device:
        print('on', flush=True)
        while kind != 'read':
            {'names': lambda: device.query('*IDN?'), 'short': lambda: device.query('*OPC?'),
             'writes': lambda: device.write('*CLS')}[kind]()
        device.read()           # of an instrument that has nothing to say


def second(address, _args):
    process = child(address, 'names', 5000, None)
    ok, said = answers(address)
    check('an adapter in use is refused', not ok, said)
    time.sleep(0.5)
    check('the program that has it goes on', process.poll() is None)
    process.kill()
    process.wait()
    check('after it was killed', *answers(address))


def kills(address, _args):
    rng = random.Random(4)
    for kind, timeout_ms, rounds in (('names', 5000, 8), ('short', 5000, 8), ('writes', 5000, 8), ('read', 3000, 2),
                                     ('read', 5000, 1)):
        said, failed = [], 0
        for _ in range(rounds):
            child(address, kind, timeout_ms, 0.2 + 0.6 * rng.random())
            ok, took = answers(address)
            failed += not ok
            said.append(took)
        check(f"{rounds} killed in {kind}, timeout {timeout_ms / 1000:g} s", not failed, ', '.join(said))


def cycle_port(instance_id):
    """The hub takes the adapter's port off and on, as if the plug were pulled."""
    from ctypes import wintypes

    def ask(key):
        return subprocess.run(['powershell', '-NoProfile', '-Command',
                               f"(Get-PnpDeviceProperty -InstanceId '{instance_id}' -KeyName {key}).Data"],
                              capture_output=True, text=True).stdout.strip()
    hub, port = ask('DEVPKEY_Device_Parent'), int(ask('DEVPKEY_Device_Address'))
    path = '\\\\?\\' + hub.replace('\\', '#') + '#{f18a0e88-c30c-11d0-8815-00a0c906bed8}'
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.DeviceIoControl.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                       ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]

    def cycle():
        handle = kernel.CreateFileW(path, 0x40000000, 3, None, 3, 0, None)
        both, done = (wintypes.DWORD * 2)(port, 0), wintypes.DWORD()
        if not kernel.DeviceIoControl(handle, 0x220444, both, 8, both, 8, ctypes.byref(done), None):
            print('      the hub refused, error', ctypes.get_last_error())
        kernel.CloseHandle(handle)
    return cycle


def on_winusb():
    return next((one for one in windows.adapters() if one.on_winusb), None)


def unplug(address, _args):
    cycle = cycle_port(on_winusb().instance_id)
    for turn in range(4):
        error, asked, began = None, 0, time.monotonic()
        try:
            with Session(address) as device:
                threading.Timer(0.7 + 0.13 * turn, cycle).start()
                while time.monotonic() - began < 6:
                    last = time.monotonic()
                    device.query('*IDN?')
                    asked += 1
        except Exception as found:
            error = found
        noticed = time.monotonic() - last
        check(f'unplugged, {turn + 1}', error is not None and noticed < 1,
              f"after {asked} questions, noticed in {1e3 * noticed:.0f} ms: {type(error).__name__}")
        time.sleep(1.5)
        check('   and plugged in again', *answers(address))


def driver(address, _args):
    from ctypes import wintypes
    adapter = on_winusb()
    with windows._Opened(adapter.instance_id) as opened:          # DIIDFLAG_INSTALLNULLDRIVER
        windows._windows().newdev.DiInstallDevice(None, opened.devices, ctypes.byref(opened.device), None, 0x4,
                                                  ctypes.byref(wintypes.BOOL()))
    time.sleep(1)
    check('without any driver', windows.find(adapter.instance_id).service == '')
    for turn in range(3):
        began = time.monotonic()
        restart = windows.use_winusb(adapter.instance_id)
        check(f'on WinUSB, {turn + 1}', on_winusb() and not restart, f"{time.monotonic() - began:.1f} s")
        check('   and it answers', *answers(address))
        if not adapter.has_other_driver:
            continue
        began = time.monotonic()
        restart = windows.give_back(adapter.instance_id)
        check('   given back', not on_winusb() and not restart,
              f"{windows.find(adapter.instance_id).service}, {time.monotonic() - began:.1f} s")
    if on_winusb() is None:
        windows.use_winusb(adapter.instance_id)
    process = child(address, 'names', 5000, None)
    try:
        windows.give_back(adapter.instance_id)
        check('not given back while a program has it', False)
    except windows.AdapterInUse as error:
        time.sleep(0.5)
        check('not given back while a program has it', process.poll() is None and on_winusb(), str(error))
    process.kill()
    process.wait()
    check('   and it answers', *answers(address))


def soak(address, args):
    with Session(address) as device:
        n, wrong, took = traffic(device, seconds=60 * args.minutes, seed=5)
        error = device.query(':SYST:ERR?').strip()
    check(f'{args.minutes:g} minutes without a pause', not wrong and error.startswith('0'),
          f"{n} questions, {wrong} wrong, median {1e3 * statistics.median(took):.1f} ms, longest {1e3 * max(took):.0f} ms")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('address')
    parser.add_argument('--only', default=','.join(PARTS))
    parser.add_argument('--minutes', type=float, default=5)
    parser.add_argument('--child', choices=['names', 'short', 'writes', 'read'], help=argparse.SUPPRESS)
    parser.add_argument('--timeout', type=int, default=5000, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        return as_child(args.address, args.child, args.timeout)
    print(platform.platform(), 'Python', platform.python_version())
    print(json.dumps(visa_backend.report('@py')['ni_usb']))
    ok, said = answers(args.address)
    check('it answers, output off', ok, said)
    if not ok:
        return 1
    may_change = WINDOWS and windows.is_administrator() and on_winusb() is not None
    for part in args.only.split(','):
        if part in ('unplug', 'driver') and not may_change:
            print(f"left out: {part}")
            continue
        try:
            globals()[part](args.address, args)
        except Exception as error:
            check(part, False, f"{type(error).__name__}: {error}")
    check('it answers, output off', *answers(args.address))
    failed = [name for name, ok, _said in results if not ok]
    print(f"{len(results) - len(failed)} of {len(results)} passed" + (f"; failed: {', '.join(failed)}" if failed else ''))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
