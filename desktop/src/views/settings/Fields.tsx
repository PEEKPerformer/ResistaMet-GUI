// The fields of one group of the profile, and what there is to say about each:
// what it was, where a screen has a value of its own, and, when asked for,
// what it does.

import { applying, SettingField } from "../../components/forms/SettingField";
import { FIELD_META } from "../../generated/settings";
import { dialledIn } from "../../lib/dialledIn";
import { explain } from "../../lib/explain";
import { MODE_LABEL, type FieldSpec } from "../../lib/fields";
import { plainMessage } from "../../lib/issueText";
import { same } from "../../lib/overridesModel";
import { settingValue } from "../../lib/settingWords";
import { resetWords, SAFE_RANGE, sweptField, type SweepSource } from "../../lib/sweep/plan";
import { giveBack, useAllTabs } from "../../state/overrides";
import { useForm } from "./form";
import styles from "./settings.module.css";

export interface FieldsProps {
  /** The section of the profile they are stored in. */
  stored: string;
  model: string;
  specs: readonly FieldSpec[];
  explained?: boolean | undefined;
  disabled?: boolean | undefined;
}

export function Fields({ stored, model, specs, explained = false, disabled = false }: FieldsProps) {
  const form = useForm();
  const valueOf = (key: string) => form.valueOf(stored, key) ?? FIELD_META[model]?.[key]?.default;
  return (
    <div className={styles.fields}>
      {applying({ fields: [...specs] }, valueOf).map((spec) => (
        <Field key={spec.key} {...{ spec: sweptField(spec, valueOf("sweep_source")), stored, model, explained, disabled, valueOf }} />
      ))}
    </div>
  );
}

interface FieldProps extends Required<Omit<FieldsProps, "specs">> {
  spec: FieldSpec;
  valueOf: (key: string) => unknown;
}

function Field({ spec, stored, model, explained, disabled, valueOf }: FieldProps) {
  const { state, set } = useForm();
  const tabs = useAllTabs();
  const meta = FIELD_META[model]?.[spec.key] ?? {};
  const value = valueOf(spec.key);
  // Its numbers are volts for one source and amps for the other: none is kept.
  const safe = spec.key === "sweep_source" ? SAFE_RANGE : null;
  const put = (next: unknown) => set(Object.entries({ [spec.key]: next, ...safe?.[next as SweepSource] }).map(([key, value]) => ({ section: stored, key, value })));
  const reset = safe !== null && Object.entries(safe[value as SweepSource]).every(([key, number]) => same(valueOf(key), number));

  const issue = state.issues.find((i) => i.section === stored && i.key === spec.key);
  const before = state.before[stored] ?? {};
  // A source goes back with the numbers it had: one of them by itself would
  // come back in the other unit.
  const swept = Object.keys(SAFE_RANGE.voltage);
  const was = swept.includes(spec.key) && "sweep_source" in before ? undefined : before[spec.key];
  const undo = () => set((safe === null ? [spec.key] : [spec.key, ...swept]).flatMap((key) => (key in before ? [{ section: stored, key, value: before[key] }] : [])));
  const { overriddenBy } = spec;
  const overridden = overriddenBy !== undefined && valueOf(overriddenBy.key) === overriddenBy.when;
  const sibling = spec.zeroLike === undefined ? undefined : valueOf(spec.zeroLike);
  const hint = overridden ? overriddenBy.hint : spec.hint;
  const about = explained ? explain(model, spec.key) : null;

  return (
    <div className={styles.field} data-wide={choiceLength(spec) > 20}>
      <SettingField
        spec={spec}
        meta={meta}
        value={value}
        onChange={put}
        invalid={issue !== undefined}
        disabled={disabled || overridden}
        zeroLike={typeof sibling === "number" && sibling !== 0 ? sibling : undefined}
      />
      <div className={styles.notes}>
        {issue ? <p className={styles.refused}>Not stored: {plainMessage(issue.message)}</p> : null}
        {was !== undefined ? (
          <p>
            Was {settingValue(spec.key, was, spec.unit)}.{" "}
            <button type="button" className={styles.link} aria-label={`Undo ${spec.label}`} onClick={undo}>
              Undo
            </button>
          </p>
        ) : null}
        {was !== undefined && reset ? <p role="status">{resetWords(value as SweepSource)}</p> : null}
        {dialledIn(tabs, state.username, spec.key, value).map((tab) => (
          <p key={tab.mode}>
            {MODE_LABEL[tab.mode]} is set to {settingValue(spec.key, tab.value, spec.unit)}.{" "}
            <button
              type="button"
              className={styles.link}
              aria-label={`Use this ${spec.label} in ${MODE_LABEL[tab.mode]}`}
              onClick={() => giveBack(tab.mode, spec.key, value)}
            >
              Use this one
            </button>
          </p>
        ))}
        {hint && !about ? <p>{hint}</p> : null}
        {about ? <p>{about}</p> : null}
      </div>
    </div>
  );
}

/** The letters of a choice whose options all stand in a row. */
const choiceLength = ({ options = {} }: FieldSpec): number => Object.values(options).join("").length;

/** What putting these fields back to the program's defaults would change. */
export function useReset(groups: readonly Pick<FieldsProps, "stored" | "model" | "specs">[]) {
  const { valueOf, set } = useForm();
  const changes = groups.flatMap(({ stored, model, specs }) =>
    specs.flatMap(({ key }) => {
      const byDefault = FIELD_META[model]?.[key]?.default;
      return byDefault === undefined || same(valueOf(stored, key), byDefault) ? [] : [{ section: stored, key, value: byDefault }];
    }),
  );
  return { count: changes.length, reset: () => set(changes) };
}
