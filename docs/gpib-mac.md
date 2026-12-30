---
title: "NI GPIB-USB-HS on an Apple silicon Mac, without NI-488.2"
description: "NI's last GPIB driver for the Mac is for macOS 11 and 12 on Intel. How to use a GPIB-USB-HS on a newer Mac, with a Keithley 2400 or from Python, free."
---

# NI GPIB-USB-HS on an Apple silicon Mac

**NI has no driver for it.** Its last one, [NI-488.2 21.5.1](https://www.ni.com/pdf/manuals/ni-488.2-macos-21.5.1.html), is for macOS 11 and 12, and [not supported on Apple silicon](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA0VU00000055n30AA&l=en-US). Newer versions of [NI-VISA for macOS](https://www.ni.com/pdf/manuals/ni-visa-macos-2023-q3.html) do not support GPIB. They still open, and list serial ports, but never a GPIB instrument.

ResistaMet has a driver of its own. It is free (MIT license), runs as an ordinary program without a kernel extension, and needs nothing from NI.

## With a Keithley 2400 or 2420

[Install the app](installation.md#mac), plug the adapter in, press **Connect**. If NI-VISA is on the Mac all the same, set **Settings ▸ Instrument ▸ More ▸ VISA** to **pyvisa-py** first.

The app needs a Mac with Apple silicon. For an Intel Mac there is only [the source](installation.md#from-the-source), not tried there.

## With another instrument, from Python

With Python 3.10 or later; Apple's own is older, Homebrew's is not.

```bash
brew install libusb python
python3 -m venv gpib && source gpib/bin/activate
pip install "resistamet-gui[usb] @ git+https://github.com/PEEKPerformer/ResistaMet-GUI"
```

```python
import pyvisa
from resistamet_gui import gpib_usb

gpib_usb.install()                     # once, before the first resource
rm = pyvisa.ResourceManager("@py")
print(rm.list_resources())             # asks all 31 addresses on the bus

instrument = rm.open_resource("GPIB0::24::INSTR")
print(instrument.query("*IDN?"))
```

No `GPIB0::…` in the list? `gpib_usb.available()` is `False` when libusb or pyusb is missing, and `gpib_usb.find_adapters()` is empty when the Mac does not see the adapter.

The driver has talked to a Keithley 2400 and a 2420, and to nothing else so far.

## Which adapters

| Adapter | |
|---|---|
| **NI GPIB-USB-HS** | Two of them, on a Mac with Apple silicon |
| NI GPIB-USB-HS+, NI GPIB-USB-B, Keithley KUSB-488A, Measurement Computing USB-488 | The driver knows them. **Never tried** |
| Prologix, AR488 | They need no driver on a Mac. ResistaMet [cannot use an instrument behind one yet](gpib.md#current-limitation-a-run-does-not-connect-through-it-yet) |

## What to know

- **If the adapter hangs or comes out, an output that was on stays on.** Turn it off at the front panel. Then unplug the adapter and plug it in again.
- **A timeout of 5 s can take 20 s.** [The adapter's own clock](error-codes.md#timeouts).
- NI-VISA Configuration may list the adapter as `USB0::…::RAW`. It never lists the instrument behind it.

More under [GPIB adapters and drivers](gpib.md#ni-gpib-usb-hs-on-macos-and-linux). What has run, command by command, is in [the driver's README](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/resistamet_gui/gpib_usb/README.md).

## Other drivers

We have tried none of these.

| | License | |
|---|---|---|
| [ugpibd](https://github.com/berg/ugpibd) | GPL-3.0 | A program in Rust that runs in the background |
| [ni-gpib-usb-hs](https://github.com/embeddedci-com/ni-gpib-usb-hs) | GPL-2.0 | Python |
| [GPIB-MacARM](https://github.com/terenceyjh/GPIB-MacARM) | GPL-2.0 | Python |
| [Open GPIB for macOS](https://github.com/thiago4455/darwin-gpib) | MIT | Built on Apple's DriverKit, with a C interface. By its README for macOS 15.4 or later, and tested with a KUSB-488B only |
