// The settings column of a measurement view: the mode's fields, its timing
// knobs, and whatever the view adds under them.

import type { ReactNode } from "react";
import { FieldRow, SettingsForm } from "../../components/forms/SettingsForm";
import { Panel } from "../../components/ui";
import { FIELD_META, type Mode } from "../../generated/settings";
import type { Issue } from "../../lib/api";
import { MODE_FIELDS, MODE_TIMING, TIMING_FIELDS, type FieldGroup } from "../../lib/fields";
import styles from "./runView.module.css";

interface Props {
  mode: Mode;
  /** The mode's own fields unless the view has reason to alter them. */
  groups?: FieldGroup[];
  values: Record<string, unknown>;
  issues: Issue[];
  disabled: boolean;
  onChange: (key: string, value: unknown) => void;
  children?: ReactNode;
}

export function SettingsPanel({ mode, groups = MODE_FIELDS[mode], values, issues, disabled, onChange, children }: Props) {
  return (
    <aside className={styles.settings}>
      <Panel title="Settings" bodyClassName={styles.settingsBody}>
        <SettingsForm mode={mode} groups={groups} values={values} onChange={onChange} issues={issues} disabled={disabled} />
        <div className={styles.sectionTitle}>Timing</div>
        {TIMING_FIELDS.filter((f) => MODE_TIMING[mode].includes(f.key)).map((spec) => (
          <FieldRow
            key={spec.key}
            spec={spec}
            meta={FIELD_META.InstrumentSettings?.[spec.key] ?? {}}
            value={values[spec.key]}
            onChange={(v) => onChange(spec.key, v)}
            issue={issues.find((i) => i.key === spec.key)}
            disabled={disabled}
          />
        ))}
        {children}
      </Panel>
    </aside>
  );
}
