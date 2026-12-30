---
title: "Install ResistaMet for the Keithley 2400 on Windows or Mac"
description: "Download and install ResistaMet for a Keithley 2400-series SourceMeter: Windows 10 and 11, Macs with Apple silicon, and the NI drivers for GPIB."
search:
  boost: 4
---

# Install ResistaMet

Download the file for your computer from the [releases page](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/latest), under **Assets**. You need no Python.

| You have | File |
|---|---|
| Windows 10 or 11 | `ResistaMet_2.0.0_x64-setup.exe` |
| A Mac with Apple silicon (M1 or later) | `ResistaMet_2.0.0_aarch64.dmg` |
| A Mac with an Intel processor, or Linux | No app. [Run it from the source](#from-the-source) |

<!-- Linux: a row above, a section after Mac and a line under the driver come from the branch v2-linux. -->

The files are not signed with a certificate that Windows or Apple knows, so both stop you once.

## Windows

1. Open the file. Windows says **Windows protected your PC**. Press **More info**, then **Run anyway**.
2. Follow the installer. It needs no administrator.
3. Install [the driver](#the-driver-for-the-instrument) if you have an instrument.
4. Start **ResistaMet** from the Start menu. The first start can take more than a minute, because Windows checks the new files. If it says **The measurement backend did not start** (the part that measures), press **Try again**.

**No Run anyway?** An administrator manages this PC and has to allow the program. For administrators there is `ResistaMet_2.0.0_x64_en-US.msi`, which installs for all users. Do not use it on a PC that has had the other installer.

If Microsoft's WebView2 is missing, the installer downloads it from the internet.

## Mac

1. Open the file and drag **ResistaMet** to **Applications**.
2. Open ResistaMet. macOS refuses. Press **Done**, not *Move to Trash*.
3. Open **System Settings ▸ Privacy & Security**, scroll to **Security** and press **Open Anyway**. The button is there for about an hour.
4. Confirm with your password.

macOS asks again after each update. [Apple describes the steps too](https://support.apple.com/102445).

<a id="the-driver-for-the-instrument"></a>

## The driver for the instrument: NI-VISA and NI-488.2

**Windows, NI GPIB adapter:** install [NI-VISA](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html) and [NI-488.2](https://www.ni.com/en/support/downloads/drivers/download.ni-488-2.html), then restart the PC. NI's installers need an administrator.

**Mac, NI GPIB-USB-HS:** install nothing, the app has its own driver. If NI-VISA is on the Mac all the same, set **Settings ▸ Instrument ▸ More ▸ VISA** to **pyvisa-py**.

**On the instrument:** **MENU ▸ COMMUNICATION ▸ GPIB**. The address from the factory is 24. A 2450 needs its [SCPI 2400 command set](troubleshooting.md#what-a-failed-connection-says).

RS-232, Ethernet and other adapters: see [Adapters and drivers](gpib.md).

## Update

Stop the measurement, then run the new installer over the old version. Settings and data stay. Do not update in the middle of a series that you want to compare.

[Version 1](from-version-1.md) can stay installed beside version 2.

## Remove

**Windows:** Settings ▸ Apps ▸ ResistaMet ▸ Uninstall. **Delete the application data** also deletes settings and operators. **Mac:** drag the app to the Trash. Your [data files](desktop.md#where-things-are) stay on both.

## Check a download

Compare the file's SHA-256 sum with its line in `SHA256SUMS.txt` on the releases page. In the folder of the file:

```powershell
Get-FileHash .\ResistaMet_2.0.0_x64-setup.exe      # Windows, PowerShell
```

```bash
shasum -a 256 ResistaMet_2.0.0_aarch64.dmg         # Mac, Terminal
```

## From the source

The measuring part without the window, for [scripts](api.md). Python 3.10 or later:

```bash
git clone https://github.com/PEEKPerformer/ResistaMet-GUI.git
cd ResistaMet-GUI
python -m venv .venv
.venv/bin/pip install -e ".[usb,hdf5]"     # Windows: .venv\Scripts\pip
```

`usb` is the driver for NI adapters on a Mac or Linux and needs libusb. The window: [`desktop/README.md`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/desktop/README.md).
