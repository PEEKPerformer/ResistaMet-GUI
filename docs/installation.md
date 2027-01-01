---
title: "Install ResistaMet for the Keithley 2400: Windows, Mac, Linux"
description: "Download and install ResistaMet for a Keithley 2400-series SourceMeter: Windows 10 and 11, Macs with Apple silicon, Linux, and the GPIB drivers."
search:
  boost: 4.4
---

# Install ResistaMet

Download the file for your computer from the [releases page](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/latest), under **Assets**. You need no Python.

<div data-search-exclude markdown>

| You have | File |
|---|---|
| Windows 10 or 11 | `ResistaMet_2.0.1_x64-setup.exe` |
| A Mac with Apple silicon (M1 or later) | `ResistaMet_2.0.1_aarch64.dmg` |
| Ubuntu 22.04 or later, Debian 12 or later | `resistamet_2.0.1_amd64.deb` |
| Another Linux on a PC | `resistamet_2.0.1_amd64.AppImage` |
| A Mac with an Intel processor | No app. [Run it from the source](#from-the-source) |

</div>

The files are not signed with a certificate that Windows or Apple knows, so both stop you once. Linux does not.

## Windows

1. Open the file. Windows says **Windows protected your PC**. Press **More info**, then **Run anyway**.
2. Follow the installer. It needs no administrator.
3. Install [the driver](#the-driver-for-the-instrument) if you have an instrument.
4. Start **ResistaMet** from the Start menu. The first start can take more than a minute, because Windows checks the new files. If it says **The measurement backend did not start** (the part that measures), press **Try again**.

**No Run anyway?** An administrator manages this PC and has to allow the program. There is also [an installer for administrators](#for-all-users-of-a-windows-pc).

**Windows 11 says that Smart App Control blocked the app?** It lets no unsigned program through, and ResistaMet is not signed. There is no exception for a single program, only switching Smart App Control off for the whole PC, under **Windows Security ▸ App & browser control**. Windows is less protected then. Or use another PC.

If Microsoft's WebView2 is missing, the installer downloads it from the internet.

### For all users of a Windows PC

`ResistaMet_2.0.1_x64_en-US.msi` installs into `C:\Program Files\ResistaMet`, where only an administrator can change the app. Take it for a PC that several people use.

**If the usual installer was there before,** remove that app first. Version 2.0.1 and older leave their folder in the registry, and the `.msi` would go there again. Type this once in PowerShell, as the person who had installed it:

```powershell
reg delete HKCU\Software\uconn\ResistaMet /f
```

## Mac

1. Open the file and drag **ResistaMet** to **Applications**.
2. Open ResistaMet. macOS refuses. Press **Done**, not *Move to Trash*.
3. Open **System Settings ▸ Privacy & Security**, scroll to **Security** and press **Open Anyway**. The button is there for about an hour.
4. Confirm with your password.

macOS asks again after each update. [Apple describes the steps too](https://support.apple.com/102445).

## Linux

**Ubuntu, Debian and their relatives.** In the folder of the file, type this, then start the app from the menu:

```bash
sudo apt install ./resistamet_2.0.1_amd64.deb
```

**Other distributions.** The AppImage is the whole app in one file. Allow it to run, then open it:

```bash
chmod +x resistamet_2.0.1_amd64.AppImage
./resistamet_2.0.1_amd64.AppImage
```

### The GPIB adapter with the AppImage

Linux keeps the adapter to itself until a rule allows you to use it. The `.deb` brings the rule. For the AppImage, type these two lines once, then unplug the adapter and plug it back in:

```bash
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="3923", ATTR{idProduct}=="709b|7618|702a|702b|725c|725d", MODE="0660", GROUP="plugdev", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/60-ni-gpib-usb.rules
sudo udevadm control --reload
```

<a id="the-driver-for-the-instrument"></a>

## The driver for the instrument: NI-VISA and NI-488.2

**Windows, NI GPIB-USB-HS:** nothing to install either, if no other program needs the adapter: press **Use this adapter** in **Settings ▸ Instrument**. [What that does](gpib.md#windows-without-nis-software)

**Windows, with LabVIEW or KickStart on the PC, or another NI adapter:** install [NI-VISA](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html) and [NI-488.2](https://www.ni.com/en/support/downloads/drivers/download.ni-488-2.html), then restart the PC. NI's installers need an administrator.

**Mac, NI GPIB-USB-HS:** install nothing, the app has its own driver. If NI-VISA is on the Mac all the same, set **Settings ▸ Instrument ▸ More ▸ VISA** to **pyvisa-py**.

**Linux, NI GPIB-USB-HS:** install nothing, the app has its own driver. The AppImage needs [two lines](#the-gpib-adapter-with-the-appimage) once.

**On the instrument:** **MENU ▸ COMMUNICATION ▸ GPIB**. The address from the factory is 24. A 2450 needs its [SCPI 2400 command set](troubleshooting.md#what-a-failed-connection-says).

RS-232, Ethernet and other adapters: see [Adapters and drivers](gpib.md).

## Update

Stop the measurement, then run the new installer over the old version. An AppImage: put the new file in the place of the old one. Settings and data stay. Do not update in the middle of a series that you want to compare.

[Version 1](from-version-1.md) can stay installed beside version 2.

## Remove

**Windows:** Settings ▸ Apps ▸ ResistaMet ▸ Uninstall. **Delete the application data** also deletes settings and operators. **Mac:** drag the app to the Trash. **Linux:** `sudo apt remove resistamet`, or delete the AppImage. Your [data files](desktop.md#where-things-are) stay.

## Check a download

Compare the file's SHA-256 sum with its line in `SHA256SUMS.txt` on the releases page. In the folder of the file:

```powershell
Get-FileHash .\ResistaMet_2.0.1_x64-setup.exe      # Windows, PowerShell
```

```bash
shasum -a 256 ResistaMet_2.0.1_aarch64.dmg         # Mac, Terminal
sha256sum resistamet_2.0.1_amd64.deb               # Linux
```

## From the source

The measuring part without the window, for [scripts](api.md). Python 3.10 or later:

```bash
git clone https://github.com/PEEKPerformer/ResistaMet-GUI.git
cd ResistaMet-GUI
python -m venv .venv
.venv/bin/pip install -e ".[usb,hdf5]"     # Windows: .venv\Scripts\pip
```

`usb` is the driver for NI adapters on a Mac or Linux and needs libusb, on Linux also [the rule above](#the-gpib-adapter-with-the-appimage). The window: [`desktop/README.md`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/desktop/README.md).
