// What stands under More in a settings strip: what is changed less often, in
// groups, and how far it all is from where it started.

import type { ReactNode } from "react";
import { Key } from "../../ui";
import { startedFrom } from "./SettingField";
import type { ModeSettings } from "./useModeSettings";
import styles from "./More.module.css";

export function More({ locked = false, children }: { locked?: boolean; children: ReactNode }) {
  return (
    <fieldset className={styles.more} disabled={locked}>
      {children}
    </fieldset>
  );
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={title} className={styles.group}>
      <h3>{title}</h3>
      <div>{children}</div>
    </div>
  );
}

export const Changed = ({ children }: { children: ReactNode }) => <div className={styles.changed}>{children}</div>;

/** While anything is not as it started. */
export const WayBack = ({ run }: { run: Pick<ModeSettings, "changed" | "reset" | "test"> }) =>
  run.changed === 0 ? null : (
    <Key size="small" onClick={run.reset}>
      Back to the {startedFrom(run)}
    </Key>
  );
