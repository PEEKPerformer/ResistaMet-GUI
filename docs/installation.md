---
title: "Install ResistaMet for the Keithley 2400 on Windows or Mac"
description: "Download and install ResistaMet for a Keithley 2400-series SourceMeter: Windows 10 and 11, Macs with Apple silicon, and the NI drivers for GPIB."
---

# Installation

ResistaMet 2 is a desktop app for Windows and for Macs with Apple silicon. It needs no Python. To try it without an instrument, install the app only: it has a [simulated instrument](quickstart.md#without-an-instrument).

| You have | Do this |
|---|---|
| A Windows PC | [Install the app](#windows), then [NI-VISA](#the-driver-for-the-instrument) if the instrument is connected by GPIB |
| A Mac with Apple silicon | [Install the app](#mac) |
| A Mac with an Intel processor, or Linux | There is no app to download. [Run it from the source](#from-the-source) |
| Version 1 on this PC | Install the app beside it, then read [Coming from version 1](from-version-1.md) |

All downloads are on the [releases page](https://github.com/PEEKPerformer/ResistaMet-GUI/releases/latest), under **Assets**:

| File | For |
|---|---|
| `ResistaMet_2.0.0_x64-setup.exe` | Windows. **Take this one** |
| `ResistaMet_2.0.0_x64_en-US.msi` | Windows PCs that an IT department manages. It installs for all users and needs an administrator. Not for a PC that has had the other installer: there it does not go to Program Files |
| `ResistaMet_2.0.0_aarch64.dmg` | Macs with Apple silicon (M1 and later) |
| `SHA256SUMS.txt` | To [check a download](#check-a-download) |

The installers are not signed with a certificate that Windows or Apple knows. Both systems therefore stop you once. What you will see, and what to press, is below.

## Windows

1. Download `ResistaMet_2.0.0_x64-setup.exe` and open it.
2. Windows shows a blue window, **Windows protected your PC**. Press **More info**. It then says *Unknown publisher*. Press **Run anyway**.

    If there is no **Run anyway**, the PC is managed and its administrator has to allow the program. To be sure that you have the file we published, [check it](#check-a-download) first.

3. Follow the installer. It installs for your Windows account only and needs no administrator. The program goes to `C:\Users\<you>\AppData\Local\ResistaMet`.
4. Start **ResistaMet** from the Start menu.

**The first start is slow.** On an older lab PC it took more than a minute (68 s measured), while Windows checks the new files. The window says **Starting the measurement backend** and counts the seconds. Later starts take a few seconds. If it says **The measurement backend did not start**, press **Try again**.

The app shows its window with Microsoft's WebView2, which Windows 11 and an up-to-date Windows 10 have. If it is missing, the installer downloads it and needs the internet for that.

## Mac

1. Download `ResistaMet_2.0.0_aarch64.dmg`, open it and drag **ResistaMet** to **Applications**.
2. Open ResistaMet. macOS says that it was not opened, because Apple could not check it for malware. Press **Done**, not *Move to Trash*.
3. Open **System Settings ▸ Privacy & Security** and scroll down to **Security**. It says that ResistaMet was blocked. Press **Open Anyway**. The button is there for about an hour after step 2.
4. macOS asks once more and wants your password. Confirm it.

After that the app opens like any other. An update is a new app to macOS: it asks again. Apple describes the same steps under [Safely open apps on your Mac](https://support.apple.com/102445).

The app is signed, but not in the name of a developer whom Apple knows, and Apple has not checked it. The signature shows only that nothing in the app was changed after it was built.

## The driver for the instrument

The app talks to the instrument through a VISA library.

**Windows, NI GPIB adapter.** Install two things from NI, then restart the PC:

- [NI-VISA](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html)
- [NI-488.2](https://www.ni.com/en/support/downloads/drivers/download.ni-488-2.html), the driver of the GPIB adapter

The lab where ResistaMet is made works this way.

**Mac, NI GPIB-USB-HS.** Install nothing. NI has no driver for current versions of macOS, so the app brings its own. If NI-VISA is installed on the Mac all the same, set **Settings ▸ Instrument ▸ More ▸ VISA** to **pyvisa-py**.

**Other connections** (RS-232, a 2450 by Ethernet, Prologix adapters) have not been tried with version 2, and an instrument behind a Prologix adapter cannot be used yet. See [VISA backends and GPIB adapters](gpib.md).

On the instrument, the interface has to be set to GPIB: **MENU ▸ COMMUNICATION ▸ GPIB**. The address from the factory is 24. A 2450 has to be set to its [SCPI 2400 command set](troubleshooting.md#what-a-failed-connection-says).

[What has been tested](tested.md) says which models, measurements and systems have been tried on a real instrument.

## Check a download

`SHA256SUMS.txt` on the release page has one line for each file: its SHA-256 sum and its name. If the sum of your file is the same, the download is whole and is the file we published.

=== "Windows"

    Open PowerShell and type:

    ```powershell
    cd ~\Downloads
    Get-FileHash .\ResistaMet_2.0.0_x64-setup.exe
    ```

    Compare the `Hash` with the line in `SHA256SUMS.txt`. Capital and small letters are the same.

=== "Mac"

    Open Terminal, with `SHA256SUMS.txt` in the same folder, and type:

    ```bash
    cd ~/Downloads
    shasum -a 256 -c SHA256SUMS.txt --ignore-missing
    ```

    It answers `ResistaMet_2.0.0_aarch64.dmg: OK`.

## Update

Download the new installer and run it over the old version. Stop a measurement first. Settings and data stay. The first start after an update is slow again.

Each data file says which version wrote it, and **Settings ▸ About** which one is installed. For a series of samples that will be compared, do not update in the middle.

## Remove

**Windows:** Settings ▸ Apps ▸ ResistaMet ▸ Uninstall. The box **Delete the application data** also deletes the settings and the operators. Leave it empty to keep them. The files in the [data folder](desktop.md#the-data-folder) stay either way.

**Mac:** drag the app from **Applications** to the Trash. Settings, data and logs [stay where they are](desktop.md#where-things-are).

## From the source

For work on the program itself, for scripts, and for systems without an app.

### The backend alone

The Python package is the part that measures. It has no window. It gives two commands: [`resistamet-api`](api.md), which a script can drive over HTTP, and [`resistamet-mcp`](mcp.md) for AI agents. Python 3.10 or later:

```bash
git clone https://github.com/PEEKPerformer/ResistaMet-GUI.git
cd ResistaMet-GUI
python -m venv .venv
.venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
.venv/bin/resistamet-api --simulate --config config.json --no-watchdog
```

| Extra | Adds |
|---|---|
| `pip install -e ".[hdf5]"` | Files in HDF5 format |
| `pip install -e ".[usb]"` | NI GPIB-USB adapters on a Mac or Linux. Needs libusb as well (`brew install libusb`, or your distribution's `libusb-1.0`) |
| `pip install -e ".[mcp]"` | The server for AI agents |
| `pip install -e ".[dev]"` | What the tests need |

The package is not on PyPI.

### The app

You also need Node 22.12 or later and Rust (stable, from <https://rustup.rs>). With the backend installed in `.venv` as above:

```bash
cd desktop
npm install
RESISTAMET_SIMULATE=1 npm run tauri dev      # without the variable: the real instrument
```

[`desktop/README.md`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/desktop/README.md) has the rest: the parts of the app, its tests, building an installer. On Linux only the backend is used; the window has not been built there.

A checkout keeps `config.json` and `measurement_data/` in the folder of the repository, not where the installed app has them.
