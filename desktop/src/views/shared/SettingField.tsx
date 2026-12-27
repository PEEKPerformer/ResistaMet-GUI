// One setting of a mode as a field of the strip: its kind and bounds come from
// the schema, its name and unit from lib/fields.ts. A value that is not the
// profile's carries a mark.

import type { ReactNode } from "react";
import { SettingField as Control } from "../../components/forms/SettingField";
import type { Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { metaOf, specOf } from "../../lib/fieldOf";
import { same, type Overrides } from "../../lib/overridesModel";
import styles from "./SettingField.module.css";

export interface Settings {
  overrides: Overrides;
  profile: Overrides | null;
  resolved: Resolved | null;
  onChange: (key: string, value: unknown) => void;
}

export function differs(settings: Pick<Settings, "overrides" | "profile">, key: string): boolean {
  return settings.profile !== null && key in settings.profile && !same(settings.overrides[key], settings.profile[key]);
}

export function refuses(settings: Pick<Settings, "resolved">, key: string): boolean {
  return settings.resolved?.issues.some((issue) => issue.key === key && issue.severity === "error") ?? false;
}

/** The mark of a value that is not the profile's, on any field. */
export function Marked({ on, children }: { on: boolean; children: ReactNode }) {
  return (
    <div className={styles.marked} data-on={on}>
      {children}
      {on ? <span className={styles.spoken}>differs from the profile</span> : null}
    </div>
  );
}

export interface SettingFieldProps {
  mode: Mode;
  name: string;
  settings: Settings;
  /** How many figures a number's field is wide, and how many it shows. */
  figures?: number | undefined;
  digits?: number | undefined;
}

export function SettingField({ mode, name, settings, figures, digits }: SettingFieldProps) {
  const spec = specOf(mode, name);
  const { overrides, onChange } = settings;
  if (spec.showWhen && !spec.showWhen.in.includes(overrides[spec.showWhen.key])) return null;
  return (
    <Marked on={differs(settings, name)}>
      <Control
        spec={spec}
        meta={metaOf(mode, name)}
        value={overrides[name]}
        invalid={refuses(settings, name)}
        figures={figures}
        digits={digits}
        onChange={(value) => onChange(name, value)}
      />
    </Marked>
  );
}
