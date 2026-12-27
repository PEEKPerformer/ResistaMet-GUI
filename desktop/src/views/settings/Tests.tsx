// What a test starts from. A shipped test does not change: values of one's
// own are kept as a copy under a title, and one's own test takes them as its
// next version, because data files cite the version they were measured with.

import { useCallback, useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { CommitField } from "../../components/forms/CommitField";
import { SettingField } from "../../components/forms/SettingField";
import { FIELD_META, MODE_MODEL } from "../../generated/settings";
import type { Input, Listed, TestList } from "../../generated/tests";
import { MODE_LABEL } from "../../lib/fields";
import { PROFILE_GROUPS } from "../../lib/profileFields";
import { settingName, settingSpec, settingValue } from "../../lib/settingWords";
import { FixedField, Key, NumberField, Reason, Select, TextField } from "../../ui";
import { useForm, useKept } from "./form";
import { Group, Section } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

type Values = Record<string, unknown>;
interface Changes {
  settings: Values;
  inputs: Values;
}

const NONE: Changes = { settings: {}, inputs: {} };
const entries = <T,>(of: Record<string, T | undefined> | undefined): [string, T][] => Object.entries(of ?? {}).filter((entry): entry is [string, T] => entry[1] !== undefined);

export function Tests() {
  const api = useApi();
  const { username } = useForm().state;
  const [list, setList] = useState<TestList | null>(null);
  const [chosen, setChosen] = useKept<string | null>("test", null);
  const [changes, setChanges] = useKept<Record<string, Changes>>("test values", {});
  const { busy, error, ask } = useAsk();

  const read = useCallback(async () => setList(await api.tests(username)), [api, username]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => void ask("read", read), [read]);

  const test = list?.tests.find((t) => t.definition.id === chosen) ?? list?.tests[0];
  if (!list || !test) return <Section title="Tests">{error ? <Reason>{error}</Reason> : <p role="status">Reading the tests</p>}</Section>;
  const { id } = test.definition;

  const keep = (title: string, shared: boolean) =>
    ask("keep", async () => {
      const { settings, inputs } = changes[id] ?? NONE;
      const kept = await api.saveTest({ username, title, shared, based_on: { id }, settings: settings as Record<string, boolean | number | string>, inputs });
      await read();
      setChanges({ ...changes, [id]: NONE });
      setChosen(kept.definition.id);
    });
  const withdraw = () =>
    ask("withdraw", async () => {
      await api.withdrawTest(id, username, test.scope === "shared");
      setChosen(null);
      await read();
    });

  return (
    <Section title="Tests" note="What a test starts from. Files name the test and the version they were measured with.">
      <Select label="Test" figures={36} options={list.tests.map((t) => ({ value: t.definition.id, label: t.scope === "built-in" ? t.definition.title : `${t.definition.title} (${t.scope === "shared" ? "everybody's" : username}, version ${t.definition.version})` }))} value={id} onChange={setChosen} disabled={busy !== null} />
      <One key={`${id} ${test.definition.version}`} test={test} changes={changes[id] ?? NONE} onChange={(next) => setChanges({ ...changes, [id]: next })} busy={busy !== null} onKeep={keep} onWithdraw={() => void withdraw()} />
      {error ? <Reason>{error}</Reason> : null}
      {list.unreadable.map((broken) => (
        <Reason key={broken.id}>
          {broken.id} cannot be used: {broken.reason}
        </Reason>
      ))}
    </Section>
  );
}

interface OneProps {
  test: Listed;
  changes: Changes;
  onChange: (changes: Changes) => void;
  busy: boolean;
  onKeep: (title: string, shared: boolean) => void;
  onWithdraw: () => void;
}

function One({ test: { definition, scope }, changes, onChange, busy, onKeep, onWithdraw }: OneProps) {
  const { valueOf, state } = useForm();
  const own = scope !== "built-in";
  const [title, setTitle] = useState(own ? definition.title : `${definition.title}, ${state.username}`);
  const changed = Object.keys(changes.settings).length + Object.keys(changes.inputs).length > 0;
  const open = entries(definition.open);
  const fixed = entries(definition.fixed);
  const inputs = entries(definition.inputs);
  return (
    <>
      <p>
        {definition.purpose} <span className={styles.quiet}>{MODE_LABEL[definition.mode]}.</span>
      </p>
      {inputs.length > 0 ? (
        <Group title="Entered">
          <div className={styles.fields}>
            {inputs.map(([key, input]) => (
              <div key={key} className={styles.field}>
                <InputField input={input} value={key in changes.inputs ? changes.inputs[key] : input.default} onChange={(value) => onChange({ ...changes, inputs: { ...changes.inputs, [key]: value } })} />
                <div className={styles.notes}>{input.note}</div>
              </div>
            ))}
          </div>
        </Group>
      ) : null}
      {open.length > 0 ? (
        <Group title="Open">
          <div className={styles.fields}>
            {open.map(([key, { suggested, note }]) => {
              const spec = settingSpec(key);
              if (!spec) return null;
              const byProfile = suggested === undefined || suggested === null;
              const value = key in changes.settings ? changes.settings[key] : byProfile ? valueOf("measurement", key) : suggested;
              return (
                <div key={key} className={styles.field}>
                  <SettingField spec={spec} meta={metaOf(key, definition.mode)} value={value} onChange={(next) => onChange({ ...changes, settings: { ...changes.settings, [key]: next } })} disabled={busy} />
                  <div className={styles.notes}>
                    {key in changes.settings ? <p>{byProfile ? "The default" : settingValue(key, suggested)} until this is kept.</p> : byProfile ? <p>{state.username}'s default.</p> : null}
                    {note ? <p>{note}</p> : null}
                  </div>
                </div>
              );
            })}
          </div>
        </Group>
      ) : null}
      {fixed.length > 0 ? (
        <Group title="Fixed">
          <div className={styles.fields}>
            {fixed.map(([key, { value, reason }]) => (
              <div key={key} className={styles.field}>
                <FixedField label={settingSpec(key)?.label ?? settingName(key)} value={settingValue(key, value)} />
                <div className={styles.notes}>{reason}</div>
              </div>
            ))}
          </div>
        </Group>
      ) : null}
      <div className={styles.line}>
        {own ? null : <TextField label="Keep as" figures={36} value={title} onChange={setTitle} disabled={busy} />}
        <Key kind="primary" disabled={busy || !changed || title.trim().length < 3} onClick={() => onKeep(title.trim(), scope === "shared")}>
          {own ? `Keep as version ${definition.version + 1}` : "Keep"}
        </Key>
        <Key disabled={busy || !changed} onClick={() => onChange(NONE)}>
          Drop changes
        </Key>
        {own ? (
          <Key disabled={busy} onClick={onWithdraw}>
            Take off the list
          </Key>
        ) : null}
      </div>
    </>
  );
}

function InputField({ input, value, onChange }: { input: Input; value: unknown; onChange: (value: unknown) => void }) {
  const { label, kind = "number", unit, above, at_least: least } = input;
  if (kind === "text") return <CommitField label={label} figures={24} value={String(value ?? "")} onChange={(text) => onChange(text || null)} />;
  return (
    <NumberField
      label={label}
      unit={unit || undefined}
      value={typeof value === "number" ? value : null}
      // Left empty, it is asked for at the start.
      nullable
      placeholder="asked for"
      integer={kind === "whole number"}
      min={typeof above === "number" ? above + Number.EPSILON : (least ?? undefined)}
      onChange={onChange}
    />
  );
}

/** Bounds and choices, from the mode's model or the one all modes share. */
function metaOf(key: string, mode: Listed["definition"]["mode"]) {
  const shared = PROFILE_GROUPS.find(({ specs }) => specs.some((spec) => spec.key === key));
  return FIELD_META[MODE_MODEL[mode]]?.[key] ?? FIELD_META[shared?.model ?? ""]?.[key] ?? {};
}
