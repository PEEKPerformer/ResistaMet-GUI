// A labelled engineering number: "1.000 mA", typed as 1, 1m, 1 mA or 1e-3.
// What typed text means and when it is refused is EngineeringInput's.

import type { ComponentProps } from "react";
import { EngineeringInput } from "../../components/ui/EngineeringInput";
import { Well } from "./Field";
import styles from "./NumberField.module.css";

export interface NumberFieldProps extends ComponentProps<typeof EngineeringInput> {
  label: string;
  /** How many figures it is wide. */
  figures?: number | undefined;
}

export function NumberField({ figures = 5, ...input }: NumberFieldProps) {
  return (
    <Well label={input.label} figures={figures} className={styles.number}>
      <EngineeringInput {...input} />
    </Well>
  );
}
