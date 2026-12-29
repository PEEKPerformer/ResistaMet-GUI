---
title: "NI GPIB-USB-HS on a Mac, NI-VISA and pyvisa-py"
description: "Use an NI GPIB-USB-HS adapter on macOS with Apple silicon, without an NI driver. Which VISA library reaches which GPIB adapter, and how to find out."
---

# GPIB and VISA backends

ResistaMet talks to the instrument through [PyVISA](https://pyvisa.readthedocs.io/). PyVISA in turn sits on one of two things, and which one decides what hardware you can reach:

| Backend | `visa_library` | What it is | Reaches |
|---|---|---|---|
| Vendor VISA | `@ivi` | NI-VISA (or Keysight, R&S) installed system-wide | Whatever the vendor's drivers support. On Windows with NI-488.2 that includes NI GPIB adapters. |
| pyvisa-py | `@py` | A pure-Python VISA, installed with ResistaMet | Serial (`ASRL…`), Ethernet (`TCPIP…`), USB-TMC, Prologix-style GPIB adapters, and, through ResistaMet's built-in driver, NI GPIB-USB adapters |
| Automatic | `""` (default) | PyVISA's own choice: the vendor library if one is installed, otherwise pyvisa-py | |

The choice is the machine-local [`visa_library`](settings.md#machine-local-settings) setting. A file path to a specific VISA library is also accepted as a stored setting; the API takes one only from the `ui` role and only if the file exists, and never as a per-request override.

**When Automatic is wrong.** A vendor library can be installed and still have no GPIB driver behind it. That is the normal state of a Mac with NI-VISA: NI's last macOS GPIB driver (NI-488.2 21.5.1) has a kernel extension that does not load on macOS 13 or later, so NI-VISA opens, lists serial ports, and never shows a GPIB instrument. Automatic picks that library because it is there. Set the backend to **pyvisa-py**.

On a Windows PC with NI-VISA and NI-488.2, leave it on Automatic.

## Diagnosing with `--check-visa`

`--check-visa` prints one JSON line saying what this machine has, and exits. It works on a lab PC with only the installed app ([where the program is](troubleshooting.md#no-instruments-are-found)). It is the first thing to run when the app sees no instruments.

```bash
resistamet-api --check-visa
resistamet-api --check-visa bus                            # also enumerate resources
resistamet-api --check-visa bus --visa-library @py         # try a backend without saving it
```

Without `bus` nothing touches an instrument. With `bus` the resources are enumerated, which puts traffic on the GPIB bus and can disturb a run in another program; it is also the only form that opens a configured GPIB interface. `--visa-library` and `--gpib-interface` override this machine's stored settings for the one call. Exit status is 0 when a VISA implementation opened and 1 when none could.

Real output from the Mac this page was written on (NI-VISA 23.5 installed, Homebrew libusb, no adapter plugged in), reformatted:

```json
{
  "requested": "",
  "ni_usb": {"available": true, "libusb": null, "adapters": []},
  "gpib_interface": {"configured": ""},
  "ok": true,
  "backend": {"requested": "", "kind": "ivi",
              "library": "/Library/Frameworks/visa.framework/visa", "version": "23.5.0"}
}
```

Automatic resolved to the vendor library, which on this Mac cannot see GPIB. The same machine with `--check-visa bus --visa-library @py` (one Bluetooth serial port removed from the list):

```json
{
  "requested": "@py",
  "ni_usb": {"available": true, "libusb": null, "adapters": []},
  "gpib_interface": {"configured": ""},
  "ok": true,
  "backend": {"requested": "@py", "kind": "py", "library": "pyvisa-py", "version": "0.8.1"},
  "resources": ["ASRL/dev/cu.debug-console::INSTR", "ASRL/dev/cu.Bluetooth-Incoming-Port::INSTR"]
}
```

| Field | Meaning |
|---|---|
| `requested` | The `visa_library` value used |
| `ok` | A ResourceManager opened. `false` comes with an `error` string and exit status 1. |
| `backend.kind` | `ivi`, `py`, or `unknown` |
| `backend.library`, `backend.version` | The vendor library's path and version, or `pyvisa-py` and its version |
| `ni_usb.available` | pyusb imports and a libusb library loads, so the built-in NI driver can work |
| `ni_usb.libusb` | Path of the libusb bundled with a frozen app, when that is the one in use; `null` when the system's libusb is used (a source install) |
| `ni_usb.adapters` | NI adapters found on USB: `model`, `serial`, `bus`, `address`, `needs_firmware`. Found by USB enumeration only; nothing is sent to them. |
| `gpib_interface.configured` | The `gpib_interface` value used |
| `gpib_interface.opened`, `.error` | With `bus` only: whether the interface opened, and why not |
| `diagnosis` | What stands between this computer and the address it is set to, as `code`, `title`, `next_step`, `on_bus` and `detail` ([the messages](troubleshooting.md#what-a-failed-connection-says)); `null` when nothing found here does. Without `bus` it can only see a missing library, or under pyvisa-py a missing adapter. |
| `resources` | With `bus` only: what `list_resources()` returned (`resources_error` if it failed) |

Reading it: `ni_usb.available: false` means libusb or pyusb is missing. `adapters: []` with the adapter plugged in means the operating system does not show it to libusb. An adapter listed but no `GPIB0::…` under `resources` means nothing answered on the bus (instrument off, cable, address).

## NI GPIB-USB-HS on macOS and Linux

ResistaMet contains its own user-space driver for the NI GPIB-USB-HS family (`resistamet_gui/gpib_usb`). It talks to the adapter over libusb and registers itself with pyvisa-py, so with the **pyvisa-py** backend the instrument appears under the usual name, `GPIB0::24::INSTR`, and the board as `GPIB0::INTFC`. No NI software and no kernel driver are involved. The driver is MIT-licensed and was written from a protocol description, not from the GPL drivers. It imports nothing else from ResistaMet; its own [README](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/gpib_usb/README.md) describes it for use without ResistaMet.

### Requirements

- The pyvisa-py backend (`visa_library` = `@py`, or Automatic on a machine with no vendor VISA).
- pyusb: `pip install -e ".[usb]"`.
- A libusb-1.0 shared library. macOS: `brew install libusb`. Linux: your distribution's `libusb-1.0` package. The frozen macOS backend inside the desktop app bundles its own copy.

If any of these is missing the driver does not register, nothing else breaks, and `--check-visa` shows `ni_usb.available: false`.

On Windows the route is NI-VISA with NI-488.2, not this driver. The frozen Windows backend reported the driver as unavailable when it was checked on a lab PC (2026-09-18), which is the intended state there.

### What has and has not met hardware

| | Status |
|---|---|
| Attach sequence, identify, resistance runs, stop during settling, immediate restart, shutdown mid-run with the output confirmed off, compliance detection | Run on GPIB-USB-HS 01CEE482 with a Keithley 2400 on macOS, 2026-09-18, with every transfer on the adapter's *framed* read and write instructions. **This is what the driver does by default.** |
| Timeout expiries, long answers read in framed pieces of 1024 bytes | The same unit, 2026-09-21; the short codes' expiries again on 2026-09-23 (spec §10.11) |
| The instructions NI's own driver uses: *raw* reads and writes on the adapter's second endpoint pair, and serial poll as a single instruction | Written on 2026-09-19 from USB captures of NI's driver on Windows, driving a second GPIB-USB-HS (013CC9DF) with a Keithley 2420. An earlier form was tried on 01CEE482 on 2026-09-21 (spec §11.2). In their present form, NI's own messages byte for byte, they ran on 01CEE482 on 2026-09-23 (spec §10.11): a raw read with nothing to read ended at its timeout code's expiry, answers of 1536 and 35 000 bytes arrived whole, raw writes of 2049, 3000 and 6000 bytes went through, and a write to an empty address failed at once with no listeners and the next query answered. The single-instruction serial poll's status byte agreed with `*STB?` (2026-09-21). Off by default. |
| The `GPIB0::INTFC` board resource | Run on 01CEE482, 2026-09-23 (spec §10.11): IFC, REN on and off, command bytes, with an instrument session on the same board answering throughout. No run of its data transfers is recorded. ResistaMet's own measurements do not use it. |
| Service-request wait | The write that arms the adapter for a service request, and the request it then reports, ran on 01CEE482, 2026-09-23 (spec §10.11). The wait as written now ran on the same unit on macOS the same day: five service requests in one session, each seen in 7-8 ms with status byte 96; waits with nothing pending timed out at 1.14-1.16 s for 1 s; other calls from another thread went through during a wait, and a close ended one in 0.5 s. The second unit, 013CC9DF with a Keithley 2420, reported the request differently the same day (spec §10.12). 01CEE482 pushed 8 bytes carrying the instrument's status byte, which the adapter had read by polling the instrument itself. 013CC9DF sent a 4-byte packet, `31 a5 nn 00`, with no status byte, and did not poll the instrument. For that form the wait returns None at once, and the caller has to serial-poll the instrument for its status byte and clear the cause of the request (on the 2420, `*ESR?`). The wait raised a protocol error on the 4-byte packet on the bench. The version that accepts it then ran on that unit on macOS the same day: five service requests in one session, each returned None in 2-3 ms and each cleared by `*ESR?`. In a separate session a 1 s wait before `*OPC` timed out at 1.18 s, a wait after `*OPC` returned None in 2 ms, the serial poll that followed returned 96 and, after `*ESR?`, 0, and a wait with nothing pending timed out at 1.18 s. Nothing in ResistaMet or pyvisa-py 0.8.1 calls it. |
| Unplugging the adapter mid-run and plugging it back in | 01CEE482, 2026-09-21 and 2026-09-23. How the operating system reports it differs by platform (below). The driver's check for the macOS case ran on the bench on 2026-09-23 with a single look and was too early: libusb still listed the adapter for about 10 ms, so the first call reported an I/O error. The check now waits up to 100 ms, and in that form ran on the same unit on macOS the same day: with the cable pulled during a loop of `*IDN?` queries, the first failed call returned `VI_ERROR_CONN_LOST` after 0.116 s with no recovery attempted, and the next failed at once the same way. After the replug the adapter was back in 4.7 s and a new session in the same process answered in 0.138 s. |
| GPIB-USB-HS+, GPIB-USB-B, KUSB-488A, Measurement Computing USB-488 | In the device table; never connected. A GPIB-USB-B that has not had its firmware loaded is listed with `needs_firmware: true` and cannot be driven. |
| Linux | Run on 2026-09-23 in an Ubuntu 26.04 arm64 virtual machine on the Mac, the adapter passed through (spec §10.11); not on a Linux machine of its own. The udev rule in the [package README](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/gpib_usb/README.md#linux) was checked there, and so was the detach of a kernel driver that had claimed the adapter. Without the rule, opening the adapter fails with a message that names the device node and the rule. |

The default matters because of how reads are sized. Which read instruction goes out depends on how many bytes the caller *asks* for, not on how many arrive, and PyVISA asks for 20 480 bytes on every read. With NI's instructions switched on, every reply, a single `:READ?` included, would come in through the raw path, which in its present form has run on one adapter, on one day. So they stay off by default, and every transfer uses the framed instructions that have the most bench time, in pieces of at most 1024 bytes.

To try NI's instructions, set

```bash
export NI_GPIB_USB_INSTRUCTIONS=1
```

before starting ResistaMet (`1`, `true`, `yes` or `on`; unset or anything else keeps the framed paths). The variable is read each time a board is opened, and the driver's attach log line names the mode in force. Two older names are read as aliases, with the same meaning: `RESISTAMET_GPIB_NI_INSTRUCTIONS`, and the switch's first name, `RESISTAMET_GPIB_RAW_TRANSFERS`. If more than one is set, the first of `NI_GPIB_USB_INSTRUCTIONS`, `RESISTAMET_GPIB_NI_INSTRUCTIONS`, `RESISTAMET_GPIB_RAW_TRANSFERS` that is set decides. While the raw paths were the default, `RESISTAMET_GPIB_RAW_TRANSFERS=0` was the way back to the framed ones; it still selects them, and is no longer needed.

`RESISTAMET_DISABLE_NI_USB=1` keeps the driver from registering at all, so pyvisa-py behaves as shipped. It exists for tests and for bug reports.

### Behavior to know about

- **Every connection scans the bus.** ResistaMet checks that the address is in `list_resources()` before it opens it. With this driver a listing is a real bus scan: interface clear, remote enable, then each of the 31 primary addresses is addressed in turn to see who listens. It takes a moment and other instruments on the bus see it.
- **Board numbers.** The first NI adapter is `GPIB0`, unless linux-gpib is installed and already has boards, in which case NI adapters are numbered after them.
- **Timeouts are coarse.** The adapter takes a code from a fixed table, not a time. A timeout goes out as the code NI's driver sends for it, the smallest nominal limit not below it (5 s is the 10 s code, 0xfd; a sweep's 11 to 16 s the 30 s code, 0xfe), except that 264 to 300 ms go out as 0xfb and 268 to 300 s as 0x02, because the next code down ends sooner than asked. What the adapter then waits differs by unit: for 0xfd, 16.78 s on the unit NI's driver was captured on and 20.0 s on the bench unit. A read is bounded as a whole by the longer of the two, not by the timeout set, so with the instrument silent **a 5 s timeout reports after about 20 s**, with whatever bytes had arrived. `VI_TMO_INFINITE` is stopped by the driver after 600 s. The per-code figures are in [Troubleshooting](troubleshooting.md#a-timeout-takes-about-20-s-although-5-s-was-asked) and the [package README](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/gpib_usb/README.md#what-a-timeout-means).
- **An unplugged adapter.** The operation in flight, and every later one on that session, fails at once with `VI_ERROR_CONN_LOST`; the driver does not retry on a device that is gone. On Linux libusb reports the device gone at the first failed call. On macOS it does not: the transfer in flight fails with an I/O error and every later request with "Other error" (spec §10.11), so after such an error the driver watches the USB bus for up to 100 ms, since libusb keeps an unplugged adapter listed for about 10 ms, and reports it gone if it leaves. An error with the adapter still there is reported up to 100 ms later for that. After the adapter is plugged back in, the next connection finds it again with no restart. When the cable was pulled mid-run on the bench (2026-09-21), the run's file was finalised, but the output-off at cleanup could not reach the instrument, so its **output stayed on** until the next session addressed it.

### A hung adapter

Symptom: connecting fails with

```
GPIB-USB-HS accepted the initialisation message but never replied: the adapter is hung. Unplug it and plug it back in.
```

or the first command after connecting never answers, even after the timeout. Seen once on the bench (2026-09-18): the adapter's firmware stops replying on its data endpoints while still answering USB control requests. Nothing the host can send recovers it, including a USB bus reset. **Unplug the adapter and plug it back in**; that cured it at once. The trigger observed was an addressed command sent within about a millisecond of the adapter taking control of the bus; the driver now waits 100 ms there, and the hang did not recur in the bench runs that followed.

## Prologix and AR488 adapters

A Prologix GPIB-USB, a Prologix GPIB-ETHERNET, or an AR488 is a serial or TCP device that speaks a text protocol. pyvisa-py supports them, but only routes `GPIB<board>::<address>::INSTR` to the adapter while the adapter's own *interface resource* is open. The machine-local [`gpib_interface`](settings.md#machine-local-settings) setting names that resource; ResistaMet opens it together with the ResourceManager and keeps it open.

Resource-name grammar (`INTFC` in capitals; `[board]` defaults to 0 and is the `<board>` of the instrument address you then use):

| Adapter | Operating system | `gpib_interface` |
|---|---|---|
| Serial (USB) | macOS | `PRLGX-ASRL[board]::/dev/cu.usbserial-XXXXXXXX::INTFC` |
| Serial (USB) | Linux | `PRLGX-ASRL[board]::/dev/ttyUSB0::INTFC` |
| Serial (USB) | Windows | `PRLGX-ASRL[board]::5::INTFC` for COM5: the port number alone, not `COM5` |
| Ethernet | any | `PRLGX-TCPIP[board]::<host>[::port]::INTFC`, port 1234 by default |

For example `PRLGX-ASRL::/dev/cu.usbserial-PX12345::INTFC` with the instrument at `GPIB0::24::INSTR`. A value that does not match `PRLGX-ASRL…::INTFC` or `PRLGX-TCPIP…::INTFC` is rejected when the setting is saved, and nothing else is ever opened as an interface: a scan or identify that names, say, `ASRL3::INSTR` as the interface is refused without touching that port.

- It needs the **pyvisa-py** backend. Under a vendor library the setting is ignored and a warning is logged, because NI-VISA has no such resource class.
- If the interface cannot be opened, the error names it (`Could not open GPIB interface PRLGX-ASRL…`) instead of a later "nothing answers". A scan or identify through the API answers 503 with that text.
- It is not opened under `--simulate`.
- Clearing the setting releases the adapter's port; the interface is otherwise held for as long as the program runs.

### Current limitation: a run does not connect through it yet

The interface opens, and `--check-visa bus`, the desktop app's scan and `GET /instruments/resources` report that it opened. **Connecting to the instrument through it fails.** Before opening an address, `VisaInstrument.connect` (`resistamet_gui/instrument.py`) requires the address to appear in `list_resources()` and otherwise fails with

```
Nothing answers at GPIB0::24::INSTR. ResistaMet cannot yet find an instrument behind a Prologix-style adapter.
```

pyvisa-py cannot enumerate the instruments behind a Prologix adapter (its listing for them is empty), so the address is never in the list and every run, identify and connection test is refused. A strict expected-failure test, `test_a_keithley_connects_through_a_prologix_interface` in `tests/test_visa_backend.py`, holds the place and will start failing the moment the check is relaxed.

Also open: everything about this route has been tested against a scripted stand-in on a socket, never against a real Prologix or AR488 adapter; and on these sessions pyvisa-py rejects the read-termination setting ResistaMet applies at connect, so PyVISA's default terminations stay in force. Whether a Keithley accepts that has not been checked.

## Other routes pyvisa-py provides

A Keithley over RS-232 (`ASRL/dev/cu.…::INSTR`, `ASRL5::INSTR`) or a 2450 over Ethernet (`TCPIP::<host>::INSTR`) needs only the pyvisa-py backend and the address. Neither was bench-checked in this round of work.

**Find instruments** lists what is plugged into the computer. It does not search the network: type the address of an instrument on Ethernet. A Mac asks once whether ResistaMet may reach devices on the local network when it opens such an address, and at no other time.
