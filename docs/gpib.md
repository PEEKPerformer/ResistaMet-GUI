---
title: "NI GPIB-USB-HS on Linux, Mac and Windows with a Keithley 2400"
description: "Which GPIB adapter works on Linux, Mac and Windows, NI-VISA or pyvisa-py, how to ask what this PC finds, and what does not work yet. On Linux without linux-gpib."
---

# GPIB adapters and drivers for a Keithley 2400

You need this page when the [first steps](troubleshooting.md#no-instruments-are-found) did not find the instrument, or when you have another adapter than an NI GPIB-USB-HS.

| Your adapter | Windows | Mac, Linux |
|---|---|---|
| **NI GPIB-USB-HS** | The app's own driver, [at the press of a button](#windows-without-nis-software), or NI-VISA and NI-488.2 from NI | The app's own driver, with **VISA** on **pyvisa-py** |
| Another NI GPIB-USB adapter, Keithley KUSB-488A, Measurement Computing USB-488 | Its maker's driver. Not tested | The app's own driver knows them. **Never tried** |
| **Prologix, AR488** | [Does not work yet](#current-limitation-a-run-does-not-connect-through-it-yet) | The same |
| **RS-232, Ethernet** (2450) | **pyvisa-py**, and type the address. [Not tested](#rs-232-and-ethernet) | The same |

What ran on which instrument is under [What was tested](tested.md#systems).

## Which VISA to choose

**Settings ▸ Instrument ▸ More ▸ VISA** (`visa_library`), for this PC:

| Choice | In the file | What it is |
|---|---|---|
| **Automatic** | `""` | NI-VISA, or another maker's, when one is installed; otherwise pyvisa-py. On Windows also pyvisa-py when the adapter is on ResistaMet's own driver. Right on Windows |
| **NI-VISA** | `@ivi` | The library installed on this PC. It reaches what its maker's drivers reach |
| **pyvisa-py** | `@py` | Comes with ResistaMet. Serial, Ethernet, USB of the instrument itself, and NI GPIB-USB adapters through the app's own driver |

**Automatic is wrong on a Mac with NI-VISA.** NI's last GPIB driver for the Mac does not load on macOS 13 or later. NI-VISA still opens and lists serial ports, but never a GPIB instrument. Choose **pyvisa-py**.

## Diagnosing with `--check-visa`

It prints one line about this PC and exits. [How to start it](troubleshooting.md#no-instruments-are-found) in the installed app; from the source:

```bash
resistamet-api --check-visa bus
resistamet-api --check-visa bus --visa-library @py     # try a choice without storing it
```

**`bus` sends traffic to the instruments and can disturb a measurement of another program.** Without `bus` nothing touches an instrument, and `resources` is missing. For example, on a Mac without an adapter:

```json
{"requested": "@py",
 "ni_usb": {"available": true, "libusb": null, "adapters": []},
 "gpib_interface": {"configured": ""},
 "ok": true,
 "backend": {"requested": "@py", "kind": "py", "library": "pyvisa-py", "version": "0.8.1"},
 "resources": ["ASRL/dev/cu.debug-console::INSTR"]}
```

| You see | It means |
|---|---|
| `"ok": false` | No VISA library opened; `error` says why. The exit status is 1 |
| `"kind": "ivi"` | A library installed on this PC answered. `"py"` is pyvisa-py |
| `ni_usb` `"available": false` | The app's own driver cannot work. From the source, libusb or pyusb is missing |
| `"adapters": []` with the adapter plugged in | The system does not show it. Try another USB port or cable. On Windows: it is on NI's driver, or on none |
| An adapter with `"needs_firmware": true` | An older GPIB-USB-B. It cannot be used here |
| An adapter, and no `GPIB0::…` in `resources` | Nothing answered on the bus: instrument off, cable, address |
| `gpib_interface` with `opened`, `error` | Whether a Prologix-style adapter opened |
| `diagnosis` | What stands between this PC and its instrument, [in words](troubleshooting.md#what-a-failed-connection-says) |

## Windows without NI's software

Plug in the adapter and open **Settings ▸ Instrument**. When Windows has no driver for it, the app says so and offers **Use this adapter**. Windows asks once for an administrator. Nothing is downloaded, and the PC does not restart.

**On a PC that several people use, install the app for all users first**, with [the `.msi`](installation.md). The usual installer puts the app in your own folder, where any program you run can change it, and on **Yes** Windows runs a part of the app as administrator. The `.msi` puts it in `C:\Program Files\ResistaMet`, where only an administrator can change it. Not on a PC that has had the usual installer: there the `.msi` takes the old folder again, even after the app was removed.

The adapter is then on WinUSB, a driver that is part of Windows, and ResistaMet talks to it directly. **LabVIEW, NI MAX and other programs cannot use it any more.** If you need them, install NI-VISA and NI-488.2 instead. With NI's driver on the PC, the app uses that and offers nothing.

**To give the adapter back** when NI's driver is installed too: the same place, **Give it back to NI's driver**. Or in Device Manager: right-click the adapter, **Uninstall device**, then **Action ▸ Scan for hardware changes**.

With two adapters, one on each driver, **Automatic** reaches the one on ResistaMet's. For the other choose **NI-VISA**.

With NI's driver installed, a command puts the adapter on ResistaMet's all the same. Close ResistaMet and every other program that measures. Then, in PowerShell run as administrator, with your account's name in the path and the instance id that Device Manager shows under **Details**:

```powershell
& "C:\Users\YOU\AppData\Local\ResistaMet\resistamet-api\resistamet-api.exe" --adapter-driver use "USB\VID_3923&PID_709B\01234567"
```

## NI GPIB-USB-HS on macOS and Linux

*On a Mac, start with [NI GPIB-USB-HS on an Apple silicon Mac](gpib-mac.md).*

The app's own driver needs nothing from NI. The instrument has its usual address, `GPIB0::24::INSTR`. The apps for the Mac and for Linux have all they need inside. For Python:

```bash
pip install "resistamet-gui[usb] @ git+https://github.com/PEEKPerformer/ResistaMet-GUI"
brew install libusb          # Linux: the package libusb-1.0
```

On Linux a rule has to let you use the adapter. The `.deb` brings it, otherwise it is [two lines to type](installation.md#the-gpib-adapter-with-the-appimage).

- **If the cable comes out during a measurement, the output stays on.** The file is finished, but nobody can reach the instrument. Turn it off at its front panel. The next connection turns it off too.
- **Each connection asks all 31 addresses** who is there. Other instruments on the bus notice it.
- **An instrument that is silent takes about 20 s to be given up**, not the 5 s asked for. No reading is affected.
- **After a crash the adapter can be busy with the last order.** It lets go by itself, mostly within a minute, after a long sweep later. Or unplug it and plug it in again.
- With linux-gpib on the PC, its boards come first and the NI adapters are numbered after them.

What has run on which adapter, the switch to NI's own instructions and the times are in [the driver's README](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/gpib_usb/README.md). It can also be used without ResistaMet. `RESISTAMET_DISABLE_NI_USB=1` keeps it out, for a bug report.

## Prologix and AR488 adapters

### Current limitation: a run does not connect through it yet

The adapter opens, and **Find instruments** says so. **The instrument behind it cannot be used**: every connection ends with

```
Nothing answers at GPIB0::24::INSTR. ResistaMet cannot yet find an instrument behind a Prologix-style adapter.
```

ResistaMet connects only to addresses that VISA lists, and pyvisa-py lists nothing behind such an adapter. None of this has been tried with a real Prologix or AR488, only with a stand-in for one.

To try it anyway, choose **pyvisa-py** and enter the adapter under **Settings ▸ Instrument ▸ More ▸ Prologix interface** (`gpib_interface`):

| Adapter | Write |
|---|---|
| USB, Windows, COM5 | `PRLGX-ASRL::5::INTFC` |
| USB, Mac | `PRLGX-ASRL::/dev/cu.usbserial-XXXXXXXX::INTFC` |
| USB, Linux | `PRLGX-ASRL::/dev/ttyUSB0::INTFC` |
| Ethernet | `PRLGX-TCPIP::<host>::INTFC`, port 1234 |

The app keeps its port open for as long as it runs. Empty the field to let it go.

## RS-232 and Ethernet

Choose **pyvisa-py** and type the address: `ASRL5::INSTR` for COM5, `ASRL/dev/cu.…::INSTR` on a Mac, `TCPIP::<host>::INSTR` for a 2450. [Neither has been tried on an instrument.](tested.md#systems)

**Find instruments** does not search the network. A Mac asks once whether ResistaMet may reach devices on it.
