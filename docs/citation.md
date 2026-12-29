---
title: "How to cite ResistaMet"
description: "Citation, DOI and BibTeX for ResistaMet, and published work that used it."
---

# Citation

If you use ResistaMet in your research, please cite it. **Settings ▸ About** has the citation ready to copy.

## The program

```
Ferland, B. (2026). ResistaMet GUI: An Open-Source Electrical Measurement Suite
for Keithley 2400-family Sourcemeters [Software]. Zenodo. https://doi.org/10.5281/zenodo.19919751
```

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.19919751.svg)](https://doi.org/10.5281/zenodo.19919751)

This DOI stands for all versions and leads to the newest one.

## The exact version

Results can differ between versions ([an example](from-version-1.md#what-is-measured-differently)), so name the one you measured with. It is in every data file as `software_version`, and in **Settings ▸ About**. Each release has a DOI of its own: open the [Zenodo record](https://doi.org/10.5281/zenodo.19919751) and choose it under **Versions**.

In a methods section, for example: *Sheet resistance was measured with a Keithley 2420 and ResistaMet 2.0.0 (four-point probe, ASTM F84 correction for the sample diameter, current 100 µA in both directions, 20 readings per spot).*

## BibTeX

```bibtex
@software{ferland_resistamet_gui,
  author    = {Ferland, Brenden},
  title     = {{ResistaMet GUI: An Open-Source Electrical Measurement Suite
               for Keithley 2400-family Sourcemeters}},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.19919751},
  url       = {https://doi.org/10.5281/zenodo.19919751}
}
```

[`CITATION.cff`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/CITATION.cff) has the same for programs; GitHub makes **Cite this repository** from it.

## Published work that used ResistaMet

**Bandara, Liu, Ferland, Mahmoudi, Adamson.** *Moisture-driven electric power generation using graphene-based hydrogels for sustained power output and self-powered sensing.* *Journal of Materials Chemistry A* **14**(26), 16724–16734 (2026). [DOI: 10.1039/D5TA09936F](https://doi.org/10.1039/D5TA09936F).

> The current was recorded with an early version of ResistaMet, which the paper describes as PyVISA in Python.

**Ferland & Adamson.** *Interfacial Self-Assembly of Graphene Networks at 1 vol% Enables Piezoresistive and Electrothermal Silicone Foams.* ChemRxiv preprint (2026). [DOI: 10.26434/chemrxiv-2026-vsz4h](https://doi.org/10.26434/chemrxiv-2026-vsz4h).

> Piezoresistive characterization (resistance mode) and voltage-controlled de-icing.

**Sun group, UConn Institute of Materials Science.** Adopted for four-point-probe measurements (no published work cited yet — please reach out if you'd like to be added).

If you publish work using ResistaMet GUI, please open an [issue](https://github.com/PEEKPerformer/ResistaMet-GUI/issues) or PR to add your paper here.
