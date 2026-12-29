// The question for a profile in which the size the factor is for and the size
// spots are placed on are not the same.

import { sizeWords, type TwoSizes as Sizes } from "../../lib/map/sampleSize";
import { Key, Notice } from "../../ui";
import type { FourPoint } from "./useFourPoint";

export function TwoSizes({ sizes, onSize }: { sizes: Sizes; onSize: FourPoint["onSize"] }) {
  const { corrected, outlined } = sizes;
  return (
    <Notice
      tone="attention"
      title="Which size is the film?"
      action={
        <>
          <Key onClick={() => onSize(outlined)}>{sizeWords(outlined)}</Key>
          <Key onClick={() => onSize(corrected)}>{corrected.shape === "endless" ? "No size" : sizeWords(corrected)}</Key>
        </>
      }
    >
      The profile places spots on {sizeWords(outlined)} and works out Rs for {corrected.shape === "endless" ? "an infinite sheet" : sizeWords(corrected)}.
    </Notice>
  );
}
