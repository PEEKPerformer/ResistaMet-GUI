// A name on one line. Where there is no room for all of it the middle goes:
// the ending is what tells wafer 12 from wafer 13.

import styles from "./Shortened.module.css";

/** `ending`: how many letters of it stay, less a word they would cut. */
export function Shortened({ children: name, ending = 10 }: { children: string; ending?: number }) {
  // Whole letters, so that none outside the basic plane is cut in two.
  const letters = [...name];
  if (letters.length < ending + 3) return <span className={styles.whole}>{name}</span>;
  const cut = Math.max(letters.length - ending, letters.indexOf(" ", letters.length - ending));
  return (
    <span className={styles.name} dir="auto">
      <span>{letters.slice(0, cut).join("")}</span>
      <span>{letters.slice(cut).join("")}</span>
    </span>
  );
}
