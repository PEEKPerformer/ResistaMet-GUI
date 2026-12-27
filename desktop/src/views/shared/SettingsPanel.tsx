// The settings column of a measurement view: the mode's fields, its timing
// knobs, and whatever the view adds under them.

import type { ReactNode } from "react";
import { FieldRow, SettingsForm } from "../../components/forms/SettingsForm";
import { Button, Panel } from "../../components/ui";
import { FIELD_META, type Mode } from "../../generated/settings";
import type { Issue } from "../../lib/api";
import { MODE_FIELDS, MODE_TIMING, TIMING_FIELDS, type FieldGroup } from "../../lib/fields";
import styles from "./runView.module.css";
import type { Run } from "./useRun";

interface Props {
  mode: Mode;
  run: Pick<Run, "changed" | "reset" | "resets" | "locked" | "onChange">;
  /** The mode's own fields unless the view has reason to alter them. */
  groups?: FieldGroup[];
  /** Null when what the run uses is not known. */
  values: Record<string, unknown> | null;
  issues: Issue[];
  /** When the view has something to do before a value is stored. */
  onChange?: (key: string, value: unknown) => void;
  children?: ReactNode;
}

export function SettingsPanel({ mode, run, groups = MODE_FIELDS[mode], values, issues, onChange = run.onChange, children }: Props) {
  const disabled = run.locked;
  return (
    <aside className={styles.settings}>
      <Panel
        key={run.resets}
        title="Settings"
        bodyClassName={styles.settingsBody}
        actions={
          run.changed > 0 && !disabled ? (
            <Button size="sm" variant="ghost" onClick={run.reset} title={`${run.changed} ${run.changed === 1 ? "value differs" : "values differ"} from the profile`}>
              Reset to profile
            </Button>
          ) : undefined
        }
      >
        {values === null ? (
          <div className={styles.derived}>This run was started before this window could see it; its settings are not known here.</div>
        ) : (
          <>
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
          </>
        )}
      </Panel>
    </aside>
  );
}
