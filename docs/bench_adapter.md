---
title: "Check a GPIB-USB adapter with bench_adapter.py"
description: "What ResistaMet's own driver for the NI GPIB-USB-HS was put through on Windows and Linux: killed programs, pulled plugs, changes of driver, and twenty minutes of traffic."
search:
  exclude: true
---

# Bench check: the adapter

`scripts/bench_adapter.py` puts an NI GPIB-USB adapter under ResistaMet's own driver through what goes wrong in a lab. **The output of the instrument stays off throughout.** It takes about seven minutes, with a Keithley 2400-series instrument on the bus.

```bash
python scripts/bench_adapter.py GPIB0::24::INSTR
```

On Windows the adapter has to be [on ResistaMet's driver](gpib.md#windows-without-nis-software). The parts `unplug` and `driver` need a terminal run as administrator.

## On the bench, 31 December 2026

Windows 10 (build 19045), NI GPIB-USB-HS, Keithley 2400, NI-488.2 25.8 also installed.

| What | Result |
|---|---|
| Put on WinUSB | 0.4 to 0.7 s, no restart. Also from no driver at all |
| Given back to NI's driver | 0.8 to 1.5 s, no restart. NI-VISA reads the instrument after it, and the adapter's entry in the registry is what it was before |
| Changed while a program has the adapter open | Refused in both directions; the program goes on undisturbed |
| 20 minutes without a pause | 73 552 questions, no wrong answer. Median 7 ms, longest 76 ms |
| A program killed in the middle of a transfer | 107 of 107 times the next program works, without a hand on the cable. Mostly within 2 s. After a read of an instrument that has nothing to say it can take 40 s |
| The USB port cut off by the hub in the middle of a question, as when the plug is pulled | 16 of 16 times noticed at once. With the port back on, the next connection works |
| A second program | Is told that another program has the adapter. The first goes on |

**The same resistor through both drivers.** On another PC with Windows 10 and a Keithley 2420, 680 Ω in 4-wire, 1 mA, 300 readings each time, one driver after the other:

| Driver | Mean | Scatter (SD) | Time of a reading |
|---|---|---|---|
| ResistaMet's | 680.4434 Ω | 0.0037 Ω | 87.6 ms |
| NI's | 680.4458 Ω | 0.0042 Ω | 88.2 ms |
| ResistaMet's | 680.4454 Ω | 0.0037 Ω | 89.1 ms |
| NI's | 680.4455 Ω | 0.0040 Ω | 88.3 ms |

The memory of the instrument, 2500 readings in one answer of 70 kB, came the same six times in a row through each. All 53 checks of [`bench_state.py`](bench_state.md) that need nobody at the instrument passed through ResistaMet's driver.

**The change under an open program is refused for a reason.** Windows would enter the new driver, keep the old one at work, and ask for a restart. Giving the adapter back in that state lost it until it was plugged in again.

**On Linux,** the same day: Ubuntu 24.04 inside Windows (WSL), another GPIB-USB-HS, the 2420 with its output off. All 14 checks that are not for Windows passed. After each of 27 killed programs the next one worked, in half a second, or 17 s after a read of an instrument that has nothing to say.

**Not tried:** Windows 11 with an adapter (that Windows of its generation offers the driver is tested on every change), another adapter than the GPIB-USB-HS, and a PC on which NI's software never was. The missing driver was made by taking it off.
