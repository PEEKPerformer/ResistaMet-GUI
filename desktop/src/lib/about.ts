// What the About page says that no program can work out for itself. The same
// words stand in CITATION.cff and LICENSE.md, and about.test.ts compares them.

export const TITLE = "ResistaMet GUI: An Open-Source Electrical Measurement Suite for Keithley 2400-family Sourcemeters";
export const AUTHOR = "Ferland, B.";
export const DOI = "10.5281/zenodo.19919751";
export const REPOSITORY = "https://github.com/PEEKPerformer/ResistaMet-GUI";
export const LICENCE = "MIT License";
export const COPYRIGHT = "Copyright (c) 2025 Brenden Ferland";
export const TYPEFACE = "Sofia Sans Semi Condensed, SIL Open Font License 1.1";

export const citation = (version: string): string => `${AUTHOR} ${TITLE}, version ${version}. https://doi.org/${DOI}`;

/** "701e7e00, changed since": enough of the commit to find it by. */
export function buildText({ commit, dirty }: { commit: string; dirty: boolean | null }): string {
  if (commit === "unknown") return "not known";
  return `${commit.slice(0, 8)}${dirty ? ", changed since" : ""}`;
}
