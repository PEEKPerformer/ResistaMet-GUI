<h1 align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png"><img src="docs/logo.png" alt="" width="42" align="top"></picture> ResistaMet</h1>

<p align="center">
  <b>Measure resistance, I-V curves and sheet resistance with a Keithley 2400 or 2420.</b><br>
  Four-point probe and van der Pauw included. Free, for Windows, Mac and Linux, no programming.
</p>

<p align="center">
  <a href="https://github.com/PEEKPerformer/ResistaMet-GUI/releases/download/v2.0.1/ResistaMet_2.0.1_x64-setup.exe"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_windows_dark.png"><img src="docs/screenshots/readme_windows.png" alt="Download for Windows 10 or 11" width="250"></picture></a>
  <a href="https://github.com/PEEKPerformer/ResistaMet-GUI/releases/download/v2.0.1/ResistaMet_2.0.1_aarch64.dmg"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_mac_dark.png"><img src="docs/screenshots/readme_mac.png" alt="Download for Mac with Apple silicon" width="250"></picture></a>
  <a href="https://github.com/PEEKPerformer/ResistaMet-GUI/releases/download/v2.0.1/resistamet_2.0.1_amd64.deb"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_linux_dark.png"><img src="docs/screenshots/readme_linux.png" alt="Download for Ubuntu or Debian Linux" width="250"></picture></a>
  <br><sub>Fedora, Arch, openSUSE: <a href="https://github.com/PEEKPerformer/ResistaMet-GUI/releases/download/v2.0.1/resistamet_2.0.1_amd64.AppImage">the AppImage</a></sub>
</p>

<p align="center">
  <a href="https://bfer.land/ResistaMet-GUI/quickstart/">Quick start</a> ·
  <a href="https://bfer.land/ResistaMet-GUI/">Documentation</a> ·
  <a href="https://github.com/PEEKPerformer/ResistaMet-GUI/issues">Questions</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="docs/screenshots/readme_four_point_dark.png">
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/screenshots/readme_four_point.png">
    <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/screenshots/readme_four_point_dark_phone.gif">
    <source media="(max-width: 600px)" srcset="docs/screenshots/readme_four_point_phone.gif">
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_four_point_dark.gif">
    <img src="docs/screenshots/readme_four_point.gif" alt="Five spots on a wafer, measured one after the other with a four-point probe. The app draws the current in the film, colors each spot by its value, and gives the mean sheet resistance with its uncertainty: 364.6 ± 2.5 ohms per square.">
  </picture>
  <br><sub>A four-point measurement with ASTM F84 corrections. All pictures: simulated instrument.</sub>
</p>

<p align="center">
  <a href="docs/screenshots/resistance_running.png"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_resistance_dark.png"><img src="docs/screenshots/readme_resistance.png" alt="A resistance that rises over time, with its mean, scatter and drift" width="270"></picture></a>
  <a href="docs/screenshots/sweep_result.png"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_sweep_dark.png"><img src="docs/screenshots/readme_sweep.png" alt="An I-V sweep from -1 to 1 V and back" width="270"></picture></a>
  <a href="docs/screenshots/van_der_pauw_wiring.png"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/readme_van_der_pauw_dark.png"><img src="docs/screenshots/readme_van_der_pauw.png" alt="A square film with four contacts, and which lead goes to which" width="270"></picture></a>
</p>

It also sources a constant voltage or current. Each run, and each spot on a film, is one CSV file with the settings it was measured with.

## What you need

- **A Keithley 2400 or 2420.** The [other 2400 models](https://bfer.land/ResistaMet-GUI/tested/) are not tested yet.
- **An NI GPIB-USB-HS adapter.** Nothing to install for it: the app has its own driver, on Windows too. [With NI's driver on the PC](https://bfer.land/ResistaMet-GUI/installation/#the-driver-for-the-instrument) it uses that.

No instrument at hand? The app can [simulate one](https://bfer.land/ResistaMet-GUI/quickstart/#without-an-instrument).

The installers are unsigned, so Windows and macOS warn you. Windows: **More info ▸ Run anyway**. Mac: **System Settings ▸ Privacy & Security ▸ Open Anyway**. [Step by step](https://bfer.land/ResistaMet-GUI/installation/)

## Can you trust it?

Every kind of measurement ran on a real 2400 and 2420 with a 680 Ω resistor. Maps, and van der Pauw on a film, ran only in the simulator. The app for Linux was tested on a real 2420, with Ubuntu running inside Windows. The calculations are tested against ASTM F84 and F76. [What was tested, and what was not](https://bfer.land/ResistaMet-GUI/tested/)

## More

- **Using version 1?** It keeps working beside version 2. [What changed](https://bfer.land/ResistaMet-GUI/from-version-1/), and [which old data to correct](https://bfer.land/ResistaMet-GUI/old-data/)
- **Writing scripts?** [Control it from Python](https://bfer.land/ResistaMet-GUI/api/), or [work on the app itself](CONTRIBUTING.md).
- **Publishing?** [Please cite it](https://bfer.land/ResistaMet-GUI/citation/): [doi.org/10.5281/zenodo.19919751](https://doi.org/10.5281/zenodo.19919751)

<sub>**Version:** 2.0.1 · [MIT license](LICENSE.md) · Made by Brenden Ferland at the Institute of Materials Science, University of Connecticut</sub>
