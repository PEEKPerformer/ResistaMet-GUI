// Which theme is showing: the one chosen, or the system's for as long as it
// is being followed.

export type DarkQuery = Pick<MediaQueryList, "matches"> & {
  addEventListener(type: "change", listener: () => void): void;
  removeEventListener(type: "change", listener: () => void): void;
};

/** Show the theme now and whenever it changes. Returns how to stop. */
export function followTheme(choice: "dark" | "light" | "system", system: DarkQuery, show: (theme: "dark" | "light") => void): () => void {
  if (choice !== "system") {
    show(choice);
    return () => undefined;
  }
  const update = () => show(system.matches ? "dark" : "light");
  update();
  system.addEventListener("change", update);
  return () => system.removeEventListener("change", update);
}
