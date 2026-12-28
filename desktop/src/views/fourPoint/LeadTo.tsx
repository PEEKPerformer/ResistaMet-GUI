// What a line says is missing, pressed to go to its field.

import { goToField } from "../../ui";
import styles from "./fourPoint.module.css";

export function LeadTo({ field, children }: { field: string; children: string }) {
  return (
    <button type="button" className={styles.leadTo} onClick={() => goToField(field)}>
      {children}
    </button>
  );
}
