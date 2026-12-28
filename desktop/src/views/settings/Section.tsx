// A section of Settings: its name, the keys that go for all of it, its fields.

import { useState, type ReactNode } from "react";
import { FIELD_META } from "../../generated/settings";
import { Key } from "../../ui";
import { Fields, useReset, type FieldsProps } from "./Fields";
import styles from "./settings.module.css";

export function Section({ title, note, actions, children }: { title: string; note?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className={styles.section} aria-label={title}>
      <header className={styles.head}>
        <h1>{title}</h1>
        {actions ? <div className={styles.keys}>{actions}</div> : null}
      </header>
      {note ? <p className={styles.note}>{note}</p> : null}
      {children}
    </section>
  );
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={styles.group} aria-label={title}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}

/** One of a <dl>. */
export function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

export interface FieldGroupProps extends Pick<FieldsProps, "stored" | "model" | "specs"> {
  title?: string | undefined;
}

/** A section that is fields and no more: explained on request, and put back
 *  to the program's defaults with one key, each value then undoable. */
export function FieldSection({ title, note, groups, children }: { title: string; note?: ReactNode; groups: readonly FieldGroupProps[]; children?: ReactNode }) {
  const [explained, setExplained] = useState(false);
  const { count, reset } = useReset(groups);
  const explainable = groups.some(({ model, specs }) => specs.some(({ key }) => FIELD_META[model]?.[key]?.description));
  return (
    <Section
      title={title}
      note={note}
      actions={
        <>
          {explainable ? (
            <Key size="small" aria-pressed={explained} onClick={() => setExplained(!explained)}>
              Explain
            </Key>
          ) : null}
          {count > 0 ? (
            <Key size="small" onClick={reset}>
              Back to defaults
            </Key>
          ) : null}
        </>
      }
    >
      {groups.map(({ title: name, ...group }) =>
        name ? (
          <Group key={name} title={name}>
            <Fields {...group} explained={explained} />
          </Group>
        ) : (
          <Fields key={group.model} {...group} explained={explained} />
        ),
      )}
      {children}
    </Section>
  );
}
