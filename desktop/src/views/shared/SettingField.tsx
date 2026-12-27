// One setting of a mode as a field of the strip: its kind and bounds come from
// the schema, its name and unit from lib/fields.ts. A value that is not the
// profile's carries a mark.

import type { ReactNode } from "react";
import { SettingField as Control } from "../../components/forms/SettingField";
import type { Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { metaOf, specOf } from "../../lib/fieldOf";
import { isHeld } from "../../lib/namedTest";
import { same, type Overrides } from "../../lib/overridesModel";
import type { RunTest } from "./runTest";
import styles from "./SettingField.module.css";

export interface Settings {
  overrides: Overrides;
  profile: Overrides | null;
  resolved: Resolved | null;
  test?: RunTest | null;
  onChange: (key: string, value: unknown) => void;
}

/** The test of this screen holds the setting. It has no field then: it is on
 *  the test's page with its reason, and there it can be changed. */
export function held({ test, overrides }: Pick<Settings, "test" | "overrides">, key: string): boolean {
  return isHeld(test?.definition, key, overrides[key]);
}

export function differs(settings: Pick<Settings, "overrides" | "profile">, key: string): boolean {
  return settings.profile !== null && key in settings.profile && !same(settings.overrides[key], settings.profile[key]);
}

export function refuses(settings: Pick<Settings, "resolved">, key: string): boolean {
  return settings.resolved?.issues.some((issue) => issue.key === key && issue.severity === "error") ?? false;
}

/** What the values on the tab were before anybody changed one. */
export const startedFrom = ({ test }: { test?: unknown }): "test" | "profile" => (test ? "test" : "profile");

/** The mark of a value that is not the one the tab started from, on any field. */
export function Marked({ settings, name, children }: { settings: Settings; name: string | readonly string[]; children: ReactNode }) {
  const on = [name].flat().some((key) => differs(settings, key));
  return (
    <div className={styles.marked} data-on={on}>
      {children}
      {on ? <span className="spoken">differs from the {startedFrom(settings)}</span> : null}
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
  if (held(settings, name)) return null;
  if (spec.showWhen && !spec.showWhen.in.includes(overrides[spec.showWhen.key])) return null;
  return (
    <Marked settings={settings} name={name}>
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
