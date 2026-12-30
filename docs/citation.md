---
title: "How to cite ResistaMet"
description: "Citation, DOI and BibTeX for ResistaMet, a sentence for the methods section, and published work that used it."
---

# How to cite ResistaMet

```
Ferland, B. (2026). ResistaMet GUI: An Open-Source Electrical Measurement Suite
for Keithley 2400-family Sourcemeters [Software]. Zenodo. https://doi.org/10.5281/zenodo.19919751
```

**Settings ▸ About** has it ready to copy. This DOI stands for all versions and leads to the newest.

## In the methods section

Name the version you measured with, because results can differ between versions. It is in every data file as `software_version`. For example:

> Sheet resistance was measured with a Keithley 2420 and ResistaMet 2.0.0 (four-point probe, ASTM F84 correction for the sample diameter, current 100 µA in both directions, 20 readings per spot).

How to write the ± is under [What the ± means](uncertainty.md). Each version also has a DOI of its own: open the [Zenodo record](https://doi.org/10.5281/zenodo.19919751) and choose it under **Versions**.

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

[`CITATION.cff`](https://github.com/PEEKPerformer/ResistaMet-GUI/blob/main/CITATION.cff) has the same for programs.

## Published work that used it

- **Bandara, Liu, Ferland, Mahmoudi, Adamson.** *Moisture-driven electric power generation using graphene-based hydrogels for sustained power output and self-powered sensing.* J. Mater. Chem. A **14**(26), 16724–16734 (2026). [10.1039/D5TA09936F](https://doi.org/10.1039/D5TA09936F). The current was recorded with an early version, which the paper describes as PyVISA in Python.
- **Ferland, Adamson.** *Interfacial Self-Assembly of Graphene Networks at 1 vol% Enables Piezoresistive and Electrothermal Silicone Foams.* ChemRxiv preprint (2026). [10.26434/chemrxiv-2026-vsz4h](https://doi.org/10.26434/chemrxiv-2026-vsz4h). Resistance under strain, and de-icing at a set voltage.
- The **Sun group** at the UConn Institute of Materials Science uses it for four-point measurements. No paper yet.

Is yours missing? [Tell us](https://github.com/PEEKPerformer/ResistaMet-GUI/issues).
