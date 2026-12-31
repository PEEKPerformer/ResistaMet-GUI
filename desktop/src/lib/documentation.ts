// The documentation, and the headings of it that a screen points to. The shell
// opens the same site (src-tauri/src/documentation.rs), and mkdocs.yml has its
// address; documentation.test.ts compares the three.

export const DOCUMENTATION = "https://bfer.land/ResistaMet-GUI/";

/** tests/test_docs_links.py checks that these headings are there. */
export const HELP = {
  outputLeftOn: "troubleshooting/#the-output-may-still-be-on",
  notReached: "troubleshooting/#what-a-failed-connection-says",
  adapterDriver: "gpib/#windows-without-nis-software",
} as const;
